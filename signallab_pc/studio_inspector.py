"""Inspect the active tool's guidance and provenance alongside the result."""
from PySide6.QtCore import Qt
from shiboken6 import isValid
from PySide6.QtWidgets import (
    QApplication, QDockWidget, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .guide_context import configured_guide, field_in_focus


class Inspector(QDockWidget):
    def __init__(self, window):
        super().__init__('Inspector', window)
        self.setObjectName('studioInspector')
        self.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        self.owner = window
        self.field = ''
        self.route = None
        self.result_id = None
        self.state = None
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(12, 10, 12, 12)
        self.body.setSpacing(8)
        self.title = self.add_text('sectionTitle')
        self.description = self.add_text('muted')
        self.field_title = self.add_text('sectionTitle')
        self.field_help = self.add_text('')
        self.copy_example = QPushButton('Copiar ejemplo')
        self.copy_example.clicked.connect(self.copy_current_example)
        self.body.addWidget(self.copy_example)
        self.result_title = self.add_text('sectionTitle')
        self.result = self.add_text('muted')
        self.origin = QPushButton('Ver resultado y origen')
        self.origin.clicked.connect(self.open_result)
        self.body.addWidget(self.origin)
        self.guide = QPushButton('Abrir guía completa')
        self.guide.clicked.connect(self.open_guide)
        self.body.addWidget(self.guide)
        self.body.addStretch()
        scroll.setWidget(content)
        self.setWidget(scroll)
        self.setMinimumWidth(230)
        window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self)
        self.hide()
        self.visibilityChanged.connect(self.refresh)
        QApplication.instance().focusChanged.connect(self.focus_changed)

    def add_text(self, name):
        label = QLabel()
        label.setObjectName(name)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.body.addWidget(label)
        return label

    def focus_changed(self, previous, focus):
        if focus is not None and self.owner.stack.isAncestorOf(focus):
            self.refresh()

    def refresh(self, *_):
        if not self.isVisible():
            return
        window = self.owner
        route = window.current_operation
        page = window.pages.get(route)
        if route != self.route:
            self.route, self.field = route, ''
        focus = QApplication.focusWidget()
        context = configured_guide(route, page, focus) if page and window.current_entry else None
        self.title.setText(context.label if context else window.title.text())
        description = window.current_entry['summary'] if window.current_entry else (
            'Abrí una herramienta para consultar sus parámetros y resultados.')
        self.description.setText(context.instructions if context else description)
        self.guide.setVisible(bool(window.current_entry))
        operation = context.operation if context else None
        self.example = operation.example if operation else ''
        self.copy_example.setVisible(bool(self.example))
        self.copy_example.setToolTip(self.example)
        if page and focus and page.isAncestorOf(focus):
            self.field = field_in_focus(page, focus, operation)
            details = dict(operation.field_rows()).get(self.field) if operation else None
            self.field_help.setText((details or focus.toolTip()) if self.field else '')
        self.field_title.setText(self.field)
        self.field_title.setVisible(bool(self.field))
        self.field_help.setVisible(bool(self.field_help.text() and self.field))
        self.refresh_result(page)

    def refresh_result(self, page):
        if page is not self.owner.pages.get(self.route):
            return
        panel = getattr(page, 'panel', page)
        state = getattr(page, 'result_state', None) or getattr(panel, 'result_state', None)
        if self.state is not state:
            if self.state is not None and isValid(self.state):
                self.state.status_changed.disconnect(self.result.setText)
            self.state = state
            if state is not None:
                state.status_changed.connect(self.result.setText)
        view = getattr(page, 'basic_result', None) or getattr(panel, 'view', None)
        self.result_id = next((key for key in getattr(view, 'result_ids', ()) if key), None)
        self.result_title.setText('Resultado')
        self.result_title.setVisible(page is not None)
        self.result.setText(state.text() if state is not None else '')
        self.result.setVisible(bool(self.result.text()))
        self.origin.setVisible(self.result_id is not None)

    def copy_current_example(self):
        if self.example:
            QApplication.clipboard().setText(self.example)
            self.owner.statusBar().showMessage('Ejemplo copiado al portapapeles.')

    def open_result(self):
        if self.result_id is not None:
            self.owner.focus_result(self.result_id)

    def open_guide(self):
        if self.route and self.owner.current_entry:
            self.owner.show_tool_help(self.route, field=self.field)
