from __future__ import annotations

import re

from sherborn.bibliography.extractor import parse_bibtex_entry
from sherborn.exporters.site_snapshot import DocumentReference

# The columns of the "References" feed type
# (config/sync/feeds.feed_type.references.yml in
# ~/Projects/chrysomelidae-drupal), ";"-delimited. Key becomes the
# reference's guid.
REFERENCE_FIELDNAMES = ["Key", "authors", "titulo", "citation_text", "Date", "idioma"]

_AND_SEPARATOR_RE = re.compile(r"\s+and\s+", re.IGNORECASE)


def build_reference_row(
    bibtex_text: str | None, reference: DocumentReference
) -> dict[str, str]:
    fields = parse_bibtex_entry(bibtex_text) if bibtex_text else {}
    return {
        "Key": reference.key,
        "authors": _AND_SEPARATOR_RE.sub("; ", fields.get("author", "")),
        "titulo": fields.get("title", ""),
        "citation_text": reference.citation_text,
        "Date": fields.get("year", ""),
        "idioma": reference.language,
    }
