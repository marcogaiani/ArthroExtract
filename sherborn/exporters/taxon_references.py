from __future__ import annotations

import sys
from uuid import uuid4

from sherborn.taxonomy.ancestry import TaxonAncestry

# Matches the chrysomelidae_taxon Drupal module's `taxon_reference` entity
# (taxon <-> reference junction: src/Entity/TaxonReference.php in
# ~/Projects/chrysomelidae-drupal) -- "Referencias por Taxon" in the
# Drupal UI. `uuid` here is a fresh per-row identifier for this review
# CSV, not that entity's own Drupal-assigned uuid.
TAXON_REFERENCE_FIELDNAMES = ["uuid", "taxon", "reference", "role", "locator"]

# classify_document_roles()'s fallback ("record") isn't one of
# taxon_reference.role's ~40 allowed_values -- map it to Drupal's own
# catch-all rather than letting an invalid value reach the CSV.
_ROLE_MAP = {
    "record": "other",
}


def build_taxon_reference_rows(
    claim_rows: list[dict],
    reference: str,
    ancestry: TaxonAncestry,
) -> list[dict]:
    """
    One row per (claim, role) -- a claim can carry more than one
    document_role (e.g. a paper that is both a revision and a new
    description for the same species). `reference` is the single Key
    that export_drupal_bibliography.py will also assign this document
    (see scripts/export_taxon_references.py), since every claim here
    comes from the same source document -- current scope is this
    document's own contribution, not the other papers it cites.
    """
    rows: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    for claim_row in claim_rows:
        confidence = claim_row.get("confidence")
        if confidence and float(confidence) != 1.0:
            continue  # INCOMPLETE fragment, not a real species name.

        roles = [r.strip() for r in (claim_row.get("document_roles") or "").split(";") if r.strip()]
        if not roles:
            continue

        scientific_name = claim_row.get("scientific_name", "")
        taxon_guid = ancestry.guid_of(scientific_name)
        if not taxon_guid:
            print(
                f"warning: {scientific_name!r} not found in the taxon CSV -- "
                "skipping (no Drupal taxon to attach this reference to yet)",
                file=sys.stderr,
            )
            continue

        for role in roles:
            mapped_role = _ROLE_MAP.get(role, role)
            key = (taxon_guid, reference, mapped_role)
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "uuid": str(uuid4()),
                    "taxon": taxon_guid,
                    "reference": reference,
                    "role": mapped_role,
                    "locator": "",
                }
            )

    return rows
