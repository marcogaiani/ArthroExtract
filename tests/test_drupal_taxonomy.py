from __future__ import annotations

from sherborn.exporters.drupal_taxonomy import build_drupal_rows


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


def test_includes_new_venezuela_claim():
    rows = build_drupal_rows([_row()], curator="Curator")

    assert len(rows) == 1
    assert rows[0]["term_name"] == "Genusa speciesa"
    assert rows[0]["nomenclatorial_status"] == "Accepted"


def test_excludes_claim_not_mentioning_venezuela():
    # Real bug: a document can extract genuine new-to-the-backbone taxa
    # that have nothing to do with Venezuela (e.g. new country records
    # for Peru/Paraguay/French Guiana only). Those must not become
    # arthropoda.net taxonomy-term proposals just because they're absent
    # from the existing CSV.
    rows = build_drupal_rows(
        [_row(scientific_name="Acidomeria cincticornis", mentions_venezuela="False")],
        curator="Curator",
    )

    assert rows == []


def test_excludes_claim_already_in_backbone():
    rows = build_drupal_rows([_row(gazetteer_status="known")], curator="Curator")

    assert rows == []


def test_synonym_claim_included_with_synonym_status():
    rows = build_drupal_rows(
        [_row(taxonomic_status="synonym")], curator="Curator"
    )

    assert len(rows) == 1
    assert rows[0]["nomenclatorial_status"] == "Synonym"
