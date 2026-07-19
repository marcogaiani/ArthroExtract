from __future__ import annotations

from pathlib import Path

from sherborn.document.builder import DocumentBuilder
from sherborn.document.markdown_lexer import MarkdownLexer, MarkdownTokenType
from sherborn.document.models import (
    BulletList,
    Document,
    Figure,
    Heading,
    NumberedList,
    Paragraph,
    Table,
)


class MarkdownBuilder(DocumentBuilder):
    """Build a Document from a Markdown file."""

    def build(self, source: Path) -> Document:
        document = Document(
            parser="markdown",
            parser_version="0.2",
        )

        document.source.filename = source.name
        document.source.local_path = source

        text = source.read_text(encoding="utf-8")

        lexer = MarkdownLexer()
        tokens = lexer.tokenize(text)

        for token in tokens:
            if token.type is MarkdownTokenType.BLANK:
                continue

            elif token.type is MarkdownTokenType.HEADING:
                document.nodes.append(Heading(level=token.level, text=token.text))

            elif token.type is MarkdownTokenType.PARAGRAPH:
                document.nodes.append(Paragraph(text=token.text))

            elif token.type is MarkdownTokenType.BULLET_LIST:
                document.nodes.append(BulletList(items=token.items or []))

            elif token.type is MarkdownTokenType.NUMBERED_LIST:
                document.nodes.append(NumberedList(items=token.items or []))

            elif token.type is MarkdownTokenType.TABLE:
                rows = token.rows or []
                document.nodes.append(Table(rows=rows))

            elif token.type is MarkdownTokenType.FIGURE:
                path = token.items[0] if token.items else None
                document.nodes.append(Figure(caption=token.text, path=path))

        return document
