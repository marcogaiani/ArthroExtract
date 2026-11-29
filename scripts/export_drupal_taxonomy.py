from __future__ import annotations

import csv
import sys
from pathlib import Path

from export_common import DEFAULT_OUTPUT_DIR, REPO_ROOT, claim_paths, load_site
from sherborn.exporters.drupal_taxonomy import (
    HELD_FIELDNAMES,
    TAXON_FIELDNAMES,
    build_taxon_rows,
)
from sherborn.exporters.site_snapshot import load_checklist_guids

CHECKLIST_CSV = REPO_ROOT / "data" / "taxonomy" / "venezuela_taxa.csv"


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print("    python scripts/export_drupal_taxonomy.py <output_csv> [claims_csv ...]")
        print(
            f"    With no claims_csv given, reads every *_claims.csv in "
            f"{DEFAULT_OUTPUT_DIR} (excluding *_venezuela_claims.csv). Writes the "
            "','-delimited 'Taxon' feed, only for names the site doesn't hold yet."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    paths = [Path(p) for p in sys.argv[2:]] or claim_paths("_claims.csv")
    if not paths:
        sys.exit(f"No claims CSVs found in {DEFAULT_OUTPUT_DIR}")

    claim_rows: list[dict] = []
    for path in paths:
        with path.open(encoding="utf-8", newline="") as f:
            claim_rows.extend(csv.DictReader(f))
    print(f"Read {len(claim_rows)} claims from {len(paths)} file(s)")

    rows, held = build_taxon_rows(
        claim_rows, load_site(), load_checklist_guids(CHECKLIST_CSV)
    )

    # Never beside the output: that may be a feed folder, which the site reads whole.
    held_path = DEFAULT_OUTPUT_DIR / f"{output_path.stem}_held.csv"
    for path, fieldnames, content in (
        (output_path, TAXON_FIELDNAMES, rows),
        (held_path, HELD_FIELDNAMES, held),
    ):
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(content)
    print(f"Wrote {len(rows)} new-taxon rows to {output_path}")
    print(f"Held {len(held)} names for review in {held_path}")


if __name__ == "__main__":
    main()
