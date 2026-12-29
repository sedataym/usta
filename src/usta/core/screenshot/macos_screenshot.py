"""Capture inside USTA's process so screen access belongs to the application."""

import io
import math
import os
import sys
import threading
from dataclasses import dataclass

from PIL import Image
from PySide6.QtCore import QRect

from usta.core.exceptions import ScreenCaptureError, ScreenCapturePermissionError
from usta.core.screenshot.base_screenshot import BaseScreenshot

_PERMISSION_MESSAGE = (
    "Screen Recording access is unavailable. Enable USTA in System Settings > "
    "Privacy & Security > Screen & System Audio Recording, then quit and reopen USTA."
)
_WINDOW_GONE_MESSAGE = "The selected window is no longer available; stop and pick it again."
_IGNORED_OWNERS = {"Window Server", "Dock", "Control Center", "Notification Center"}
_MIN_WINDOW_SIDE = 40


@dataclass(frozen=True)
class WindowInfo:
    window_id: int
    owner: str
    title: str
    width: int = 0
    height: int = 0

    @property
    def label(self) -> str:
        name = f"{self.owner} — {self.title}" if self.title else self.owner
        return f"{name}  ({self.width}×{self.height})"


def list_windows() -> list[WindowInfo]:
    """Return normal on-screen windows of other applications, front to back."""
    import Quartz

    options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    infos = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or []
    own_pid = os.getpid()
    windows = []
    for info in infos:
        if info.get("kCGWindowLayer", 0) != 0:
            continue
        if info.get("kCGWindowOwnerPID") == own_pid:
            continue
        owner = str(info.get("kCGWindowOwnerName") or "")
        if not owner or owner in _IGNORED_OWNERS:
            continue
        bounds = info.get("kCGWindowBounds") or {}
        if bounds.get("Width", 0) < _MIN_WINDOW_SIDE or bounds.get("Height", 0) < _MIN_WINDOW_SIDE:
            continue
        windows.append(
            WindowInfo(
                int(info["kCGWindowNumber"]),
                owner,
                str(info.get("kCGWindowName") or ""),
                int(bounds.get("Width", 0)),
                int(bounds.get("Height", 0)),
            )
        )
    return windows


