from __future__ import annotations

import logging
import sys
import threading
from typing import Callable

try:
    from pynput import keyboard
except ImportError:  # pragma: no cover - depends on optional runtime dependency
    keyboard = None

logger = logging.getLogger(__name__)
_permission_warning_emitted = False


class GlobalHotkey:
    """Small wrapper around pynput's global hotkey listener."""

    READY_TIMEOUT_SECONDS = 2.0

    def __init__(self, hotkey: str, callback: Callable[[], None]):
        self.hotkey = hotkey
        self.callback = callback
        self._listener = None
        self._hotkey = None
        self._hotkey_keys = frozenset()
        self._is_pressed = False

    def _on_activate(self):
        if self._is_pressed:
            return

        self._is_pressed = True
        self.callback()

    def _on_press(self, key):
        self._hotkey.press(self._listener.canonical(key))

    def _on_release(self, key):
        canonical_key = self._listener.canonical(key)
        self._hotkey.release(canonical_key)
        if canonical_key in self._hotkey_keys:
            self._is_pressed = False

    def start(self) -> bool:
        global _permission_warning_emitted
        if keyboard is None:
            logger.warning("Global hotkey support is unavailable because pynput is not installed.")
            return False

        if self._listener is not None:
            return True

        try:
            hotkey_keys = keyboard.HotKey.parse(self.hotkey)
            self._hotkey_keys = frozenset(hotkey_keys)
            self._hotkey = keyboard.HotKey(hotkey_keys, self._on_activate)
            listener_type = keyboard.Listener
            if sys.platform == "darwin":
                from usta.core.platform.macos.hotkey_listener import (
                    MainThreadLayoutListener,
                    has_accessibility_permission,
                )

                if not has_accessibility_permission():
                    if not _permission_warning_emitted:
                        logger.warning(
                            "macOS Accessibility permission is missing; global shortcuts may be "
                            "unavailable. Open System Settings > Privacy & Security > Accessibility, "
                            "allow the app/terminal running USTA, then restart USTA. Python: %s",
                            sys.executable,
                        )
                        _permission_warning_emitted = True
                else:
                    _permission_warning_emitted = False
                listener_type = MainThreadLayoutListener
            self._listener = listener_type(
                on_press=self._on_press,
                on_release=self._on_release,
            )
            self._listener.start()
            if sys.platform != "darwin":
                self._wait_until_ready()
        except Exception:
            logger.exception("Failed to start global hotkey listener for %s", self.hotkey)
            self._listener = None
            self._hotkey = None
            self._hotkey_keys = frozenset()
            self._is_pressed = False
            return False

        return True

    def _wait_until_ready(self):
        """Block until the listener thread has set up its backend.

        pynput's X11 stop() is meant to wait for this itself, but its check
        (hasattr(self, "_context")) is always true on Python 3.14, where
        threading.Thread has a `_context` attribute. Stopping a listener that has
        not finished starting then fails with "no attribute '_display_record'",
        e.g. when the default hotkey is replaced right after startup.
        pynput's wait() has no timeout and never returns if the listener dies
        while starting, so wait on a helper thread.
        """
        waiter = threading.Thread(target=self._listener.wait, name="usta-hotkey-ready", daemon=True)
        waiter.start()
        waiter.join(self.READY_TIMEOUT_SECONDS)
        if waiter.is_alive():
            logger.warning(
                "Global hotkey listener for %s did not become ready within %.1f s",
                self.hotkey,
                self.READY_TIMEOUT_SECONDS,
            )

    def stop(self):
        if self._listener is None:
            return

        try:
            self._listener.stop()
        except Exception:
            logger.exception("Failed to stop global hotkey listener for %s", self.hotkey)
        finally:
            self._listener = None
            self._hotkey = None
            self._hotkey_keys = frozenset()
            self._is_pressed = False
