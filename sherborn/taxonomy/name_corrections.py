from __future__ import annotations

import csv
from pathlib import Path

DEFAULT_CORRECTIONS_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "taxonomy" / "name_corrections.csv"
)


def load_name_corrections(path: Path = DEFAULT_CORRECTIONS_PATH) -> dict[str, str]:
    """
    Printed name -> accepted name, for misprints and spelling variants the
    curator has confirmed. An entry is a genus ("Allocolapis"), a binomial
    ("Dircema nigripenne") or a trinomial. The source text is never edited: claims
    carry the accepted name and their evidence keeps what was printed.
    """
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {
            row["printed_name"].strip(): row["accepted_name"].strip()
            for row in csv.DictReader(f)
            if row.get("printed_name") and row.get("accepted_name")
        }
