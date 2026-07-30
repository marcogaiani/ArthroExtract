from __future__ import annotations

import sys
from typing import Iterable
from uuid import uuid4

DRUPAL_FIELDNAMES = [
    "position",
    "term_guid",
    "term_name",
    "parent_term",
    "author",
    "rank_",
    "nomenclatorial_status",
    "curators",
]

# Linnaean order, used only to sequence "position" so a parent row always
# precedes any child row in this same batch that references it via
# parent_term -- required for a sequential Drupal import of terms that
# don't exist yet. Ranks not in this table (e.g. subspecies) sort last.
_RANK_ORDER = {
    "superfamily": 0,
    "family": 1,
    "subfamily": 2,
    "tribe": 3,
    "genus": 4,
    "species": 5,
}

_RANK_DISPLAY = {
    "superfamily": "Superfamily",
    "family": "Family",
    "subfamily": "Subfamily",
    "tribe": "Tribe",
    "genus": "Genus",
    "species": "Species",
}


def _author_field(authorship: str, year: str) -> str:
    authorship = (authorship or "").strip()
    year = (year or "").strip()
    if authorship and year:
        return f"{authorship}, {year}"
    return authorship or year


def build_drupal_rows(claim_rows: Iterable[dict], curator: str) -> list[dict]:
    """
    Build rows for a Drupal taxonomy-term import CSV (arthropoda.net) from
    claim dicts shaped like scripts/export_taxon_claims.py's FIELDNAMES.

    Scope: only claims with gazetteer_status == "new" -- names not already
    in arthropoda.net's own taxon CSV -- AND mentions_venezuela == "True".
    Claims already matched there (known/possible_match) are excluded,
    since re-exporting them with a freshly generated term_guid would
    create duplicate terms on import. The mentions_venezuela requirement
    matters just as much: a document can introduce plenty of "new"
    (not-yet-catalogued) names that have nothing to do with Venezuela --
    e.g. a South American Coreidae paper with new country records for
    Peru/Paraguay/French Guiana only -- and arthropoda.net is a
    Venezuela-specific taxonomy backbone, not a general Neotropical one.
    Synonym-status claims (taxonomic_status == "synonym") ARE included,
    exported with nomenclatorial_status="Synonym" rather than "Accepted".

    Deduplicates by (scientific_name lowercased, rank) since the same new
    name can be extracted from more than one document -- first occurrence
    wins. A later occurrence with different authorship or parent_name is
    a real data conflict, not just a duplicate, so it's reported to
    stderr rather than silently dropped.
    """
    picked: dict[tuple[str, str], dict] = {}

    for row in claim_rows:
        if row.get("gazetteer_status") != "new":
            continue
        if (row.get("mentions_venezuela") or "").strip().lower() != "true":
            continue
        scientific_name = (row.get("scientific_name") or "").strip()
        rank = (row.get("rank") or "").strip().lower()
        if not scientific_name or not rank:
            continue

        key = (scientific_name.lower(), rank)
        existing = picked.get(key)
        if existing is None:
            picked[key] = row
            continue

        if (existing.get("authorship"), existing.get("parent_name")) != (
            row.get("authorship"),
            row.get("parent_name"),
        ):
            print(
                f"warning: conflicting duplicate for {scientific_name!r} "
                f"({rank}) -- kept authorship={existing.get('authorship')!r} "
                f"parent={existing.get('parent_name')!r}, "
                f"ignored authorship={row.get('authorship')!r} "
                f"parent={row.get('parent_name')!r}",
                file=sys.stderr,
            )

    ordered = sorted(
        picked.values(),
        key=lambda r: (
            _RANK_ORDER.get((r.get("rank") or "").strip().lower(), 99),
            (r.get("scientific_name") or "").strip().lower(),
        ),
    )

    out_rows = []
    for position, row in enumerate(ordered, start=1):
        rank = (row.get("rank") or "").strip().lower()
        out_rows.append(
            {
                "position": position,
                "term_guid": str(uuid4()),
                "term_name": (row.get("scientific_name") or "").strip(),
                "parent_term": (row.get("parent_name") or "").strip(),
                "author": _author_field(
                    row.get("authorship", ""), row.get("year_authorship", "")
                ),
                "rank_": _RANK_DISPLAY.get(rank, rank.capitalize()),
                "nomenclatorial_status": "Synonym"
                if row.get("taxonomic_status") == "synonym"
                else "Accepted",
                "curators": curator,
            }
        )
    return out_rows
