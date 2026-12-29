import logging
import warnings

from usta.config import OCR_LANG_MAPPING
from usta.core.ocr.base_ocr import BaseOCREngine
from usta.core.ocr.image_input import ImageSource, to_bgr_array

logger = logging.getLogger(__name__)


class EasyOCREngine(BaseOCREngine):
    def __init__(self):
        self.reader = None
        self.current_langs = ["en"]

    def set_language(self, lang_code: str):
        mapping = OCR_LANG_MAPPING.get(lang_code, OCR_LANG_MAPPING["en"])
        new_lang = mapping["easy"]

        # Always include 'en' as base, but add the target language if different
        target_langs = list({"en", new_lang})

        if target_langs != self.current_langs:
            self.current_langs = target_langs
            self.reader = None  # Trigger re-initialization on next read
            logger.info(f"EasyOCREngine: Languages scheduled for update: {self.current_langs}")

    def read_text(self, image: ImageSource) -> str:
        if self.reader is None:
            import easyocr

            logger.info(f"EasyOCREngine: Initializing reader with {self.current_langs}")
            self.reader = easyocr.Reader(self.current_langs, gpu=True)

        try:
            with warnings.catch_warnings():
                # EasyOCR hardcodes pin_memory=True; PyTorch already ignores it on
                # MPS and on CPU-only builds (e.g. the AppImage). Silence only that
                # warning for those devices.
                pin_memory_warning = {
                    "mps": r"'pin_memory' argument is set as true but not supported on MPS",
                    "cpu": r"'pin_memory' argument is set as true but no accelerator is found",
                }.get(str(getattr(self.reader, "device", "")).split(":")[0])
                if pin_memory_warning:
                    warnings.filterwarnings(
                        "ignore",
                        message=pin_memory_warning,
                        category=UserWarning,
                        module=r"torch\.utils\.data\.dataloader",
                    )
                res = self.reader.readtext(to_bgr_array(image))
            clean = " ".join([r[1] for r in res])
            return " ".join(clean.split()).strip().strip("_").rstrip(":")
        except Exception as e:
            logger.error(f"EasyOCR Error: {e}")
            return ""
