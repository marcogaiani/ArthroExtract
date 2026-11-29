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
    "Argentina": ["Argentina", "Argentinien", "Argentine"],
    "Bahamas": ["Bahamas"],
    "Belize": ["Belize", "Belice"],
    "Bolivia": ["Bolivia", "Bolivien", "Bolivie"],
    "Brasil": ["Brasil", "Brazil", "Brasilien", "Brésil"],
    "Canada": ["Canada", "Canadá"],
    "Chile": ["Chile"],
    "Colombia": ["Colombia", "Kolumbien", "Colombie"],
    "Costa Rica": ["Costa Rica", "C. Rica"],
    "Cuba": ["Cuba"],
    "Dominican Republic": ["Dominican Republic", "República Dominicana"],
    "Ecuador": ["Ecuador", "Équateur"],
    "El Salvador": ["El Salvador"],
    "French Guiana": [
        "French Guiana", "Guyana Francesa", "Guayana Francesa", "Guyane Française",
        "Fr. Guyana", "Fr. Guyane", "Fr. Guiana", "Guyana fr.", "Franz. Guayana",
    ],
    "Guatemala": ["Guatemala"],
    "Guyana": ["Guyana", "British Guiana", "Br. Guiana", "Br. Guyana"],
    "Haiti": ["Haiti", "Haití"],
    "Honduras": ["Honduras"],
    "Jamaica": ["Jamaica"],
    "Mexico": ["Mexico", "México", "Mexiko", "Mexique"],
    "Nicaragua": ["Nicaragua"],
    "Panama": ["Panama", "Panamá"],
    "Paraguay": ["Paraguay"],
    "Peru": ["Peru", "Perú", "Pérou"],
    "Suriname": ["Suriname", "Surinam"],
    "Trinidad and Tobago": [
        "Trinidad and Tobago", "Trinidad y Tobago", "Trinidad & Tobago", "Trinidad",
    ],
    "United States": ["United States", "USA", "U.S.A.", "U .S.A.", "Estados Unidos"],
    "Uruguay": ["Uruguay"],
    "Venezuela": ["Venezuela", "Vénézuéla", "Vénézuela"],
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
    # Not \b: some aliases end in a period ("Guyana fr.").
    + r")(?!\w)",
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


# Collector and museum notes ("(Mus. Stockholm)", "(coll. ..., S. Paulo)") --
# every parenthesis except one that itself opens with a country, as in
# "(Venezuela: Aragua)" or "(Trinidad, W.I.)".
_NOTE_PARENTHESIS_RE = re.compile(
    r"\((?!\s*" + _COUNTRY + r")[^()]*\)", re.IGNORECASE
)
# Where a locality list starts a new entry: the paragraph's start, or after
# punctuation that closes the previous one.
_ENTRY_HEAD_RE = re.compile(
    r"(?:^|[.;:(\-\u2013\u2014\u00b7]\s*)(?P<country>" + _COUNTRY + r")"
    r"(?=\s*(?:[:,;.()\-\u2013\u2014]|D\.\s?F|Delta\b|$))",
    re.IGNORECASE,
)
_OPENS_LOCALITY_LIST_RE = re.compile(
    r"^(?:#+\s*)?(?:[-\u2013*\u00b7]\s*)?(?:Virkki.{0,200}\(\s*)?" + _COUNTRY, re.IGNORECASE
)
# "COLOMBIA, PANAM\u00c1, TRINIDAD." / "Br. Guiana. - Surinam." -- nothing but
# countries and separators.
_LIST_FILLER_RE = re.compile(r"(?:[\s,;.:\-\u2013\u2014&]|\b(?:y|and|und|et|e)\b|W\.\s?I\.)*")


def locality_countries(paragraph: str) -> list[str]:
    """
    Countries a locality paragraph records, as opposed to ones it merely
    mentions: it must open with a country, and only a country heading an
    entry counts. Prose ("the form from Peru") and collection addresses give
    nothing.
    """
    text = re.sub(r"\s+", " ", paragraph).strip()
    if not _OPENS_LOCALITY_LIST_RE.match(text):
        return []
    text = _NOTE_PARENTHESIS_RE.sub("", text)
    if _LIST_FILLER_RE.fullmatch(_COUNTRY_RE.sub("", re.sub(r"[()#]", "", text))):
        return find_countries(text)
    return find_countries(" ".join(
        match.group("country") + " " for match in _ENTRY_HEAD_RE.finditer(text)
    ))
