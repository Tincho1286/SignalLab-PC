"""Desktop document tabs with an overflow index, not microscopic tab captions."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QMenu, QSizePolicy, QTabBar, QToolButton, QWidget

from .design import icon


class DocumentTabs(QTabBar):
    def tabSizeHint(self, index):
        hint = super().tabSizeHint(index)
        return QSize(min(248, max(116, hint.width())), max(27, hint.height()))

    def minimumTabSizeHint(self, index):
        # Keep the tab caption readable and let Qt scroll the strip when it fills.
        return self.tabSizeHint(index)


class DocumentStrip(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('documentStrip')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 5, 0)
        row.setSpacing(3)
        self.tabs = DocumentTabs(self)
        self.tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row.addWidget(self.tabs, 1)
        self.new_document = QToolButton(self)
        self.new_document.setIcon(icon('new'))
        self.new_document.setAccessibleName('Abrir herramienta')
        self.new_document.setToolTip('Abrir herramienta o resultado · Ctrl+K')
        self.new_document.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        row.addWidget(self.new_document)
        self.index = QToolButton(self)
        self.index.setObjectName('documentIndex')
        self.index.setAccessibleName('Documentos abiertos')
        self.index.setToolTip('Ver y seleccionar todos los documentos abiertos')
        self.index.setIcon(icon('menu'))
        self.index.setIconSize(QSize(16, 16))
        self.index.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.index.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.index.setMenu(QMenu(self.index))
        self.index.menu().aboutToShow.connect(self.populate)
        row.addWidget(self.index)

    def populate(self):
        menu = self.index.menu()
        menu.clear()
        for i in range(self.tabs.count()):
            title = self.tabs.tabToolTip(i) or self.tabs.tabText(i)
            item = menu.addAction(title)
            item.setCheckable(True)
            item.setChecked(i == self.tabs.currentIndex())
            item.triggered.connect(lambda _checked=False, key=self.tabs.tabData(i): self.select(key))

    def select(self, key):
        for i in range(self.tabs.count()):
            if self.tabs.tabData(i) == key:
                self.tabs.setCurrentIndex(i)
                return
