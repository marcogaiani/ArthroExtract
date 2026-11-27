from __future__ import annotations

from uuid import uuid4

from sherborn.taxonomy.countries import find_countries

# Matches the chrysomelidae_taxon Drupal module's `distribution` entity
# (taxon <-> region junction: src/Entity/Distribution.php in
# ~/Projects/chrysomelidae-drupal) -- "Taxa por Geografia" in the Drupal
# UI. Column order/names and the ";" delimiter (see
# scripts/export_taxon_geography.py) match the real, already-in-production
# feed files at web/sites/default/files/feeds/geo/*.csv: `taxon`/`region`/
# `source` are matched by label (scientific name / region name / citation
# text), not by guid -- there is no guid lookup in this module on purpose.
#
# `region` is auto-filled by scanning distribution_text for known country
# names (sherborn.taxonomy.countries), one row per country found -- the
# same country-list shape the real production feed files already fan out
# by hand (Bechyné 1965's per-species range lists). When no country is
# recognized (empty distribution_text, or prose the scanner can't parse),
# `region`/`geo` fall back to blank. `_review_evidence` (appended after the
# real Drupal columns, safe for Feeds to ignore) always carries the full
# raw text either way, so an auto-filled `region` can still be checked
# against its source rather than trusted blindly -- claims, not facts,
# until reviewed.
TAXON_GEOGRAPHY_FIELDNAMES = [
    "uuid",
    "taxon",
    "region",
    "geo",
    "occurrence_status",
    "source",
    "_review_evidence",
]

# distribution.occurrence_status is a required field in Drupal. Every
# production row seen so far is "native" (Bechyné 1965's country-level
# range data) -- every row here gets that same placeholder and needs a
# manual pass in Drupal if the corpus text implies otherwise.
DEFAULT_OCCURRENCE_STATUS = "native"

_EVIDENCE_FIELDS = [
    ("type_locality_text", "type locality"),
    ("material_examined_text", "material examined"),
    ("distribution_text", "distribution"),
    ("literature_text", "literature record"),
    ("subspecies_venezuela", "inherited from subspecies"),
]


def build_taxon_geography_rows(
    venezuela_claim_rows: list[dict],
    source: str,
) -> list[dict]:
    """
    One row per Venezuela-flagged claim that carries at least one piece of
    locality text -- reads the same `*_venezuela_claims.csv` shape
    export_taxon_claims.py already writes, so callers should pass those
    rows (not the unfiltered `*_claims.csv`). `source` is the citation-text
    string (see sherborn.exporters.citation_text) for the document all of
    these claims came from.
    """
    rows: list[dict] = []

    for claim_row in venezuela_claim_rows:
        confidence = claim_row.get("confidence")
        if (
            confidence
            and float(confidence) != 1.0
            and not claim_row.get("gazetteer_status")
        ):
            # INCOMPLETE fragment, not a real species name. A low-confidence
            # claim that did get a gazetteer lookup is a bare "Genus species"
            # heading (author on the next line) -- a real name, kept.
            continue

        scientific_name = claim_row.get("scientific_name", "").strip()
        if not scientific_name:
            continue

        evidence = " | ".join(
            f"{label}: {claim_row[field]}"
            for field, label in _EVIDENCE_FIELDS
            if claim_row.get(field)
        )
        if not evidence:
            continue  # nothing for a human to resolve into a region/geo from.

        countries = find_countries(claim_row.get("distribution_text", ""))
        if not countries and "True" in (
            claim_row.get("material_examined_venezuela"),
            claim_row.get("described_from_venezuela"),
        ):
            # Locality-list monographs give only "VENEZUELA, Estado: ..." in
            # material examined / type locality, no country-range prose.
            countries = ["Venezuela"]
        if claim_row.get("subspecies_venezuela") and "Venezuela" not in countries:
            countries = [*countries, "Venezuela"]
        regions = countries or [""]  # fall back to one blank-region review row.

        for region in regions:
            rows.append(
                {
                    "uuid": str(uuid4()),
                    "taxon": scientific_name,
                    "region": region,
                    "geo": "",
                    "occurrence_status": DEFAULT_OCCURRENCE_STATUS,
                    "source": source,
                    "_review_evidence": evidence,
                }
            )

    return rows
