from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

from sherborn.exporters.site_snapshot import SNAPSHOT_FILES

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SNAPSHOT_DIR = REPO_ROOT / "data" / "site"
DEFAULT_DRUPAL_ROOT = REPO_ROOT.parent / "chrysomelidae-drupal"
LANDO = Path.home() / ".lando" / "bin" / "lando"

# Read-only. Column order matches SNAPSHOT_FILES.
QUERIES = {
    "taxa.csv": "SELECT name, guid, rank FROM taxon_field_data",
    "references.csv": "SELECT guid, citation_text FROM reference",
    "taxon_references.csv": (
        "SELECT t.name, r.guid, tr.role FROM taxon_reference tr "
        "JOIN taxon_field_data t ON t.id = tr.taxon "
        "JOIN reference r ON r.id = tr.reference"
    ),
    "distributions.csv": (
        "SELECT t.name, g.name, r.guid FROM distribution_field_data d "
        "JOIN taxon_field_data t ON t.id = d.taxon "
        "LEFT JOIN region_field_data g ON g.id = d.region "
        "LEFT JOIN distribution__source s ON s.entity_id = d.id "
        "LEFT JOIN reference r ON r.id = s.source_target_id"
    ),
    "regions.csv": "SELECT name FROM region_field_data",
}


def _query(drupal_root: Path, sql: str) -> list[list[str]]:
    result = subprocess.run(
        [
            str(LANDO), "drush", "sqlq",
            "--extra=--default-character-set=utf8mb4 --skip-column-names",
            sql,
        ],
        cwd=drupal_root,
        capture_output=True,
        check=True,
    )
    return [
        ["" if value == "NULL" else value for value in line.split("\t")]
        for line in result.stdout.decode("utf-8").splitlines()
        if line
    ]


def main() -> None:
    if len(sys.argv) > 3 or sys.argv[1:2] == ["--help"]:
        print("Usage:")
        print("    python scripts/pull_site_snapshot.py [drupal_root] [snapshot_dir]")
        print(
            f"    Reads the local Lando site at drupal_root (default "
            f"{DEFAULT_DRUPAL_ROOT}) and writes what it holds to snapshot_dir "
            f"(default {DEFAULT_SNAPSHOT_DIR}). Run it again after every import."
        )
        sys.exit(1)

    drupal_root = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DRUPAL_ROOT
    snapshot_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_SNAPSHOT_DIR

    # Query everything before writing, so a failure can't leave a mixed snapshot.
    results = {name: _query(drupal_root, sql) for name, sql in QUERIES.items()}

    snapshot_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in results.items():
        with (snapshot_dir / name).open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(SNAPSHOT_FILES[name])
            writer.writerows(rows)
        print(f"{name}: {len(rows)} rows")


if __name__ == "__main__":
    main()
