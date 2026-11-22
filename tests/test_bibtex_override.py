from sherborn.bibliography.extractor import parse_bibtex_entry
from sherborn.exporters.bibtex import build_bibtex_entry
from sherborn.exporters.citation_text import format_citation_text

OVERRIDE = {
    "authors": "Bechyné, Jan and Springlová de Bechyné, Bohumila",
    "year": "1975",
    "title": "Notas sobre la serie filética de Monomacra",
    "journal": "Revista de la Facultad de Agronomía (Maracay)",
    "volume": "8",
    "pages": "25-140",
    "doi": "",
}


def test_override_entry_yields_citation_text_without_doi():
    bib = build_bibtex_entry(
        doi=None, citation=None, keywords=["Monomacra"], fallback_key="x",
        use_network=False, override=OVERRIDE,
    )
    fields = parse_bibtex_entry(bib)
    assert fields["year"] == "1975"
    assert fields["keywords"] == "Monomacra"
    text = format_citation_text(bib)
    assert text.startswith("Bechyné J, Springlová De Bechyné B. 1975. Notas")
    assert text.endswith("8:25-140")


def test_no_override_keeps_old_fallback():
    bib = build_bibtex_entry(
        doi=None, citation=None, keywords=["A b"], fallback_key="doc1",
        use_network=False,
    )
    assert format_citation_text(bib) is None
