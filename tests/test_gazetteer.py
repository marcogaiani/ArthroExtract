from __future__ import annotations

from sherborn.taxonomy.gazetteer import GazetteerMatchStatus, TaxonGazetteer


def test_existing_subspecies_is_known_not_new(tmp_path):
    csv_path = tmp_path / "taxa.csv"
    csv_path.write_text(
        "guid,term_name,authors,rank_,parent_term,nomenclatural_status\n"
        "g1,Allocolaspis halli inordinata,,Subspecies,Allocolaspis halli,Accepted\n",
        encoding="utf-8",
    )
    result = TaxonGazetteer(csv_path).lookup(
        "Allocolaspis halli inordinata", "subspecies"
    )

    assert result.status is GazetteerMatchStatus.KNOWN
    assert result.matched_records[0].guid == "g1"


def test_sibling_subspecies_is_new_but_spelling_variant_is_possible_match(tmp_path):
    csv_path = tmp_path / "taxa.csv"
    csv_path.write_text(
        "guid,term_name,authors,rank_,parent_term,nomenclatural_status\n"
        "g1,Brachypnoea exilis debilis,,Subspecies,Brachypnoea exilis,Accepted\n"
        "g2,Maecolaspis lebasi praecipitata,,Subspecies,Maecolaspis lebasi,Accepted\n",
        encoding="utf-8",
    )
    gazetteer = TaxonGazetteer(csv_path)

    sibling = gazetteer.lookup("Brachypnoea exilis exilis", "subspecies")
    variant = gazetteer.lookup("Maecolaspis lebasi precipitata", "subspecies")

    assert sibling.status is GazetteerMatchStatus.NEW
    assert variant.status is GazetteerMatchStatus.POSSIBLE_MATCH
