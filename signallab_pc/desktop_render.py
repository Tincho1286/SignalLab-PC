"""Prepare desktop forms before their first visible presentation."""

from functools import wraps

from PySide6.QtCore import QEventLoop, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication


def document_transition(method):
    """Present a complete document, not intermediate geometry or selectors."""
    @wraps(method)
    def present(window, *args, **kwargs):
        enabled = window.updatesEnabled()
        if enabled:
            window.setUpdatesEnabled(False)
        try:
            return method(window, *args, **kwargs)
        finally:
            if enabled:
                window.setUpdatesEnabled(True)
    return present


class VisualPreparation:
    """Lay out and paint cached pages using the real desktop's geometry.

    Qt defers show/resize/polish work until a widget first becomes visible.
    Show the main window off-screen during preparation, keeping the splash
    as the only user-visible window. Render into an ephemeral image rather
    than creating or storing a second set of widgets or figure windows.
    """
    def __init__(self, window):
        self.window = window
        self.original = window.stack.currentWidget()
        self.image = QImage()

    def __enter__(self):
        self.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.window.show()
        self.settle()
        return self

    @staticmethod
    def settle():
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def prepare(self, view, *, page=None, document=None):
        if document is not None:
            document.stack.setCurrentWidget(page)
            document.stack.updateGeometry()
        self.window.stack.setCurrentWidget(view)
        view.ensurePolished()
        self.settle()
        # Rendering forces the initial Qt paint of the same visible control
        # tree, including the compact/wide workspace and expression previews.
        size = view.size()
        ratio = view.devicePixelRatioF()
        width, height = max(1, round(size.width()*ratio)), max(1, round(size.height()*ratio))
        if self.image.width() != width or self.image.height() != height:
            self.image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
            self.image.setDevicePixelRatio(ratio)
        self.image.fill(Qt.GlobalColor.transparent)
        view.render(self.image)

    def __exit__(self, *_):
        self.window.stack.setCurrentWidget(self.original)
        self.window.hide()
        self.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
        self.image = QImage()
