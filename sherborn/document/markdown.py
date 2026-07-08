from __future__ import annotations

from pathlib import Path

from sherborn.document.builder import DocumentBuilder
from sherborn.document.models import Document


class MarkdownBuilder(DocumentBuilder):
    """Build a Document from a Markdown file."""

    def build(self, source: Path) -> Document:
        document = Document(
            parser="markdown",
            parser_version="0.1",
        )

        document.source.filename = source.name
        document.source.local_path = source

        text = source.read_text(encoding="utf-8")

        # TODO:
        # Convert Markdown into document nodes.
        # MarkdownLexer.tokenize() in markdown_lexer.py is the intended
        # next piece here -- it is written but not yet wired in.

        return document
