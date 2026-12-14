import threading
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock

from usta.application.pipeline import Pipeline


class PipelineLifecycleTests(unittest.TestCase):
    def make_pipeline(self):
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        translator = Mock()

        def translate(request):
            from usta.application.results import TranslationResult

            entered.set()
            release.wait(3)
            finished.set()
            return TranslationResult(
                "translated",
                request.source_lang,
                request.target_lang,
                request.engine_name,
                request.session_id,
            )

        translator.translate_request.side_effect = translate
        capture = Mock()
        capture.capture_frame.return_value = True
        ocr = Mock()
        ocr.read_result.return_value = Mock(text="hello")
        publisher = Mock()
        result = Mock()
        errors = Mock()
        pipeline = Pipeline(
            ocr_factory=lambda: ocr,
            capture_factory=lambda name: capture,
            translator_factory=lambda: translator,
            publisher=publisher,
            on_translation=result,
            on_error=errors,
            image_path="/tmp/fake.jpeg",
        )
        return pipeline, entered, release, finished, result, publisher, errors

    def test_stop_does_not_wait_for_api_and_suppresses_late_result(self):
        pipeline, entered, release, finished, result, publisher, errors = self.make_pipeline()
        thread = threading.Thread(target=pipeline.run)
        pipeline.start()
        thread.start()
        self.assertTrue(entered.wait(2))
        start = time.monotonic()
        pipeline.stop()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertLess(time.monotonic() - start, 1)
        release.set()
        self.assertTrue(finished.wait(2))
        pipeline.close()
        result.assert_not_called()
        publisher.broadcast.assert_not_called()

    def test_reconfigure_discards_previous_session_metadata(self):
        pipeline, entered, release, finished, result, publisher, errors = self.make_pipeline()
        pipeline.start()
        thread = threading.Thread(target=pipeline.run)
        thread.start()
        self.assertTrue(entered.wait(2))
        pipeline.configure(replace(pipeline.settings, target_lang="German"))
        release.set()
        self.assertTrue(finished.wait(2))
        pipeline.stop()
        thread.join(2)
        pipeline.close()
        result.assert_not_called()
        publisher.broadcast.assert_not_called()

    def test_engine_error_never_becomes_translation(self):
        from usta.application.results import EngineError

        pipeline, entered, release, finished, result, publisher, errors = self.make_pipeline()
        pipeline.translator_factory = lambda: Mock(
            translate_request=Mock(side_effect=EngineError("api", "failed"))
        )
        errors.side_effect = lambda message: pipeline.stop()
        pipeline.start()
        pipeline.run()
        pipeline.close()
        errors.assert_called_once()
        result.assert_not_called()
        publisher.broadcast.assert_not_called()


class PipelinePermissionPromptTests(unittest.TestCase):
    def test_capture_backend_receives_permission_prompt_callback(self):
        captured = threading.Event()
        capture = Mock()
        capture.capture_frame.side_effect = lambda *args: captured.set() or False
        on_prompt = Mock()
        pipeline = Pipeline(
            ocr_factory=Mock,
            capture_factory=lambda name: capture,
            translator_factory=Mock,
            publisher=Mock(),
            on_translation=Mock(),
            on_error=Mock(),
            on_permission_prompt=on_prompt,
            image_path="/tmp/fake.jpeg",
        )
        pipeline.start()
        thread = threading.Thread(target=pipeline.run)
        thread.start()
        self.assertTrue(captured.wait(2))
        pipeline.stop()
        thread.join(2)
        pipeline.close()
        capture.set_permission_prompt_handler.assert_called_with(on_prompt)


class PipelineCaptureFailureTests(unittest.TestCase):
    def test_portal_failure_stops_and_is_reported_for_an_alert(self):
        from usta.core.exceptions import PortalCaptureError

        capture = Mock()
        capture.capture_frame.side_effect = PortalCaptureError("Portal screen capture failed")
        failed, errors = Mock(), Mock()
        pipeline = Pipeline(
            ocr_factory=Mock,
            capture_factory=lambda name: capture,
            translator_factory=Mock,
            publisher=Mock(),
            on_translation=Mock(),
            on_error=errors,
            on_capture_failed=failed,
            image_path="unused",
        )
        self.addCleanup(pipeline.close)
        pipeline.start()
        pipeline.run()
        self.assertTrue(pipeline.is_stopped)
        self.assertEqual(capture.capture_frame.call_count, 1)
        failed.assert_called_once_with("Portal screen capture failed")
        errors.assert_not_called()
