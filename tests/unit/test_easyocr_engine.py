import unittest
import warnings

from usta.core.ocr.easyocr_engine import EasyOCREngine

PIN_MEMORY_WARNING = (
    "'pin_memory' argument is set as true but not supported on MPS now, "
    "device pinned memory won't be used."
)
# Emitted by CPU-only PyTorch builds (e.g. the AppImage).
CPU_PIN_MEMORY_WARNING = (
    "'pin_memory' argument is set as true but no accelerator is found, "
    "then device pinned memory won't be used."
)


class WarningReader:
    """External reader boundary emitting the warnings seen from PyTorch."""

    def __init__(self, device, pin_memory_warning=PIN_MEMORY_WARNING):
        self.device = device
        self.pin_memory_warning = pin_memory_warning

    def readtext(self, image_path):
        warnings.warn_explicit(
            self.pin_memory_warning,
            UserWarning,
            "dataloader.py",
            759,
            module="torch.utils.data.dataloader",
        )
        warnings.warn_explicit(
            "Other OCR warning",
            UserWarning,
            "dataloader.py",
            760,
            module="torch.utils.data.dataloader",
        )
        return [(None, "  Hello   world: ", 0.95)]


class EasyOCRWarningTests(unittest.TestCase):
    def test_mps_filters_only_known_pin_memory_warning_and_preserves_text(self):
        engine = EasyOCREngine()
        engine.reader = WarningReader("mps")
        with warnings.catch_warnings(record=True) as recorded:
            warnings.simplefilter("always")
            result = engine.read_text("image.png")
        self.assertEqual(result, "Hello world")
        self.assertEqual([str(w.message) for w in recorded], ["Other OCR warning"])
        self.assertEqual(engine.reader.device, "mps")

    def test_cpu_filters_only_no_accelerator_pin_memory_warning(self):
        engine = EasyOCREngine()
        engine.reader = WarningReader("cpu", CPU_PIN_MEMORY_WARNING)
        with warnings.catch_warnings(record=True) as recorded:
            warnings.simplefilter("always")
            result = engine.read_text("image.png")
        self.assertEqual(result, "Hello world")
        self.assertEqual([str(w.message) for w in recorded], ["Other OCR warning"])

    def test_cuda_warning_behavior_is_unchanged(self):
        for message in (PIN_MEMORY_WARNING, CPU_PIN_MEMORY_WARNING):
            with self.subTest(message=message):
                engine = EasyOCREngine()
                engine.reader = WarningReader("cuda:0", message)
                with warnings.catch_warnings(record=True) as recorded:
                    warnings.simplefilter("always")
                    engine.read_text("image.png")
                self.assertEqual([str(w.message) for w in recorded], [message, "Other OCR warning"])

    def test_warning_filter_is_restored_after_mps_read(self):
        engine = EasyOCREngine()
        engine.reader = WarningReader("mps")
        with warnings.catch_warnings(record=True) as recorded:
            warnings.simplefilter("always")
            engine.read_text("image.png")
            warnings.warn_explicit(
                PIN_MEMORY_WARNING,
                UserWarning,
                "dataloader.py",
                759,
                module="torch.utils.data.dataloader",
            )
        self.assertEqual(
            [str(w.message) for w in recorded], ["Other OCR warning", PIN_MEMORY_WARNING]
        )
