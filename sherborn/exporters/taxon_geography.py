from __future__ import annotations

import sys
from uuid import uuid4

from sherborn.taxonomy.ancestry import TaxonAncestry

# Matches the chrysomelidae_taxon Drupal module's `distribution` entity
# (taxon <-> region junction: src/Entity/Distribution.php in
# ~/Projects/chrysomelidae-drupal) -- "Taxa por Geografia" in the Drupal
# UI. `uuid` here is a fresh per-row identifier for this review CSV, not
# that entity's own Drupal-assigned uuid.
#
# region/geo are always blank -- Sherborn has no structured
# locality/region extraction yet (LocalityClaim in sherborn/claims/models.py
# is an unused stub). This is a v1 review file: locality_evidence carries
# the raw text a human resolves into a `region` guid (and, if precise
# enough, a `geo` WKT point) before import, same as every other Sherborn
# export -- claims, not facts, until reviewed.
TAXON_GEOGRAPHY_FIELDNAMES = ["uuid", "taxon", "region", "occurrence_status", "geo", "locality_evidence"]

# distribution.occurrence_status is a required field in Drupal with no
# Sherborn-derived source yet. Every row gets this placeholder and needs
# a manual pass in Drupal -- change here if a different default reads
# better for this corpus.
DEFAULT_OCCURRENCE_STATUS = "native"

_EVIDENCE_FIELDS = [
    ("type_locality_text", "type locality"),
    ("material_examined_text", "material examined"),
    ("distribution_text", "distribution"),
    ("literature_text", "literature record"),
]


def build_taxon_geography_rows(
    venezuela_claim_rows: list[dict],
    ancestry: TaxonAncestry,
) -> list[dict]:
    """
    One row per Venezuela-flagged claim that carries at least one piece of
    locality text -- reads the same `*_venezuela_claims.csv` shape
    export_taxon_claims.py already writes, so callers should pass those
    rows (not the unfiltered `*_claims.csv`).
    """
    rows: list[dict] = []

    for claim_row in venezuela_claim_rows:
        confidence = claim_row.get("confidence")
        if confidence and float(confidence) != 1.0:
            continue  # INCOMPLETE fragment, not a real species name.

        scientific_name = claim_row.get("scientific_name", "")
        taxon_guid = ancestry.guid_of(scientific_name)
        if not taxon_guid:
            print(
                f"warning: {scientific_name!r} not found in the taxon CSV -- "
                "skipping (no Drupal taxon to attach a distribution record to yet)",
                file=sys.stderr,
            )
            continue

        evidence = " | ".join(
            f"{label}: {claim_row[field]}"
            for field, label in _EVIDENCE_FIELDS
            if claim_row.get(field)
        )
        if not evidence:
            continue  # nothing for a human to resolve into a region/geo from.

        rows.append(
            {
                "uuid": str(uuid4()),
                "taxon": taxon_guid,
                "region": "",
                "occurrence_status": DEFAULT_OCCURRENCE_STATUS,
                "geo": "",
                "locality_evidence": evidence,
            }
        )

    return rows
