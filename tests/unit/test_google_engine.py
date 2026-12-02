import unittest

from usta.application.results import EngineError
from usta.core.translation.google_engine import GoogleEngine


class FakeResponse:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params, timeout))
        return self.response


def engine_with(response, source="en", target="tr"):
    session = FakeSession(response)
    engine = GoogleEngine(source, target, session_factory=lambda: session)
    return engine, session


class GoogleEngineTests(unittest.TestCase):
    def test_joins_translated_segments(self):
        payload = [
            [["Kapıyı aç. ", "Open the door. ", None, None, 10], ["Anahtarı al.", "Take the key."]],
            None,
            "en",
        ]
        engine, _ = engine_with(FakeResponse(200, payload))
        self.assertEqual(
            engine.translate("Open the door. Take the key."), "Kapıyı aç. Anahtarı al."
        )

    def test_sends_selected_languages(self):
        engine, session = engine_with(FakeResponse(200, [[["Merhaba", "Hello"]]]))
        engine.set_languages("auto", "de")
        engine.translate("Hello")
        _, params, timeout = session.calls[0]
        self.assertEqual(params["sl"], "auto")
        self.assertEqual(params["tl"], "de")
        self.assertEqual(params["q"], "Hello")
        self.assertIsNotNone(timeout)

    def test_blocked_request_is_error_not_original_text(self):
        engine, _ = engine_with(FakeResponse(429, text="<html>Sorry...</html>"))
        with self.assertRaises(EngineError):
            engine.translate("Hello")

    def test_malformed_response_is_error(self):
        for response in (
            FakeResponse(200, None),
            FakeResponse(200, [None]),
            FakeResponse(200, [[]]),
        ):
            engine, _ = engine_with(response)
            with self.subTest(payload=response._payload), self.assertRaises(EngineError):
                engine.translate("Hello")

    def test_network_failure_is_error(self):
        class BrokenSession:
            def get(self, *args, **kwargs):
                raise OSError("connection reset")

        engine = GoogleEngine(session_factory=BrokenSession)
        with self.assertRaises(EngineError):
            engine.translate("Hello")

    def test_session_is_created_lazily_and_reused(self):
        created = []

        def factory():
            session = FakeSession(FakeResponse(200, [[["Merhaba", "Hello"]]]))
            created.append(session)
            return session

        engine = GoogleEngine(session_factory=factory)
        self.assertEqual(created, [])
        engine.translate("Hello")
        engine.translate("Hello")
        self.assertEqual(len(created), 1)


if __name__ == "__main__":
    unittest.main()
