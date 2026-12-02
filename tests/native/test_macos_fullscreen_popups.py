"""Popups and dialogs opened from the control panel must stay in a fullscreen Space."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox, QVBoxLayout, QWidget


def wait_for_events(milliseconds=30):
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


@unittest.skipUnless(
    os.environ.get("USTA_NATIVE_TESTS") == "1" and sys.platform == "darwin", "Requires macOS Cocoa"
)
class MacOSFullscreenPopupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import AppKit
        import objc

        cls.cocoa = AppKit
        cls.objc = objc
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def native(self, widget):
        return self.objc.objc_object(c_void_p=int(widget.winId())).window()

    def setUp(self):
        from usta.ui.platform.macos.fullscreen_popups import MacOSFullscreenPopups
        from usta.ui.platform.macos.hotkeys import MacOSHotkeyWindow

        self.popups = MacOSFullscreenPopups(self.app)
        # Mirror the control panel: a nonactivating Tool panel with its own rules.
        self.panel = QWidget()
        self.panel.setWindowFlags(Qt.Tool)
        self.panel.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
        self.panel.setAttribute(Qt.WA_ShowWithoutActivating, True)
        layout = QVBoxLayout(self.panel)
        self.combo = QComboBox()
        self.combo.addItems(["English", "Turkish", "German"])
        layout.addWidget(self.combo)
        self.panel.move(150, 150)
        self.panel_native = MacOSHotkeyWindow(self.panel)

    def tearDown(self):
        self.panel_native.stop()
        self.panel.close()
        self.panel.deleteLater()
        self.popups.close()
        wait_for_events()

    def test_combo_popup_and_message_box_open_inside_another_apps_fullscreen(self):
        # USTA is already running when the game goes fullscreen.
        self.panel_native.show(focus=False)
        wait_for_events(400)
        # The user then switches to the game, which leaves USTA inactive.
        self.cocoa.NSApp.deactivate()
        wait_for_events(300)
        helper = Path(__file__).parents[1] / "helpers" / "macos_fullscreen_host.py"
        with tempfile.TemporaryDirectory() as directory:
            state_file = Path(directory) / "state.json"
            exit_file = Path(directory) / "exit"
            process = subprocess.Popen(
                [sys.executable, str(helper), str(state_file), str(exit_file)]
            )
            try:

                def wait_for_fullscreen(expected):
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        wait_for_events(50)
                        if state_file.exists():
                            try:
                                state = json.loads(state_file.read_text())
                            except json.JSONDecodeError:
                                continue
                            if state["fullscreen"] == expected:
                                return
                        self.assertIsNone(process.poll(), "Fullscreen host exited unexpectedly")
                    self.fail("Native fullscreen transition did not complete")

                def assert_in_fullscreen_space(widget, name):
                    wait_for_events(400)
                    window = self.native(widget)
                    self.assertTrue(window.isVisible(), f"{name} is not visible")
                    self.assertTrue(window.isOnActiveSpace(), f"{name} left the fullscreen Space")
                    self.assertGreaterEqual(
                        window.level(), self.cocoa.NSStatusWindowLevel, f"{name} is below panel"
                    )
                    workspace = self.cocoa.NSWorkspace.sharedWorkspace()
                    self.assertEqual(
                        workspace.frontmostApplication().processIdentifier(),
                        process.pid,
                        f"{name} switched away from the fullscreen app",
                    )

                wait_for_fullscreen(True)
                wait_for_events(500)
                self.assertTrue(self.native(self.panel).isOnActiveSpace())
                workspace = self.cocoa.NSWorkspace.sharedWorkspace()
                self.assertEqual(workspace.frontmostApplication().processIdentifier(), process.pid)

                self.combo.showPopup()
                assert_in_fullscreen_space(self.combo.view().window(), "Combo popup")
                self.combo.hidePopup()

                box = QMessageBox(self.panel)
                box.setText("Preset saved")
                box.show()
                assert_in_fullscreen_space(box, "Message box")
                box.close()

                exit_file.touch()
                wait_for_fullscreen(False)
            finally:
                process.terminate()
                process.wait(timeout=5)
