from __future__ import annotations

from sherborn.exporters.site_snapshot import DocumentReference
from sherborn.exporters.taxon_geography import DEFAULT_OCCURRENCE_STATUS, build_taxon_geography_rows

REF = DocumentReference("KEY", "REF", "es", True)


def _claim_row(**overrides) -> dict:
    base = {
        "scientific_name": "Genusa speciesa",
        "mentions_venezuela": "True",
        "confidence": "1.0",
        "type_locality_text": "",
        "material_examined_text": "VENEZUELA - Aragua: Rancho Grande",
        "distribution_text": "",
        "literature_text": "",
    }
    base.update(overrides)
    return base


def test_builds_row_with_blank_region_and_geo():
    rows = build_taxon_geography_rows([_claim_row()], source=REF)

    assert len(rows) == 1
    row = rows[0]
    assert row["taxon"] == "Genusa speciesa"
    assert row["region"] == ""
    assert row["geo"] == ""
    assert row["occurrence_status"] == DEFAULT_OCCURRENCE_STATUS
    assert row["source"] == "REF"
    assert "material examined: VENEZUELA - Aragua: Rancho Grande" in row["_review_evidence"]


def test_combines_multiple_evidence_fields():
    rows = build_taxon_geography_rows(
        [_claim_row(distribution_text="Colombia, Venezuela, Ecuador")], source=REF
    )

    assert "distribution: Colombia, Venezuela, Ecuador" in rows[0]["_review_evidence"]
    assert "material examined:" in rows[0]["_review_evidence"]


def test_skips_claim_with_no_locality_text():
    rows = build_taxon_geography_rows([_claim_row(material_examined_text="")], source=REF)

    assert rows == []


def test_skips_incomplete_fragment():
    rows = build_taxon_geography_rows([_claim_row(confidence="0.4")], source=REF)

    assert rows == []


def test_skips_claim_with_no_scientific_name():
    rows = build_taxon_geography_rows([_claim_row(scientific_name="")], source=REF)

    assert rows == []


def test_fans_out_one_row_per_recognized_country():
    rows = build_taxon_geography_rows(
        [_claim_row(distribution_text="Mexico, Guatemala and Venezuela.")], source=REF
    )

    assert [r["region"] for r in rows] == ["Mexico", "Guatemala", "Venezuela"]
    # Every fanned-out row keeps the full evidence, not just its own country.
    assert all("material examined:" in r["_review_evidence"] for r in rows)
    assert all(r["taxon"] == "Genusa speciesa" and r["source"] == "REF" for r in rows)


def test_falls_back_to_blank_region_when_no_country_recognized():
    rows = build_taxon_geography_rows(
        [_claim_row(distribution_text="Only known from the type locality.")], source=REF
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
        source=REF,
    )

    assert [r["region"] for r in rows] == ["Venezuela"]
    assert "inherited from subspecies" in rows[0]["_review_evidence"]


def test_skips_record_already_on_the_site():
    rows = build_taxon_geography_rows(
        [_claim_row(distribution_text="Colombia, Venezuela")],
        source=REF,
        existing={("genusa speciesa", "venezuela", "KEY")},
    )

    assert [r["region"] for r in rows] == ["Colombia"]


def test_same_taxon_and_region_is_exported_once_with_a_stable_uuid():
    rows = build_taxon_geography_rows([_claim_row(), _claim_row()], source=REF)
    again = build_taxon_geography_rows([_claim_row()], source=REF)

    assert len(rows) == 1
    assert rows[0]["uuid"] == again[0]["uuid"]


def test_venezuela_material_is_kept_beside_another_distribution_country():
    rows = build_taxon_geography_rows(
        [
            {
                "scientific_name": "Alagoasa trifasciata trifasciata",
                "confidence": "1.0",
                "distribution_text": "Perú",
                "material_examined_text": "Venezuela: Bolívar.",
                "material_examined_venezuela": "True",
            }
        ],
        DocumentReference("KEY", "citation", "de", True),
    )

    assert {r["region"] for r in rows} == {"Peru", "Venezuela"}


def _recorded(name="Genusa speciesa", **overrides):
    overrides.setdefault("countries", "Venezuela")
    return _claim_row(scientific_name=name, **overrides)


def test_every_recorded_country_gets_a_row_and_species_inherits_subspecies():
    rows = build_taxon_geography_rows(
        [
            _recorded("Genusa speciesa", countries=""),
            _recorded(
                "Genusa speciesa alpha",
                rank="subspecies",
                parent_name="Genusa speciesa",
                countries="Venezuela; Colombia",
            ),
        ],
        REF,
    )

    assert {(r["taxon"], r["region"]) for r in rows} == {
        (name, region)
        for name in ("Genusa speciesa", "Genusa speciesa alpha")
        for region in ("Venezuela", "Colombia")
    }


def test_taxon_outside_venezuela_only_if_already_on_site():
    row = _claim_row(
        mentions_venezuela="False", material_examined_text="", countries="Peru"
    )

    assert build_taxon_geography_rows([row], REF) == []
    assert [r["region"] for r in build_taxon_geography_rows([row], REF, on_site=lambda n: True)] == ["Peru"]


def test_endemic_label_marks_row_or_flags_conflict():
    labels = {"genusa speciesa": "Pantepui"}

    (row,) = build_taxon_geography_rows([_recorded()], REF, endemic_labels=labels)
    assert row["occurrence_status"] == "endemic"

    (row,) = build_taxon_geography_rows(
        [_recorded()], REF, endemic_labels=labels,
        known_countries={"genusa speciesa": {"Peru"}},
    )
    assert row["occurrence_status"] == "native"
    assert row["_review_evidence"].startswith("CHECK:")
