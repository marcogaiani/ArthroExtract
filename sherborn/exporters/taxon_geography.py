from __future__ import annotations

import re
from typing import Callable

from sherborn.exporters.site_snapshot import DocumentReference, stable_uuid
from sherborn.taxonomy.countries import find_countries

# The columns of the "Taxa por Geografia" feed type, ";"-delimited: `taxon`,
# `region` and `source` are matched by name / region name / citation_text.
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
    ("countries", "countries recorded"),
]

# A catalogue's own statement: "Venezuela (endemic)."
_STATED_ENDEMIC_RE = re.compile(
    r"Venezuela\s*\(\s*end[e\u00e9]mi(?:c|ca|co)\s*\)", re.IGNORECASE
)
_NO_RECORD = ("", "false")


def recorded_countries(claim_rows: list[dict]) -> dict[str, list[str]]:
    """
    Taxon name to every country its claims record: its own accounts plus, as
    for Venezuela, those of its subspecies. Synonyms pass nothing up and
    refuted records count for nothing.
    """
    found: dict[str, dict[str, None]] = {}
    for row in claim_rows:
        name = row.get("scientific_name", "").strip()
        if not name or row.get("venezuela_reliability") == "erroneous":
            continue
        listed = [c.strip() for c in (row.get("countries") or "").split(";") if c.strip()]
        listed += find_countries(row.get("distribution_text", ""))
        if (
            "True" in (
                row.get("material_examined_venezuela"),
                row.get("described_from_venezuela"),
            )
            or row.get("subspecies_venezuela")
        ):
            listed.append("Venezuela")
        names = [name]
        if row.get("rank") == "subspecies" and row.get("taxonomic_status") != "synonym":
            names.append(row.get("parent_name", "").strip())
        for taxon in filter(None, names):
            found.setdefault(taxon, {}).update(dict.fromkeys(listed))
    return {name: list(countries) for name, countries in found.items()}


def build_taxon_geography_rows(
    claim_rows: list[dict],
    source: DocumentReference,
    existing: set[tuple[str, str, str]] = frozenset(),
    *,
    on_site: Callable[[str], bool] = lambda name: False,
    endemic_labels: dict[str, str] | None = None,
    known_countries: dict[str, set[str]] | None = None,
) -> list[dict]:
    """
    One row per taxon and recorded country, from a document's `*_claims.csv`
    rows. A taxon gets rows if this document records it from Venezuela or it
    is already on the site (`on_site`); others have nothing to attach to.
    Records already on the site (`existing`: lowercased taxon, lowercased
    region, reference key) are left alone.

    A Venezuela row is marked endemic when the document says so or the
    checklist labels the taxon (`endemic_labels`: lowercased name to area)
    and no other country is known for it (`known_countries`: lowercased name
    to countries from every source). Otherwise the conflict is noted in
    _review_evidence for the curator.
    """
    rows: list[dict] = []
    seen: set[tuple[str, str]] = set()
    countries_of = recorded_countries(claim_rows)
    endemic_labels = endemic_labels or {}
    known_countries = known_countries or {}

    for claim_row in claim_rows:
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
        if not scientific_name or claim_row.get("venezuela_reliability") == "erroneous":
            continue

        countries = countries_of.get(scientific_name, [])
        in_venezuela = (
            "Venezuela" in countries
            or claim_row.get("mentions_venezuela") == "True"
        )
        if not in_venezuela and not on_site(scientific_name):
            continue

        evidence = " | ".join(
            f"{label}: {claim_row[field]}"
            for field, label in _EVIDENCE_FIELDS
            if claim_row.get(field)
        )
        if not evidence and not countries:
            continue  # nothing for a human to resolve into a region/geo from.
        # A Venezuela record with no country recognized stays visible as a
        # blank-region review row.
        regions = countries or [""]

        key = scientific_name.lower()
        elsewhere = sorted(
            (set(countries) | set(known_countries.get(key, ()))) - {"Venezuela"}
        )
        label = endemic_labels.get(key)
        stated = bool(
            _STATED_ENDEMIC_RE.search(claim_row.get("distribution_text") or "")
        )

        for region in regions:
            if (key, region.lower(), source.key) in existing:
                continue
            if (scientific_name, region) in seen:
                continue
            seen.add((scientific_name, region))
            status = DEFAULT_OCCURRENCE_STATUS
            note = ""
            if (label or stated) and region in ("Venezuela", ""):
                basis = "this document" if stated else f"checklist: {label}"
                if elsewhere:
                    note = (
                        f"CHECK: labelled endemic ({basis}) but also recorded "
                        f"from {', '.join(elsewhere)} | "
                    )
                elif region:
                    status = "endemic"
                    note = f"endemic per {basis} | "
            elif label or stated:
                note = (
                    "CHECK: labelled endemic "
                    f"({'this document' if stated else 'checklist: ' + label}) "
                    "but this record is outside Venezuela | "
                )
            if region == "Venezuela" and claim_row.get("mentions_venezuela") == "False":
                note = "CHECK: Venezuela read from a country list only | " + note
            rows.append(
                {
                    "uuid": stable_uuid(
                        "distribution", scientific_name, source.key, region
                    ),
                    "taxon": scientific_name,
                    "region": region,
                    "geo": "",
                    "occurrence_status": status,
                    "source": source.citation_text,
                    "_review_evidence": note + evidence,
                }
            )

    return rows
