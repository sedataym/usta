"""Single-owner capture loop with immutable translation jobs."""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from usta.application.results import PerformanceTimings, TranslationRequest
from usta.application.settings import AppSettings
from usta.config import get_language_code
from usta.core.exceptions import PortalCanceledError, PortalCaptureError, ScreenCaptureError
from usta.core.ocr.ocr_manager import OCRManager
from usta.core.translation.translator_manager import TranslatorManager

logger = logging.getLogger(__name__)


class Pipeline:
    LOOP_SLEEP_SECONDS = 0.2

    def __init__(
        self,
        *,
        capture_factory,
        publisher,
        image_path,
        on_translation,
        on_error,
        ocr_factory=OCRManager,
        translator_factory=TranslatorManager,
        rect_factory=tuple,
        preprocess=None,
        on_performance=lambda value: None,
        on_timings=lambda value: None,
        on_translating=lambda value: None,
        on_permission_prompt=lambda active: None,
        on_capture_failed=None,
    ):
        self.capture_factory = capture_factory
        self.publisher = publisher
        self.image_path = image_path
        self.on_translation = on_translation
        self.on_error = on_error
        self.ocr_factory = ocr_factory
        self.translator_factory = translator_factory
        self.rect_factory = rect_factory
        self.preprocess = preprocess
        self.on_performance = on_performance
        self.on_timings = on_timings
        self.on_translating = on_translating
        self.on_permission_prompt = on_permission_prompt
        # Capture failures the user must be alerted to; plain errors if unset.
        self.on_capture_failed = on_capture_failed or on_error
        self._settings = AppSettings()
        self._lock = threading.RLock()
        self._stopped = threading.Event()
        self._stopped.set()
        self._session = 0
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="usta-translation")
        self._future = None
        self._job = None
        self._job_started = None
        self._job_ocr_seconds = None

    @property
    def session_id(self):
        with self._lock:
            return self._session

    @property
    def is_stopped(self):
        return self._stopped.is_set()

    def is_current(self, session):
        with self._lock:
            return not self._stopped.is_set() and self._session == session

    @property
    def settings(self):
        with self._lock:
            return deepcopy(self._settings)

    def configure(self, settings: AppSettings) -> None:
        with self._lock:
            self._settings = deepcopy(settings)
            self._session += 1

    def start(self) -> None:
        with self._lock:
            self._session += 1
            self._stopped.clear()

    def stop(self) -> None:
        with self._lock:
            self._session += 1
            self._stopped.set()

    def close(self) -> None:
        self.stop()
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _translate(self, request, keys):
        # This manager is used only by the translation owner thread, never by UI.
        translation_started = time.perf_counter()
        translator = self.translator_factory()
        for name, key in keys.items():
            translator.set_api_key(name, key)
        result = translator.translate_request(request)
        completed = time.perf_counter()
        return result, completed, completed - translation_started

    def _collect(self):
        if self._future is None or not self._future.done():
            return
        future, job, started = self._future, self._job, self._job_started
        ocr_seconds = self._job_ocr_seconds
        self._future = self._job = self._job_started = self._job_ocr_seconds = None
        with self._lock:
            valid = not self._stopped.is_set() and job.session_id == self._session
            if not valid:
                return
            self.on_translating(False)
            try:
                result, completed, translation_seconds = future.result()
            except Exception as exc:
                self.on_error(str(exc))
                return
            self.on_translation(result.translated_text)
            self.publisher.broadcast(
                original=job.text,
                translated=result.translated_text,
                source_lang=job.source_lang,
                target_lang=job.target_lang,
                engine=job.engine_name,
            )
            self.on_timings(
                PerformanceTimings(ocr_seconds, translation_seconds, completed - started)
            )
            self.on_performance(completed - started)

    def run(self) -> None:
        capture = None
        applied = -1
        capture_name = None
        last_text = ""
        ocr = self.ocr_factory()
        try:
            self.publisher.start()
            while not self._stopped.is_set():
                try:
                    with self._lock:
                        settings, session = deepcopy(self._settings), self._session
                    if session != applied:
                        if capture is None or capture_name != settings.screenshot_engine:
                            if capture is not None:
                                capture.close()
                            capture = self.capture_factory(settings.screenshot_engine)
                            capture.set_permission_prompt_handler(self.on_permission_prompt)
                            capture_name = settings.screenshot_engine
                        capture.set_target_window(settings.capture_window_id or None)
                        ocr.set_engine(settings.ocr_engine)
                        ocr.set_language(
                            get_language_code(settings.source_lang, settings.source_lang)
                        )
                        applied = session
                        last_text = ""
                    self._collect()
                    if self._stopped.is_set():
                        break
                    started = time.perf_counter()
                    frame = capture.capture_frame(
                        self.rect_factory(settings.capture_rect),
                        self.image_path,
                        settings.dpi_scale,
                    )
                    if frame:
                        ocr_started = time.perf_counter()
                        if settings.ocr_engine == "Tesseract" and self.preprocess:
                            frame = self.preprocess(frame)
                        text = ocr.read_result(frame).text
                        ocr_seconds = time.perf_counter() - ocr_started
                        with self._lock:
                            if (
                                session == self._session
                                and not self._stopped.is_set()
                                and len(text) > 2
                                and text != last_text
                                and self._future is None
                            ):
                                request = TranslationRequest(
                                    text,
                                    get_language_code(settings.source_lang, settings.source_lang),
                                    get_language_code(settings.target_lang, settings.target_lang),
                                    settings.translator_engine,
                                    session,
                                )
                                self._job = request
                                self._job_started = started
                                self._job_ocr_seconds = ocr_seconds
                                self._future = self._executor.submit(
                                    self._translate, request, settings.translator_api_keys
                                )
                                last_text = text
                                self.on_translating(True)
                except PortalCaptureError as exc:
                    self.stop()
                    self.on_capture_failed(str(exc))
                except ScreenCaptureError as exc:
                    self.stop()
                    self.on_error(str(exc))
                except PortalCanceledError:
                    self.stop()
                except Exception as exc:
                    logger.exception("Capture/OCR pipeline failed")
                    self.on_error(str(exc))
                self._stopped.wait(self.LOOP_SLEEP_SECONDS)
        except Exception as exc:
            self.on_error(str(exc))
        finally:
            try:
                if capture is not None:
                    capture.close()
            finally:
                self.publisher.stop()
                self.on_translating(False)
