from __future__ import annotations

import csv
from pathlib import Path

from sherborn.exporters.taxon_references import build_taxon_reference_rows
from sherborn.taxonomy.ancestry import TaxonAncestry


def _claim_row(**overrides) -> dict:
    base = {
        "scientific_name": "Genusa speciesa",
        "confidence": "1.0",
        "document_roles": "catalogue",
    }
    base.update(overrides)
    return base


def _ancestry(tmp_path: Path, rows: list[tuple] = []) -> TaxonAncestry:
    csv_path = tmp_path / "taxa.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["guid", "term_name", "rank_", "parent_term"])
        for term_name, guid in rows:
            writer.writerow([guid, term_name, "species", ""])
    return TaxonAncestry(csv_path)


def test_builds_one_row_per_role(tmp_path):
    ancestry = _ancestry(tmp_path, [("Genusa speciesa", "guid-1")])

    rows = build_taxon_reference_rows(
        [_claim_row(document_roles="original_description; catalogue")],
        reference="REF1",
        ancestry=ancestry,
    )

    roles = {r["role"] for r in rows}
    assert roles == {"original_description", "catalogue"}
    assert all(r["taxon"] == "guid-1" and r["reference"] == "REF1" for r in rows)
    assert all(r["locator"] == "" for r in rows)


def test_unmapped_fallback_role_becomes_other(tmp_path):
    # classify_document_roles()'s fallback ("record") isn't a valid
    # taxon_reference.role value in Drupal.
    ancestry = _ancestry(tmp_path, [("Genusa speciesa", "guid-1")])

    rows = build_taxon_reference_rows(
        [_claim_row(document_roles="record")], reference="REF1", ancestry=ancestry
    )

    assert len(rows) == 1
    assert rows[0]["role"] == "other"


def test_skips_claim_with_no_document_roles(tmp_path):
    ancestry = _ancestry(tmp_path, [("Genusa speciesa", "guid-1")])

    rows = build_taxon_reference_rows(
        [_claim_row(document_roles="")], reference="REF1", ancestry=ancestry
    )

    assert rows == []


def test_skips_incomplete_fragment(tmp_path):
    ancestry = _ancestry(tmp_path, [("Genusa speciesa", "guid-1")])

    rows = build_taxon_reference_rows(
        [_claim_row(confidence="0.4")], reference="REF1", ancestry=ancestry
    )

    assert rows == []


def test_skips_taxon_not_yet_in_backbone(tmp_path, capsys):
    rows = build_taxon_reference_rows([_claim_row()], reference="REF1", ancestry=_ancestry(tmp_path))

    assert rows == []
    assert "Genusa speciesa" in capsys.readouterr().err


def test_deduplicates_same_role_across_claims(tmp_path):
    ancestry = _ancestry(tmp_path, [("Genusa speciesa", "guid-1")])

    rows = build_taxon_reference_rows(
        [_claim_row(), _claim_row()], reference="REF1", ancestry=ancestry
    )

    assert len(rows) == 1
