from docx import Document
from io import BytesIO

import fitz
import pytest

from app.ingestion.chunker import chunk_pages, chunk_text
from app.ingestion.cleaner import clean_text
from app.ingestion.extractors.docx import DocxExtractor
from app.ingestion.extractors.pdf import PdfExtractor
from app.ingestion.extractors.txt import TxtExtractor
from app.ingestion.types import ExtractedPage


def test_clean_text_preserves_structure_and_normalizes_whitespace() -> None:
    assert clean_text("Heading\r\n\r\n  item  one\r\n\r\n\r\n\r\nNext") == (
        "Heading\n\nitem one\n\n\nNext"
    )


def test_chunking_honors_overlap_and_does_not_loop() -> None:
    assert chunk_text("abcdefgh", 5, 2) == [(0, 5), (3, 8)]
    assert chunk_text("", 5, 2) == []
    with pytest.raises(ValueError):
        chunk_text("text", 5, 5)


def test_chunk_pages_preserves_page_metadata() -> None:
    chunks = chunk_pages(
        [ExtractedPage("abcdefgh", page_number=2, source_ref="page:2")],
        chunk_size=5,
        overlap=1,
    )

    assert [chunk.text for chunk in chunks] == ["abcde", "efgh"]
    assert chunks[0].page_number == 2
    assert chunks[0].source_ref == "page:2;chunk:0"
    assert chunks[0].char_start == 0
    assert chunks[0].char_end == 5


def test_pdf_extractor_returns_page_numbers() -> None:
    pdf = fitz.open()
    first = pdf.new_page()
    first.insert_text((72, 72), "First page")
    second = pdf.new_page()
    second.insert_text((72, 72), "Second page")
    data = pdf.tobytes()
    pdf.close()

    pages = PdfExtractor().extract(data)

    assert len(pages) == 2
    assert pages[0].page_number == 1
    assert "First page" in pages[0].text
    assert pages[1].page_number == 2


def test_docx_extractor_preserves_paragraph_text() -> None:
    document = Document()
    document.add_paragraph("First paragraph")
    document.add_paragraph("Second paragraph")
    output = BytesIO()
    document.save(output)

    pages = DocxExtractor().extract(output.getvalue())

    assert pages[0].page_number is None
    assert "First paragraph" in pages[0].text
    assert "Second paragraph" in pages[0].text


def test_txt_extractor_supports_utf8_and_utf16() -> None:
    assert TxtExtractor().extract("UTF-8 text".encode("utf-8"))[0].text == "UTF-8 text"
    assert TxtExtractor().extract("UTF-16 text".encode("utf-16"))[0].text == "UTF-16 text"
