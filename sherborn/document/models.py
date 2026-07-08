from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional
from uuid import UUID, uuid4


# ============================================================
# Document source
# ============================================================

@dataclass(slots=True)
class DocumentSource:
    """Information about where the document was obtained."""

    repository: Optional[str] = None
    url: Optional[str] = None
    filename: Optional[str] = None
    local_path: Optional[Path] = None
    access_date: Optional[date] = None


# ============================================================
# Metadata
# ============================================================

@dataclass(slots=True)
class Metadata:
    """Bibliographic metadata for a document."""

    title: Optional[str] = None
    authors: list[str] = field(default_factory=list)
    year: Optional[int] = None
    journal: Optional[str] = None
    volume: Optional[str] = None
    issue: Optional[str] = None
    pages: Optional[str] = None
    doi: Optional[str] = None


# ============================================================
# Base node
# ============================================================

@dataclass(slots=True)
class Node:
    """Base class for every document node."""

    id: UUID = field(default_factory=uuid4)
    page: Optional[int] = None


# ============================================================
# Text nodes
# ============================================================

@dataclass(slots=True)
class Heading(Node):
    level: int = 1
    text: str = ""


@dataclass(slots=True)
class Paragraph(Node):
    text: str = ""


# ============================================================
# Lists
# ============================================================

@dataclass(slots=True)
class BulletList(Node):
    items: list[str] = field(default_factory=list)


@dataclass(slots=True)
class NumberedList(Node):
    items: list[str] = field(default_factory=list)


# ============================================================
# Tables and figures
# ============================================================

@dataclass(slots=True)
class Table(Node):
    caption: Optional[str] = None
    rows: list[list[str]] = field(default_factory=list)


@dataclass(slots=True)
class Figure(Node):
    caption: Optional[str] = None
    path: Optional[str] = None


# ============================================================
# References
# ============================================================

@dataclass(slots=True)
class Citation(Node):
    text: str = ""


@dataclass(slots=True)
class Reference(Node):
    text: str = ""


# ============================================================
# Whole document
# ============================================================

@dataclass(slots=True)
class Document:
    """Internal representation of a parsed document."""

    id: UUID = field(default_factory=uuid4)

    source: DocumentSource = field(default_factory=DocumentSource)

    metadata: Metadata = field(default_factory=Metadata)

    parser: Optional[str] = None
    parser_version: Optional[str] = None

    nodes: list[Node] = field(default_factory=list)