class MacOSScreenshot(BaseScreenshot):
    CAPTURE_TIMEOUT_SECONDS = 5

    def __init__(self):
        self._permission_requested = False
        self._window_id = None
        # (filter, display origin) for the selected window, rebuilt when it disappears.
        self._window_target = None

    @staticmethod
    def is_available() -> bool:
        return sys.platform == "darwin"

    def set_target_window(self, window_id):
        window_id = int(window_id) if window_id else None
        if window_id != self._window_id:
            self._window_id = window_id
            self._window_target = None

    def _ensure_access(self):
        import Quartz

        if not Quartz.CGPreflightScreenCaptureAccess():
            if not self._permission_requested:
                self._permission_requested = True
                Quartz.CGRequestScreenCaptureAccess()
            if not Quartz.CGPreflightScreenCaptureAccess():
                raise ScreenCapturePermissionError(_PERMISSION_MESSAGE)

    def _wait(self, start):
        """Run a ScreenCaptureKit call and block until its completion handler fires."""
        done = threading.Event()
        result = {}

        def finish(**values):
            result.update(values)
            done.set()

        start(finish)
        if not done.wait(self.CAPTURE_TIMEOUT_SECONDS):
            raise ScreenCaptureError("macOS screen capture timed out; stop and try again.")
        if "error" in result:
            raise result["error"]
        return result.get("value")

    @staticmethod
    def _native_error(error):
        import ScreenCaptureKit

        if error.code() == ScreenCaptureKit.SCStreamErrorUserDeclined:
            return ScreenCapturePermissionError(_PERMISSION_MESSAGE)
        return ScreenCaptureError(str(error.localizedDescription()))

    def _image_handler(self, finish):
        import AppKit
        import objc

        def completed(image, error):
            try:
                if error is not None:
                    raise self._native_error(error)
                if image is None:
                    raise ScreenCaptureError("macOS returned no screen image.")
                with objc.autorelease_pool():
                    bitmap = AppKit.NSBitmapImageRep.alloc().initWithCGImage_(image)
                    png = bitmap.representationUsingType_properties_(
                        AppKit.NSBitmapImageFileTypePNG, {}
                    )
                    if png is None:
                        raise ScreenCaptureError("macOS could not encode the captured image.")
                    with Image.open(io.BytesIO(bytes(png))) as frame:
                        finish(value=frame.convert("RGB"))
            except Exception as exc:
                finish(error=exc)

        return completed

    def _resolve_window_target(self, rect):
        import Quartz
        import ScreenCaptureKit

        def start(finish):
            def completed(content, error):
                if error is not None:
                    finish(error=self._native_error(error))
                else:
                    finish(value=content)

            ScreenCaptureKit.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(  # noqa: E501
                True, False, completed
            )

        content = self._wait(start)
        window = next((w for w in content.windows() or [] if w.windowID() == self._window_id), None)
        if window is None:
            raise ScreenCaptureError(_WINDOW_GONE_MESSAGE)
        displays = list(content.displays() or [])
        if not displays:
            raise ScreenCaptureError("macOS reported no display to capture.")
        center = Quartz.CGPointMake(rect.x() + rect.width() / 2, rect.y() + rect.height() / 2)
        display = next(
            (d for d in displays if Quartz.CGRectContainsPoint(d.frame(), center)), displays[0]
        )
        content_filter = ScreenCaptureKit.SCContentFilter.alloc().initWithDisplay_includingWindows_(
            display, [window]
        )
        origin = display.frame().origin
        return content_filter, (origin.x, origin.y)

    def _capture_window_region(self, rect):
        import Quartz
        import ScreenCaptureKit

        manager = ScreenCaptureKit.SCScreenshotManager
        if not hasattr(manager, "captureImageWithFilter_configuration_completionHandler_"):
            raise ScreenCaptureError("Window capture requires macOS 14 or newer.")
        if self._window_target is None:
            self._window_target = self._resolve_window_target(rect)
        content_filter, (origin_x, origin_y) = self._window_target
        scale = 2.0
        if hasattr(content_filter, "pointPixelScale"):
            scale = float(content_filter.pointPixelScale()) or scale
        config = ScreenCaptureKit.SCStreamConfiguration.alloc().init()
        config.setSourceRect_(
            Quartz.CGRectMake(rect.x() - origin_x, rect.y() - origin_y, rect.width(), rect.height())
        )
        config.setWidth_(max(1, round(rect.width() * scale)))
        config.setHeight_(max(1, round(rect.height() * scale)))
        config.setShowsCursor_(False)
        try:
            return self._wait(
                lambda finish: manager.captureImageWithFilter_configuration_completionHandler_(
                    content_filter, config, self._image_handler(finish)
                )
            )
        except ScreenCapturePermissionError:
            raise
        except ScreenCaptureError:
            # The window may have closed or moved to another display; look it up again.
            self._window_target = None
            raise

    def _capture_region(self, rect):
        import Quartz
        import ScreenCaptureKit

        self._ensure_access()
        if self._window_id is not None:
            return self._capture_window_region(rect)

        manager = ScreenCaptureKit.SCScreenshotManager
        if not hasattr(manager, "captureImageInRect_completionHandler_"):
            raise ScreenCaptureError("Native region capture requires macOS 15.2 or newer.")
        return self._wait(
            lambda finish: manager.captureImageInRect_completionHandler_(
                Quartz.CGRectMake(rect.x(), rect.y(), rect.width(), rect.height()),
                self._image_handler(finish),
            )
        )

    def capture_frame(
        self, rect: QRect, image_path: str, dpi_scale: float = 1.0
    ) -> Image.Image | None:
        """Return the frame in memory; macOS temporary folders live on disk."""
        if (
            rect.width() <= 0
            or rect.height() <= 0
            or not math.isfinite(dpi_scale)
            or dpi_scale <= 0
        ):
            return None
        try:
            frame = self._capture_region(rect)
            size = (
                max(1, round(rect.width() * dpi_scale)),
                max(1, round(rect.height() * dpi_scale)),
            )
            if frame.size != size:
                frame = frame.resize(size, Image.Resampling.LANCZOS)
            return frame
        except ScreenCaptureError:
            raise
        except Exception as exc:
            raise ScreenCaptureError(f"macOS screen capture failed: {exc}") from exc
