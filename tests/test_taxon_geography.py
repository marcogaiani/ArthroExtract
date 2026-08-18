from __future__ import annotations

import csv
from pathlib import Path

from sherborn.exporters.taxon_geography import DEFAULT_OCCURRENCE_STATUS, build_taxon_geography_rows
from sherborn.taxonomy.ancestry import TaxonAncestry


def _claim_row(**overrides) -> dict:
    base = {
        "scientific_name": "Genusa speciesa",
        "confidence": "1.0",
        "type_locality_text": "",
        "material_examined_text": "VENEZUELA - Aragua: Rancho Grande",
        "distribution_text": "",
        "literature_text": "",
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


def test_builds_row_with_blank_region_and_geo(tmp_path):
    ancestry = _ancestry(tmp_path, [("Genusa speciesa", "guid-1")])

    rows = build_taxon_geography_rows([_claim_row()], ancestry=ancestry)

    assert len(rows) == 1
    row = rows[0]
    assert row["taxon"] == "guid-1"
    assert row["region"] == ""
    assert row["geo"] == ""
    assert row["occurrence_status"] == DEFAULT_OCCURRENCE_STATUS
    assert "material examined: VENEZUELA - Aragua: Rancho Grande" in row["locality_evidence"]


def test_combines_multiple_evidence_fields(tmp_path):
    ancestry = _ancestry(tmp_path, [("Genusa speciesa", "guid-1")])

    rows = build_taxon_geography_rows(
        [_claim_row(distribution_text="Colombia, Venezuela, Ecuador")], ancestry=ancestry
    )

    assert "distribution: Colombia, Venezuela, Ecuador" in rows[0]["locality_evidence"]
    assert "material examined:" in rows[0]["locality_evidence"]


def test_skips_claim_with_no_locality_text(tmp_path):
    ancestry = _ancestry(tmp_path, [("Genusa speciesa", "guid-1")])

    rows = build_taxon_geography_rows([_claim_row(material_examined_text="")], ancestry=ancestry)

    assert rows == []


def test_skips_incomplete_fragment(tmp_path):
    ancestry = _ancestry(tmp_path, [("Genusa speciesa", "guid-1")])

    rows = build_taxon_geography_rows([_claim_row(confidence="0.4")], ancestry=ancestry)

    assert rows == []


def test_skips_taxon_not_yet_in_backbone(tmp_path, capsys):
    rows = build_taxon_geography_rows([_claim_row()], ancestry=_ancestry(tmp_path))

    assert rows == []
    assert "Genusa speciesa" in capsys.readouterr().err
