from __future__ import annotations

import csv
import sys
from pathlib import Path

from export_common import (
    DEFAULT_OUTPUT_DIR,
    REPO_ROOT,
    claim_paths,
    documents,
    load_site,
    warn_unmatched_taxa,
)
from sherborn.exporters.site_snapshot import load_checklist_endemic
from sherborn.exporters.taxon_geography import (
    DEFAULT_OCCURRENCE_STATUS,
    TAXON_GEOGRAPHY_FIELDNAMES,
    build_taxon_geography_rows,
    recorded_countries,
)

CHECKLIST_CSV = REPO_ROOT / "data" / "taxonomy" / "venezuela_taxa.csv"


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print("    python scripts/export_taxon_geography.py <output_csv> [claims_csv ...]")
        print(
            f"    With no claims_csv given, reads every *_claims.csv in "
            f"{DEFAULT_OUTPUT_DIR} (excluding *_venezuela_claims.csv), pairing each with "
            "its <name>.bib for the 'source' column. Writes the ';'-delimited 'Taxa por "
            "Geografia' feed: every recorded country of each taxon recorded from Venezuela "
            "or already on the site, only for records the site doesn't hold yet. This is "
            "a review file: occurrence_status defaults "
            f"to {DEFAULT_OCCURRENCE_STATUS!r} and region may be blank -- check both "
            "against the trailing _review_evidence column (which Feeds ignores)."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    paths = [Path(p) for p in sys.argv[2:]] or claim_paths("_claims.csv")
    if not paths:
        sys.exit(f"No claims CSVs found in {DEFAULT_OUTPUT_DIR}")

    site = load_site()
    rows: list[dict] = []
    loaded = []
    for path, _, source in documents(paths, "_claims.csv", site):
        with path.open(encoding="utf-8", newline="") as f:
            loaded.append((path, source, list(csv.DictReader(f))))

    # Endemism is judged against every country known from any source: the
    # claims being exported and the records already on the site.
    known: dict[str, set[str]] = {}
    for _, _, claim_rows in loaded:
        for name, countries in recorded_countries(claim_rows).items():
            known.setdefault(name.lower(), set()).update(countries)
    spelled = {r.lower(): r for c in known.values() for r in c}
    for taxon, region, _ in site.distributions:
        if region:
            known.setdefault(taxon, set()).add(spelled.get(region, region.title()))
    endemic = load_checklist_endemic(CHECKLIST_CSV)

    for path, source, claim_rows in loaded:
        doc_rows = build_taxon_geography_rows(
            claim_rows,
            source,
            site.distributions,
            on_site=site.has_taxon,
            endemic_labels=endemic,
            known_countries=known,
        )
        rows.extend(doc_rows)
        status = "" if source.on_site else " -- reference not on the site yet"
        print(f"{path.name}: {len(doc_rows)} new geography rows{status}")

    warn_unmatched_taxa(rows, site)
    unknown = sorted({r["region"] for r in rows if r["region"] and r["region"].lower() not in site.regions})
    if unknown:
        print(
            f"warning: regions not defined on the site: {', '.join(unknown)}",
            file=sys.stderr,
        )
    blank = sum(not r["region"] for r in rows)
    if blank:
        print(f"warning: {blank} rows have no region -- fill in or delete them", file=sys.stderr)

    conflicts = sorted(
        {r["taxon"] for r in rows if "CHECK: labelled endemic" in r["_review_evidence"]}
    )
    if conflicts:
        print(
            f"warning: {len(conflicts)} taxa labelled endemic are recorded outside "
            f"Venezuela: {', '.join(conflicts)}",
            file=sys.stderr,
        )
    print(f"{sum(r['occurrence_status'] == 'endemic' for r in rows)} rows marked endemic")

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TAXON_GEOGRAPHY_FIELDNAMES, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} geography rows to {output_path}")


if __name__ == "__main__":
    main()
