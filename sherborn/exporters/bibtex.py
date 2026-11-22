from __future__ import annotations

import re

from sherborn.bibliography.extractor import fetch_bibtex_from_doi

# Matches the final closing brace of a single-entry BibTeX record, however
# the source formatted whitespace/trailing comma before it (real-world
# DOI-negotiated BibTeX is one long line, e.g. "..., year={2024} }\n").
_FINAL_BRACE_RE = re.compile(r"\}\s*$")


def _inject_keywords(bibtex_text: str, keywords: list[str]) -> str:
    """Add a keywords field to an existing BibTeX entry, right before its
    closing brace."""
    if not keywords:
        return bibtex_text

    body = _FINAL_BRACE_RE.sub("", bibtex_text.rstrip())
    if not body.rstrip().endswith(","):
        body = body.rstrip() + ","
    keyword_field = ", ".join(keywords)
    return f"{body}\n  keywords = {{{keyword_field}}}\n}}\n"


def _citekey(citation: dict | None, doi: str | None, fallback: str) -> str:
    if citation and citation.get("authors"):
        first_author = re.split(r",|&", citation["authors"])[0].strip()
        surname = first_author.split()[-1] if first_author else ""
        year = citation.get("year")
        if surname and year:
            return re.sub(r"[^\w]", "", surname) + str(year)
    if doi:
        return re.sub(r"[^\w]", "_", doi)
    return re.sub(r"[^\w]", "_", fallback) or "unknown"


def _build_fallback_entry(
    doi: str | None,
    citation: dict | None,
    keywords: list[str],
    fallback_key: str,
) -> str:
    """
    Construct a minimal BibTeX entry when no DOI-negotiated record is
    available (no DOI in the document, or the fetch failed/was
    unreachable). Built entirely from parse_citation_line()'s best-effort
    text parse -- incomplete for documents that parser doesn't recognize,
    but still gives a citable stub with the keywords attached.
    """
    key = _citekey(citation, doi, fallback_key)
    fields: list[tuple[str, str]] = []
    if citation:
        if citation.get("authors"):
            fields.append(("author", citation["authors"]))
        if citation.get("title"):
            fields.append(("title", citation["title"]))
        if citation.get("journal"):
            fields.append(("journal", citation["journal"]))
        if citation.get("year"):
            fields.append(("year", str(citation["year"])))
        if citation.get("volume"):
            fields.append(("volume", citation["volume"]))
        if citation.get("pages"):
            fields.append(("pages", citation["pages"]))
        if citation.get("url"):
            fields.append(("url", citation["url"]))
    if doi:
        fields.append(("doi", doi))
    if keywords:
        fields.append(("keywords", ", ".join(keywords)))

    lines = [f"@misc{{{key},"]
    lines += [f"  {name} = {{{value}}}," for name, value in fields]
    lines.append("}")
    return "\n".join(lines) + "\n"


def build_bibtex_entry(
    doi: str | None,
    citation: dict | None,
    keywords: list[str],
    fallback_key: str,
    use_network: bool = True,
    override: dict | None = None,
) -> str:
    """
    Build one BibTeX entry for a document, with a `keywords` field listing
    the taxon names (plain "Genus species" form) extracted from it -- so a
    Drupal import can match keywords straight against taxonomy term names,
    linking bibliography to taxa without a separate join step.

    Prefers authoritative DOI-negotiated metadata (Crossref/DataCite) over
    the document's own "how to cite" text, which is journal-specific and
    not guaranteed to parse. Falls back to a minimal entry built from
    parse_citation_line()'s fields when there's no DOI, the fetch fails,
    or use_network is False.
    """
    override = override or {}
    doi = override.get("doi") or doi
    if doi and use_network:
        fetched = fetch_bibtex_from_doi(doi)
        if fetched:
            return _inject_keywords(fetched, keywords)

    if override.get("authors") and override.get("year") and override.get("title"):
        return _build_override_entry(override, doi, keywords)

    return _build_fallback_entry(doi, citation, keywords, fallback_key)


def _build_override_entry(override: dict, doi: str | None, keywords: list[str]) -> str:
    """Entry from manually supplied metadata (data/metadata/document_metadata.csv).
    `authors` is already BibTeX-style ("Surname, Given and ...")."""
    first_surname = override["authors"].split(",")[0].split(" and ")[0].strip()
    key = re.sub(r"[^\w]", "", first_surname) + override["year"]
    fields = [
        ("author", override["authors"]),
        ("title", override["title"]),
        ("journal", override.get("journal")),
        ("year", override["year"]),
        ("volume", override.get("volume")),
        ("pages", override.get("pages")),
        ("doi", doi),
        ("keywords", ", ".join(keywords)),
    ]
    lines = [f"@article{{{key},"]
    lines += [f"  {name} = {{{value}}}," for name, value in fields if value]
    lines.append("}")
    return "\n".join(lines) + "\n"
