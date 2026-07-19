from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum, auto


class MarkdownTokenType(Enum):
    HEADING = auto()
    PARAGRAPH = auto()
    BULLET_LIST = auto()
    NUMBERED_LIST = auto()
    TABLE = auto()
    FIGURE = auto()
    BLANK = auto()


@dataclass(slots=True)
class MarkdownToken:
    type: MarkdownTokenType
    text: str
    level: int = 0
    # Populated only for TABLE and list tokens; other token types leave
    # this empty and rely on `text`.
    rows: list[list[str]] | None = None
    items: list[str] | None = None


_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET_RE = re.compile(r"^\s*[-*+]\s+(.*)$")
_NUMBERED_RE = re.compile(r"^\s*\d+[.)]\s+(.*)$")
_FIGURE_RE = re.compile(r"^!\[(.*?)\]\((.*?)\)\s*$")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")


class MarkdownLexer:
    """
    Tokenize Markdown text (as produced by docling's export_to_markdown)
    into a flat list of MarkdownToken.

    This is line-oriented, not a full CommonMark parser -- it is built
    to match docling's output conventions specifically (ATX headings,
    GFM pipe tables, standard image syntax), not arbitrary Markdown.
    """

    def tokenize(self, text: str) -> list[MarkdownToken]:
        lines = text.split("\n")
        tokens: list[MarkdownToken] = []

        i = 0
        n = len(lines)

        while i < n:
            line = lines[i]

            if line.strip() == "":
                tokens.append(MarkdownToken(MarkdownTokenType.BLANK, ""))
                i += 1
                continue

            heading_match = _HEADING_RE.match(line)
            if heading_match:
                level = len(heading_match.group(1))
                text_content = heading_match.group(2).strip()
                tokens.append(
                    MarkdownToken(MarkdownTokenType.HEADING, text_content, level=level)
                )
                i += 1
                continue

            figure_match = _FIGURE_RE.match(line)
            if figure_match:
                caption = figure_match.group(1).strip()
                path = figure_match.group(2).strip()
                tokens.append(
                    MarkdownToken(MarkdownTokenType.FIGURE, caption, items=[path])
                )
                i += 1
                continue

            # Table: a row line immediately followed by a separator line
            # (e.g. |---|---|) is the GFM table signal.
            if (
                _TABLE_ROW_RE.match(line)
                and i + 1 < n
                and _TABLE_SEP_RE.match(lines[i + 1])
            ):
                rows: list[list[str]] = []
                rows.append(_split_table_row(line))
                i += 2  # skip header row + separator row
                while i < n and _TABLE_ROW_RE.match(lines[i]):
                    rows.append(_split_table_row(lines[i]))
                    i += 1
                tokens.append(
                    MarkdownToken(MarkdownTokenType.TABLE, "", rows=rows)
                )
                continue

            bullet_match = _BULLET_RE.match(line)
            if bullet_match:
                items = [bullet_match.group(1).strip()]
                i += 1
                while i < n and _BULLET_RE.match(lines[i]):
                    items.append(_BULLET_RE.match(lines[i]).group(1).strip())
                    i += 1
                tokens.append(
                    MarkdownToken(MarkdownTokenType.BULLET_LIST, "", items=items)
                )
                continue

            numbered_match = _NUMBERED_RE.match(line)
            if numbered_match:
                items = [numbered_match.group(1).strip()]
                i += 1
                while i < n and _NUMBERED_RE.match(lines[i]):
                    items.append(_NUMBERED_RE.match(lines[i]).group(1).strip())
                    i += 1
                tokens.append(
                    MarkdownToken(MarkdownTokenType.NUMBERED_LIST, "", items=items)
                )
                continue

            # Paragraph: accumulate consecutive plain lines until a blank
            # line or a line matching one of the other token types.
            paragraph_lines = [line.strip()]
            i += 1
            while i < n and _is_paragraph_continuation(lines[i]):
                paragraph_lines.append(lines[i].strip())
                i += 1
            tokens.append(
                MarkdownToken(
                    MarkdownTokenType.PARAGRAPH, " ".join(paragraph_lines)
                )
            )

        return tokens


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _is_paragraph_continuation(line: str) -> bool:
    if line.strip() == "":
        return False
    if _HEADING_RE.match(line):
        return False
    if _FIGURE_RE.match(line):
        return False
    if _BULLET_RE.match(line):
        return False
    if _NUMBERED_RE.match(line):
        return False
    if _TABLE_ROW_RE.match(line):
        return False
    return True
