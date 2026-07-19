from __future__ import annotations

import re

# Keyword -> role mapping, checked against the document title. Order
# doesn't matter -- a title can match more than one (e.g. a paper can be
# both a "revision" and describe new species).
_ROLE_KEYWORDS = {
    "original_description": [
        r"\bnew species\b",
        r"\bsp\.\s*nov\.",
        r"\bspp\.\s*nov\.",
        r"\bgen\.\s*nov\.",
        r"\bdescription of\b",
    ],
    "revision": [r"\brevision\b"],
    "catalogue": [r"\bcatalogue\b", r"\bcatalog\b"],
    "checklist": [r"\bchecklist\b"],
    "key": [r"\bkey to\b"],
    "redescription": [r"\bredescription\b"],
}


def classify_document_roles(title: str) -> list[str]:
    """
    Best-effort classification of what kind of contribution a paper makes,
    based on its title alone. This is a coarse, corpus-wide default role
    applied to every Venezuela-flagged species from the document -- it is
    overridden per-species in TaxonExtractor when a species' own
    authorship year/author matches the document (i.e. this document is
    that species' original description, not just a catalogue mention).

    Falls back to ["record"] if nothing matches -- still useful:
    the taxon was recorded/discussed in this paper, role just unspecified.
    """
    title_lower = title.lower()
    roles = [
        role
        for role, patterns in _ROLE_KEYWORDS.items()
        if any(re.search(p, title_lower) for p in patterns)
    ]
    return roles or ["record"]
