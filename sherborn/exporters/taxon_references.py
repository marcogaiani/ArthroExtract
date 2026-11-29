from __future__ import annotations

from sherborn.exporters.site_snapshot import DocumentReference, stable_uuid

# The columns of the "Referencias por Taxon" feed type, ";"-delimited:
# `taxon` is matched by scientific name and `reference` by citation_text.
TAXON_REFERENCE_FIELDNAMES = ["uuid", "taxon", "reference", "role", "locator"]

# classify_document_roles()'s fallback ("record") isn't one of
# taxon_reference.role's ~40 allowed_values -- map it to Drupal's own
# catch-all rather than letting an invalid value reach the CSV.
_ROLE_MAP = {
    "record": "other",
}


def build_taxon_reference_rows(
    claim_rows: list[dict],
    reference: DocumentReference,
    existing: set[tuple[str, str, str]] = frozenset(),
) -> list[dict]:
    """
    One row per (claim, role) -- a claim can carry more than one
    document_role (e.g. a paper that is both a revision and a new
    description for the same species). Every claim here comes from the same
    source document, `reference` -- current scope is this document's own
    contribution, not the other papers it cites. Links already on the site
    (`existing`: lowercased taxon, reference key, role) are left alone.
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
            if (scientific_name.lower(), reference.key, mapped_role) in existing:
                continue
            key = (scientific_name, reference.key, mapped_role)
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "uuid": stable_uuid("taxon_reference", *key),
                    "taxon": scientific_name,
                    "reference": reference.citation_text,
                    "role": mapped_role,
                    "locator": "",
                }
            )

    return rows
