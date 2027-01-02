"""Inspect the active tool's guidance and provenance alongside the result."""
from functools import lru_cache

from PySide6.QtCore import Qt
from shiboken6 import isValid
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDockWidget, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .guide_context import configured_guide, field_in_focus


@lru_cache(maxsize=1)
def example_index():
    from .library_catalog import example_operation, guided_example_records, example_records
    from .operation_guides import operation_guides
    from .workspaces import ROUTES

    guides = operation_guides()
    index = {}
    for example in (*guided_example_records(), *example_records()):
        route = ROUTES[tuple(example['tool'])]
        variant = example_operation(example, guides.get(route[1:3], ()))
        index.setdefault((route, variant), []).append(example)
    return index


def example_value(example, operation, field):
    """Only copy literal input data, never the procedure or its explanation."""
    form = example.get('form', example.get('request', {}))
    fields = dict(form)
    for value in form.values():
        if isinstance(value, dict):
            for name, item in value.items():
                fields.setdefault(name, item)
    labels = operation.field_labels if operation else {}
    names = [name for name, label in labels.items() if label == field]
    if 'formula' in names:
        names.append('expression')
    names.extend(('expression', 'formula', 'samples', 'clocked_samples', 'coefficients'))
    for name in names:
        value = fields.get(name)
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            value = ', '.join(value)
        if isinstance(value, str) and value and name not in getattr(operation, 'when', {}):
            return labels.get(name, 'Expresión' if name in ('expression', 'formula') else 'Datos'), value
    return '', ''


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
        self.examples = QComboBox()
        self.examples.setAccessibleName('Ejemplo de la biblioteca')
        self.examples.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.examples.currentIndexChanged.connect(self.show_example)
        self.body.addWidget(self.examples)
        self.preview = self.add_text('muted')
        self.load_example = QPushButton('Cargar ejemplo')
        self.load_example.clicked.connect(self.apply_example)
        self.body.addWidget(self.load_example)
        self.copy_example = QPushButton('Copiar valor')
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
        self.operation = operation
        if page and focus and page.isAncestorOf(focus):
            self.field = field_in_focus(page, focus, operation)
            details = dict(operation.field_rows()).get(self.field) if operation else None
            self.field_help.setText((details or focus.toolTip()) if self.field else '')
        self.field_title.setText(self.field)
        self.field_title.setVisible(bool(self.field))
        self.field_help.setVisible(bool(self.field_help.text() and self.field))
        key = (route, operation.key if operation else None)
        if key != getattr(self, 'example_key', None):
            self.example_key = key
            self.examples.blockSignals(True)
            self.examples.clear()
            for example in example_index().get(key, ()):
                self.examples.addItem(example['title'], example)
            self.examples.blockSignals(False)
        self.show_example()
        self.refresh_result(page)

    def show_example(self, *_):
        selected = self.examples.currentData()
        self.examples.setVisible(bool(selected))
        self.load_example.setVisible(bool(selected))
        self.example = ''
        if selected:
            self.examples.setToolTip(selected['title'])
            label, self.example = example_value(selected, self.operation, self.field)
            self.preview.setText(f'{label}\n{self.example[:200]}' if self.example else selected.get('data', selected['title']))
        self.preview.setVisible(bool(selected))
        self.copy_example.setVisible(bool(self.example))
        self.copy_example.setText('Copiar ' + label.lower() if self.example else 'Copiar valor')
        self.copy_example.setToolTip(self.example)

    def apply_example(self):
        selected = self.examples.currentData()
        if selected and self.route == self.owner.current_operation:
            self.owner.open_library_example(selected)
            self.refresh()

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
