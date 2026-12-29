import io

import fitz

from app.ingestion.cleaner import clean_text
from app.ingestion.extractors.base import TextExtractor
from app.ingestion.types import ExtractedPage


class PdfExtractor(TextExtractor):
    def extract(self, data: bytes) -> list[ExtractedPage]:
        pages: list[ExtractedPage] = []
        with fitz.open(stream=data, filetype="pdf") as document:
            for page_index, page in enumerate(document):
                text = clean_text(page.get_text("text"))
                page_number = page_index + 1
                pages.append(
                    ExtractedPage(
                        text=text,
                        page_number=page_number,
                        source_ref=f"page:{page_number}",
                    )
                )
        return pages
