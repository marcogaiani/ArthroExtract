from __future__ import annotations

import csv
from pathlib import Path

# Manual bibliographic metadata for documents the automatic path can't
# resolve (no DOI, e.g. 1969-78 reprints). One row per document, keyed by
# the output prefix (e.g. "1970_Separata_181"). `authors` is BibTeX style:
# "Surname, Given and Surname, Given".
DEFAULT_METADATA_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "data"
    / "metadata"
    / "document_metadata.csv"
)

_FIELDS = ("authors", "year", "title", "journal", "volume", "pages", "doi")


def load_document_metadata(path: Path | None = None) -> dict[str, dict]:
    path = path or DEFAULT_METADATA_PATH
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {
            row["document"].strip(): {k: (row.get(k) or "").strip() for k in _FIELDS}
            for row in csv.DictReader(f)
            if (row.get("document") or "").strip()
        }
