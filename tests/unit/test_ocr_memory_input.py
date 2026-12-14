"""Every OCR engine accepts an in-memory frame as well as a file path."""

import io
import subprocess
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from usta.core.ocr.easyocr_engine import EasyOCREngine
from usta.core.ocr.paddleocr_engine import PaddleOCREngine
from usta.core.ocr.rapidocr_engine import RapidOCREngine
from usta.core.ocr.tesseract_engine import TesseractEngine

RED = (255, 0, 0)


class MemoryInputTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGB", (6, 4), RED)

    def assert_bgr(self, array):
        self.assertEqual(array.shape, (4, 6, 3))
        self.assertEqual(array.dtype, np.uint8)
        self.assertTrue(array.flags["C_CONTIGUOUS"])
        self.assertEqual(array[0, 0].tolist(), [0, 0, 255])

    def test_easyocr_receives_bgr_array(self):
        engine = EasyOCREngine()
        engine.reader = Mock(device="cpu")
        engine.reader.readtext.return_value = [(None, "hello", 0.9)]
        self.assertEqual(engine.read_text(self.image), "hello")
        self.assert_bgr(engine.reader.readtext.call_args.args[0])

    def test_paddleocr_receives_bgr_array(self):
        engine = PaddleOCREngine()
        engine.ocr = Mock()
        engine.ocr.ocr.return_value = [[(None, ("hello", 0.9))]]
        self.assertEqual(engine.read_text(self.image), "hello")
        self.assert_bgr(engine.ocr.ocr.call_args.args[0])

    def test_tesseract_receives_image_on_stdin(self):
        done = subprocess.CompletedProcess([], 0, stdout="héllo\n".encode(), stderr=b"")
        with patch("usta.core.ocr.tesseract_engine.subprocess.run", return_value=done) as run:
            self.assertEqual(TesseractEngine().read_text(self.image), "héllo")
        self.assertEqual(run.call_args.args[0][:3], ["tesseract", "stdin", "stdout"])
        with Image.open(io.BytesIO(run.call_args.kwargs["input"])) as sent:
            self.assertEqual(sent.size, (6, 4))
            self.assertEqual(sent.getpixel((0, 0)), RED)

    def test_tesseract_still_reads_files_by_path(self):
        done = subprocess.CompletedProcess([], 0, stdout=b"hello\n", stderr=b"")
        with patch("usta.core.ocr.tesseract_engine.subprocess.run", return_value=done) as run:
            self.assertEqual(TesseractEngine().read_text("frame.jpeg"), "hello")
        self.assertEqual(run.call_args.args[0][:3], ["tesseract", "frame.jpeg", "stdout"])
        self.assertIsNone(run.call_args.kwargs["input"])

    def test_rapidocr_recognizes_text_with_the_bundled_model(self):
        from rapidocr_onnxruntime.utils import OrtInferSession

        # The engine patches this class globally; do not leak that into other tests.
        self.addCleanup(setattr, OrtInferSession, "__init__", OrtInferSession.__init__)
        image = Image.new("RGB", (640, 120), "white")
        ImageDraw.Draw(image).text(
            (30, 30), "Hello World", font=ImageFont.load_default(50), fill="black"
        )
        text = RapidOCREngine().read_text(image)
        self.assertEqual(text.replace(" ", ""), "HelloWorld")
