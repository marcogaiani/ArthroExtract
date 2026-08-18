from __future__ import annotations

import csv
import sys
from pathlib import Path

from sherborn.exporters.drupal_bibliography import build_bibliography_row
from sherborn.exporters.taxon_references import TAXON_REFERENCE_FIELDNAMES, build_taxon_reference_rows
from sherborn.taxonomy.ancestry import TaxonAncestry

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "output"
DEFAULT_TAXON_CSV = REPO_ROOT / "data" / "taxonomy" / "venezuela_taxa.csv"


def _default_claim_paths() -> list[Path]:
    return sorted(
        p
        for p in DEFAULT_OUTPUT_DIR.glob("*_claims.csv")
        if not p.name.endswith("_venezuela_claims.csv")
    )


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print("    python scripts/export_taxon_references.py <output_csv> [claims_csv ...]")
        print(
            f"    With no claims_csv given, reads every *_claims.csv in {DEFAULT_OUTPUT_DIR} "
            "(excluding *_venezuela_claims.csv). Each <name>_claims.csv must have a sibling "
            "<name>.bib, written alongside it by export_taxon_claims.py -- the 'reference' "
            "column is that document's Key, computed the same way "
            "export_drupal_bibliography.py computes it, so the two line up once both are "
            "imported into Drupal."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    claim_paths = [Path(p) for p in sys.argv[2:]] or _default_claim_paths()
    if not claim_paths:
        print(f"No claims CSVs found in {DEFAULT_OUTPUT_DIR}", file=sys.stderr)
        sys.exit(1)

    ancestry = TaxonAncestry(DEFAULT_TAXON_CSV)

    rows: list[dict] = []
    for claims_path in claim_paths:
        doc_prefix = claims_path.name[: -len("_claims.csv")]
        bib_path = claims_path.with_name(doc_prefix + ".bib")
        if not bib_path.exists():
            print(f"warning: no .bib found for {claims_path.name} -- skipping", file=sys.stderr)
            continue

        bib_text = bib_path.read_text(encoding="utf-8")
        reference = build_bibliography_row(
            bibtex_text=bib_text, tags=[], fallback_identifier=bib_path.stem
        )["Key"]

        with claims_path.open(encoding="utf-8", newline="") as f:
            claim_rows = list(csv.DictReader(f))

        doc_rows = build_taxon_reference_rows(claim_rows, reference=reference, ancestry=ancestry)
        rows.extend(doc_rows)
        print(f"{claims_path.name}: {len(doc_rows)} taxon-reference rows (reference={reference})")

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TAXON_REFERENCE_FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} taxon-reference rows to {output_path}")


if __name__ == "__main__":
    main()
