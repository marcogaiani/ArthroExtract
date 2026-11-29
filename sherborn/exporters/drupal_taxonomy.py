from __future__ import annotations

import sys
from difflib import get_close_matches
from typing import Iterable

from sherborn.exporters.site_snapshot import SiteSnapshot, stable_uuid

# The columns of the "Taxon" feed type
# (config/sync/feeds.feed_type.taxon.yml in ~/Projects/chrysomelidae-drupal),
# ","-delimited. parent/synonym_of/basionym are matched by taxon name,
# citation by citation_text.
TAXON_FIELDNAMES = [
    "name",
    "guid",
    "rank",
    "authority",
    "parent",
    "nomenclatural_status",
    "synonym_of",
    "synonymy_type",
    "basionym",
    "citation",
]

# Linnaean order, so that a parent row always precedes any child row that
# references it by name -- a sequential import can only resolve parents it has
# already created. These are the ids of the site's rank entities.
_RANK_ORDER = {
    rank: position
    for position, rank in enumerate(
        [
            "class",
            "order",
            "suborder",
            "superfamily",
            "family",
            "subfamily",
            "tribe",
            "subtribe",
            "genus",
            "subgenus",
            "species",
            "subspecies",
        ]
    )
}


def _author_field(authorship: str, year: str) -> str:
    authorship = (authorship or "").strip()
    year = (year or "").strip()
    if authorship and year:
        return f"{authorship}, {year}"
    return authorship or year


# How alike two names must be to be treated as spellings of one another.
_VARIANT_CUTOFF = 0.9

HELD_FIELDNAMES = TAXON_FIELDNAMES + ["held_because"]


def build_taxon_rows(
    claim_rows: Iterable[dict],
    site: SiteSnapshot,
    checklist: dict[tuple[str, str], str] | None = None,
) -> tuple[list[dict], list[dict]]:
    """
    Rows for names the target site doesn't hold yet, from claim dicts shaped
    like scripts/export_taxon_claims.py's FIELDNAMES.

    Returns (rows to import, rows held for the curator).

    Scope: claims with mentions_venezuela == "True" and a name absent from the
    site, whether or not the checklist already has it. Names on the site are
    never re-exported: the feed would update them, overwriting hand
    corrections, or duplicate them under a second guid.

    A name is held back instead when it looks like another spelling of a site
    or checklist name, when the site has its guid under a different name, or when its
    parent is held -- importing any of these risks a second record.

    A qualifying claim's parent must be on the site or in this batch, so a new
    parent is pulled in from the claims even without its own Venezuela mention,
    as many levels up as the claims support. A broken chain is reported to
    stderr: the feed would import that row with a blank parent.

    The guid is the checklist's (`checklist`: (lowercased name, rank) to
    guid). A name the checklist lacks gets one derived from rank and name, so
    re-running the export, or importing into a second site, gives the same
    record the same guid.

    Duplicates by (name, rank) keep the first occurrence; a later one with
    different authorship or parent is reported as a conflict.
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
        if not scientific_name or not rank or site.has_taxon(scientific_name):
            return False
        confidence = row.get("confidence")
        if (
            confidence
            and float(confidence) != 1.0
            and not row.get("gazetteer_status")
        ):
            return False  # INCOMPLETE fragment, not a real species name.
        if rank not in _RANK_ORDER:
            print(
                f"warning: {scientific_name!r} has rank {rank!r}, which the "
                "site doesn't define -- skipped",
                file=sys.stderr,
            )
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
        if not parent_name or site.has_taxon(parent_name):
            return  # no parent, or the site already has this ancestor

        parent_row = by_name.get(parent_name.lower())
        if parent_row is None:
            unresolved.add((parent_name, scientific_name))
            return
        _include_with_ancestors(parent_row, _chain | {scientific_name.lower()})

    for row in all_rows:
        if (row.get("mentions_venezuela") or "").strip().lower() != "true":
            continue
        _include_with_ancestors(row)

    for parent_name, child_name in sorted(unresolved):
        print(
            f"warning: {child_name!r}'s parent {parent_name!r} is neither on "
            "the site nor in the claims -- it would import with a blank "
            "parent; add the parent first",
            file=sys.stderr,
        )

    # Accepted names first, so a synonym's synonym_of can resolve.
    ordered = sorted(
        picked.values(),
        key=lambda r: (
            r.get("taxonomic_status") == "synonym",
            _RANK_ORDER[(r.get("rank") or "").strip().lower()],
            (r.get("scientific_name") or "").strip().lower(),
        ),
    )

    checklist = checklist or {}
    # A site name that the claims spell exactly is a taxon in its own right
    # (a sibling subspecies, say), not a variant spelling of a missing one.
    candidates = [n for n in site.taxa if n not in by_name]
    names_by_guid = {
        record["guid"]: record["name"]
        for records in site.taxa.values()
        for record in records
        if record.get("guid")
    }

    out_rows: list[dict] = []
    held: dict[str, dict] = {}  # lowercased name -> row
    for row in ordered:
        rank = (row.get("rank") or "").strip().lower()
        name = (row.get("scientific_name") or "").strip()
        parent_name = (row.get("parent_name") or "").strip()
        # A synonym claim's parent_name is the accepted name it is listed
        # under; the site records that as both parent and synonym_of.
        is_synonym = row.get("taxonomic_status") == "synonym"
        listed_guid = checklist.get((name.lower(), rank))
        guid = listed_guid or stable_uuid("taxon", rank, name)

        out = {
            "name": name,
            "guid": guid,
            "rank": rank,
            "authority": _author_field(
                row.get("authorship", ""), row.get("year_authorship", "")
            ),
            "parent": parent_name,
            "nomenclatural_status": "invalid" if is_synonym else "accepted",
            "synonym_of": parent_name if is_synonym else "",
            "synonymy_type": "",
            "basionym": "",
            "citation": "",
        }

        similar = get_close_matches(name.lower(), candidates, n=1, cutoff=_VARIANT_CUTOFF)
        reason = ""
        if guid in names_by_guid:
            reason = f"the site has this guid as {names_by_guid[guid]!r}"
        elif similar:
            reason = f"similar to the site's {site.taxa[similar[0]][0]['name']!r}"
        elif not listed_guid and row.get("gazetteer_status") == "possible_match":
            reason = f"similar to the checklist's {row.get('gazetteer_match')!r}"
        elif parent_name.lower() in held:
            reason = f"its parent {parent_name!r} is held"

        if reason:
            held[name.lower()] = {**out, "held_because": reason}
        else:
            out_rows.append(out)

    return out_rows, list(held.values())
