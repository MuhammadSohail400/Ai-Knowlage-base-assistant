from dataclasses import dataclass


@dataclass(frozen=True)
class ExtractedPage:
    text: str
    page_number: int | None
    source_ref: str


@dataclass(frozen=True)
class TextChunk:
    text: str
    page_number: int | None
    page_end: int | None
    source_ref: str
    char_start: int
    char_end: int
