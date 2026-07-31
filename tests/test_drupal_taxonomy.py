from __future__ import annotations

import csv
from pathlib import Path

from sherborn.exporters.drupal_taxonomy import build_drupal_rows
from sherborn.taxonomy.ancestry import TaxonAncestry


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


def _ancestry(tmp_path: Path, rows: list[tuple[str, str, str]] = []) -> TaxonAncestry:
    csv_path = tmp_path / "taxa.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["term_name", "rank_", "parent_term"])
        writer.writerows(rows)
    return TaxonAncestry(csv_path)


def test_includes_new_venezuela_claim(tmp_path):
    rows = build_drupal_rows([_row()], curator="Curator", ancestry=_ancestry(tmp_path))

    assert len(rows) == 1
    assert rows[0]["term_name"] == "Genusa speciesa"
    assert rows[0]["nomenclatorial_status"] == "Accepted"


def test_excludes_claim_not_mentioning_venezuela(tmp_path):
    # Real bug: a document can extract genuine new-to-the-backbone taxa
    # that have nothing to do with Venezuela (e.g. new country records
    # for Peru/Paraguay/French Guiana only). Those must not become
    # arthropoda.net taxonomy-term proposals just because they're absent
    # from the existing CSV.
    rows = build_drupal_rows(
        [_row(scientific_name="Acidomeria cincticornis", mentions_venezuela="False")],
        curator="Curator",
        ancestry=_ancestry(tmp_path),
    )

    assert rows == []


def test_excludes_claim_already_in_backbone(tmp_path):
    rows = build_drupal_rows(
        [_row(gazetteer_status="known")], curator="Curator", ancestry=_ancestry(tmp_path)
    )

    assert rows == []


def test_synonym_claim_included_with_synonym_status(tmp_path):
    rows = build_drupal_rows(
        [_row(taxonomic_status="synonym")], curator="Curator", ancestry=_ancestry(tmp_path)
    )

    assert len(rows) == 1
    assert rows[0]["nomenclatorial_status"] == "Synonym"


def test_genus_already_in_backbone_is_not_duplicated(tmp_path):
    # The common case: a new species of an already-catalogued genus. The
    # genus doesn't need its own row -- Drupal's importer resolves
    # parent_term against the existing term by name.
    ancestry = _ancestry(tmp_path, [("Genusa", "Genus", "")])

    rows = build_drupal_rows([_row()], curator="Curator", ancestry=ancestry)

    assert len(rows) == 1
    assert rows[0]["term_name"] == "Genusa speciesa"


def test_new_genus_is_pulled_in_even_without_its_own_venezuela_mention(tmp_path):
    # The real bug this fixes: a species claim qualifies (new + Venezuela)
    # but its genus's own claim row has mentions_venezuela=False (typical
    # -- the genus heading itself carries no locality text) and would
    # otherwise be silently dropped, leaving the species' parent_term
    # pointing at a term that doesn't exist anywhere.
    genus_row = _row(
        scientific_name="Genusa",
        rank="genus",
        parent_name="",
        mentions_venezuela="False",
        gazetteer_status="new",
    )
    species_row = _row()

    rows = build_drupal_rows(
        [genus_row, species_row], curator="Curator", ancestry=_ancestry(tmp_path)
    )

    names = {r["term_name"] for r in rows}
    assert names == {"Genusa", "Genusa speciesa"}
    genus_out = next(r for r in rows if r["term_name"] == "Genusa")
    assert genus_out["rank_"] == "Genus"
    # Parent-before-child, required for a sequential Drupal import.
    species_position = next(r for r in rows if r["term_name"] == "Genusa speciesa")["position"]
    assert genus_out["position"] < species_position


def test_climbs_multiple_new_ranks(tmp_path):
    # Genus and tribe both new-to-site: the species pulls in its genus,
    # which in turn pulls in its tribe.
    tribe_row = _row(
        scientific_name="Tribea", rank="tribe", parent_name="", mentions_venezuela="False"
    )
    genus_row = _row(
        scientific_name="Genusa",
        rank="genus",
        parent_name="Tribea",
        mentions_venezuela="False",
    )
    species_row = _row()

    rows = build_drupal_rows(
        [tribe_row, genus_row, species_row],
        curator="Curator",
        ancestry=_ancestry(tmp_path),
    )

    assert {r["term_name"] for r in rows} == {"Tribea", "Genusa", "Genusa speciesa"}


def test_unresolvable_ancestor_warns_but_does_not_crash(tmp_path, capsys):
    # Genus is new-to-site but has no claim row of its own anywhere in the
    # batch (e.g. the extractor never produced a genus-level claim) --
    # the species is still exported, but the gap must be surfaced.
    rows = build_drupal_rows([_row()], curator="Curator", ancestry=_ancestry(tmp_path))

    assert len(rows) == 1
    err = capsys.readouterr().err
    assert "Genusa" in err
    assert "no claim data of its own" in err
