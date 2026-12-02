"""Ask which window to capture before translation starts."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from usta.i18n import _

ENTIRE_SCREEN = 0


class WindowPickerDialog(QDialog):
    def __init__(self, windows, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("Capture Source"))
        # Same as the control panel: a Tool NSPanel that joins fullscreen Spaces
        # and sits at the status level, so it never opens beneath the panel.
        self.setWindowFlags((self.windowFlags() & ~Qt.WindowType_Mask) | Qt.Tool)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMinimumSize(420, 360)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(_("Choose what to capture:")))

        self.list = QListWidget()
        entire = QListWidgetItem(_("🖥 Entire Screen"))
        entire.setData(Qt.UserRole, ENTIRE_SCREEN)
        self.list.addItem(entire)
        for window in windows:
            item = QListWidgetItem(window.label)
            item.setData(Qt.UserRole, window.window_id)
            self.list.addItem(item)
        self.list.setAlternatingRowColors(True)
        # Translucent grey stripes read well in both light and dark appearance.
        self.list.setStyleSheet(
            "QListWidget { alternate-background-color: rgba(127, 127, 127, 0.14); }"
            "QListWidget::item { padding: 8px 6px;"
            " border-bottom: 1px solid rgba(127, 127, 127, 0.22); }"
            "QListWidget::item:selected { background-color: #1565C0; color: white; }"
        )
        self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _item: self.accept())
        layout.addWidget(self.list)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        start = buttons.button(QDialogButtonBox.Ok)
        start.setText(_("▶ Start"))
        start.setStyleSheet(
            "background-color: #2E7D32; color: white; font-weight: bold; padding: 6px 14px;"
        )
        buttons.button(QDialogButtonBox.Cancel).setStyleSheet(
            "background-color: #C62828; color: white; font-weight: bold; padding: 6px 14px;"
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_window_id(self):
        item = self.list.currentItem()
        return ENTIRE_SCREEN if item is None else int(item.data(Qt.UserRole))


def choose_capture_window(parent=None):
    """Return the chosen window id (0 = entire screen), or None when cancelled."""
    from usta.core.screenshot.macos_screenshot import list_windows

    try:
        windows = list_windows()
    except Exception:
        windows = []
    from usta.ui.platform.macos.hotkeys import MacOSHotkeyWindow

    dialog = WindowPickerDialog(windows, parent)
    native = MacOSHotkeyWindow(dialog)
    try:
        native.show()
        accepted = dialog.exec() == QDialog.Accepted
    finally:
        native.stop()
    return dialog.selected_window_id() if accepted else None
