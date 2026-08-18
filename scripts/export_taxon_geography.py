from __future__ import annotations

import csv
import sys
from pathlib import Path

from sherborn.exporters.taxon_geography import (
    DEFAULT_OCCURRENCE_STATUS,
    TAXON_GEOGRAPHY_FIELDNAMES,
    build_taxon_geography_rows,
)
from sherborn.taxonomy.ancestry import TaxonAncestry

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "output"
DEFAULT_TAXON_CSV = REPO_ROOT / "data" / "taxonomy" / "venezuela_taxa.csv"


def _default_venezuela_claim_paths() -> list[Path]:
    return sorted(DEFAULT_OUTPUT_DIR.glob("*_venezuela_claims.csv"))


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print("    python scripts/export_taxon_geography.py <output_csv> [venezuela_claims_csv ...]")
        print(
            f"    With no venezuela_claims_csv given, reads every *_venezuela_claims.csv in "
            f"{DEFAULT_OUTPUT_DIR}. This is a v1 review file, not a finished import: region "
            "and geo are always left blank (Sherborn has no region/coordinate resolution yet) "
            f"and occurrence_status defaults to {DEFAULT_OCCURRENCE_STATUS!r} for every row -- "
            "both need a manual pass against locality_evidence before import."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    claim_paths = [Path(p) for p in sys.argv[2:]] or _default_venezuela_claim_paths()
    if not claim_paths:
        print(f"No venezuela_claims CSVs found in {DEFAULT_OUTPUT_DIR}", file=sys.stderr)
        sys.exit(1)

    ancestry = TaxonAncestry(DEFAULT_TAXON_CSV)

    rows: list[dict] = []
    for claims_path in claim_paths:
        with claims_path.open(encoding="utf-8", newline="") as f:
            claim_rows = list(csv.DictReader(f))

        doc_rows = build_taxon_geography_rows(claim_rows, ancestry=ancestry)
        rows.extend(doc_rows)
        print(f"{claims_path.name}: {len(doc_rows)} geography rows")

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TAXON_GEOGRAPHY_FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} geography rows to {output_path}")


if __name__ == "__main__":
    main()
