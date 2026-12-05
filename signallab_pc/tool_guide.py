"""Short guidance for an input choice or a calculation convention."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel


class ToolGuide(QLabel):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setObjectName('muted')
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
