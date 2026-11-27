from __future__ import annotations

import re

# Canonical spelling -> aliases actually seen in the corpus (English and
# Spanish papers both occur -- see docs/roadmap.md). Canonical spelling
# matches the live Region entities in the chrysomelidae_taxon Drupal
# module (confirmed 2026-08-18 via `lando drush sql-query "SELECT name
# FROM region_field_data"` against ~/Projects/chrysomelidae-drupal) --
# most notably "Brasil", not "Brazil". "French Guiana" is NOT currently a
# Region entity there despite appearing in real corpus text and in
# Marco's own production geo-01.csv -- it's kept here anyway since it's a
# real country the corpus mentions; Drupal will need that Region created
# (autocreate or by hand) before rows naming it can actually link.
_CANONICAL_ALIASES: dict[str, list[str]] = {
    "Argentina": ["Argentina"],
    "Bahamas": ["Bahamas"],
    "Belize": ["Belize", "Belice"],
    "Bolivia": ["Bolivia"],
    "Brasil": ["Brasil", "Brazil"],
    "Canada": ["Canada", "Canadá"],
    "Chile": ["Chile"],
    "Colombia": ["Colombia"],
    "Costa Rica": ["Costa Rica"],
    "Cuba": ["Cuba"],
    "Dominican Republic": ["Dominican Republic", "República Dominicana"],
    "Ecuador": ["Ecuador"],
    "El Salvador": ["El Salvador"],
    "French Guiana": ["French Guiana", "Guyana Francesa", "Guayana Francesa"],
    "Guatemala": ["Guatemala"],
    "Guyana": ["Guyana"],
    "Haiti": ["Haiti", "Haití"],
    "Honduras": ["Honduras"],
    "Jamaica": ["Jamaica"],
    "Mexico": ["Mexico", "México"],
    "Nicaragua": ["Nicaragua"],
    "Panama": ["Panama", "Panamá"],
    "Paraguay": ["Paraguay"],
    "Peru": ["Peru", "Perú"],
    "Suriname": ["Suriname", "Surinam"],
    "Trinidad and Tobago": ["Trinidad and Tobago", "Trinidad y Tobago", "Trinidad & Tobago"],
    "United States": ["United States", "USA", "U.S.A.", "Estados Unidos"],
    "Uruguay": ["Uruguay"],
    "Venezuela": ["Venezuela"],
}

# Longest alias first so e.g. "Guyana Francesa"/"French Guiana" match
# whole rather than leaving a dangling "Guyana" match behind -- re tries
# alternatives left-to-right and takes the first that fits at a given
# position, not the longest, so ordering here is load-bearing.
_ALIAS_TO_CANONICAL: dict[str, str] = {
    alias.lower(): canonical
    for canonical, aliases in _CANONICAL_ALIASES.items()
    for alias in aliases
}
_COUNTRY_RE = re.compile(
    r"\b(?:"
    + "|".join(
        re.escape(alias)
        for alias in sorted(_ALIAS_TO_CANONICAL, key=len, reverse=True)
    )
    + r")\b",
    re.IGNORECASE,
)


# A bare range list closing a short account: "Colombia - Venezuela.",
# "... anteriormente. Colombia. - Venezuela: Zulia."
_COUNTRY = _COUNTRY_RE.pattern
_RANGE_ITEM = _COUNTRY + r"(?::\s*[^\W\d_][\w ,]*?)?"
_CLOSING_RANGE_RE = re.compile(
    r"(?:^|\.\s+)(?P<range>" + _RANGE_ITEM
    + r"(?:\s*\.?\s*[-\u2013]\s*" + _RANGE_ITEM + r")*)\s*\.$",
    re.IGNORECASE,
)


def closing_country_range(text: str) -> str | None:
    """The dash-separated country list that is the whole of `text`, or its
    last sentence; None when it ends in anything else."""
    match = _CLOSING_RANGE_RE.search(text)
    return match.group("range") if match else None


def find_countries(text: str) -> list[str]:
    """
    Every known country mentioned in `text`, canonical-spelling and
    deduplicated, in first-mention order. Deliberately a substring scan
    rather than a delimiter-based list parse -- real distribution_text is
    often a clean list ("Mexico, Guatemala, ... Colombia and Venezuela.")
    but just as often prose with trailing qualifiers ("Venezuela
    (endemic) (Canhedo 2006).", "; distribución altitudinal: 0-1700 m
    snm...") that a naive split() would mangle.

    Returns [] rather than guessing when nothing in the known list
    matches -- callers should fall back to surfacing the raw text for
    manual review, not to inventing a region.
    """
    if not text:
        return []

    seen: dict[str, None] = {}
    for match in _COUNTRY_RE.finditer(text):
        canonical = _ALIAS_TO_CANONICAL[match.group(0).lower()]
        seen.setdefault(canonical, None)
    return list(seen)
