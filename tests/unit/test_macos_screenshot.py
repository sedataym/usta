import io
import tempfile
import unittest
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image
from PySide6.QtCore import QRect

from usta.application.pipeline import Pipeline
from usta.core.exceptions import ScreenCaptureError, ScreenCapturePermissionError
from usta.core.screenshot.image_processor import ImageProcessor
from usta.core.screenshot.macos_screenshot import MacOSScreenshot


class MacOSCaptureTests(unittest.TestCase):
    def native_modules(self, *, allowed=True, error=None):
        data = io.BytesIO()
        Image.new("RGB", (80, 40), "white").save(data, format="PNG")
        bitmap = Mock()
        bitmap.representationUsingType_properties_.return_value = data.getvalue()
        appkit = Mock(NSBitmapImageFileTypePNG=4)
        appkit.NSBitmapImageRep.alloc.return_value.initWithCGImage_.return_value = bitmap
        quartz = SimpleNamespace(
            CGPreflightScreenCaptureAccess=Mock(return_value=allowed),
            CGRequestScreenCaptureAccess=Mock(return_value=False),
            CGRectMake=lambda x, y, width, height: ((x, y), (width, height)),
        )
        manager = Mock()
        manager.captureImageInRect_completionHandler_.side_effect = lambda rect, callback: callback(
            object(), error
        )
        return {
            "Quartz": quartz,
            "ScreenCaptureKit": SimpleNamespace(
                SCScreenshotManager=manager, SCStreamErrorUserDeclined=-3801
            ),
            "AppKit": appkit,
            "objc": SimpleNamespace(autorelease_pool=nullcontext),
        }

    def test_missing_access_requests_once_and_never_starts_capture(self):
        modules = self.native_modules(allowed=False)
        engine = MacOSScreenshot()
        with patch.dict("sys.modules", modules):
            for _ in range(2):
                with self.assertRaises(ScreenCapturePermissionError):
                    engine.capture_frame(QRect(0, 0, 40, 20), "unused")
        modules["Quartz"].CGRequestScreenCaptureAccess.assert_called_once()
        modules[
            "ScreenCaptureKit"
        ].SCScreenshotManager.captureImageInRect_completionHandler_.assert_not_called()

    def test_granted_access_captures_in_process_with_negative_coordinates_and_dpi(self):
        modules = self.native_modules()
        with patch.dict("sys.modules", modules):
            with patch("PIL.ImageGrab.grab", side_effect=AssertionError("external grab used")):
                image = MacOSScreenshot().capture_frame(QRect(-20, 30, 40, 20), "unused", 2)
        self.assertEqual(image.size, (80, 40))
        self.assertEqual(image.mode, "RGB")
        native_call = modules[
            "ScreenCaptureKit"
        ].SCScreenshotManager.captureImageInRect_completionHandler_
        self.assertEqual(native_call.call_args.args[0], ((-20, 30), (40, 20)))
        modules["Quartz"].CGRequestScreenCaptureAccess.assert_not_called()

    def test_native_permission_denial_is_fatal_even_if_preflight_was_granted(self):
        error = SimpleNamespace(code=lambda: -3801, localizedDescription=lambda: "denied")
        with patch.dict("sys.modules", self.native_modules(error=error)):
            with self.assertRaises(ScreenCapturePermissionError):
                MacOSScreenshot().capture_frame(QRect(0, 0, 40, 20), "unused")

    def test_capture_timeout_stops_without_writing_a_late_frame(self):
        modules = self.native_modules()
        modules[
            "ScreenCaptureKit"
        ].SCScreenshotManager.captureImageInRect_completionHandler_.side_effect = None
        with (
            patch.dict("sys.modules", modules),
            patch("usta.core.screenshot.macos_screenshot.threading.Event.wait", return_value=False),
        ):
            with self.assertRaises(ScreenCaptureError):
                MacOSScreenshot().capture_frame(QRect(0, 0, 40, 20), "unused")

    def test_pipeline_hands_frames_to_ocr_without_writing_them_to_disk(self):
        for engine_name, size in (("Apple Vision", (40, 20)), ("Tesseract", (180, 100))):
            with self.subTest(engine=engine_name), tempfile.TemporaryDirectory() as directory:
                seen = []

                def read(frame):
                    seen.append((frame, list(Path(directory).iterdir())))
                    pipeline.stop()
                    return Mock(text="")

                errors = Mock(side_effect=lambda message: pipeline.stop())
                pipeline = Pipeline(
                    capture_factory=lambda name: MacOSScreenshot(),
                    publisher=Mock(),
                    image_path=str(Path(directory) / "snapshot.jpeg"),
                    ocr_factory=lambda: Mock(read_result=read),
                    on_translation=Mock(),
                    on_error=errors,
                    rect_factory=lambda values: QRect(0, 0, 40, 20),
                    preprocess=ImageProcessor.preprocess_for_tesseract,
                )
                self.addCleanup(pipeline.close)
                pipeline.configure(
                    replace(pipeline.settings, ocr_engine=engine_name, dpi_scale=1.0)
                )
                pipeline.start()
                with patch.dict("sys.modules", self.native_modules()):
                    pipeline.run()
                errors.assert_not_called()
                frame, files = seen[0]
                self.assertIsInstance(frame, Image.Image)
                self.assertEqual(frame.size, size)
                self.assertEqual(files, [])
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_pipeline_stops_after_one_capture_permission_failure(self):
        capture = Mock()
        capture.capture_frame.side_effect = ScreenCapturePermissionError(
            "Screen Recording unavailable"
        )
        errors = []

        def on_error(message):
            errors.append(message)
            if len(errors) == 2:
                pipeline.stop()  # Bound a broken retry loop so the regression cannot hang.

        pipeline = Pipeline(
            capture_factory=lambda name: capture,
            publisher=Mock(),
            image_path="unused",
            ocr_factory=Mock,
            on_translation=Mock(),
            on_error=on_error,
        )
        self.addCleanup(pipeline.close)
        pipeline.start()
        pipeline.run()
        self.assertEqual(errors, ["Screen Recording unavailable"])
        self.assertEqual(capture.capture_frame.call_count, 1)
        capture.close.assert_called_once()


