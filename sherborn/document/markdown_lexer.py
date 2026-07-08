from __future__ import annotations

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


class MarkdownLexer:
    def tokenize(self, text: str) -> list[MarkdownToken]:
        raise NotImplementedError
