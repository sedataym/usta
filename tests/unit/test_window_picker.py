import unittest

from PySide6.QtWidgets import QApplication

from usta.core.screenshot.macos_screenshot import WindowInfo
from usta.ui.platform.macos.window_picker import ENTIRE_SCREEN, WindowPickerDialog


class WindowPickerDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_entire_screen_is_first_and_default(self):
        dialog = WindowPickerDialog([WindowInfo(9, "Game", "Level 1", 800, 600)])
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.list.count(), 2)
        self.assertEqual(dialog.selected_window_id(), ENTIRE_SCREEN)

    def test_selecting_a_window_returns_its_id(self):
        windows = [WindowInfo(9, "Game", "", 800, 600), WindowInfo(12, "Video", "", 640, 360)]
        dialog = WindowPickerDialog(windows)
        self.addCleanup(dialog.deleteLater)
        dialog.list.setCurrentRow(2)
        self.assertEqual(dialog.selected_window_id(), 12)
        self.assertEqual(dialog.list.item(2).text(), "Video  (640×360)")
