from __future__ import annotations

from sherborn.exporters.drupal_taxonomy import TAXON_FIELDNAMES, build_taxon_rows
from sherborn.exporters.site_snapshot import SiteSnapshot


def _row(**overrides) -> dict:
    base = {
        "scientific_name": "Genusa speciesa",
        "rank": "species",
        "parent_name": "Genusa",
        "taxonomic_status": "",
        "authorship": "Author",
        "year_authorship": "2020",
        "gazetteer_status": "new",
        "mentions_venezuela": "True",
    }
    base.update(overrides)
    return base


def _site(*names: str) -> SiteSnapshot:
    return SiteSnapshot(taxa={n.lower(): [{"name": n}] for n in names})


def _rows(claim_rows, site, checklist=None):
    return build_taxon_rows(claim_rows, site, checklist)[0]


def test_includes_new_venezuela_claim_in_feed_columns():
    rows = _rows([_row()], _site("Genusa"))

    assert len(rows) == 1
    assert list(rows[0]) == TAXON_FIELDNAMES
    assert rows[0]["name"] == "Genusa speciesa"
    assert rows[0]["rank"] == "species"
    assert rows[0]["authority"] == "Author, 2020"
    assert rows[0]["parent"] == "Genusa"
    assert rows[0]["nomenclatural_status"] == "accepted"
    assert rows[0]["synonym_of"] == ""


def test_excludes_claim_not_mentioning_venezuela():
    rows = _rows([_row(mentions_venezuela="False")], _site())

    assert rows == []


def test_checklist_name_missing_from_the_site_keeps_the_checklist_guid():
    rows = _rows(
        [_row(gazetteer_status="known")],
        _site("Genusa"),
        {("genusa speciesa", "species"): "checklist-guid"},
    )

    assert rows[0]["guid"] == "checklist-guid"


def test_excludes_incomplete_fragment():
    rows = _rows([_row(confidence="0.4", gazetteer_status="")], _site("Genusa"))

    assert rows == []


def test_variant_spelling_of_a_site_name_is_held_with_its_children():
    subspecies = _row(
        scientific_name="Genusa speciesi speciesi",
        rank="subspecies",
        parent_name="Genusa speciesi",
    )
    species = _row(scientific_name="Genusa speciesi")

    rows, held = build_taxon_rows(
        [species, subspecies], _site("Genusa", "Genusa speciesy")
    )

    assert rows == []
    assert [r["name"] for r in held] == [
        "Genusa speciesi",
        "Genusa speciesi speciesi",
    ]
    assert "Genusa speciesy" in held[0]["held_because"]
    assert "parent" in held[1]["held_because"]


def test_similar_site_name_the_claims_also_spell_is_a_separate_taxon():
    rows = _rows(
        [_row(scientific_name="Genusa speciesi"), _row(scientific_name="Genusa speciesy")],
        _site("Genusa", "Genusa speciesy"),
    )

    assert [r["name"] for r in rows] == ["Genusa speciesi"]


def test_guid_the_site_holds_under_another_name_is_held():
    site = SiteSnapshot(
        taxa={"renamed": [{"name": "Renamed", "guid": "g1"}], "genusa": [{"name": "Genusa"}]}
    )

    rows, held = build_taxon_rows([_row()], site, {("genusa speciesa", "species"): "g1"})

    assert rows == []
    assert "Renamed" in held[0]["held_because"]


def test_excludes_name_already_on_the_site():
    # The claims can predate an import: the site is the final word.
    rows = _rows([_row()], _site("Genusa", "Genusa speciesa"))

    assert rows == []


def test_guid_is_stable_across_runs():
    first = _rows([_row()], _site("Genusa"))
    second = _rows([_row(authorship="Other")], _site("Genusa"))

    assert first[0]["guid"] == second[0]["guid"]


def test_synonym_points_at_its_accepted_name():
    rows = _rows(
        [_row(taxonomic_status="synonym", parent_name="Genusa acceptoa")],
        _site("Genusa acceptoa"),
    )

    assert rows[0]["nomenclatural_status"] == "invalid"
    assert rows[0]["synonym_of"] == "Genusa acceptoa"
    assert rows[0]["parent"] == "Genusa acceptoa"


def test_new_parents_are_pulled_in_and_listed_first():
    # The tribe and genus headings carry no locality text of their own.
    tribe_row = _row(
        scientific_name="Tribea", rank="tribe", parent_name="", mentions_venezuela="False"
    )
    genus_row = _row(
        scientific_name="Genusa",
        rank="genus",
        parent_name="Tribea",
        mentions_venezuela="False",
    )

    rows = _rows([_row(), genus_row, tribe_row], _site())

    assert [r["name"] for r in rows] == ["Tribea", "Genusa", "Genusa speciesa"]


def test_unresolvable_ancestor_warns_but_does_not_crash(capsys):
    rows = _rows([_row()], _site())

    assert len(rows) == 1
    assert "neither on the site nor in the claims" in capsys.readouterr().err


def test_rank_the_site_does_not_define_is_skipped(capsys):
    rows = _rows([_row(rank="section")], _site("Genusa"))

    assert rows == []
    assert "rank" in capsys.readouterr().err


def test_variant_of_a_checklist_name_is_held():
    row = _row(gazetteer_status="possible_match", gazetteer_match="Genusa speciosa")

    rows, held = build_taxon_rows([row], _site("Genusa"))

    assert rows == []
    assert "Genusa speciosa" in held[0]["held_because"]
