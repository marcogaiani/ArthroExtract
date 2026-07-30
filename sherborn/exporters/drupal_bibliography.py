from __future__ import annotations

import hashlib
import re
from typing import Iterable

from sherborn.bibliography.extractor import parse_bibtex_entry
from sherborn.taxonomy.ancestry import TaxonAncestry

# Exact column order Zotero's own CSV export uses -- the arthropoda.net
# Drupal import maps against these header names, so both the set and the
# order need to match a native Zotero export byte-for-byte, even though
# this pipeline only ever populates a handful of them.
ZOTERO_FIELDNAMES = [
    "Key", "Item Type", "Publication Year", "Author", "Title",
    "Publication Title", "ISBN", "ISSN", "DOI", "Url", "Abstract Note",
    "Date", "Date Added", "Date Modified", "Access Date", "Pages",
    "Num Pages", "Issue", "Volume", "Number Of Volumes",
    "Journal Abbreviation", "Short Title", "Series", "Series Number",
    "Series Text", "Series Title", "Publisher", "Place", "Language",
    "Rights", "Type", "Archive", "Archive Location", "Library Catalog",
    "Call Number", "Extra", "Notes", "File Attachments",
    "Link Attachments", "Manual Tags", "Automatic Tags", "Editor",
    "Series Editor", "Translator", "Contributor", "Attorney Agent",
    "Book Author", "Cast Member", "Commenter", "Composer", "Cosponsor",
    "Counsel", "Interviewer", "Producer", "Recipient", "Reviewed Author",
    "Scriptwriter", "Words By", "Guest", "Number", "Edition",
    "Running Time", "Scale", "Medium", "Artwork Size", "Filing Date",
    "Application Number", "Assignee", "Issuing Authority", "Country",
    "Meeting Name", "Conference Name", "Court", "References", "Reporter",
    "Legal Status", "Priority Numbers", "Programming Language", "Version",
    "System", "Code", "Code Number", "Section", "Session", "Committee",
    "History", "Legislative Body",
]

# Zotero item keys are 8 chars drawn from a restricted alphabet (digits
# 2-9 plus uppercase letters, skipping easily-confused glyphs like 0/1/O/I)
# -- matched here only so generated keys are visually indistinguishable
# from real ones, not because the exact alphabet is load-bearing.
_KEY_ALPHABET = "23456789ABCDEFGHIJKLMNPQRSTUVWXYZ"

_ITEM_TYPE_MAP = {
    "article": "journalArticle",
    "misc": "journalArticle",
    "inproceedings": "conferencePaper",
    "incollection": "bookSection",
    "book": "book",
    "phdthesis": "thesis",
    "mastersthesis": "thesis",
    "techreport": "report",
}

_MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7,
    "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
    "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_AND_SEPARATOR_RE = re.compile(r"\s+and\s+", re.IGNORECASE)


def _stable_key(identifier: str) -> str:
    """
    Deterministic 8-char Zotero-shaped key so re-running the export for
    the same document always produces the same Key -- needed if Drupal's
    importer treats Key as a stable identifier for updates/dedup.
    """
    digest = hashlib.sha1(identifier.encode("utf-8")).digest()
    value = int.from_bytes(digest, "big")
    base = len(_KEY_ALPHABET)
    chars = []
    for _ in range(8):
        value, remainder = divmod(value, base)
        chars.append(_KEY_ALPHABET[remainder])
    return "".join(chars)


def _format_authors(bibtex_author_field: str) -> str:
    """
    BibTeX joins authors with " and "; Zotero's CSV export joins with
    "; ". The citation-line fallback's raw author string never contains
    " and ", so it passes through unchanged.
    """
    return _AND_SEPARATOR_RE.sub("; ", bibtex_author_field)


def _format_date(year: str, month: str | None) -> str:
    month_number = _MONTH_MAP.get((month or "").strip().lower())
    if month_number:
        return f"{year}-{month_number:02d}"
    return year


def build_manual_tags(
    claim_rows: Iterable[dict], ancestry: TaxonAncestry
) -> list[str]:
    """
    Build the Manual Tags list for one document's bibliography row: every
    Venezuela-relevant taxon name the pipeline extracted, widened with
    each name's full ancestor chain (genus -> family -> order -> ...)
    from venezuela_taxa.csv. Needed because arthropoda.net's taxon pages
    only surface references tagged with their own exact term -- a
    species-only tag would make the reference invisible on its family or
    order page.

    Only claims with mentions_venezuela == "True" contribute tags. A
    document can extract plenty of real taxonomic content that has
    nothing to do with Venezuela (e.g. a South American Coreidae paper
    reporting new country records for Peru/Paraguay/French Guiana only)
    -- tagging those species anyway would either silently fail to link
    (if arthropoda.net's tag field doesn't auto-create terms) or create
    unwanted non-Venezuela taxonomy terms as a side effect of importing
    bibliography (if it does), defeating the same mentions_venezuela
    scoping build_drupal_rows() applies to new-term proposals. A document
    with no Venezuela-relevant claims at all ends up with an empty tag
    list -- the bibliography row itself is still exported, just with no
    taxon-page linkage.

    A name absent from venezuela_taxa.csv (a genuinely new taxon) simply
    contributes no ancestors -- it's still included as its own literal
    tag, same as the existing .bib exporter's flat keywords list.
    """
    tags: set[str] = set()
    for row in claim_rows:
        if (row.get("mentions_venezuela") or "").strip().lower() != "true":
            continue

        scientific_name = (row.get("scientific_name") or "").strip()
        if scientific_name:
            tags.add(scientific_name)
            tags.update(ancestry.ancestors_of(scientific_name))

        parent_name = (row.get("parent_name") or "").strip()
        if parent_name:
            tags.add(parent_name)
            tags.update(ancestry.ancestors_of(parent_name))

    return sorted(tags, key=str.lower)


def build_bibliography_row(
    bibtex_text: str | None,
    tags: Iterable[str],
    fallback_identifier: str,
) -> dict[str, str]:
    """
    Build one Zotero-CSV-shaped row for a document, sourced from its
    already-generated .bib entry (DOI-negotiated metadata when available,
    otherwise the citation-line fallback -- see exporters/bibtex.py). The
    row is import-compatible with a native Zotero CSV export: same
    columns, same order, unpopulated fields left blank.
    """
    row = {name: "" for name in ZOTERO_FIELDNAMES}
    fields = parse_bibtex_entry(bibtex_text) if bibtex_text else {}

    doi = fields.get("doi")
    row["Key"] = _stable_key(doi or fallback_identifier)
    row["Item Type"] = _ITEM_TYPE_MAP.get(fields.get("_entry_type", ""), "journalArticle")

    if fields.get("author"):
        row["Author"] = _format_authors(fields["author"])
    if fields.get("title"):
        row["Title"] = fields["title"]
    if fields.get("journal"):
        row["Publication Title"] = fields["journal"]
    if fields.get("issn"):
        row["ISSN"] = fields["issn"]
    if fields.get("isbn"):
        row["ISBN"] = fields["isbn"]
    if doi:
        row["DOI"] = doi
    if fields.get("url"):
        row["Url"] = fields["url"]
    if fields.get("volume"):
        row["Volume"] = fields["volume"]
    if fields.get("number"):
        row["Issue"] = fields["number"]
    if fields.get("pages"):
        row["Pages"] = fields["pages"]
    if fields.get("publisher"):
        row["Publisher"] = fields["publisher"]
    if fields.get("year"):
        row["Publication Year"] = fields["year"]
        row["Date"] = _format_date(fields["year"], fields.get("month"))

    row["Manual Tags"] = "; ".join(tags)
    return row
