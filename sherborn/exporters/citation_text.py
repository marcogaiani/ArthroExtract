from __future__ import annotations

import re

from sherborn.bibliography.extractor import parse_bibtex_entry

_AND_SEPARATOR_RE = re.compile(r"\s+and\s+", re.IGNORECASE)


def _format_author(bibtex_author: str) -> str | None:
    """
    "SURNAME, GIVEN NAMES" (BibTeX order, any case) -> "Surname GN" -- title
    cased surname, given names collapsed to bare initials with no dots or
    spaces. Matches the "Bechyné J, Bechyné BS." style already in
    production use (web/sites/default/files/feeds/*/*.csv in
    ~/Projects/chrysomelidae-drupal).
    """
    if "," not in bibtex_author:
        return bibtex_author.strip() or None
    surname, given = bibtex_author.split(",", 1)
    surname = surname.strip().title()
    initials = "".join(part[0].upper() for part in given.split() if part)
    if not surname:
        return None
    return f"{surname} {initials}" if initials else surname


def format_citation_text(bibtex_text: str | None) -> str | None:
    """
    Renders a document's already-extracted BibTeX fields into the
    "Author IN, Author IN. Year. Title. Journal. Volume:Pages" citation
    string that ~/Projects/chrysomelidae-drupal's `reference.citation_text`
    (and therefore `taxon_reference.reference` / `distribution.source`,
    which Feeds matches by this label, not by guid) already uses in
    production.

    Returns None -- rather than a partial/garbled string -- if the source
    .bib has no resolved author+year+title (e.g. no DOI ever matched), so
    a caller can fall back to something else instead of feeding Drupal a
    reference it can't actually match or usefully autocreate.
    """
    fields = parse_bibtex_entry(bibtex_text) if bibtex_text else {}
    if not (fields.get("author") and fields.get("year") and fields.get("title")):
        return None

    authors = [
        formatted
        for raw in _AND_SEPARATOR_RE.split(fields["author"])
        if (formatted := _format_author(raw))
    ]
    if not authors:
        return None

    parts = [f"{', '.join(authors)}. {fields['year']}. {fields['title']}."]
    if fields.get("journal"):
        parts.append(f"{fields['journal']}.")
    if fields.get("volume"):
        locator = fields["volume"]
        if fields.get("pages"):
            locator += f":{fields['pages']}"
        parts.append(locator)
    elif fields.get("pages"):
        parts.append(fields["pages"])

    return " ".join(parts)
