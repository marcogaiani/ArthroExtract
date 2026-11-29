from __future__ import annotations

from sherborn.exporters.site_snapshot import DocumentReference
from sherborn.exporters.taxon_references import build_taxon_reference_rows

REF = DocumentReference("KEY", "REF", "es", True)


def _claim_row(**overrides) -> dict:
    base = {
        "scientific_name": "Genusa speciesa",
        "confidence": "1.0",
        "document_roles": "catalogue",
    }
    base.update(overrides)
    return base


def test_builds_one_row_per_role():
    rows = build_taxon_reference_rows(
        [_claim_row(document_roles="original_description; catalogue")],
        reference=REF,
    )

    roles = {r["role"] for r in rows}
    assert roles == {"original_description", "catalogue"}
    assert all(r["taxon"] == "Genusa speciesa" for r in rows)
    assert all(r["reference"] == "REF" for r in rows)
    assert all(r["locator"] == "" for r in rows)


def test_unmapped_fallback_role_becomes_other():
    # classify_document_roles()'s fallback ("record") isn't a valid
    # taxon_reference.role value in Drupal.
    rows = build_taxon_reference_rows([_claim_row(document_roles="record")], reference=REF)

    assert len(rows) == 1
    assert rows[0]["role"] == "other"


def test_skips_claim_with_no_document_roles():
    rows = build_taxon_reference_rows([_claim_row(document_roles="")], reference=REF)

    assert rows == []


def test_skips_incomplete_fragment():
    rows = build_taxon_reference_rows([_claim_row(confidence="0.4")], reference=REF)

    assert rows == []


def test_skips_claim_with_no_scientific_name():
    rows = build_taxon_reference_rows([_claim_row(scientific_name="")], reference=REF)

    assert rows == []


def test_deduplicates_same_role_across_claims():
    rows = build_taxon_reference_rows([_claim_row(), _claim_row()], reference=REF)

    assert len(rows) == 1


def test_skips_link_already_on_the_site_and_keeps_new_ones():
    rows = build_taxon_reference_rows(
        [_claim_row(document_roles="original_description; catalogue")],
        reference=REF,
        existing={("genusa speciesa", "KEY", "catalogue")},
    )

    assert [r["role"] for r in rows] == ["original_description"]


def test_uuid_is_stable_across_runs():
    first = build_taxon_reference_rows([_claim_row()], reference=REF)
    second = build_taxon_reference_rows([_claim_row()], reference=REF)

    assert first[0]["uuid"] == second[0]["uuid"]
