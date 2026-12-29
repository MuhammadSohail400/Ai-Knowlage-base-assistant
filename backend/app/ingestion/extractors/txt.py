from app.ingestion.cleaner import clean_text
from app.ingestion.extractors.base import TextExtractor
from app.ingestion.types import ExtractedPage


class TxtExtractor(TextExtractor):
    def extract(self, data: bytes) -> list[ExtractedPage]:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("utf-16")
        return [
            ExtractedPage(
                text=clean_text(text),
                page_number=None,
                source_ref="text:1",
            )
        ]
