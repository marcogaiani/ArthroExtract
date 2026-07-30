from __future__ import annotations

import csv
from pathlib import Path

from sherborn.bibliography.extractor import parse_bibtex_entry
from sherborn.exporters.drupal_bibliography import (
    ZOTERO_FIELDNAMES,
    build_bibliography_row,
    build_manual_tags,
)
from sherborn.taxonomy.ancestry import TaxonAncestry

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


def test_build_bibliography_row_maps_fields():
    row = build_bibliography_row(
        bibtex_text=_CLEAN_BIBTEX,
        tags=["Order", "Ferreira genus"],
        fallback_identifier="fallback",
    )

    assert set(row.keys()) == set(ZOTERO_FIELDNAMES)
    assert row["Item Type"] == "journalArticle"
    assert row["Publication Title"] == "Arthropod Systematics & Phylogeny"
    assert row["Publication Year"] == "2026"
    assert row["Date"] == "2026-03"
    assert row["DOI"] == "10.3897/asp.84.e154913"
    assert row["Manual Tags"] == "Order; Ferreira genus"
    assert len(row["Key"]) == 8


def test_build_bibliography_row_key_is_deterministic():
    row1 = build_bibliography_row(_CLEAN_BIBTEX, [], "fallback")
    row2 = build_bibliography_row(_CLEAN_BIBTEX, [], "fallback")

    assert row1["Key"] == row2["Key"]


def test_build_bibliography_row_degrades_gracefully_with_no_bibtex():
    row = build_bibliography_row(
        bibtex_text=None, tags=["Some species"], fallback_identifier="doc123"
    )

    assert row["Item Type"] == "journalArticle"
    assert row["Manual Tags"] == "Some species"
    assert row["Title"] == ""
    assert row["Key"]


def _write_taxa_csv(path: Path, rows: list[tuple[str, str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["term_name", "rank_", "parent_term"])
        for term_name, rank, parent_term in rows:
            writer.writerow([term_name, rank, parent_term])


def test_build_manual_tags_expands_known_species_to_ancestors(tmp_path):
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(
        csv_path,
        [
            ("Mantodea", "Order", ""),
            ("Acanthopidae", "Family", "Mantodea"),
            ("Tithrone", "Genus", "Acanthopidae"),
            ("Tithrone laeta", "Species", "Tithrone"),
        ],
    )
    ancestry = TaxonAncestry(csv_path)
    claim_rows = [
        {
            "scientific_name": "Tithrone laeta",
            "parent_name": "Tithrone",
            "mentions_venezuela": "True",
        }
    ]

    tags = build_manual_tags(claim_rows, ancestry)

    assert set(tags) == {"Tithrone laeta", "Tithrone", "Acanthopidae", "Mantodea"}


def test_build_manual_tags_expands_new_species_via_known_genus(tmp_path):
    # gazetteer_status "new" (species itself absent from the backbone
    # CSV) but the genus is already catalogued -- the species' own tag
    # plus the genus's real ancestor chain should both surface.
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(
        csv_path,
        [
            ("Mantodea", "Order", ""),
            ("Acanthopidae", "Family", "Mantodea"),
            ("Tithrone", "Genus", "Acanthopidae"),
        ],
    )
    ancestry = TaxonAncestry(csv_path)
    claim_rows = [
        {
            "scientific_name": "Tithrone brandnewi",
            "parent_name": "Tithrone",
            "mentions_venezuela": "True",
        }
    ]

    tags = build_manual_tags(claim_rows, ancestry)

    assert set(tags) == {"Tithrone brandnewi", "Tithrone", "Acanthopidae", "Mantodea"}


def test_build_manual_tags_dedupes_and_sorts_case_insensitively(tmp_path):
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(csv_path, [])
    ancestry = TaxonAncestry(csv_path)
    claim_rows = [
        {"scientific_name": "beta", "parent_name": "", "mentions_venezuela": "True"},
        {"scientific_name": "Alpha", "parent_name": "", "mentions_venezuela": "True"},
        {"scientific_name": "beta", "parent_name": "", "mentions_venezuela": "True"},
    ]

    tags = build_manual_tags(claim_rows, ancestry)

    assert tags == ["Alpha", "beta"]


def test_build_manual_tags_excludes_non_venezuela_claims(tmp_path):
    # Real bug: a document can extract genuine taxonomic content that has
    # nothing to do with Venezuela at all (e.g. a South American Coreidae
    # paper with new country records for Peru/Paraguay/French Guiana
    # only). Those claims must not contribute tags, or the bibliography
    # entry ends up linked to taxon pages the paper never actually
    # discusses in a Venezuela context.
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(csv_path, [])
    ancestry = TaxonAncestry(csv_path)
    claim_rows = [
        {
            "scientific_name": "Acidomeria cincticornis",
            "parent_name": "Acidomeria",
            "mentions_venezuela": "False",
        },
        {
            "scientific_name": "Vilga serrulata",
            "parent_name": "Vilga",
            "mentions_venezuela": "False",
        },
    ]

    tags = build_manual_tags(claim_rows, ancestry)

    assert tags == []
