from __future__ import annotations

from uuid import uuid4

# Matches the chrysomelidae_taxon Drupal module's `taxon_reference` entity
# (taxon <-> reference junction: src/Entity/TaxonReference.php in
# ~/Projects/chrysomelidae-drupal) -- "Referencias por Taxon" in the
# Drupal UI. Column order/names and the ";" delimiter (see
# scripts/export_taxon_references.py) match the real, already-in-production
# feed files at web/sites/default/files/feeds/references/*.csv: `taxon` and
# `reference` are matched by label (scientific name / citation text), not
# by guid -- there is no guid lookup in this module on purpose.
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
) -> list[dict]:
    """
    One row per (claim, role) -- a claim can carry more than one
    document_role (e.g. a paper that is both a revision and a new
    description for the same species). `reference` is the citation-text
    string (see sherborn.exporters.citation_text) that Drupal's `reference`
    entities are matched/autocreated by, since every claim here comes from
    the same source document -- current scope is this document's own
    contribution, not the other papers it cites.
    """
    rows: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    for claim_row in claim_rows:
        confidence = claim_row.get("confidence")
        if (
            confidence
            and float(confidence) != 1.0
            and not claim_row.get("subspecies_venezuela")
        ):
            continue  # INCOMPLETE fragment, not a real species name.

        roles = [r.strip() for r in (claim_row.get("document_roles") or "").split(";") if r.strip()]
        if not roles:
            continue

        scientific_name = claim_row.get("scientific_name", "").strip()
        if not scientific_name:
            continue

        for role in roles:
            mapped_role = _ROLE_MAP.get(role, role)
            key = (scientific_name, reference, mapped_role)
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "uuid": str(uuid4()),
                    "taxon": scientific_name,
                    "reference": reference,
                    "role": mapped_role,
                    "locator": "",
                }
            )

    return rows
