import unittest

from usta.config import LANGUAGES, OCR_LANG_MAPPING, get_language_code
from usta.core.platform.capabilities import LANGUAGES as BASE_LANGUAGES
from usta.core.platform.capabilities import OCR_LANG_MAPPING as BASE_OCR_LANG_MAPPING

OCR_ENGINE_KEYS = {"tess", "easy", "paddle", "rapid"}


class LanguageCatalogTests(unittest.TestCase):
    def test_every_language_has_translation_codes(self):
        for name, language in BASE_LANGUAGES.items():
            with self.subTest(language=name):
                self.assertTrue(language["code"])
                for provider in ("google", "deepl"):
                    self.assertEqual(set(language[provider]), {"source", "target"})

    def test_every_language_has_ocr_mapping_for_all_engines(self):
        for name, language in BASE_LANGUAGES.items():
            if language["code"] == "auto":
                continue
            with self.subTest(language=name):
                self.assertIn(language["code"], BASE_OCR_LANG_MAPPING)
                self.assertEqual(set(BASE_OCR_LANG_MAPPING[language["code"]]), OCR_ENGINE_KEYS)

    def test_polish_is_available(self):
        self.assertIn("Polish", LANGUAGES)
        self.assertEqual(get_language_code("Polish", "en"), "pl")
        self.assertEqual(
            OCR_LANG_MAPPING["pl"],
            {"tess": "pol", "easy": "pl", "paddle": "pl", "rapid": "latin"},
        )


if __name__ == "__main__":
    unittest.main()
