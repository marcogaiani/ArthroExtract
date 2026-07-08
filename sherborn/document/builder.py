from __future__ import annotations

from pathlib import Path

from sherborn.document.models import Document


class DocumentBuilder:
    """Base class for building Document objects."""

    def build(self, source: Path) -> Document:
        raise NotImplementedError
