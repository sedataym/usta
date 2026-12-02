import logging

from usta.application.results import EngineError
from usta.config import get_translation_language_code
from usta.core.translation.base_translator import BaseTranslator

logger = logging.getLogger(__name__)

TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"
REQUEST_TIMEOUT_SECONDS = 10


def _default_session():
    # Google answers Python's stock TLS clients (httpx, urllib) with HTTP 429 and
    # serves curl-style clients normally, so use curl_cffi with a browser fingerprint.
    from curl_cffi import requests

    return requests.Session(impersonate="chrome")


class GoogleEngine(BaseTranslator):
    def __init__(self, source="en", target="tr", session_factory=None):
        self.source = source
        self.target = target
        self._session_factory = session_factory or _default_session
        self._session = None

    def set_languages(self, source: str, target: str):
        self.source = source
        self.target = target

    @property
    def session(self):
        if self._session is None:
            self._session = self._session_factory()
        return self._session

    def translate(self, text: str) -> str:
        params = {
            "client": "gtx",
            "sl": get_translation_language_code(self.source, "google", "source"),
            "tl": get_translation_language_code(self.target, "google", "target"),
            "dt": "t",
            "q": text,
        }
        try:
            response = self.session.get(
                TRANSLATE_URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS
            )
        except Exception as e:
            raise EngineError(
                "translation", "Google translation failed; check the connection."
            ) from e

        if response.status_code != 200:
            logger.warning("Google translation returned HTTP %s", response.status_code)
            raise EngineError(
                "translation",
                f"Google translation failed (HTTP {response.status_code}).",
            )

        try:
            segments = response.json()[0]
            translated = "".join(segment[0] for segment in segments if segment and segment[0])
        except Exception as e:
            raise EngineError(
                "translation", "Google translation returned an unexpected response."
            ) from e
        if not translated:
            raise EngineError(
                "translation", "Google translation returned an unexpected response."
            )
        return translated
