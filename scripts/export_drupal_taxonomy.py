from __future__ import annotations

import csv
import sys
from pathlib import Path

from sherborn.exporters.drupal_taxonomy import DRUPAL_FIELDNAMES, build_drupal_rows
from sherborn.taxonomy.ancestry import TaxonAncestry

CURATOR = "Gaiani, Marco A."

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "output"
DEFAULT_TAXON_CSV = REPO_ROOT / "data" / "taxonomy" / "venezuela_taxa.csv"


def _default_claim_paths() -> list[Path]:
    # "*_claims.csv" also matches "*_venezuela_claims.csv" (it's a valid
    # suffix of that name too), so exclude it explicitly rather than rely
    # on the glob pattern alone.
    return sorted(
        p
        for p in DEFAULT_OUTPUT_DIR.glob("*_claims.csv")
        if not p.name.endswith("_venezuela_claims.csv")
    )


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print(
            "    python scripts/export_drupal_taxonomy.py <output_csv> [claims_csv ...]"
        )
        print(
            f"    With no claims_csv given, reads every *_claims.csv in "
            f"{DEFAULT_OUTPUT_DIR} (excluding *_venezuela_claims.csv)."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    claim_paths = [Path(p) for p in sys.argv[2:]] or _default_claim_paths()
    if not claim_paths:
        print(f"No claims CSVs found in {DEFAULT_OUTPUT_DIR}", file=sys.stderr)
        sys.exit(1)

    claim_rows: list[dict] = []
    for path in claim_paths:
        with path.open(encoding="utf-8", newline="") as f:
            claim_rows.extend(csv.DictReader(f))
    print(f"Read {len(claim_rows)} claims from {len(claim_paths)} file(s)")

    ancestry = TaxonAncestry(DEFAULT_TAXON_CSV)
    drupal_rows = build_drupal_rows(claim_rows, curator=CURATOR, ancestry=ancestry)

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=DRUPAL_FIELDNAMES)
        writer.writeheader()
        writer.writerows(drupal_rows)
    print(f"Wrote {len(drupal_rows)} new-taxon rows to {output_path}")


if __name__ == "__main__":
    main()
