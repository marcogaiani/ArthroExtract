from __future__ import annotations

import csv
import sys
from pathlib import Path

from sherborn.exporters.citation_text import format_citation_text
from sherborn.exporters.taxon_geography import (
    DEFAULT_OCCURRENCE_STATUS,
    TAXON_GEOGRAPHY_FIELDNAMES,
    build_taxon_geography_rows,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "output"


def _default_venezuela_claim_paths() -> list[Path]:
    return sorted(DEFAULT_OUTPUT_DIR.glob("*_venezuela_claims.csv"))


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print("    python scripts/export_taxon_geography.py <output_csv> [venezuela_claims_csv ...]")
        print(
            f"    With no venezuela_claims_csv given, reads every *_venezuela_claims.csv in "
            f"{DEFAULT_OUTPUT_DIR}, pairing each with its sibling <name>.bib for the 'source' "
            "column. Matches the real, already-in-production feed format at "
            "~/Projects/chrysomelidae-drupal/web/sites/default/files/feeds/geo/*.csv: "
            "';'-delimited, taxon/source matched by label, not guid. This is still a v1 review "
            f"file: region/geo are always blank and occurrence_status defaults to "
            f"{DEFAULT_OCCURRENCE_STATUS!r} for every row -- both need a manual pass against "
            "the trailing _review_evidence column (safe for Feeds to ignore) before import."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    claim_paths = [Path(p) for p in sys.argv[2:]] or _default_venezuela_claim_paths()
    if not claim_paths:
        print(f"No venezuela_claims CSVs found in {DEFAULT_OUTPUT_DIR}", file=sys.stderr)
        sys.exit(1)

    rows: list[dict] = []
    seen_sources: dict[str, str] = {}  # source -> claims filename, for dedup warnings
    for claims_path in claim_paths:
        doc_prefix = claims_path.name[: -len("_venezuela_claims.csv")]
        bib_path = claims_path.with_name(doc_prefix + ".bib")
        if not bib_path.exists():
            print(f"warning: no .bib found for {claims_path.name} -- skipping", file=sys.stderr)
            continue

        source = format_citation_text(bib_path.read_text(encoding="utf-8"))
        if not source:
            print(
                f"warning: {bib_path.name} has no resolved author+year+title "
                "(no DOI ever matched) -- skipping, nothing to match a source against",
                file=sys.stderr,
            )
            continue

        # Same underlying paper can exist twice in the corpus under two
        # filenames (e.g. scarabaeidae/2677-Article_Text -- same DOI, see
        # docs/roadmap.md) -- without this, both copies would double every
        # row for that document.
        existing_source = seen_sources.get(source)
        if existing_source is not None:
            print(
                f"warning: {claims_path.name} has the same source as "
                f"{existing_source} -- skipping as a duplicate",
                file=sys.stderr,
            )
            continue
        seen_sources[source] = claims_path.name

        with claims_path.open(encoding="utf-8", newline="") as f:
            claim_rows = list(csv.DictReader(f))

        doc_rows = build_taxon_geography_rows(claim_rows, source=source)
        rows.extend(doc_rows)
        print(f"{claims_path.name}: {len(doc_rows)} geography rows")

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TAXON_GEOGRAPHY_FIELDNAMES, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} geography rows to {output_path}")


if __name__ == "__main__":
    main()
