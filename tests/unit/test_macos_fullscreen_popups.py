import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QWidget

from usta.ui.platform.macos.fullscreen_popups import MacOSFullscreenPopups
from usta.ui.platform.macos.overlay import MacOSOverlayRules


class MacOSFullscreenPopupsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = Mock()
        self.window.styleMask.return_value = 1
        self.window.level.return_value = 0
        self.window.isKindOfClass_.return_value = True
        view = Mock()
        view.window.return_value = self.window
        appkit = SimpleNamespace(
            NSPanel=object(),
            NSWindowStyleMaskNonactivatingPanel=128,
            NSWindowCollectionBehaviorCanJoinAllSpaces=1,
            NSWindowCollectionBehaviorFullScreenAuxiliary=256,
            NSWindowCollectionBehaviorCanJoinAllApplications=1 << 18,
            NSStatusWindowLevel=25,
            NSPopUpMenuWindowLevel=101,
        )
        objc = SimpleNamespace(objc_object=Mock(return_value=view))
        patcher = patch.dict("sys.modules", {"AppKit": appkit, "objc": objc})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.popups = MacOSFullscreenPopups(self.app)
        self.addCleanup(self.popups.close)

    def show(self, widget):
        self.addCleanup(widget.deleteLater)
        widget.show()
        self.addCleanup(widget.close)

    def test_dialog_becomes_nonactivating_fullscreen_panel_above_control_panel(self):
        dialog = QDialog()
        self.show(dialog)
        self.assertTrue(dialog.testAttribute(Qt.WA_ShowWithoutActivating))
        self.window.setStyleMask_.assert_called_with(1 | 128)
        self.window.setCollectionBehavior_.assert_called_with(1 | 256 | (1 << 18))
        self.window.setLevel_.assert_called_with(25)
        self.window.setHidesOnDeactivate_.assert_called_with(False)

    def test_combo_popup_gets_popup_menu_level(self):
        host = QWidget()
        combo = QComboBox(host)
        combo.addItems(["a", "b"])
        self.show(host)
        combo.showPopup()
        self.addCleanup(combo.hidePopup)
        self.assertTrue(combo.view().window().testAttribute(Qt.WA_ShowWithoutActivating))
        self.window.setLevel_.assert_called_with(101)

    def test_plain_windows_and_panels_with_own_rules_are_left_alone(self):
        self.show(QWidget())
        panel = QWidget()
        panel.setWindowFlags(Qt.Tool)
        MacOSOverlayRules(panel)
        self.show(panel)
        self.window.setCollectionBehavior_.assert_not_called()
        self.assertFalse(panel.testAttribute(Qt.WA_ShowWithoutActivating))

    def test_close_stops_filtering(self):
        self.popups.close()
        self.show(QDialog())
        self.window.setCollectionBehavior_.assert_not_called()
