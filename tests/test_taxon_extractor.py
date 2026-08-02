from __future__ import annotations

from sherborn.document.models import Document, Heading
from sherborn.extractors.taxon import TaxonExtractor, TaxonHeadingClassifier, TaxonNameKind


def _claims_by_name(claims, name):
    return [c for c in claims if c.scientific_name == name]


def test_bare_suprageneric_heading_without_author_is_recognized():
    # Real gap: "## Naucoridae" / "## Ambrysinae" style plain section
    # dividers (no author/year attached) were previously invisible to the
    # classifier entirely -- only "Name Author, Year" suprageneric
    # headings were recognized.
    result = TaxonHeadingClassifier().classify("Naucoridae", is_heading=True)

    assert result.kind is TaxonNameKind.GENUS
    assert result.rank == "family"
    assert result.genus == "Naucoridae"
    assert result.authorship is None


def test_bare_heading_without_iczn_suffix_is_not_a_taxon():
    # A bare capitalized word with no recognized family-group suffix must
    # not be swept up as a taxon -- otherwise an ordinary section heading
    # risks being misread as a new suprageneric claim.
    result = TaxonHeadingClassifier().classify("Overview", is_heading=True)

    assert result.kind is TaxonNameKind.NOT_A_TAXON


def test_bare_suprageneric_only_recognized_as_heading():
    # Same text on a Paragraph node must not match -- mirrors the
    # existing is_heading restriction on _BARE_SUPRASPECIFIC_RE.
    result = TaxonHeadingClassifier().classify("Naucoridae", is_heading=False)

    assert result.kind is TaxonNameKind.NOT_A_TAXON


def test_genus_embedded_only_in_species_heading_gets_synthesized_ancestor():
    # The real bug: Australambrysus never gets its own "Genus X Author,
    # Year" banner -- it only ever appears embedded in a species heading,
    # under a Naucoridae -> Ambrysinae heading pair. Without synthesis,
    # its species had a parent_name resolving to nothing on export.
    document = Document(
        nodes=[
            Heading(level=2, text="Naucoridae"),
            Heading(level=2, text="Ambrysinae"),
            Heading(level=2, text="Australambrysus aguaro Sites, 2023"),
        ]
    )
    claims = TaxonExtractor().extract(document)

    family = _claims_by_name(claims, "Naucoridae")
    subfamily = _claims_by_name(claims, "Ambrysinae")
    genus = _claims_by_name(claims, "Australambrysus")
    species = _claims_by_name(claims, "Australambrysus aguaro")

    assert len(family) == 1 and family[0].parent_name is None
    assert len(subfamily) == 1 and subfamily[0].parent_name == "Naucoridae"
    assert len(genus) == 1
    assert genus[0].parent_name == "Ambrysinae"
    assert genus[0].confidence == 0.5  # inferred, not a real heading match
    assert genus[0].extractor == "TaxonExtractor.implicit_ancestor"
    assert len(species) == 1 and species[0].parent_name == "Australambrysus"


def test_second_species_same_genus_does_not_duplicate_synthesized_genus():
    document = Document(
        nodes=[
            Heading(level=2, text="Naucoridae"),
            Heading(level=2, text="Ambrysinae"),
            Heading(level=2, text="Australambrysus aguaro Sites, 2023"),
            Heading(level=2, text="Australambrysus margaritifer Jordão, 2024"),
        ]
    )
    claims = TaxonExtractor().extract(document)

    assert len(_claims_by_name(claims, "Australambrysus")) == 1
    assert len(_claims_by_name(claims, "Australambrysus aguaro")) == 1
    assert len(_claims_by_name(claims, "Australambrysus margaritifer")) == 1


def test_new_family_heading_resets_subfamily_context():
    document = Document(
        nodes=[
            Heading(level=2, text="Naucoridae"),
            Heading(level=2, text="Ambrysinae"),
            Heading(level=2, text="Helotrephidae"),  # new family
            Heading(level=2, text="Neotrephinae"),  # new subfamily, under Helotrephidae
            Heading(level=2, text="Paratrephes hintoni China, 1940"),
        ]
    )
    claims = TaxonExtractor().extract(document)

    helotrephidae = _claims_by_name(claims, "Helotrephidae")[0]
    neotrephinae = _claims_by_name(claims, "Neotrephinae")[0]
    genus = _claims_by_name(claims, "Paratrephes")[0]

    # Helotrephidae is a family, coarser than the previously tracked
    # Ambrysinae (a subfamily) -- must not inherit it as a parent.
    assert helotrephidae.parent_name is None
    assert neotrephinae.parent_name == "Helotrephidae"
    assert genus.parent_name == "Neotrephinae"


def test_title_parenthetical_seeds_family_and_subfamily():
    # scarabaeidae_docling.md never repeats "Scarabaeidae"/"Scarabaeinae"
    # as an in-body heading -- the title's parenthetical scope is the
    # only ancestor signal available at all for genera in that document.
    document = Document(
        nodes=[Heading(level=2, text="Agamopus Bates, 1887")],
    )
    extractor = TaxonExtractor(
        document_title=(
            "The dung beetles of Venezuela (Coleoptera: Scarabaeidae: "
            "Scarabaeinae): catalogue and updated distribution"
        )
    )
    claims = extractor.extract(document)

    family = _claims_by_name(claims, "Scarabaeidae")[0]
    subfamily = _claims_by_name(claims, "Scarabaeinae")[0]
    genus = _claims_by_name(claims, "Agamopus")[0]

    assert family.parent_name is None
    assert subfamily.parent_name == "Scarabaeidae"
    assert genus.parent_name == "Scarabaeinae"
    assert genus.extractor == "TaxonExtractor"  # a REAL heading match, not synthesized


def test_title_without_iczn_suffix_is_not_seeded():
    # The parenthetical convention isn't universal -- a title whose
    # parenthetical words don't carry a real family/subfamily suffix must
    # not seed a wrong ancestor.
    document = Document(nodes=[Heading(level=2, text="Agamopus Bates, 1887")])
    extractor = TaxonExtractor(
        document_title="A study of beetles (Coleoptera: Something: Otherword)"
    )
    claims = extractor.extract(document)

    assert _claims_by_name(claims, "Something") == []
    assert _claims_by_name(claims, "Otherword") == []
    assert _claims_by_name(claims, "Agamopus")[0].parent_name is None
