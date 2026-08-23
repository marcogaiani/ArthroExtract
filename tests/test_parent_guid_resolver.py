from __future__ import annotations

from sherborn.taxonomy.parent_guid_resolver import fill_missing_parent_guids


def _row(guid: str, name: str, parent_guid: str, rank: str) -> dict:
    return {
        "GUID": guid,
        "Nombre": name,
        "GUID Padre": parent_guid,
        "Rank": rank,
        "authors": "",
        "Nomenclatorial Status": "Accepted",
    }


def test_species_resolves_from_its_own_genus():
    rows = [
        _row("g1", "Genusa", "family-guid", "Genus"),  # already resolved, just an anchor
        _row("s1", "Genusa speciesa", "", "Species"),
    ]

    _, unresolved = fill_missing_parent_guids(rows, old_parent_by_name={})

    assert unresolved == []
    assert rows[1]["GUID Padre"] == "g1"


def test_subspecies_resolves_from_its_own_species():
    rows = [
        _row("s1", "Genusa speciesa", "g1", "Species"),  # already resolved, just an anchor
        _row("ss1", "Genusa speciesa subspa", "", "Subspecies"),
    ]

    _, unresolved = fill_missing_parent_guids(rows, old_parent_by_name={})

    assert unresolved == []
    assert rows[1]["GUID Padre"] == "s1"


def test_missing_genus_is_reported_not_guessed():
    rows = [_row("s1", "Genusa speciesa", "", "Species")]

    _, unresolved = fill_missing_parent_guids(rows, old_parent_by_name={})

    assert len(unresolved) == 1
    assert rows[0]["GUID Padre"] == ""
    assert "no Genus named 'Genusa'" in unresolved[0]["reason"]


def test_homonym_genus_is_not_guessed():
    # Real case found in Marco's master export: two unrelated genera both
    # named "Racasta". A species under either one must not be silently
    # attached to whichever homonym happens to be found first.
    rows = [
        _row("g1", "Homonymus", "family-guid-a", "Genus"),  # anchors, already resolved
        _row("g2", "Homonymus", "family-guid-b", "Genus"),
        _row("s1", "Homonymus speciesa", "", "Species"),
    ]

    _, unresolved = fill_missing_parent_guids(rows, old_parent_by_name={})

    assert rows[2]["GUID Padre"] == ""
    assert len(unresolved) == 1
    assert "homonym" in unresolved[0]["reason"]


def test_genus_resolves_via_old_csv_name_fallback():
    # A genus's own name never reveals its family -- only a source that
    # already recorded the parent by name (the old reference CSV) can
    # resolve it.
    rows = [
        _row("f1", "Familya", "order-guid", "Family"),  # already resolved, just an anchor
        _row("g1", "Genusa", "", "Genus"),
    ]
    old_parent_by_name = {"genusa": "Familya"}

    _, unresolved = fill_missing_parent_guids(rows, old_parent_by_name)

    assert unresolved == []
    assert rows[1]["GUID Padre"] == "f1"


def test_genus_missing_from_old_csv_is_reported():
    rows = [_row("g1", "Genusa", "", "Genus")]

    _, unresolved = fill_missing_parent_guids(rows, old_parent_by_name={})

    assert len(unresolved) == 1
    assert "not present in the old reference CSV" in unresolved[0]["reason"]


def test_old_csv_parent_missing_from_new_master_is_reported():
    rows = [_row("g1", "Genusa", "", "Genus")]
    old_parent_by_name = {"genusa": "Familya"}  # Familya has no row in `rows`

    _, unresolved = fill_missing_parent_guids(rows, old_parent_by_name)

    assert len(unresolved) == 1
    assert "isn't in the new master file" in unresolved[0]["reason"]


def test_blank_rank_is_reported_without_guessing():
    rows = [_row("x1", "Genusa speciesa subspa", "", "")]

    _, unresolved = fill_missing_parent_guids(rows, old_parent_by_name={})

    assert len(unresolved) == 1
    assert "Rank itself is blank" in unresolved[0]["reason"]


def test_already_present_parent_guid_is_left_untouched():
    rows = [_row("s1", "Genusa speciesa", "existing-guid", "Species")]

    fill_missing_parent_guids(rows, old_parent_by_name={})

    assert rows[0]["GUID Padre"] == "existing-guid"
