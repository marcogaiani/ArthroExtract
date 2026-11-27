from __future__ import annotations

import csv
from pathlib import Path

DEFAULT_CORRECTIONS_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "taxonomy" / "name_corrections.csv"
)


def load_genus_corrections(path: Path = DEFAULT_CORRECTIONS_PATH) -> dict[str, str]:
    """
    Printed genus spelling -> accepted spelling, for misprints confirmed
    against the source page. The source text is never edited: claims carry
    the accepted name and their evidence keeps what was printed.
    """
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {
            row["printed_genus"].strip(): row["accepted_genus"].strip()
            for row in csv.DictReader(f)
            if row.get("printed_genus") and row.get("accepted_genus")
        }
