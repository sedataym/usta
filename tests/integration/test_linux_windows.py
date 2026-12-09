import sys
import unittest
from unittest import mock

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QApplication

from tests.native.test_macos_hotkey_actions import pump
from usta.ui.region_selection.core_sniper import OverlayWindow, SelectionManager


class LinuxWindowContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def make_control_panel(self, os_name):
        from contextlib import ExitStack

        from usta.ui.main_window import ControlPanel

        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch("usta.ui.main_window.OS", os_name))
        stack.enter_context(mock.patch("usta.ui.overlay_window.OS", os_name))
        stack.enter_context(mock.patch("usta.core.shortcut.GlobalHotkey.start", return_value=False))
        stack.enter_context(mock.patch.object(ControlPanel, "load_settings"))
        stack.enter_context(mock.patch.object(ControlPanel, "save_settings"))
        stack.enter_context(mock.patch.object(ControlPanel, "refresh_preset_list"))
        quit_app = stack.enter_context(mock.patch.object(QApplication, "quit"))
        worker = stack.enter_context(mock.patch("usta.ui.main_window.OCRWorker")).return_value
        worker.isRunning.return_value = False
        worker.capture_rect = QRect(10, 20, 200, 50)
        worker.dpi_scale = 1.0
        worker.set_rect.side_effect = lambda rect: setattr(worker, "capture_rect", QRect(rect))
        panel = ControlPanel()
        pump(150)  # Finish the normal startup overlay-position timer.

        def close():
            panel.request_quit()
            panel.overlay.deleteLater()
            panel.deleteLater()
            pump()

        self.addCleanup(close)
        return panel, quit_app

    def test_linux_visibility_action_preserves_topmost_and_decorations(self):
        panel, quit_app = self.make_control_panel("Linux")
        self.assertIsNone(panel._macos_hotkey_window)
        self.assertIsNone(panel.overlay._macos_rules)
        with (
            mock.patch.object(panel, "raise_") as raise_window,
            mock.patch.object(panel, "activateWindow") as activate,
        ):
            panel.hide_main_window()
            panel.show_main_window()
            self.assertTrue(panel.windowFlags() & Qt.WindowStaysOnTopHint)
            raise_window.assert_called_once()
            activate.assert_called_once()
        panel.hide_main_window()
        self.assertFalse(panel.isVisible())
        self.assertTrue(panel.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertFalse(panel.windowFlags() & Qt.FramelessWindowHint)
        quit_app.assert_not_called()

    def test_linux_main_window_reopens_where_it_was_hidden(self):
        # Qt < 6.10 on xcb lets the window manager re-place (e.g. centre) a window the
        # user dragged once it is hidden and shown again; the panel restores it itself.
        panel, _ = self.make_control_panel("Linux")
        panel.move(123, 145)
        pump()
        hidden_at = panel.pos()
        panel.hide_main_window()
        # QWidget.move() is a no-op here: Qt already believes the window is at the
        # dragged position. setFramePosition() always re-sends it to the window manager.
        with mock.patch.object(QWindow, "setFramePosition") as set_pos:
            panel.show_main_window()
        set_pos.assert_called_once_with(hidden_at)

    def test_linux_portal_prompt_temporarily_drops_keep_above(self):
        # The portal's "Screen Sharing Requested" dialog is an ordinary window and
        # cannot be parented to an XWayland window, so keep-above windows would cover it.
        panel, _ = self.make_control_panel("Linux")
        panel.show_main_window()
        panel.overlay.show()
        pump()
        windows = (panel, panel.overlay)

        panel.set_capture_permission_prompt(True)
        for window in windows:
            self.assertFalse(window.windowHandle().flags() & Qt.WindowStaysOnTopHint)
            self.assertTrue(window.isVisible())

        panel.set_capture_permission_prompt(False)
        for window in windows:
            self.assertTrue(window.windowHandle().flags() & Qt.WindowStaysOnTopHint)
            self.assertTrue(window.windowFlags() & Qt.WindowStaysOnTopHint)

    def test_linux_region_selector_keeps_x11_flags_without_native_imports(self):
        with (
            mock.patch("usta.ui.region_selection.core_sniper.OS", "Linux"),
            mock.patch.dict(sys.modules, {"usta.ui.platform.macos.hotkeys": None}),
        ):
            manager = SelectionManager()
            window = OverlayWindow(self.app.primaryScreen(), manager)
            self.assertTrue(window.windowFlags() & Qt.X11BypassWindowManagerHint)
            self.assertIsNone(window._macos_hotkey_window)
            window.deleteLater()
            pump()
