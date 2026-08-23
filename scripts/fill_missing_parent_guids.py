from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

from sherborn.taxonomy.parent_guid_resolver import fill_missing_parent_guids

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OLD_TAXA_CSV = REPO_ROOT / "data" / "taxonomy" / "venezuela_taxa.csv"


def _load_master(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _load_old_parent_by_name(path: Path) -> dict[str, str]:
    """name.lower() -> parent_term, from the old venezuela_taxa.csv --
    used only as a fallback for ranks that have no name-derivable parent."""
    parent_by_name: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            name = (row.get("term_name") or "").strip()
            parent = (row.get("parent_term") or "").strip()
            if name and parent:
                parent_by_name[name.lower()] = parent
    return parent_by_name


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage:")
        print(
            "    python scripts/fill_missing_parent_guids.py "
            "<master_csv> <output_csv> [old_taxa_csv]"
        )
        print(f"    old_taxa_csv defaults to {DEFAULT_OLD_TAXA_CSV}")
        sys.exit(1)

    master_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    old_taxa_path = Path(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_OLD_TAXA_CSV

    rows = _load_master(master_path)
    old_parent_by_name = _load_old_parent_by_name(old_taxa_path)

    missing_before = sum(1 for r in rows if not r["GUID Padre"].strip())
    rows, unresolved = fill_missing_parent_guids(rows, old_parent_by_name)
    missing_after = len(unresolved)

    print(f"Read {len(rows)} rows from {master_path}")
    print(f"Missing GUID Padre before: {missing_before}")
    print(f"Resolved: {missing_before - missing_after}")
    print(f"Still unresolved: {missing_after}")

    if unresolved:
        print("\nUnresolved, by rank:")
        by_rank: dict[str, int] = defaultdict(int)
        for r in unresolved:
            by_rank[r["Rank"] or "(blank)"] += 1
        for rank, count in sorted(by_rank.items(), key=lambda kv: -kv[1]):
            print(f"  {rank}: {count}")

        report_path = output_path.with_name(output_path.stem + "_unresolved.csv")
        with report_path.open("w", encoding="utf-8", newline="") as f:
            fieldnames = list(rows[0].keys()) + ["reason"]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(unresolved)
        print(f"\nFull unresolved list written to {report_path}")

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nWrote {output_path}")


if __name__ == "__main__":
    main()
