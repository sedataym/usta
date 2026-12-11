from abc import ABC, abstractmethod

from usta.core.ocr.image_input import ImageSource


class BaseOCREngine(ABC):
    @abstractmethod
    def read_text(self, image: ImageSource) -> str:
        """Reads text from an image file or in-memory frame and returns cleaned text."""
        pass

    @abstractmethod
    def set_language(self, lang_code: str):
        """Sets the language for OCR."""
        pass
