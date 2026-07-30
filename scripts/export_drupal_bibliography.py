from __future__ import annotations

import csv
import sys
from pathlib import Path

from sherborn.exporters.drupal_bibliography import (
    ZOTERO_FIELDNAMES,
    build_bibliography_row,
    build_manual_tags,
)
from sherborn.taxonomy.ancestry import TaxonAncestry

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "output"
DEFAULT_TAXON_CSV = REPO_ROOT / "data" / "taxonomy" / "venezuela_taxa.csv"


def _default_bib_paths() -> list[Path]:
    return sorted(DEFAULT_OUTPUT_DIR.glob("*.bib"))


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print(
            "    python scripts/export_drupal_bibliography.py <output_csv> [bib_file ...]"
        )
        print(
            f"    With no bib_file given, reads every *.bib in {DEFAULT_OUTPUT_DIR}. "
            "Each <name>.bib is paired with the sibling <name>_claims.csv "
            "written alongside it by export_taxon_claims.py."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    bib_paths = [Path(p) for p in sys.argv[2:]] or _default_bib_paths()
    if not bib_paths:
        print(f"No .bib files found in {DEFAULT_OUTPUT_DIR}", file=sys.stderr)
        sys.exit(1)

    ancestry = TaxonAncestry(DEFAULT_TAXON_CSV)

    rows = []
    seen_keys: dict[str, str] = {}  # Key -> source .bib filename, for dedup warnings
    for bib_path in bib_paths:
        claims_path = bib_path.with_name(bib_path.stem + "_claims.csv")
        claim_rows: list[dict] = []
        if claims_path.exists():
            with claims_path.open(encoding="utf-8", newline="") as f:
                claim_rows = list(csv.DictReader(f))
        else:
            print(f"warning: no claims CSV found for {bib_path.name}", file=sys.stderr)

        tags = build_manual_tags(claim_rows, ancestry)
        bibtex_text = bib_path.read_text(encoding="utf-8")
        row = build_bibliography_row(
            bibtex_text=bibtex_text,
            tags=tags,
            fallback_identifier=bib_path.stem,
        )

        # Key is derived from the DOI, so two documents that are really
        # the same paper (e.g. two docling conversions of one PDF) collide
        # here -- a known corpus issue (see docs/roadmap.md). Keep the
        # first and skip the rest rather than handing Drupal duplicate rows.
        existing_source = seen_keys.get(row["Key"])
        if existing_source is not None:
            print(
                f"warning: {bib_path.name} has the same Key as "
                f"{existing_source} (same DOI) -- skipping as a duplicate",
                file=sys.stderr,
            )
            continue
        seen_keys[row["Key"]] = bib_path.name

        rows.append(row)
        print(f"{bib_path.name}: {len(tags)} tags")

    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ZOTERO_FIELDNAMES, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} bibliography rows to {output_path}")


if __name__ == "__main__":
    main()
