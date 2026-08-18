from __future__ import annotations

from sherborn.exporters.citation_text import format_citation_text


def test_matches_production_citation_style():
    # Same shape already live in
    # ~/Projects/chrysomelidae-drupal/web/sites/default/files/feeds/*/*.csv:
    # "Bechyné J, Bechyné BS. 1965. Notes sur les Chrysomelidae s.str. de
    # Venezuela et des pays limitrophes. Revista de la Facultad de
    # Agronomía (Maracay). 3:44–110"
    bibtex_text = (
        "@article{key, "
        "author={Bechyné, Jan and Bechyné, Bibi Sonia}, "
        "year={1965}, "
        "title={Notes sur les Chrysomelidae s.str. de Venezuela et des pays limitrophes}, "
        "journal={Revista de la Facultad de Agronomía (Maracay)}, "
        "volume={3}, "
        "pages={44-110}}"
    )

    result = format_citation_text(bibtex_text)

    assert result == (
        "Bechyné J, Bechyné BS. 1965. "
        "Notes sur les Chrysomelidae s.str. de Venezuela et des pays limitrophes. "
        "Revista de la Facultad de Agronomía (Maracay). 3:44-110"
    )


def test_handles_all_caps_crossref_style_names():
    # Real Sherborn .bib output for a DOI-resolved document
    # (data/output/Belostoma_zecai.bib): Crossref returns names in
    # all-caps "SURNAME, GIVEN NAMES" form.
    bibtex_text = (
        "@article{key, "
        "author={STEFANELLO, FABIANO and AZEVÊDO, CARLOS AUGUSTO SILVA DE}, "
        "year={2024}, "
        "title={New species and new records of Belostoma}, "
        "journal={Zootaxa}, "
        "volume={5497}, "
        "pages={591-600}}"
    )

    result = format_citation_text(bibtex_text)

    assert result == (
        "Stefanello F, Azevêdo CASD. 2024. "
        "New species and new records of Belostoma. Zootaxa. 5497:591-600"
    )


def test_returns_none_when_no_doi_ever_resolved():
    # Real case: data/output/12-Morales-3241.bib has only a @misc stub
    # with keywords, no author/year/title at all.
    bibtex_text = "@misc{key,\n  keywords = {Genusa speciesa},\n}"

    assert format_citation_text(bibtex_text) is None


def test_returns_none_for_empty_bibtex():
    assert format_citation_text(None) is None
    assert format_citation_text("") is None
