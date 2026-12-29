"""Document extractor package; parsers arrive in Phase 3."""
from app.ingestion.extractors.docx import DocxExtractor
from app.ingestion.extractors.pdf import PdfExtractor
from app.ingestion.extractors.txt import TxtExtractor

__all__ = ["DocxExtractor", "PdfExtractor", "TxtExtractor"]
