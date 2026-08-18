from __future__ import annotations

import csv
import sys
from pathlib import Path

from sherborn.exporters.citation_text import format_citation_text
from sherborn.exporters.taxon_references import TAXON_REFERENCE_FIELDNAMES, build_taxon_reference_rows

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "output"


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
            "<name>.bib, written alongside it by export_taxon_claims.py. Matches the real, "
            "already-in-production feed format at "
            "~/Projects/chrysomelidae-drupal/web/sites/default/files/feeds/references/*.csv: "
            "';'-delimited, taxon/reference matched by label (scientific name / citation text), "
            "not guid. Documents whose .bib has no resolved author+year+title (no DOI ever "
            "matched) are skipped -- there's no citation text to match or autocreate against."
        )
        sys.exit(1)

    output_path = Path(sys.argv[1])
    claim_paths = [Path(p) for p in sys.argv[2:]] or _default_claim_paths()
    if not claim_paths:
        print(f"No claims CSVs found in {DEFAULT_OUTPUT_DIR}", file=sys.stderr)
        sys.exit(1)

    rows: list[dict] = []
    seen_references: dict[str, str] = {}  # reference -> source claims filename, for dedup warnings
    for claims_path in claim_paths:
        doc_prefix = claims_path.name[: -len("_claims.csv")]
        bib_path = claims_path.with_name(doc_prefix + ".bib")
        if not bib_path.exists():
            print(f"warning: no .bib found for {claims_path.name} -- skipping", file=sys.stderr)
            continue

        reference = format_citation_text(bib_path.read_text(encoding="utf-8"))
        if not reference:
            print(
                f"warning: {bib_path.name} has no resolved author+year+title "
                "(no DOI ever matched) -- skipping, nothing to match a reference against",
                file=sys.stderr,
            )
            continue

        # Same underlying paper can exist twice in the corpus under two
        # filenames (e.g. scarabaeidae/2677-Article_Text -- same DOI, see
        # docs/roadmap.md) -- without this, both copies would double every
        # row for that document.
        existing_source = seen_references.get(reference)
        if existing_source is not None:
            print(
                f"warning: {claims_path.name} has the same reference as "
                f"{existing_source} -- skipping as a duplicate",
                file=sys.stderr,
            )
            continue
        seen_references[reference] = claims_path.name

        with claims_path.open(encoding="utf-8", newline="") as f:
            claim_rows = list(csv.DictReader(f))

        doc_rows = build_taxon_reference_rows(claim_rows, reference=reference)
        rows.extend(doc_rows)
        print(f"{claims_path.name}: {len(doc_rows)} taxon-reference rows (reference={reference!r})")

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TAXON_REFERENCE_FIELDNAMES, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} taxon-reference rows to {output_path}")


if __name__ == "__main__":
    main()
