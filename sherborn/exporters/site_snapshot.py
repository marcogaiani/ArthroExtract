"""
What the target Drupal site already holds, and the identifiers every
exporter derives from it.

The chrysomelidae_taxon feeds match taxa by name and references by
citation_text, and update any row whose guid/uuid they have seen. So the
exporters need to know what is already on the site: its records may have been
corrected by hand there, and must be linked to, never re-created or
overwritten. scripts/pull_site_snapshot.py writes the snapshot read here.
"""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from sherborn.bibliography.extractor import parse_bibtex_entry
from sherborn.exporters.citation_text import format_citation_text

# Column layout of each snapshot file, in the order the pull script selects.
SNAPSHOT_FILES = {
    "taxa.csv": ["name", "guid", "rank"],
    "references.csv": ["key", "citation_text"],
    "taxon_references.csv": ["taxon", "reference_key", "role"],
    "distributions.csv": ["taxon", "region", "reference_key"],
    "regions.csv": ["name"],
}

_DEFAULT_DOCUMENT_REFERENCES = (
    Path(__file__).resolve().parent.parent.parent
    / "data"
    / "metadata"
    / "document_references.csv"
)

# 8 characters, skipping easily-confused glyphs -- the shape of the Zotero
# keys the site's existing references already use.
_KEY_ALPHABET = "23456789ABCDEFGHIJKLMNPQRSTUVWXYZ"


def stable_key(identifier: str) -> str:
    """Deterministic reference key, so a re-run never mints a second record."""
    value = int.from_bytes(hashlib.sha1(identifier.encode("utf-8")).digest(), "big")
    chars = []
    for _ in range(8):
        value, remainder = divmod(value, len(_KEY_ALPHABET))
        chars.append(_KEY_ALPHABET[remainder])
    return "".join(chars)


def stable_uuid(*parts: str) -> str:
    """Deterministic UUID for a record identified by `parts`."""
    joined = "|".join(part.strip().lower() for part in parts)
    return str(uuid5(NAMESPACE_URL, f"sherborn:{joined}"))


@dataclass
class SiteSnapshot:
    """All lookups are keyed on lowercased names; reference keys are exact."""

    taxa: dict[str, list[dict]] = field(default_factory=dict)
    references: dict[str, str] = field(default_factory=dict)  # key -> citation
    taxon_references: set[tuple[str, str, str]] = field(default_factory=set)
    distributions: set[tuple[str, str, str]] = field(default_factory=set)
    regions: set[str] = field(default_factory=set)

    @classmethod
    def load(cls, directory: Path) -> "SiteSnapshot":
        def read(name: str) -> list[dict]:
            with (directory / name).open(encoding="utf-8", newline="") as f:
                return list(csv.DictReader(f))

        snapshot = cls()
        for row in read("taxa.csv"):
            snapshot.taxa.setdefault(row["name"].lower(), []).append(row)
        snapshot.references = {
            row["key"]: row["citation_text"] for row in read("references.csv")
        }
        snapshot.taxon_references = {
            (row["taxon"].lower(), row["reference_key"], row["role"])
            for row in read("taxon_references.csv")
        }
        snapshot.distributions = {
            (row["taxon"].lower(), row["region"].lower(), row["reference_key"])
            for row in read("distributions.csv")
        }
        snapshot.regions = {row["name"].lower() for row in read("regions.csv")}
        return snapshot

    def has_taxon(self, name: str) -> bool:
        return name.lower() in self.taxa

    def keys_citing(self, citation_text: str) -> list[str]:
        return [k for k, text in self.references.items() if text == citation_text]


@dataclass(frozen=True)
class DocumentReference:
    key: str
    citation_text: str
    language: str
    on_site: bool


def load_checklist_guids(path: Path) -> dict[tuple[str, str], str]:
    """(lowercased name, rank) to guid, from the checklist CSV. Names with two
    guids at one rank (homonyms) are left out."""
    found: dict[tuple[str, str], set[str]] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            guid = (row.get("guid") or "").strip()
            if guid:
                key = (row["term_name"].strip().lower(), row["rank_"].strip().lower())
                found.setdefault(key, set()).add(guid)
    return {key: guids.pop() for key, guids in found.items() if len(guids) == 1}


def load_checklist_endemic(path: Path) -> dict[str, str]:
    """Lowercased name to the area the checklist calls the taxon endemic to."""
    with path.open(encoding="utf-8", newline="") as f:
        return {
            row["term_name"].strip().lower(): row["endemic"].strip()
            for row in csv.DictReader(f)
            if (row.get("endemic") or "").strip()
        }


def load_document_references(path: Path | None = None) -> dict[str, dict]:
    """
    Per-document pins: `key` ties a document to a reference whose key was set
    on a site (shared by every site holding it); `language` is the ISO 639-1
    code, which no .bib carries.
    """
    path = path or _DEFAULT_DOCUMENT_REFERENCES
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {row["document"].strip(): row for row in csv.DictReader(f)}


def resolve_reference(
    document: str,
    bibtex_text: str | None,
    snapshot: SiteSnapshot,
    pins: dict[str, dict],
) -> DocumentReference | None:
    """
    The key and exact citation_text to use for a document. A reference already
    on the site wins over the .bib: Feeds matches the site's own text. None if
    the document is neither on the site nor has author+year+title.
    """
    pin = pins.get(document, {})
    fields = parse_bibtex_entry(bibtex_text) if bibtex_text else {}
    key = (pin.get("key") or "").strip() or stable_key(fields.get("doi") or document)
    language = (pin.get("language") or "").strip()
    citation_text = format_citation_text(bibtex_text)

    if key not in snapshot.references and citation_text:
        matches = snapshot.keys_citing(citation_text)
        if matches:
            key = matches[0]

    if key in snapshot.references:
        return DocumentReference(key, snapshot.references[key], language, True)
    if not citation_text:
        return None
    return DocumentReference(key, citation_text, language, False)
