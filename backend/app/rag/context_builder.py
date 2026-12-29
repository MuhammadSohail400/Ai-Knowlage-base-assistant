from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class RetrievalResult:
    source_id: str
    chunk_id: UUID
    document_id: UUID
    document_version_id: UUID
    document_title: str
    page_number: int | None
    source_ref: str
    excerpt: str
    score: float

    def to_dict(self) -> dict[str, object]:
        return {
            "source_id": self.source_id,
            "document_id": str(self.document_id),
            "document_version_id": str(self.document_version_id),
            "document_title": self.document_title,
            "page_number": self.page_number,
            "source_ref": self.source_ref,
            "excerpt": self.excerpt,
            "score": round(self.score, 6),
        }


def build_context(
    results: list[RetrievalResult],
    max_characters: int,
) -> tuple[str, list[RetrievalResult]]:
    blocks: list[str] = []
    selected: list[RetrievalResult] = []
    used = 0
    for result in results:
        block = (
            f"[{result.source_id}] "
            f"Document: {result.document_title}; "
            f"Version: {result.document_version_id}; "
            f"Location: {result.source_ref}\n"
            f"{result.excerpt}\n"
        )
        if used + len(block) > max_characters:
            continue
        blocks.append(block)
        selected.append(result)
        used += len(block)
    return "\n".join(blocks), selected
