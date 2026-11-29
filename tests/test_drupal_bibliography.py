from __future__ import annotations

import csv
from pathlib import Path

from sherborn.bibliography.extractor import parse_bibtex_entry
from sherborn.exporters.citation_text import format_citation_text
from sherborn.exporters.drupal_bibliography import build_reference_row
from sherborn.exporters.site_snapshot import (
    SNAPSHOT_FILES,
    DocumentReference,
    SiteSnapshot,
    resolve_reference,
)

# Real DOI-negotiated record (1137_Leavengood_2025.bib) whose citekey
# contains a stray comma-separated second token before any real field --
# the exact shape that broke a naive "split citekey at first comma" parse.
_MALFORMED_CITEKEY_BIBTEX = (
    " @article{Leavengood_Jr__2025, jr._hodecek_2025, "
    "title={New records of South American Coreidae (Hemiptera: Heteroptera: Coreoidea)}, "
    "ISSN={1942-1354}, url={http://dx.doi.org/10.64338/im.1137.ha5or}, "
    "DOI={10.64338/im.1137.ha5or}, journal={Insecta Mundi}, "
    "publisher={Center for Systematic Entomology}, "
    "author={Leavengood, Jr., John M. and Hodecek, Jiri}, year={2025}, month=Aug, "
    "pages={1–5},\n  keywords = {Acanthocephalini, Anisoscelini}\n}"
)

_CLEAN_BIBTEX = (
    "@article{Ferreira_2026, "
    "title={A revised morphology-based phylogeny}, volume={84}, "
    "ISSN={1863-7221}, DOI={10.3897/asp.84.e154913}, number={2}, "
    "journal={Arthropod Systematics &amp; Phylogeny}, "
    "author={Ferreira, Gabriel S. and Roza, André Silva}, "
    "year={2026}, month=Mar, pages={235–251}\n}"
)


def test_parse_bibtex_entry_survives_malformed_citekey():
    fields = parse_bibtex_entry(_MALFORMED_CITEKEY_BIBTEX)

    assert fields["_entry_type"] == "article"
    assert fields["author"] == "Leavengood, Jr., John M. and Hodecek, Jiri"
    assert fields["title"] == (
        "New records of South American Coreidae (Hemiptera: Heteroptera: Coreoidea)"
    )
    assert fields["journal"] == "Insecta Mundi"
    assert fields["year"] == "2025"
    assert fields["doi"] == "10.64338/im.1137.ha5or"


def test_parse_bibtex_entry_unescapes_html_entities():
    fields = parse_bibtex_entry(_CLEAN_BIBTEX)

    assert fields["journal"] == "Arthropod Systematics & Phylogeny"
    assert fields["number"] == "2"


def test_parse_bibtex_entry_handles_misc_stub():
    fields = parse_bibtex_entry("@misc{12_Morales_3241,\n  keywords = {A, B},\n}")

    assert fields["_entry_type"] == "misc"
    assert fields["keywords"] == "A, B"
    assert "author" not in fields


def test_reference_row_has_the_feed_columns():
    reference = DocumentReference("ABCD2345", "Ferreira GS. 2026. Title.", "en", False)

    row = build_reference_row(_CLEAN_BIBTEX, reference)

    assert list(row) == ["Key", "authors", "titulo", "citation_text", "Date", "idioma"]
    assert row["Key"] == "ABCD2345"
    assert row["authors"] == "Ferreira, Gabriel S.; Roza, André Silva"
    assert row["titulo"] == "A revised morphology-based phylogeny"
    assert row["citation_text"] == "Ferreira GS. 2026. Title."
    assert row["Date"] == "2026"
    assert row["idioma"] == "en"


def test_resolve_new_reference_is_deterministic():
    first = resolve_reference("doc", _CLEAN_BIBTEX, SiteSnapshot(), {})
    second = resolve_reference("doc", _CLEAN_BIBTEX, SiteSnapshot(), {})

    assert first == second
    assert len(first.key) == 8
    assert not first.on_site


def test_pinned_reference_on_site_uses_the_sites_citation_text():
    site = SiteSnapshot(references={"SITEKEY1": "Hand corrected citation."})
    pins = {"doc": {"key": "SITEKEY1", "language": "es"}}

    reference = resolve_reference("doc", _CLEAN_BIBTEX, site, pins)

    assert reference == DocumentReference(
        "SITEKEY1", "Hand corrected citation.", "es", True
    )


def test_unpinned_reference_is_recognised_by_its_citation_text():
    citation = format_citation_text(_CLEAN_BIBTEX)
    site = SiteSnapshot(references={"OTHERKEY": citation})

    reference = resolve_reference("doc", _CLEAN_BIBTEX, site, {})

    assert reference.key == "OTHERKEY"
    assert reference.on_site


def test_pinned_key_is_kept_for_a_site_without_the_reference():
    pins = {"doc": {"key": "SITEKEY1", "language": "es"}}

    reference = resolve_reference("doc", _CLEAN_BIBTEX, SiteSnapshot(), pins)

    assert reference.key == "SITEKEY1"
    assert not reference.on_site


def test_document_without_metadata_or_site_record_is_unresolved():
    assert resolve_reference("doc", None, SiteSnapshot(), {}) is None


def test_site_snapshot_loads_what_the_pull_script_writes(tmp_path):
    rows = {
        "taxa.csv": ["Genusa", "guid-1", "genus"],
        "references.csv": ["KEY", "Citation; with separator"],
        "taxon_references.csv": ["Genusa", "KEY", "other"],
        "distributions.csv": ["Genusa", "Venezuela", "KEY"],
        "regions.csv": ["Venezuela"],
    }
    for name, header in SNAPSHOT_FILES.items():
        with (tmp_path / name).open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerow(rows[name])

    site = SiteSnapshot.load(tmp_path)

    assert site.has_taxon("genusa")
    assert site.references == {"KEY": "Citation; with separator"}
    assert ("genusa", "KEY", "other") in site.taxon_references
    assert ("genusa", "venezuela", "KEY") in site.distributions
    assert site.regions == {"venezuela"}
