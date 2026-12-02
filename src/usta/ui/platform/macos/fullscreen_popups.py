"""Keep popups and dialogs of USTA's panels inside another app's fullscreen Space.

The control panel is a nonactivating NSPanel, so it can sit in a fullscreen
Space without activating USTA. Combo box lists, message boxes and the colour
dialog are panels too, but without the nonactivating style: showing one
activates USTA and macOS switches back to USTA's desktop Space. This filter
gives every such top-level window the control panel's rules before it is
ordered on screen.
"""

import logging

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QWidget

from usta.ui.platform.macos.overlay import MacOSOverlayRules

logger = logging.getLogger(__name__)

_POPUP_TYPES = {Qt.Popup, Qt.ToolTip}
_PANEL_TYPES = {Qt.Dialog, Qt.Sheet, Qt.Tool, Qt.Drawer}


class MacOSFullscreenPopups(QObject):
    """Application-wide event filter; install once on macOS."""

    def __init__(self, app):
        super().__init__(app)
        self._app = app
        app.installEventFilter(self)

    def close(self):
        self._app.removeEventFilter(self)

    def eventFilter(self, watched, event):
        # Qt sends Show before the native window is ordered front.
        if event.type() == QEvent.Show and isinstance(watched, QWidget) and watched.isWindow():
            self._prepare(watched)
        return super().eventFilter(watched, event)

    def _prepare(self, widget):
        window_type = widget.windowType()
        is_popup = window_type in _POPUP_TYPES
        if not is_popup and window_type not in _PANEL_TYPES:
            return
        # The control panel, overlay and window picker keep their own rules.
        if widget.findChild(MacOSOverlayRules, options=Qt.FindDirectChildrenOnly) is not None:
            return
        # Without this, Qt activates USTA itself while showing the window.
        widget.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self._apply(widget, is_popup)
        if not is_popup:
            # Qt may reset the level while it finishes showing the dialog.
            QTimer.singleShot(0, lambda: self._apply(widget, False, focus=True))

    @staticmethod
    def _apply(widget, is_popup, focus=False):
        try:
            import AppKit
            import objc

            window = objc.objc_object(c_void_p=int(widget.winId())).window()
            if window is None:
                return
            if window.isKindOfClass_(AppKit.NSPanel):
                style = window.styleMask() | AppKit.NSWindowStyleMaskNonactivatingPanel
                if style != window.styleMask():
                    window.setStyleMask_(style)
            behavior = (
                AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
            )
            behavior |= getattr(AppKit, "NSWindowCollectionBehaviorCanJoinAllApplications", 0)
            window.setCollectionBehavior_(behavior)
            # Above the status-level control panel; popup menus already are.
            minimum = AppKit.NSPopUpMenuWindowLevel if is_popup else AppKit.NSStatusWindowLevel
            if window.level() < minimum:
                window.setLevel_(minimum)
            window.setHidesOnDeactivate_(False)
            if focus and widget.isVisible():
                # A nonactivating panel only gets keyboard input once it is key.
                window.makeKeyWindow()
        except RuntimeError:
            pass  # The widget was deleted before the deferred call ran.
        except Exception as ex:
            logger.error("Could not apply macOS fullscreen rules to %s: %s", widget, ex)
