from __future__ import annotations

import csv
from pathlib import Path

from sherborn.taxonomy.ancestry import TaxonAncestry


def _write_taxa_csv(path: Path, rows: list[tuple]) -> None:
    # Accepts (term_name, rank, parent_term) or, for guid_of() tests,
    # (term_name, rank, parent_term, guid) -- guid defaults to "" so
    # existing 3-tuple call sites don't need to change.
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["guid", "term_name", "rank_", "parent_term"])
        for row in rows:
            term_name, rank, parent_term = row[0], row[1], row[2]
            guid = row[3] if len(row) > 3 else ""
            writer.writerow([guid, term_name, rank, parent_term])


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


def test_guid_of_resolves_existing_term(tmp_path):
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(
        csv_path,
        [("Acanthopidae", "Family", "", "guid-family-1")],
    )
    ancestry = TaxonAncestry(csv_path)

    assert ancestry.guid_of("Acanthopidae") == "guid-family-1"
    assert ancestry.guid_of("acanthopidae") == "guid-family-1"  # case-insensitive


def test_guid_of_unknown_or_blank_returns_none(tmp_path):
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(csv_path, [("Acanthopidae", "Family", "", "")])
    ancestry = TaxonAncestry(csv_path)

    assert ancestry.guid_of("Nonexistens") is None
    assert ancestry.guid_of("") is None
    assert ancestry.guid_of("Acanthopidae") is None  # present but no guid cell


def test_guid_of_homonym_is_unresolvable(tmp_path, capsys):
    # Same name recorded with two distinct GUIDs (real homonym, e.g. a
    # genus name reused in two unrelated families) -- there's no way to
    # tell which one a given claim means, so this must not guess.
    csv_path = tmp_path / "taxa.csv"
    _write_taxa_csv(
        csv_path,
        [
            ("Homonymus", "Genus", "FamilyA", "guid-a"),
            ("Homonymus", "Genus", "FamilyB", "guid-b"),
        ],
    )
    ancestry = TaxonAncestry(csv_path)

    assert ancestry.guid_of("Homonymus") is None
    assert "Homonymus" in capsys.readouterr().err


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
