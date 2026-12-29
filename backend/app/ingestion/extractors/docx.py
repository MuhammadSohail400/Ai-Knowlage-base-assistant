import io

from docx import Document

from app.ingestion.cleaner import clean_text
from app.ingestion.extractors.base import TextExtractor
from app.ingestion.types import ExtractedPage


class DocxExtractor(TextExtractor):
    def extract(self, data: bytes) -> list[ExtractedPage]:
        document = Document(io.BytesIO(data))
        paragraphs = [clean_text(paragraph.text) for paragraph in document.paragraphs]
        text = "\n".join(text for text in paragraphs if text)
        return [
            ExtractedPage(
                text=text,
                page_number=None,
                source_ref="paragraphs:1",
            )
        ]
