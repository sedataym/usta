import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image
from PySide6.QtCore import QRect

from usta.core.screenshot.macos_screenshot import MacOSScreenshot
from usta.core.screenshot.portal_screenshot import PortalScreenshot
from usta.core.screenshot.screenshot_factory import ScreenshotFactory


class ScreenshotContracts(unittest.TestCase):
    def test_linux_unavailable_portal_is_not_replaced_by_spectacle(self):
        with (
            patch("platform.system", return_value="Linux"),
            patch.object(PortalScreenshot, "is_available", return_value=False),
        ):
            engine = ScreenshotFactory.get_engine("Portal")
        self.addCleanup(engine._loop.close)
        self.assertIsInstance(engine, PortalScreenshot)

    def test_linux_uses_spectacle_only_when_selected(self):
        from usta.core.screenshot.spectacle_screenshot import SpectacleScreenshot

        with patch("platform.system", return_value="Linux"):
            self.assertIsInstance(ScreenshotFactory.get_engine("Spectacle"), SpectacleScreenshot)

    def test_portal_failure_is_fatal_and_releases_the_session(self):
        from usta.core.exceptions import PortalCaptureError

        engine = PortalScreenshot()
        self.addCleanup(engine._loop.close)
        failure = RuntimeError("PyGObject/GStreamer Python module was not found.")
        with (
            patch.object(engine, "_ensure_dependencies", side_effect=failure),
            patch.object(engine, "close") as close,
        ):
            with self.assertRaises(PortalCaptureError) as raised:
                engine.capture_frame(QRect(0, 0, 100, 50), "unused")
        self.assertIn("PyGObject/GStreamer Python module was not found.", str(raised.exception))
        close.assert_called_once()

    def test_spectacle_hands_over_the_path_of_the_written_region(self):
        from usta.core.screenshot.spectacle_screenshot import SpectacleScreenshot

        with tempfile.TemporaryDirectory() as directory:
            full, region = (str(Path(directory) / name) for name in ("full.png", "region.png"))
            engine = SpectacleScreenshot(full)

            def spectacle(command, **kwargs):
                Image.new("RGB", (200, 100), "white").save(command[-1])

            with patch("usta.core.screenshot.spectacle_screenshot.subprocess.run", spectacle):
                self.assertEqual(engine.capture_frame(QRect(10, 10, 40, 20), region, 2), region)
            with Image.open(region) as image:
                self.assertEqual(image.size, (80, 40))

    def test_spectacle_failure_returns_no_frame(self):
        from usta.core.screenshot.spectacle_screenshot import SpectacleScreenshot

        with (
            tempfile.TemporaryDirectory() as directory,
            patch("usta.core.screenshot.spectacle_screenshot.subprocess.run"),
        ):
            engine = SpectacleScreenshot(str(Path(directory) / "full.png"))
            self.assertIsNone(engine.capture_frame(QRect(0, 0, 40, 20), "unused"))

    def _started_portal(self, sample):
        engine = PortalScreenshot()
        self.addCleanup(engine._loop.close)
        engine._started = True
        engine._appsink = Mock(emit=Mock(return_value=sample))
        module = "usta.core.screenshot.portal_screenshot"
        for target, value in (
            ("Gst", SimpleNamespace(SECOND=1, MapFlags=SimpleNamespace(READ=1))),
            ("GstVideo", None),
        ):
            patcher = patch(f"{module}.{target}", value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(engine, "_ensure_dependencies")
        patcher.start()
        self.addCleanup(patcher.stop)
        # Nothing to release; keep garbage collection away from the fake Gst module.
        engine.close = Mock()
        return engine

    def _portal_sample(self):
        """A 100x50 stream frame: left half red, right half blue."""
        pixels = (b"\xff\x00\x00" * 50 + b"\x00\x00\xff" * 50) * 50
        values = {"width": 100, "height": 50, "format": "RGB"}
        sample = Mock()
        sample.get_caps.return_value.get_structure.return_value.get_value = values.get
        sample.get_buffer.return_value.map.return_value = (True, SimpleNamespace(data=pixels))
        return sample

    def test_portal_returns_the_region_in_memory_without_writing_files(self):
        engine = self._started_portal(self._portal_sample())
        with patch.object(Image.Image, "save", side_effect=AssertionError("frame written")):
            frame = engine.capture_frame(QRect(20, 5, 10, 10), "unused", 2)
        self.assertIsInstance(frame, Image.Image)
        self.assertEqual(frame.size, (20, 20))
        self.assertEqual(frame.getpixel((0, 0)), (255, 0, 0))
        self.assertEqual(frame.getpixel((19, 0)), (0, 0, 255))

    def test_portal_returns_no_frame_without_a_sample_or_outside_the_stream(self):
        self.assertIsNone(self._started_portal(None).capture_frame(QRect(0, 0, 10, 10), "unused"))
        engine = self._started_portal(self._portal_sample())
        self.assertIsNone(engine.capture_frame(QRect(500, 0, 10, 10), "unused"))

    def test_macos_uses_native_capture_regardless_of_saved_linux_engine(self):
        with (
            patch("platform.system", return_value="Darwin"),
            patch.object(MacOSScreenshot, "is_available", return_value=True),
        ):
            self.assertIsInstance(ScreenshotFactory.get_engine("Portal"), MacOSScreenshot)

    def test_portal_cancel_propagates_and_closes_resources(self):
        from usta.core.exceptions import PortalCanceledError

        engine = PortalScreenshot()
        self.addCleanup(engine._loop.close)
        with (
            patch.object(engine, "_ensure_dependencies", side_effect=PortalCanceledError()),
            patch.object(engine, "close") as close,
        ):
            with self.assertRaises(PortalCanceledError):
                engine.capture_frame(QRect(0, 0, 100, 50), "/tmp/not-written")
            close.assert_called_once()

    def _portal_with_prompt_log(self):
        engine = PortalScreenshot()
        self.addCleanup(engine._loop.close)
        prompts = []
        engine.set_permission_prompt_handler(prompts.append)
        return engine, prompts

    def test_portal_reports_permission_prompt_only_around_session_start(self):
        engine, prompts = self._portal_with_prompt_log()

        async def start_session():
            self.assertEqual(prompts, [True])  # windows are lowered before the dialog

        with (
            patch.object(engine, "_ensure_dependencies"),
            patch.object(engine, "_start_portal_session", side_effect=start_session),
            patch.object(engine, "_start_gstreamer_pipeline"),
            patch.object(engine, "_capture_current_frame", return_value=True),
        ):
            engine.capture_frame(QRect(0, 0, 100, 50), "/tmp/not-written")
            engine.capture_frame(QRect(0, 0, 100, 50), "/tmp/not-written")
        self.assertEqual(prompts, [True, False])

    def test_portal_releases_permission_prompt_when_user_cancels(self):
        from usta.core.exceptions import PortalCanceledError

        engine, prompts = self._portal_with_prompt_log()
        with (
            patch.object(engine, "_ensure_dependencies"),
            patch.object(
                engine, "_start_portal_session", new=AsyncMock(side_effect=PortalCanceledError())
            ),
            patch.object(engine, "close"),
        ):
            with self.assertRaises(PortalCanceledError):
                engine.capture_frame(QRect(0, 0, 100, 50), "/tmp/not-written")
        self.assertEqual(prompts, [True, False])
