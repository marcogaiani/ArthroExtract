from __future__ import annotations

import pytest

from sherborn.document.models import Document, Heading, Paragraph
from sherborn.extractors.taxon import (
    TaxonExtractor,
    TaxonHeadingClassifier,
    TaxonNameKind,
    _apply_venezuela_flags,
)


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


def test_bare_allcaps_heading_with_no_citation_is_not_a_taxon():
    # Real bug found in 1970_Separata_182: front-matter noise like
    # "## ZOOLOGISCHEN STAATSSAMMLUNG" (the journal's own name, part of a
    # docling-duplicated title block) matched _ALLCAPS_SPECIES_RE as an
    # INCOMPLETE species (its trailing author/year group was optional),
    # which in turn triggered a bogus synthesized "new genus" claim for
    # "Zoologischen". A bare all-caps two-word heading with nothing else
    # on the line must not be treated as a taxon at all.
    result = TaxonHeadingClassifier().classify(
        "ZOOLOGISCHEN STAATSSAMMLUNG", is_heading=True
    )

    assert result.kind is TaxonNameKind.NOT_A_TAXON


def test_allcaps_species_with_real_citation_still_matches():
    result = TaxonHeadingClassifier().classify(
        "ACANTHONYCHA COSTATIPENNIS JACOBY, 1904", is_heading=True
    )

    assert result.kind is TaxonNameKind.SPECIES
    assert result.genus == "Acanthonycha"
    assert result.species == "costatipennis"


def test_bare_hyphen_is_not_a_species_epithet():
    # Real bug found in 1975_Separata_189: a distribution-list fragment
    # "Colombia - Venezuela", split by docling so only "Colombia -"
    # reached its own node, matched as genus="Colombia" species="-" (a
    # bare hyphen satisfied the old character class) and became a bogus
    # synonym claim.
    result = TaxonHeadingClassifier().classify("Colombia -", is_heading=True)

    assert result.kind is TaxonNameKind.NOT_A_TAXON


def test_implicit_genus_not_synthesized_from_incomplete_match():
    # Even if some other bug lets a bare non-taxonomic heading through as
    # an INCOMPLETE fragment, it must not manufacture a new-genus claim --
    # that's a real Drupal-bound taxonomy term, not something to propose
    # from a low-confidence guess.
    document = Document(nodes=[Heading(level=2, text="Something Weird")])
    claims = TaxonExtractor().extract(document)

    assert _claims_by_name(claims, "Something") == []


def test_leading_artifact_variants_are_stripped():
    # The marginal-status glyph OCRs to a much wider variety of single
    # characters than originally handled -- confirmed across
    # 1975_Separata_189 and 1978_Separata_194 (digit with no period,
    # lowercase x, and several typographic symbols distinct from the
    # plain capital-letter/*/& case already covered).
    cases = [
        ("7 Heikertingeria seminigra", "Heikertingeria", "seminigra"),
        ("× Heikertingeria sucrensis n. sp.", "Heikertingeria", "sucrensis"),
        ("x Coroicona ahena n. sp.", "Coroicona", "ahena"),
        ("‹ Coroicona coelia n. sp.", "Coroicona", "coelia"),
        ("~ Diphaulaca wagneri", "Diphaulaca", "wagneri"),
        ("+ Chalatenanganya frontalis", "Chalatenanganya", "frontalis"),
    ]
    classifier = TaxonHeadingClassifier()
    for text, genus, species in cases:
        result = classifier.classify(text, is_heading=True)
        assert result.genus == genus, text
        assert result.species == species, text

    # A numbered French/German section heading ("I. Caracteres du...",
    # "2. Habrophorini...") must NOT be mistaken for this glyph -- the
    # digit-artifact form is only a bare digit with no period.
    result = classifier.classify("2. Habrophorini triste", is_heading=True)
    assert result.kind is not TaxonNameKind.SPECIES


def test_html_entity_leading_artifact_is_stripped():
    # "&lt;" unescapes to "<" before _LEADING_ARTIFACT_RE runs.
    result = TaxonHeadingClassifier().classify(
        "&lt; Monomacra sesquifasciata impulsa n. subsp.", is_heading=True
    )

    assert result.genus == "Monomacra"
    assert result.subspecies == "impulsa"


def test_trinomial_subspecies_is_recognized():
    # Real gap: "Acanthonycha jacobyi cojedenya n. subsp." was completely
    # invisible (docs/roadmap.md's "trinomial/subspecies support" item).
    result = TaxonHeadingClassifier().classify(
        "Acanthonycha jacobyi cojedenya n. subsp.", is_heading=True
    )

    assert result.kind is TaxonNameKind.SPECIES
    assert result.rank == "subspecies"
    assert result.genus == "Acanthonycha"
    assert result.species == "jacobyi"
    assert result.subspecies == "cojedenya"


