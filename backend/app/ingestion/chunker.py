from app.ingestion.types import ExtractedPage, TextChunk


def chunk_pages(
    pages: list[ExtractedPage],
    chunk_size: int,
    overlap: int,
) -> list[TextChunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be between zero and chunk_size")

    chunks: list[TextChunk] = []
    for page in pages:
        if not page.text:
            continue

        page_chunks = chunk_text(page.text, chunk_size, overlap)
        for chunk_ordinal, (start, end) in enumerate(page_chunks):
            chunks.append(
                TextChunk(
                    text=page.text[start:end],
                    page_number=page.page_number,
                    page_end=page.page_number,
                    source_ref=f"{page.source_ref};chunk:{chunk_ordinal}",
                    char_start=start,
                    char_end=end,
                )
            )
    return chunks


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[tuple[int, int]]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be between zero and chunk_size")
    if not text:
        return []

    chunks: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunks.append((start, end))
        if end == len(text):
            break
        start = end - overlap
    return chunks
