from __future__ import annotations

import csv
import sys
from pathlib import Path

from export_common import (
    DEFAULT_OUTPUT_DIR,
    claim_paths,
    documents,
    load_site,
    warn_unmatched_taxa,
)
from sherborn.exporters.taxon_references import (
    TAXON_REFERENCE_FIELDNAMES,
    build_taxon_reference_rows,
)


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print("    python scripts/export_taxon_references.py <output_csv> [claims_csv ...]")
        print(
            f"    With no claims_csv given, reads every *_claims.csv in {DEFAULT_OUTPUT_DIR} "
            "(excluding *_venezuela_claims.csv), each paired with its <name>.bib. Writes "
            "the ';'-delimited 'Referencias por Taxon' feed, only for links the site "
            "doesn't hold yet. Import the references first: on the site, that feed and "
            "'References' read the same folder, so never leave both files in it."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    paths = [Path(p) for p in sys.argv[2:]] or claim_paths("_claims.csv")
    if not paths:
        sys.exit(f"No claims CSVs found in {DEFAULT_OUTPUT_DIR}")

    site = load_site()
    rows: list[dict] = []
    for path, _, reference in documents(paths, "_claims.csv", site):
        with path.open(encoding="utf-8", newline="") as f:
            claim_rows = list(csv.DictReader(f))
        doc_rows = build_taxon_reference_rows(claim_rows, reference, site.taxon_references)
        rows.extend(doc_rows)
        status = "" if reference.on_site else " -- reference not on the site yet"
        print(f"{path.name}: {len(doc_rows)} new taxon-reference rows{status}")

    warn_unmatched_taxa(rows, site)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TAXON_REFERENCE_FIELDNAMES, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} taxon-reference rows to {output_path}")


if __name__ == "__main__":
    main()