def test_subspecies_claim_parents_to_binomial_and_synthesizes_it():
    # A subspecies never given its own species-level heading in the same
    # document (the common case -- the paper only ever describes the
    # subspecies) needs its binomial synthesized, the same way a
    # genus-less species already gets its genus synthesized -- otherwise
    # it's an orphan on export, per arthropoda.net's own convention that
    # a Subspecies row's parent is the species, not the bare genus.
    document = Document(
        nodes=[Heading(level=2, text="Acanthonycha jacobyi cojedenya n. subsp.")]
    )
    claims = TaxonExtractor().extract(document)

    genus = _claims_by_name(claims, "Acanthonycha")[0]
    species = _claims_by_name(claims, "Acanthonycha jacobyi")[0]
    subspecies = _claims_by_name(claims, "Acanthonycha jacobyi cojedenya")[0]

    assert genus.rank == "genus"
    assert species.rank == "species"
    assert species.parent_name == "Acanthonycha"
    assert subspecies.rank == "subspecies"
    assert subspecies.parent_name == "Acanthonycha jacobyi"


def test_subspecies_does_not_duplicate_an_existing_species_claim():
    document = Document(
        nodes=[
            Heading(level=2, text="Acanthonycha jacobyi Author, 1950"),
            Heading(level=2, text="Acanthonycha jacobyi cojedenya n. subsp."),
        ]
    )
    claims = TaxonExtractor().extract(document)

    assert len(_claims_by_name(claims, "Acanthonycha jacobyi")) == 1


def test_subspecies_account_is_scanned_for_venezuela_evidence():
    # Real bug found regenerating the full corpus: a subspecies account is
    # structurally identical to a species one (its own type locality,
    # material examined, etc.), but _apply_venezuela_flags was gated to
    # rank == "species" only -- every subspecies claim got
    # described_from_venezuela left unset (never even scanned), so NONE
    # could ever reach venezuela_claims.csv or the Drupal export no
    # matter what its account actually said.
    document = Document(
        nodes=[
            Heading(level=2, text="Dinaltica bogotana bucalis n. subsp."),
            Paragraph(text="Venezuela, Tachira: San Cristobal, 1000 m, 1965."),
        ]
    )
    claims = TaxonExtractor().extract(document)

    subspecies = _claims_by_name(claims, "Dinaltica bogotana bucalis")[0]
    assert subspecies.described_from_venezuela is True


def test_bare_venezuela_locality_with_no_label_is_detected():
    # Real bug: 1970_Separata_181/1971_Separata_183/1975_Separata_189 (the
    # whole Bechyné/Springlová de Bechyné Separata corpus) never use a
    # "Type locality:" label at all -- the account's first sentence right
    # after the heading IS the type locality, completely unlabeled. This
    # left described_from_venezuela unset even for species plainly
    # described from Venezuela, so venezuela_claims.csv came out empty.
    document = Document(
        nodes=[
            Heading(level=2, text="Acallepitrix dissimulans n. sp."),
            Paragraph(text="Venezuela, Monagas: Caripe, 12-IX-1965 (F. Fernandez Yepez)."),
            Paragraph(text="Long. 2 mm."),
        ]
    )
    classifier = TaxonHeadingClassifier()
    classified = [
        (node, classifier.classify(node.text, is_heading=isinstance(node, Heading)), node.text)
        for node in document.nodes
    ]

    from sherborn.claims.models import TaxonClaim

    claim = TaxonClaim(scientific_name="Acallepitrix dissimulans", rank="species")
    _apply_venezuela_flags(claim, classified, 0)

    assert claim.described_from_venezuela is True
    assert claim.type_locality_text.startswith("Venezuela")


def test_bare_locality_for_other_country_is_not_flagged():
    document = Document(
        nodes=[
            Heading(level=2, text="Acallepitrix sulcatipennis n. sp."),
            Paragraph(text="Bolivia : Yungas del Palmar, 2000 m, III-1956."),
        ]
    )
    classifier = TaxonHeadingClassifier()
    classified = [
        (node, classifier.classify(node.text, is_heading=isinstance(node, Heading)), node.text)
        for node in document.nodes
    ]

    from sherborn.claims.models import TaxonClaim

    claim = TaxonClaim(scientific_name="Acallepitrix sulcatipennis", rank="species")
    _apply_venezuela_flags(claim, classified, 0)

    assert claim.described_from_venezuela is not True


