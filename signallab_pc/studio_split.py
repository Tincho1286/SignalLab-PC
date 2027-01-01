"""Show two existing documents in the same window with one active command target."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMenu, QSplitter, QToolButton, QVBoxLayout, QWidget
from shiboken6 import isValid

from .design import icon


class DocumentSplit(QSplitter):
    def __init__(self, window):
        super().__init__(Qt.Orientation.Horizontal)
        self.owner = window
        self.pinned = None
        self.setChildrenCollapsible(False)
        self.setHandleWidth(8)
        self.addWidget(window.stack)
        self.secondary = QWidget()
        layout = QVBoxLayout(self.secondary)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        row = QHBoxLayout()
        self.activate_button = QToolButton()
        self.activate_button.clicked.connect(self.activate_secondary)
        row.addWidget(self.activate_button, 1)
        close = QToolButton()
        close.setText('Cerrar división')
        close.clicked.connect(self.clear)
        row.addWidget(close)
        layout.addLayout(row)
        self.addWidget(self.secondary)
        self.secondary.hide()
        self.button = QToolButton()
        self.button.setIcon(icon('split'))
        self.button.setAccessibleName('Dividir documentos')
        self.button.setToolTip('Mostrar dos documentos abiertos lado a lado')
        self.button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu = QMenu(self.button)
        self.menu.aboutToShow.connect(self.populate)
        self.button.setMenu(self.menu)
        window.document_strip.layout().insertWidget(1, self.button)

    def populate(self):
        self.menu.clear()
        tabs = self.owner.documents
        for index in range(tabs.count()):
            key = tabs.tabData(index)
            if index == tabs.currentIndex() or key not in self.owner.views:
                continue
            label = tabs.tabToolTip(index) or tabs.tabText(index)
            action = self.menu.addAction(label.replace('&', '&&'))
            action.setCheckable(True)
            action.setChecked(key == self.pinned)
            action.triggered.connect(lambda checked, target=key: self.pin(target) if checked else self.clear())
        if self.pinned is not None:
            self.menu.addSeparator()
            self.menu.addAction('Cerrar división', self.clear)
        elif not self.menu.actions():
            self.menu.addAction('Abrí otra herramienta para dividir la vista').setEnabled(False)

    def pin(self, key):
        window = self.owner
        index = window._document_index(key)
        if index < 0 or key not in window.views or index == window.documents.currentIndex():
            return
        self.clear()
        view = window.views[key]
        window.stack.removeWidget(view)
        self.pinned = key
        self.secondary.layout().addWidget(view)
        self.activate_button.setText('Activar · ' + window.documents.tabText(index))
        self.activate_button.setToolTip(window.documents.tabToolTip(index))
        self.secondary.show()
        view.show()
        self.setSizes([1, 1])

    def clear(self):
        if self.pinned is None:
            return
        view = self.owner.views[self.pinned]
        self.pinned = None
        self.secondary.hide()
        self.owner.stack.addWidget(view)

    def activate_secondary(self):
        if self.pinned is not None:
            self.owner.document_strip.select(self.pinned)

    def activate_focused(self):
        focus = QApplication.focusWidget()
        if self.pinned is not None and focus and self.owner.views[self.pinned].isAncestorOf(focus):
            self.activate_secondary()
            if isValid(focus):
                focus.setFocus()

    def activate(self, key, view):
        window = self.owner
        if key == self.pinned:
            previous = next((route for route, page in window.views.items()
                             if page is window.stack.currentWidget()), None)
            sizes = self.sizes()
            self.clear()
            window.stack.setCurrentWidget(view)
            if previous is not None:
                self.pin(previous)
                self.setSizes(sizes)
        else:
            window.stack.setCurrentWidget(view)

    def snapshot(self):
        if self.pinned is not None:
            return {'key': self.pinned, 'sizes': self.sizes()}

    def restore(self, state):
        self.clear()
        if state is None:
            return True
        if not isinstance(state, dict):
            return False
        key = state.get('key')
        sizes = state.get('sizes')
        if not isinstance(key, tuple) or not self.owner.views:
            return False
        if key not in self.owner.views:
            return False
        self.pin(key)
        if self.pinned and isinstance(sizes, list) and len(sizes) == 2:
            if all(isinstance(size, int) and 0 < size < 100000 for size in sizes):
                self.setSizes(sizes)
        return self.pinned is not None
