from __future__ import annotations

from collections import defaultdict

# Ranks whose own name embeds enough of the parent's name to derive it
# directly ("Genus species" -> parent is "Genus"; "Genus species subsp."
# -> parent is "Genus species"). Every other rank (Genus, Subgenus,
# Family, Subfamily, Tribe, ...) has no such convention -- a genus name
# never reveals its family -- so those can only be resolved by
# cross-referencing a source that already recorded the parent by name.
_SPECIES_PARENT_WORDS = 1
_SUBSPECIES_PARENT_WORDS = 2


def fill_missing_parent_guids(
    rows: list[dict], old_parent_by_name: dict[str, str]
) -> tuple[list[dict], list[dict]]:
    """
    Fills in "GUID Padre" wherever it's blank, on a master taxonomy
    export shaped like Marco's arthropoda.net Postgres dump: GUID,
    Nombre, "GUID Padre", Rank, authors, "Nomenclatorial Status".

    Species/Subspecies are resolved by deriving the parent's name
    directly from the row's own binomial/trinomial and looking it up
    elsewhere in the same `rows` (unambiguously -- a name shared by more
    than one row at that rank, a real homonym, is left unresolved rather
    than guessed). Every other rank has no such naming convention, so
    those fall back to `old_parent_by_name` (term_name.lower() ->
    parent_term, from an older reference CSV that already recorded
    parents by name) -- the resolved name is then matched back into
    `rows` to get an actual GUID.

    Mutates and returns `rows`; also returns one dict per still-missing
    row with a `reason` key explaining why it couldn't be resolved.
    """
    by_name_rank: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        by_name_rank[(row["Nombre"].strip(), row["Rank"].strip())].append(row)

    def _find_unambiguous(name: str, rank: str) -> tuple[dict | None, str | None]:
        candidates = by_name_rank.get((name, rank), [])
        with_guid = [c for c in candidates if c["GUID"].strip()]
        if not with_guid:
            return None, f"no {rank} named {name!r} found in the master file"
        if len(with_guid) > 1:
            return None, (
                f"{len(with_guid)} candidate {rank} rows named {name!r} "
                "(homonym) -- cannot tell which one is meant"
            )
        return with_guid[0], None

    unresolved: list[dict] = []

    for row in rows:
        if row["GUID Padre"].strip():
            continue
        rank = row["Rank"].strip()
        name = row["Nombre"].strip()

        if not rank:
            unresolved.append({**row, "reason": "Rank itself is blank in the source export"})
            continue

        resolved_guid: str | None = None
        reason: str | None = None

        if rank == "Species":
            words = name.split()
            if len(words) > _SPECIES_PARENT_WORDS:
                genus_name = words[0]
                match, reason = _find_unambiguous(genus_name, "Genus")
                if match:
                    resolved_guid = match["GUID"].strip()
            else:
                reason = f"species name {name!r} has no genus word to derive a parent from"

        elif rank == "Subspecies":
            words = name.split()
            if len(words) > _SUBSPECIES_PARENT_WORDS:
                species_name = " ".join(words[:_SUBSPECIES_PARENT_WORDS])
                match, reason = _find_unambiguous(species_name, "Species")
                if match:
                    resolved_guid = match["GUID"].strip()
            else:
                reason = f"subspecies name {name!r} has no binomial to derive a parent from"

        else:
            # Genus, Subgenus, Family, Subfamily, Tribe, Subtribe,
            # Superfamily, Suborder, Infraorder, Order: no name-derivable
            # parent. Fall back to the old reference CSV's parent_term
            # (a name), then resolve that name to a GUID in this same
            # master file.
            old_parent_name = old_parent_by_name.get(name.lower())
            if old_parent_name is None:
                reason = (
                    "not present in the old reference CSV either, and "
                    f"{rank} has no name-derivable parent"
                )
            else:
                # The parent's own rank isn't known from the old CSV's
                # bare parent_term column, so match on name across any
                # rank in the master file, same ambiguity handling.
                candidates = [
                    r
                    for r in rows
                    if r["Nombre"].strip() == old_parent_name and r["GUID"].strip()
                ]
                if not candidates:
                    reason = (
                        f"old reference CSV says its parent is {old_parent_name!r}, "
                        "but that name isn't in the new master file"
                    )
                elif len(candidates) > 1:
                    reason = (
                        f"old reference CSV says its parent is {old_parent_name!r}, "
                        f"but {len(candidates)} rows in the new master file share "
                        "that name (homonym) -- cannot tell which one is meant"
                    )
                else:
                    resolved_guid = candidates[0]["GUID"].strip()

        if resolved_guid:
            row["GUID Padre"] = resolved_guid
        else:
            unresolved.append({**row, "reason": reason or "unresolved"})

    return rows, unresolved
