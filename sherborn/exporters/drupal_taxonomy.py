from __future__ import annotations

import sys
from typing import Iterable
from uuid import uuid4

from sherborn.taxonomy.ancestry import TaxonAncestry

DRUPAL_FIELDNAMES = [
    "position",
    "term_guid",
    "term_name",
    "parent_term",
    "guid_parent",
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
    "subspecies": 6,
}

_RANK_DISPLAY = {
    "superfamily": "Superfamily",
    "family": "Family",
    "subfamily": "Subfamily",
    "tribe": "Tribe",
    "genus": "Genus",
    "species": "Species",
    "subspecies": "Subspecies",
}


def _author_field(authorship: str, year: str) -> str:
    authorship = (authorship or "").strip()
    year = (year or "").strip()
    if authorship and year:
        return f"{authorship}, {year}"
    return authorship or year


def build_drupal_rows(
    claim_rows: Iterable[dict], curator: str, ancestry: TaxonAncestry
) -> list[dict]:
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

    Ancestor backfill: a qualifying claim's parent_term must resolve to
    *something* on import -- either an existing arthropoda.net term
    (checked via `ancestry`) or another row in this same batch. A species
    can qualify (new + Venezuela) while its own genus claim doesn't (the
    genus row itself often has mentions_venezuela=False even though a
    species under it is Venezuela-relevant) -- if that genus is also
    absent from arthropoda.net, it's pulled in here too, inherited from
    the species that needs it, climbing as many levels as the claims data
    supports (genus -> tribe -> family -> ...). If a parent_name has
    neither an existing arthropoda.net term nor a claim row to pull in,
    the chain is broken -- reported to stderr rather than silently
    importing a species whose parent_term will fail to resolve.

    guid_parent: arthropoda.net's taxon-page Views filter reads the
    parent's GUID straight out of the URL, so parent_term (a name) isn't
    enough on its own -- every row also gets guid_parent, resolved either
    from `ancestry` (an already-existing arthropoda.net term) or from the
    term_guid freshly generated for that parent's own row earlier in this
    same batch (rows are emitted parent-before-child, so the lookup is
    always populated by the time a child needs it). Left blank, with a
    warning to stderr, if neither source has it.

    Deduplicates by (scientific_name lowercased, rank) since the same new
    name can be extracted from more than one document -- first occurrence
    wins. A later occurrence with different authorship or parent_name is
    a real data conflict, not just a duplicate, so it's reported to
    stderr rather than silently dropped.
    """
    all_rows = list(claim_rows)
    by_name: dict[str, dict] = {}
    for row in all_rows:
        name = (row.get("scientific_name") or "").strip().lower()
        if name and name not in by_name:
            by_name[name] = row

    picked: dict[tuple[str, str], dict] = {}
    unresolved: set[tuple[str, str]] = set()

    def _try_include(row: dict) -> bool:
        scientific_name = (row.get("scientific_name") or "").strip()
        rank = (row.get("rank") or "").strip().lower()
        if not scientific_name or not rank:
            return False

        key = (scientific_name.lower(), rank)
        existing = picked.get(key)
        if existing is None:
            picked[key] = row
            return True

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
        return False

    def _include_with_ancestors(row: dict, _chain: frozenset[str] = frozenset()) -> None:
        scientific_name = (row.get("scientific_name") or "").strip()
        # Guards against a cyclic parent_name chain in corrupt/adversarial
        # claims data -- same defensive concern TaxonAncestry itself tests
        # for over parent_term chains.
        if scientific_name.lower() in _chain:
            return
        if not _try_include(row):
            return

        parent_name = (row.get("parent_name") or "").strip()
        if not parent_name or ancestry.known(parent_name):
            return  # no parent, or Drupal already has this ancestor

        parent_row = by_name.get(parent_name.lower())
        if parent_row is None:
            unresolved.add((parent_name, scientific_name))
            return
        _include_with_ancestors(parent_row, _chain | {scientific_name.lower()})

    for row in all_rows:
        if row.get("gazetteer_status") != "new":
            continue
        if (row.get("mentions_venezuela") or "").strip().lower() != "true":
            continue
        _include_with_ancestors(row)

    for parent_name, child_name in sorted(unresolved):
        print(
            f"warning: {child_name!r}'s parent {parent_name!r} is new to "
            "arthropoda.net but has no claim data of its own (no "
            "family/order extracted) -- resolve its ancestor chain "
            "manually before import",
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
    guid_by_name: dict[str, str] = {}
    missing_guid: set[tuple[str, str]] = set()
    for position, row in enumerate(ordered, start=1):
        rank = (row.get("rank") or "").strip().lower()
        term_name = (row.get("scientific_name") or "").strip()
        parent_name = (row.get("parent_name") or "").strip()
        term_guid = str(uuid4())
        guid_by_name[term_name.lower()] = term_guid

        guid_parent = ""
        if parent_name:
            guid_parent = guid_by_name.get(parent_name.lower()) or ancestry.guid_of(
                parent_name
            ) or ""
            if not guid_parent and (parent_name, term_name) not in unresolved:
                missing_guid.add((parent_name, term_name))

        out_rows.append(
            {
                "position": position,
                "term_guid": term_guid,
                "term_name": term_name,
                "parent_term": parent_name,
                "guid_parent": guid_parent,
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

    for parent_name, child_name in sorted(missing_guid):
        print(
            f"warning: {child_name!r}'s parent {parent_name!r} is in "
            "venezuela_taxa.csv without a usable GUID (blank cell or "
            "homonym) -- guid_parent left blank, fix manually before import",
            file=sys.stderr,
        )

    return out_rows
