from __future__ import annotations

import csv
from pathlib import Path

from sherborn.taxonomy.ancestry import TaxonAncestry


def _write_taxa_csv(path: Path, rows: list[tuple[str, str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["term_name", "rank_", "parent_term"])
        for term_name, rank, parent_term in rows:
            writer.writerow([term_name, rank, parent_term])


def test_climbs_full_chain(tmp_path):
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

    assert set(ancestry.ancestors_of("Tithrone laeta")) == {
        "Tithrone",
        "Acanthopidae",
        "Mantodea",
    }
    assert set(ancestry.ancestors_of("Tithrone")) == {"Acanthopidae", "Mantodea"}
    assert ancestry.ancestors_of("Mantodea") == []


def test_unknown_name_returns_empty(tmp_path):
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(csv_path, [("Mantodea", "Order", "")])
    ancestry = TaxonAncestry(csv_path)

    assert ancestry.ancestors_of("Nonexistens") == []
    assert ancestry.ancestors_of("") == []


def test_lookup_is_case_insensitive(tmp_path):
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(
        csv_path,
        [
            ("Acanthopidae", "Family", ""),
            ("Tithrone", "Genus", "Acanthopidae"),
        ],
    )
    ancestry = TaxonAncestry(csv_path)

    assert ancestry.ancestors_of("tithrone") == ["Acanthopidae"]


def test_known_reports_presence_regardless_of_parent(tmp_path):
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(
        csv_path,
        [
            ("Mantodea", "Order", ""),  # root -- present, but no parent
            ("Acanthopidae", "Family", "Mantodea"),
        ],
    )
    ancestry = TaxonAncestry(csv_path)

    assert ancestry.known("Mantodea") is True
    assert ancestry.known("acanthopidae") is True  # case-insensitive
    assert ancestry.known("Nonexistens") is False
    assert ancestry.known("") is False


def test_homonym_unions_all_recorded_parents(tmp_path):
    # Same genus name recorded under two unrelated families -- a real
    # homonym, not a data error. Both ancestries should surface.
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(
        csv_path,
        [
            ("FamilyA", "Family", ""),
            ("FamilyB", "Family", ""),
            ("Homonymus", "Genus", "FamilyA"),
            ("Homonymus", "Genus", "FamilyB"),
        ],
    )
    ancestry = TaxonAncestry(csv_path)

    assert set(ancestry.ancestors_of("Homonymus")) == {"FamilyA", "FamilyB"}


def test_cyclic_parent_terminates(tmp_path):
    # Adversarial/corrupt data: a parent_term cycle must not hang.
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(
        csv_path,
        [
            ("A", "Genus", "B"),
            ("B", "Family", "A"),
        ],
    )
    ancestry = TaxonAncestry(csv_path)

    assert set(ancestry.ancestors_of("A")) == {"B"}
