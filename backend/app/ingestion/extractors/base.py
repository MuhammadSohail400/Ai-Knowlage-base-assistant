from abc import ABC, abstractmethod

from app.ingestion.types import ExtractedPage


class TextExtractor(ABC):
    @abstractmethod
    def extract(self, data: bytes) -> list[ExtractedPage]:
        raise NotImplementedError