def test_new_species_paragraph_is_not_a_synonym_of_the_account_above():
    document = Document(
        nodes=[
            Heading(level=2, text="Exora olivacea (Fabricius, 1801)"),
            Paragraph(text="Zepherina tiarensis n. sp."),
            Paragraph(text="VENEZUELA, Miranda: Los Teques."),
        ]
    )
    claim = _claims_by_name(TaxonExtractor().extract(document), "Zepherina tiarensis")[0]

    assert claim.taxonomic_status is None
    assert claim.parent_name == "Zepherina"
    assert claim.material_examined_venezuela


def test_account_headings_with_status_notes_or_yearless_author():
    classify = TaxonHeadingClassifier().classify
    combination = classify("Brachypnoea humeralis (nov. comb.)", is_heading=True)
    lato = classify("Maecolaspis lebasi s. lat.")
    yearless = classify("Platyphora pura (Stäl)", is_heading=True)

    assert combination.kind is TaxonNameKind.SPECIES
    assert combination.original_combination is False
    assert lato.species == "lebasi" and lato.opens_account
    assert yearless.authorship == "Stäl"


def test_section_titles_and_year_ranges_are_not_taxa():
    classify = TaxonHeadingClassifier().classify
    for text in (
        "Materials and Methods",
        "Sociedad Venezolana de Entomología Directiva 1997-1999",
    ):
        assert classify(text, is_heading=True).kind is TaxonNameKind.NOT_A_TAXON


def test_unmarked_trinomial_needs_repeated_epithet_or_known_binomial():
    document = Document(
        nodes=[
            Heading(level=2, text="Diabrotica speciosa s. lat."),
            Heading(level=2, text="Diabrotica speciosa amabilis"),
            Heading(level=2, text="Brachypnoea atra atra"),
            Heading(level=2, text="Orbitas muy lisas"),
        ]
    )
    names = {c.scientific_name for c in TaxonExtractor().extract(document)}

    assert {"Diabrotica speciosa amabilis", "Brachypnoea atra atra"} <= names
    assert "Orbitas muy lisas" not in names


def test_later_species_account_replaces_synthesized_one():
    document = Document(
        nodes=[
            Heading(level=2, text="Sphaeropis aeruginosa aeruginosa"),
            Heading(level=2, text="Sphaeropis aeruginosa s. lat."),
        ]
    )
    claims = TaxonExtractor().extract(document)

    assert len(_claims_by_name(claims, "Sphaeropis aeruginosa")) == 1


def test_known_misprinted_genus_is_corrected_but_evidence_keeps_print():
    document = Document(
        nodes=[
            Heading(level=2, text="Gynandrobrotica equestris s. lat."),
            Heading(level=2, text="Gynandrobotica equestris mimula (n. comb.)"),
        ]
    )
    extractor = TaxonExtractor(
        name_corrections={"Gynandrobotica": "Gynandrobrotica"}
    )
    claims = extractor.extract(document)

    claim = _claims_by_name(claims, "Gynandrobrotica equestris mimula")[0]
    assert claim.parent_name == "Gynandrobrotica equestris"
    assert claim.evidence[0].text.startswith("Gynandrobotica")
    assert not any("Gynandrobotica" in c.scientific_name for c in claims)


def test_binomial_correction_carries_to_subspecies_and_nominate_epithet():
    document = Document(
        nodes=[
            Heading(level=2, text="Dircema nigripenne s. lat."),
            Heading(level=2, text="Dircema nigripenne nigripenne"),
        ]
    )
    extractor = TaxonExtractor(
        name_corrections={"Dircema nigripenne": "Dircema nigripennis"}
    )
    claims = {c.scientific_name: c for c in extractor.extract(document)}

    assert "Dircema nigripennis" in claims
    nominate = claims["Dircema nigripennis nigripennis"]
    assert nominate.parent_name == "Dircema nigripennis"


def test_species_inherits_venezuela_record_from_its_subspecies():
    document = Document(
        nodes=[
            Heading(level=2, text="Maecolaspis lebasi s. lat."),
            Heading(level=2, text="Maecolaspis lebasi lebasi"),
            Paragraph(text="VENEZUELA, Aragua: Maracay."),
            Heading(level=2, text="Diabrotica speciosa s. lat."),
            Heading(level=2, text="Diabrotica speciosa amabilis"),
            Paragraph(text="BRASIL: Para."),
        ]
    )
    claims = {c.scientific_name: c for c in TaxonExtractor().extract(document)}

    species = claims["Maecolaspis lebasi"]
    assert species.subspecies_venezuela == ["Maecolaspis lebasi lebasi"]
    assert species.venezuela_reliability == "confirmed"
    assert species.document_roles == ["record"]
    assert not species.material_examined_venezuela
    assert claims["Diabrotica speciosa"].subspecies_venezuela == []