class MacOSWindowCaptureTests(unittest.TestCase):
    def native_modules(self, *, windows=(7,), display_origin=(100, 50)):
        data = io.BytesIO()
        Image.new("RGB", (80, 40), "white").save(data, format="PNG")
        bitmap = Mock()
        bitmap.representationUsingType_properties_.return_value = data.getvalue()
        appkit = Mock(NSBitmapImageFileTypePNG=4)
        appkit.NSBitmapImageRep.alloc.return_value.initWithCGImage_.return_value = bitmap
        quartz = SimpleNamespace(
            CGPreflightScreenCaptureAccess=Mock(return_value=True),
            CGRequestScreenCaptureAccess=Mock(),
            CGRectMake=lambda x, y, width, height: ((x, y), (width, height)),
            CGPointMake=lambda x, y: (x, y),
            CGRectContainsPoint=lambda frame, point: True,
        )
        display = Mock()
        display.frame.return_value = SimpleNamespace(
            origin=SimpleNamespace(x=display_origin[0], y=display_origin[1])
        )
        sc_windows = [Mock(windowID=Mock(return_value=wid)) for wid in windows]
        content = Mock()
        content.windows.return_value = sc_windows
        content.displays.return_value = [display]
        shareable = Mock()
        shareable.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_.side_effect = (  # noqa: E501
            lambda desktop, on_screen, callback: callback(content, None)
        )
        content_filter = Mock()
        content_filter.pointPixelScale.return_value = 2.0
        sc_filter = Mock()
        sc_filter.alloc.return_value.initWithDisplay_includingWindows_.return_value = content_filter
        config = Mock()
        sc_config = Mock()
        sc_config.alloc.return_value.init.return_value = config
        manager = Mock()
        manager.captureImageWithFilter_configuration_completionHandler_.side_effect = (
            lambda flt, cfg, callback: callback(object(), None)
        )
        sck = SimpleNamespace(
            SCScreenshotManager=manager,
            SCShareableContent=shareable,
            SCContentFilter=sc_filter,
            SCStreamConfiguration=sc_config,
            SCStreamErrorUserDeclined=-3801,
        )
        modules = {
            "Quartz": quartz,
            "ScreenCaptureKit": sck,
            "AppKit": appkit,
            "objc": SimpleNamespace(autorelease_pool=nullcontext),
        }
        return modules, SimpleNamespace(
            manager=manager,
            shareable=shareable,
            sc_filter=sc_filter,
            config=config,
            display=display,
            sc_windows=sc_windows,
        )

    def test_selected_window_captures_only_that_window_in_display_coordinates(self):
        modules, native = self.native_modules(windows=(3, 7))
        engine = MacOSScreenshot()
        engine.set_target_window(7)
        with patch.dict("sys.modules", modules):
            for _ in range(2):
                image = engine.capture_frame(QRect(140, 90, 40, 20), "unused", 2)
                self.assertEqual(image.size, (80, 40))
        native.sc_filter.alloc.return_value.initWithDisplay_includingWindows_.assert_called_once_with(
            native.display, [native.sc_windows[1]]
        )
        native.config.setSourceRect_.assert_called_with(((40, 40), (40, 20)))
        native.config.setWidth_.assert_called_with(80)
        native.config.setHeight_.assert_called_with(40)
        native.manager.captureImageInRect_completionHandler_.assert_not_called()
        self.assertEqual(
            native.manager.captureImageWithFilter_configuration_completionHandler_.call_count, 2
        )
        # The window lookup is cached between frames.
        self.assertEqual(
            native.shareable.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_.call_count,  # noqa: E501
            1,
        )

    def test_closed_window_is_a_fatal_capture_error(self):
        modules, native = self.native_modules(windows=(3,))
        engine = MacOSScreenshot()
        engine.set_target_window(7)
        with patch.dict("sys.modules", modules):
            with self.assertRaises(ScreenCaptureError):
                engine.capture_frame(QRect(0, 0, 40, 20), "unused")
        native.manager.captureImageWithFilter_configuration_completionHandler_.assert_not_called()

    def test_clearing_the_window_returns_to_whole_screen_capture(self):
        modules, native = self.native_modules()
        native.manager.captureImageInRect_completionHandler_.side_effect = lambda rect, callback: (
            callback(object(), None)
        )
        engine = MacOSScreenshot()
        engine.set_target_window(7)
        engine.set_target_window(None)
        with patch.dict("sys.modules", modules):
            self.assertIsNotNone(engine.capture_frame(QRect(0, 0, 40, 20), "unused"))
        native.manager.captureImageInRect_completionHandler_.assert_called_once()
        native.manager.captureImageWithFilter_configuration_completionHandler_.assert_not_called()

    def test_list_windows_skips_own_process_overlays_and_tiny_windows(self):
        import os

        from usta.core.screenshot.macos_screenshot import list_windows

        def info(number, owner, layer=0, pid=1, name="", width=800, height=600):
            return {
                "kCGWindowNumber": number,
                "kCGWindowOwnerName": owner,
                "kCGWindowLayer": layer,
                "kCGWindowOwnerPID": pid,
                "kCGWindowName": name,
                "kCGWindowBounds": {"Width": width, "Height": height},
            }

        quartz = SimpleNamespace(
            kCGWindowListOptionOnScreenOnly=1,
            kCGWindowListExcludeDesktopElements=16,
            kCGNullWindowID=0,
            CGWindowListCopyWindowInfo=Mock(
                return_value=[
                    info(1, "Game", name="Level 1"),
                    info(2, "USTA", pid=os.getpid()),
                    info(3, "Menubar", layer=25),
                    info(4, "Dock"),
                    info(5, "Tiny", width=10),
                    info(6, "Video"),
                ]
            ),
        )
        with patch.dict("sys.modules", {"Quartz": quartz}):
            windows = list_windows()
        self.assertEqual([w.window_id for w in windows], [1, 6])
        self.assertEqual(windows[0].label, "Game — Level 1  (800×600)")
        self.assertEqual(windows[1].label, "Video  (800×600)")

    def test_pipeline_applies_selected_window_to_capture_engine(self):
        capture = Mock()
        capture.capture_frame.return_value = False
        pipeline = Pipeline(
            capture_factory=lambda name: capture,
            publisher=Mock(),
            image_path="unused",
            ocr_factory=Mock,
            on_translation=Mock(),
            on_error=Mock(),
        )
        self.addCleanup(pipeline.close)
        pipeline.configure(replace(pipeline.settings, capture_window_id=42))
        capture.capture_frame.side_effect = lambda *args: pipeline.stop() or False
        pipeline.start()
        pipeline.run()
        capture.set_target_window.assert_called_with(42)
