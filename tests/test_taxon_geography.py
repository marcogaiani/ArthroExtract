from __future__ import annotations

from sherborn.exporters.taxon_geography import DEFAULT_OCCURRENCE_STATUS, build_taxon_geography_rows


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


def test_builds_row_with_blank_region_and_geo():
    rows = build_taxon_geography_rows([_claim_row()], source="Author A. 2020. Title. Journal. 1:1-2")

    assert len(rows) == 1
    row = rows[0]
    assert row["taxon"] == "Genusa speciesa"
    assert row["region"] == ""
    assert row["geo"] == ""
    assert row["occurrence_status"] == DEFAULT_OCCURRENCE_STATUS
    assert row["source"] == "Author A. 2020. Title. Journal. 1:1-2"
    assert "material examined: VENEZUELA - Aragua: Rancho Grande" in row["_review_evidence"]


def test_combines_multiple_evidence_fields():
    rows = build_taxon_geography_rows(
        [_claim_row(distribution_text="Colombia, Venezuela, Ecuador")], source="REF"
    )

    assert "distribution: Colombia, Venezuela, Ecuador" in rows[0]["_review_evidence"]
    assert "material examined:" in rows[0]["_review_evidence"]


def test_skips_claim_with_no_locality_text():
    rows = build_taxon_geography_rows([_claim_row(material_examined_text="")], source="REF")

    assert rows == []


def test_skips_incomplete_fragment():
    rows = build_taxon_geography_rows([_claim_row(confidence="0.4")], source="REF")

    assert rows == []


def test_skips_claim_with_no_scientific_name():
    rows = build_taxon_geography_rows([_claim_row(scientific_name="")], source="REF")

    assert rows == []


def test_fans_out_one_row_per_recognized_country():
    rows = build_taxon_geography_rows(
        [_claim_row(distribution_text="Mexico, Guatemala and Venezuela.")], source="REF"
    )

    assert [r["region"] for r in rows] == ["Mexico", "Guatemala", "Venezuela"]
    # Every fanned-out row keeps the full evidence, not just its own country.
    assert all("material examined:" in r["_review_evidence"] for r in rows)
    assert all(r["taxon"] == "Genusa speciesa" and r["source"] == "REF" for r in rows)


def test_falls_back_to_blank_region_when_no_country_recognized():
    rows = build_taxon_geography_rows(
        [_claim_row(distribution_text="Only known from the type locality.")], source="REF"
    )

    assert len(rows) == 1
    assert rows[0]["region"] == ""


def test_inherited_subspecies_record_gives_a_venezuela_row():
    rows = build_taxon_geography_rows(
        [
            {
                "scientific_name": "Maecolaspis lebasi",
                "confidence": "0.4",
                "gazetteer_status": "known",
                "subspecies_venezuela": "Maecolaspis lebasi lebasi",
            }
        ],
        source="Bechyné 1997",
    )

    assert [r["region"] for r in rows] == ["Venezuela"]
    assert "inherited from subspecies" in rows[0]["_review_evidence"]