def test_pen_marks_after_status_markers_are_ignored():
    classify = TaxonHeadingClassifier().classify
    new = classify("Genaphthona pryscilla n. sp. X", is_heading=True)
    comb = classify("Genaphthona coelestina (n. comb.) ^")

    assert new.species == "pryscilla" and new.is_new_species
    assert comb.species == "coelestina" and comb.opens_account


def test_new_nominate_subspecies_and_paragraph_trinomial_combination():
    document = Document(
        nodes=[
            Paragraph(text="Genaphthona lioptera lioptera (n, comb.) X"),
            Heading(level=2, text="Brasilaphthona virginia virginia n. sp."),
        ]
    )
    names = {c.scientific_name for c in TaxonExtractor().extract(document)}

    assert "Genaphthona lioptera lioptera" in names
    assert "Brasilaphthona virginia virginia" in names


def test_closing_country_range_counts_as_distribution():
    document = Document(
        nodes=[
            Heading(level=2, text="Brasilaphthona frontalis (n. comb.)"),
            Paragraph(text="Aphthona frontalis Harold, 1876, Col. Hefte 15, p. 22."),
            Paragraph(text="Colombia - Venezuela."),
        ]
    )
    claim = _claims_by_name(
        TaxonExtractor().extract(document), "Brasilaphthona frontalis"
    )[0]

    assert claim.broad_distribution_venezuela
    assert claim.distribution_text == "Colombia - Venezuela"


def test_trinomial_name_correction():
    document = Document(
        nodes=[Heading(level=2, text="Maecolaspis lebasi precipitata n. subsp.")]
    )
    extractor = TaxonExtractor(
        name_corrections={
            "Maecolaspis lebasi precipitata": "Maecolaspis lebasi praecipitata"
        }
    )
    names = {c.scientific_name for c in extractor.extract(document)}

    assert "Maecolaspis lebasi praecipitata" in names
    assert "Maecolaspis lebasi precipitata" not in names


def _extract(*nodes):
    document = Document(parser="test", parser_version="0")
    document.nodes.extend(nodes)
    return {c.scientific_name: c for c in TaxonExtractor().extract(document)}


def test_heading_split_before_new_species_marker_is_rejoined():
    claims = _extract(Heading(level=2, text="Capraita paramysia"), Heading(level=2, text="n. sp."))

    assert claims["Capraita paramysia"].document_roles == ["original_description"]


def test_locality_list_goes_to_the_authored_trinomial_that_precedes_it():
    # Real bug: the second account's heading was unread, so the first species
    # was given its Venezuela record.
    claims = _extract(
        Heading(level=2, text="Alagoasa cribriceps Schaufuss, 1874"),
        Paragraph(text="Kolumbien."),
        Heading(level=2, text="Alagoasa trifasciata trifasciata Fabricius, 1801"),
        Paragraph(text="Brasilien: Amapa."),
        Paragraph(text="Venezuela, Bolivar: Kanarakuni, 450 m."),
    )

    assert not claims["Alagoasa cribriceps"].material_examined_venezuela
    assert claims["Alagoasa trifasciata trifasciata"].material_examined_venezuela


def test_literature_citation_is_not_a_locality_list():
    claims = _extract(
        Heading(level=2, text="Ateuchus candezei (Harold, 1868)"),
        Paragraph(text="Choeridium candezei Harold, 1868: 1."),
        Paragraph(text="Roze 1955: 43 (Venezuela: Miranda: Baruta)."),
    )

    assert not claims["Ateuchus candezei"].material_examined_venezuela


@pytest.mark.parametrize(
    "boundary",
    [
        Paragraph(text="3(4) Ausser dem rosaroten Basalfleck."),
        Paragraph(text="Syphraea speciosa petulans HarOLD (nov. comb.)"),
        Paragraph(text="Brasilapthona cryptomorpha aurulenta n. subps."),
        Heading(level=2, text="3. GEN. STRABALA"),
        Heading(level=2, text="x Heikertingeria avila sp. geogr."),
    ],
)
def test_text_after_another_taxons_opening_is_not_attributed(boundary):
    claims = _extract(
        Heading(level=2, text="Syphraea bordoni n. sp."),
        Paragraph(text="Negra, superficie brillante."),
        boundary,
        Paragraph(text="Venezuela, Miranda: El Jarillo, 1500 m."),
    )

    assert not claims["Syphraea bordoni"].material_examined_venezuela


def test_marker_heading_does_not_merge_into_section_labels():
    claims = _extract(Heading(level=2, text="Material examined"), Heading(level=2, text="Paralectotype"))

    assert claims == {}
