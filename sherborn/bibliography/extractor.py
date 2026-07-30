from __future__ import annotations

import html
import re
import urllib.request

_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\)\]]+)")

# "Lozano de la Rosa C., Cupello M. & Vaz-de-Mello F.Z. 2024. The dung
#  beetles of Venezuela ...: catalogue and updated distribution. European
#  Journal of Taxonomy 959: 1-272. https://doi.org/10.5852/ejt.2024.959.2677"
#
# Fallback only -- citation-line formatting is journal-specific and not
# guaranteed to match this pattern in other documents. Prefer the DOI path
# whenever a DOI is present in the text at all.
_CITATION_LINE_RE = re.compile(
    r"(?P<authors>[A-ZÀ-ÿ][\w\séÀ-ÿ.,&\-]+?)\.?\s+"
    r"(?P<year>\d{4})\.\s+"
    r"(?P<title>.+?)\.\s+"
    r"(?P<journal>[A-ZÀ-ÿ][\w\s&]+?)\s+"
    r"(?P<volume>\d+)\s*:\s*"
    r"(?P<pages>[\d\-]+)\.?\s*"
    r"(?P<url>https?://\S+)?"
)


def extract_doi(raw_text: str) -> str | None:
    """Find the first DOI-shaped string in the raw document text."""
    match = _DOI_RE.search(raw_text)
    return match.group(1).rstrip(".") if match else None


def fetch_bibtex_from_doi(doi: str, timeout: float = 10.0) -> str | None:
    """
    Fetch canonical BibTeX for a DOI via standard DOI content negotiation.
    This is the preferred path over parsing a document's own "how to cite"
    line -- Crossref/DataCite return authoritative, consistently formatted
    records regardless of how a given journal typeset its own citation.

    Requires outbound internet access to doi.org, which is not available
    in every environment -- callers should treat a None return as "not
    reachable right now", not "no DOI metadata exists".
    """
    request = urllib.request.Request(
        f"https://doi.org/{doi}",
        headers={"Accept": "application/x-bibtex"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8")
    except Exception:
        return None


_ENTRY_HEADER_RE = re.compile(r"@(\w+)\s*\{")
_FIELD_START_RE = re.compile(r"([A-Za-z][\w.]*)\s*=")


def parse_bibtex_entry(bibtex_text: str) -> dict:
    """
    Parse a single-entry BibTeX record into a flat field dict (keys
    lowercased, values HTML-unescaped and whitespace-collapsed), plus
    "_entry_type" and "_citekey".

    Brace-depth aware rather than comma-split, since values routinely
    contain their own top-level commas (e.g. a title with a comma in it).
    The citekey is intentionally *not* trusted to end at the first comma:
    real DOI-negotiated records have been observed with a stray
    comma-separated second token before any real field starts (e.g.
    "@article{Leavengood_Jr__2025, jr._hodecek_2025, title={...}"), so the
    citekey is instead everything before the first top-level
    "identifier =" match.
    """
    text = bibtex_text.strip()
    header = _ENTRY_HEADER_RE.match(text)
    entry_type = header.group(1).lower() if header else ""
    body = text[header.end():] if header else text
    body = body.rstrip()
    if body.endswith("}"):
        body = body[:-1]

    n = len(body)
    depth = 0
    first_field_pos = None
    j = 0
    while j < n:
        ch = body[j]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif depth == 0 and _FIELD_START_RE.match(body, j):
            first_field_pos = j
            break
        j += 1

    if first_field_pos is None:
        return {"_entry_type": entry_type, "_citekey": body.strip().rstrip(",").strip()}

    citekey = body[:first_field_pos].strip().rstrip(",").strip()
    fields: dict[str, str] = {}
    i = first_field_pos
    while i < n:
        while i < n and body[i] in " \t\n,":
            i += 1
        if i >= n:
            break
        match = _FIELD_START_RE.match(body, i)
        if not match:
            break
        name = match.group(1).lower()
        i = match.end()
        while i < n and body[i] in " \t\n":
            i += 1

        if i < n and body[i] == "{":
            value_depth = 1
            k = i + 1
            while k < n and value_depth > 0:
                if body[k] == "{":
                    value_depth += 1
                elif body[k] == "}":
                    value_depth -= 1
                k += 1
            value = body[i + 1:k - 1]
            i = k
        elif i < n and body[i] == '"':
            k = body.find('"', i + 1)
            if k == -1:
                k = n
            value = body[i + 1:k]
            i = k + 1
        else:
            k = i
            bare_depth = 0
            while k < n:
                c = body[k]
                if c == "{":
                    bare_depth += 1
                elif c == "}":
                    bare_depth -= 1
                elif c == "," and bare_depth == 0:
                    break
                k += 1
            value = body[i:k].strip()
            i = k

        fields[name] = html.unescape(re.sub(r"\s+", " ", value.strip()))

    fields["_entry_type"] = entry_type
    fields["_citekey"] = citekey
    return fields


def parse_citation_line(raw_text: str) -> dict | None:
    """
    Fallback parse of an embedded "how to cite this paper" line, used only
    when no DOI is found in the document at all. Journal-specific
    formatting means this will not generalize to every source -- treat
    results as a starting point for manual review, not authoritative.
    """
    for line in raw_text.split("\n"):
        clean = html.unescape(line).strip()
        match = _CITATION_LINE_RE.match(clean)
        if match:
            groups = match.groupdict()
            return {
                "authors": groups["authors"].strip(),
                "year": int(groups["year"]),
                "title": groups["title"].strip(),
                "journal": groups["journal"].strip(),
                "volume": groups["volume"],
                "pages": groups["pages"],
                "url": groups["url"],
            }
    return None
