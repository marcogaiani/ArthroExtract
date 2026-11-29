from __future__ import annotations

import csv
import sys
from pathlib import Path

from export_common import DEFAULT_OUTPUT_DIR, documents, load_site
from sherborn.exporters.drupal_bibliography import (
    REFERENCE_FIELDNAMES,
    build_reference_row,
)


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print("    python scripts/export_drupal_bibliography.py <output_csv> [bib_file ...]")
        print(
            f"    With no bib_file given, reads every *.bib in {DEFAULT_OUTPUT_DIR}. "
            "Writes the ';'-delimited 'References' feed, only for references the "
            "site doesn't hold yet."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    bib_paths = [Path(p) for p in sys.argv[2:]] or sorted(DEFAULT_OUTPUT_DIR.glob("*.bib"))
    if not bib_paths:
        sys.exit(f"No .bib files found in {DEFAULT_OUTPUT_DIR}")

    site = load_site()
    rows = []
    for bib_path, bibtex_text, reference in documents(bib_paths, ".bib", site):
        if reference.on_site:
            print(f"{bib_path.name}: already on the site ({reference.key})")
            continue
        if not reference.language:
            print(
                f"warning: {bib_path.name} has no language in "
                "data/metadata/document_references.csv",
                file=sys.stderr,
            )
        rows.append(build_reference_row(bibtex_text, reference))
        print(f"{bib_path.name}: new reference ({reference.key})")

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REFERENCE_FIELDNAMES, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} reference rows to {output_path}")


if __name__ == "__main__":
    main()
