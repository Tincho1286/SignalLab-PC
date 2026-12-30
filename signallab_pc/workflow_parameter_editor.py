"""Typed Qt editors for workflow parameters and nested scientific settings."""

from copy import deepcopy
from weakref import ref

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from .matrix_editor import MatrixEditor
from .numeric_input import integer_field, real_field
from .scalar_expression import constant_value
from .validation import invalid
from .workflow_application import MAX_DOCUMENT_BYTES
from .workflow_fields import (Choice, ComplexGrid, Optional, Sequence, Variant, initial, parameter_help_keys,
                              parameter_label, variant_selector, visible_parameter)


def bind_row(form, widget):
    label = form.labelForField(widget)
    label.setBuddy(widget)
    widget._input_error_label = ref(label)


def _describe(widget, guidance, path):
    for key in parameter_help_keys(path):
        if key in guidance:
            _, meaning = guidance[key]
            widget.setToolTip(meaning)
            widget.setProperty('workflowHelpKey', key)
            return


def _combo(spec, value):
    widget = QComboBox()
    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    widget.setMinimumContentsLength(18)
    for item, label in spec.labels.items():
        widget.addItem(label, item)
    if value not in spec.labels:
        widget.addItem(str(value), value)
    widget.setCurrentIndex(widget.findData(value))
    widget.setEditable(spec.custom)
    return widget


def _complex_value(text):
    value = constant_value(text.replace('π', 'pi').replace('−', '-'))
    return [value.real, value.imag]


def _complex_editor(spec, value, label):
    def format_pair(pair):
        real, imag = pair
        return str(real) if not imag else f'{real}{imag:+}i'

    if spec.mode == 'scalar':
        box = QLineEdit(format_pair(value))
        box.setAccessibleName(label)

        def read():
            try:
                return _complex_value(box.text())
            except (ValueError, TypeError, SyntaxError) as exc:
                invalid(box, 'se requiere un número complejo finito.', str(exc), value=box.text())

        return box, read
    rows = [[pair] for pair in value] if spec.mode == 'vector' else value
    seed = ';'.join(','.join(format_pair(pair) for pair in row) for row in rows)
    fixed = ('Valor',) if spec.mode == 'vector' else ()
    box = MatrixEditor(seed, fixed_columns=fixed, maximum_rows=spec.dimension)
    box.columns.setMaximum(1 if fixed else spec.dimension)
    box.setAccessibleName(label)

    def read():
        if box.model.rows * box.model.columns * 6 > MAX_DOCUMENT_BYTES:
            invalid(box, 'la matriz supera el tamaño admitido por la definición.', 'Reducí filas o columnas.')
        result = []
        converted = {}
        for row in range(box.model.rows):
            cells = []
            for column in range(box.model.columns):
                index = box.model.index(row, column)
                try:
                    value = box.model.data(index) or '0'
                    if value not in converted:
                        converted[value] = _complex_value(value)
                    cells.append(converted[value])
                except (ValueError, TypeError, SyntaxError) as exc:
                    box.table.setCurrentIndex(index)
                    invalid(box, f'fila {row + 1}, columna {column + 1}.', str(exc), value=value)
            result.append(cells)
        return [line[0] for line in result] if fixed else result

    return box, read


class _SequenceEditor(QWidget):
    def __init__(self, spec, values, label, guidance, path):
        super().__init__()
        self.spec = spec
        self.values = deepcopy(list(values))
        self.index = -1
        self.reader = None
        self.guidance = guidance
        self.path = path
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.setAccessibleName(label)
        _describe(self.combo, guidance, path)
        row.addWidget(self.combo, 1)
        for title, action in (('Añadir', self.add), ('Quitar', self.remove),
                              ('↑', lambda: self.move(-1)), ('↓', lambda: self.move(1))):
            button = QPushButton(title)
            button.setAccessibleName({'↑': 'Subir elemento', '↓': 'Bajar elemento'}.get(title, title + ' elemento'))
            button.clicked.connect(action)
            row.addWidget(button)
        self.box.addLayout(row)
        self.editor = None
        self.issue = QLabel()
        self.issue.setObjectName('workflowFieldIssue')
        self.issue.hide()
        self.issue.setWordWrap(True)
        self.issue.setTextFormat(Qt.TextFormat.PlainText)
        self.box.addWidget(self.issue)
        self.combo.currentIndexChanged.connect(self.select)
        self.rebuild(0 if self.values else -1)

    def sync(self):
        if self.reader is not None:
            self.values[self.index] = self.reader()

    def try_sync(self):
        try:
            self.sync()
        except ValueError as exc:
            self.issue.setText('Revisá este elemento. ' + str(exc))
            self.issue.show()
            return False
        self.issue.hide()
        return True

    def rebuild(self, index):
        with QSignalBlocker(self.combo):
            self.combo.clear()
            for number in range(len(self.values)):
                self.combo.addItem(f'Elemento {number + 1}')
            self.combo.setCurrentIndex(index)
        self.mount(index)

    def mount(self, index):
        if self.editor is not None:
            self.box.removeWidget(self.editor)
            self.editor.hide()
            self.editor.deleteLater()
        self.index = index
        self.editor = self.reader = None
        if index >= 0:
            path = (*self.path, '[]')
            self.editor, self.reader = _build(self.spec.field, self.values[index], f'Elemento {index + 1}', self.guidance, path)
            _describe(self.editor, self.guidance, path)
            self.box.insertWidget(1, self.editor)

    def select(self, index):
        if self.try_sync():
            self.mount(index)
        else:
            with QSignalBlocker(self.combo):
                self.combo.setCurrentIndex(self.index)

    def add(self):
        if self.try_sync():
            self.values.append(deepcopy(initial(self.spec.field)))
            self.rebuild(len(self.values) - 1)

    def remove(self):
        if self.index >= 0:
            self.values.pop(self.index)
            self.issue.hide()
            self.rebuild(min(self.index, len(self.values) - 1))

    def move(self, direction):
        target = self.index + direction
        if self.index >= 0 and 0 <= target < len(self.values) and self.try_sync():
            self.values.insert(target, self.values.pop(self.index))
            self.rebuild(target)

    def value(self):
        self.sync()
        return deepcopy(self.values)


_ADVANCED_FIELDS = {'phase_reference','renormalize_internal','keep_sections','trace_states',
                    'flush','output_origin','maximum_peaks','search_first','search_last',
                    'minimum_score','minimum_margin','allow_padding','block_size'}


def _mapping(spec, value, guidance, path, *, compact=False):
    widget = QWidget()
    grid = QFormLayout(widget)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    advanced = QWidget()
    advanced_rows = QFormLayout(advanced)
    advanced_rows.setContentsMargins(0,0,0,0)
    advanced_rows.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    readers = {}
    for name, field in spec.items():
        if not visible_parameter(name, field):
            continue
        label = parameter_label(name)
        rows = advanced_rows if compact and name in _ADVANCED_FIELDS else grid
        field_path = (*path, name)
        control, reader = _build(field, value.get(name, initial(field)), label, guidance, field_path)
        control.setAccessibleName(label)
        editor = control.findChild(QLineEdit) if isinstance(field, Optional) else control
        if editor is None:
            editor = control
        editor.setProperty('workflowRowKey', name)
        _describe(control, guidance, field_path)
        if isinstance(field, (dict, Variant, Optional, Sequence)) or isinstance(field, ComplexGrid) and field.mode != 'scalar':
            group = QGroupBox(label)
            editor._input_error_label = ref(group)
            layout = QVBoxLayout(group)
            layout.addWidget(control)
            rows.addRow(group)
        else:
            rows.addRow(label, control)
            bind_row(rows, control)
        readers[name] = (field, reader)
    if advanced_rows.rowCount():
        toggle = QPushButton('Opciones avanzadas')
        toggle.setCheckable(True)
        toggle.toggled.connect(advanced.setVisible)
        advanced._open_advanced_options = lambda: toggle.setChecked(True)
        advanced.hide()
        grid.addRow(toggle)
        grid.addRow(advanced)
    else:
        advanced.deleteLater()

    def read():
        result = deepcopy(value)
        for name, (field, reader) in readers.items():
            current = reader()
            if current is None and isinstance(field, Optional) and field.omit:
                result.pop(name, None)
            elif name in value or current != initial(field):
                result[name] = current
        return result

    return widget, read


def _variant(spec, value, label, guidance, path):
    widget = QWidget()
    box = QVBoxLayout(widget)
    box.setContentsMargins(0, 0, 0, 0)
    selected = (value.get(spec.selector, spec.choices.default) if spec.selector is not None else
                'passive' if 'loss_db' in value else spec.choices.default)
    select = _combo(spec.choices, selected)
    select.setAccessibleName(parameter_label(spec.selector) if spec.selector else label)
    selector_name = variant_selector(spec)
    _describe(select, guidance, (*path, selector_name))
    box.addWidget(select)
    body, read_body = _mapping(spec.branches[selected], value, guidance, (*path, f'{selector_name}={selected}'))
    box.addWidget(body)
    cache = {}

    def read():
        settings = read_body()
        return {**settings, spec.selector: selected} if spec.selector is not None else settings

    def change():
        nonlocal selected, body, read_body
        previous = selected
        try:
            cache[selected] = read()
        except ValueError:
            with QSignalBlocker(select):
                select.setCurrentIndex(select.findData(selected))
            return
        selected = select.currentData()
        body.hide()
        box.removeWidget(body)
        body.deleteLater()
        branch = spec.branches[selected]
        saved = dict(cache.get(selected, initial(branch)))
        for name, field in branch.items():
            if spec.branches[previous].get(name) == field:
                if name in cache[previous]:
                    saved[name] = cache[previous][name]
                else:
                    saved.pop(name, None)
        body, read_body = _mapping(branch, saved, guidance, (*path, f'{selector_name}={selected}'))
        box.addWidget(body)

    select.currentIndexChanged.connect(change)
    return widget, read


def _build(spec, value, label, guidance, path):
    if isinstance(spec, Choice):
        widget = _combo(spec, value)

        def read_choice():
            if spec.custom and widget.currentText() != widget.itemText(widget.currentIndex()):
                return widget.currentText().strip()
            return widget.currentData()

        return widget, read_choice
    if isinstance(spec, Optional):
        widget = QWidget()
        box = QVBoxLayout(widget)
        box.setContentsMargins(0, 0, 0, 0)
        use = QCheckBox('Indicar valor')
        use.setAccessibleName('Indicar ' + label)
        _describe(use, guidance, path)
        use.setChecked(value is not None)
        control, read = _build(spec.field, initial(spec.field) if value is None else value, label, guidance, path)
        control.setAccessibleName(label)
        _describe(control, guidance, path)
        control.setVisible(use.isChecked())
        use.toggled.connect(control.setVisible)
        box.addWidget(use)
        box.addWidget(control)
        return widget, lambda: read() if use.isChecked() else None
    if isinstance(spec, Sequence):
        widget = _SequenceEditor(spec, value, label, guidance, path)
        return widget, widget.value
    if isinstance(spec, ComplexGrid):
        return _complex_editor(spec, value, label)
    if isinstance(spec, Variant):
        return _variant(spec, value, label, guidance, path)
    if isinstance(spec, dict):
        return _mapping(spec, value, guidance, path)
    if type(spec) is bool:
        widget = QCheckBox()
        widget.setChecked(value)
        return widget, widget.isChecked
    widget = QLineEdit(str(value))
    widget.setAccessibleName(label)
    if type(spec) is int:
        return widget, lambda: integer_field(widget)
    if type(spec) is float:
        return widget, lambda: real_field(widget)
    return widget, lambda: widget.text()


def parameter_editor(spec, values, *, compact=False, guidance=None):
    """Return a widget and a reader that keeps untouched optional document fields."""
    guidance = guidance or {}
    if isinstance(spec, dict):
        return _mapping(spec, values, guidance, (), compact=compact)
    return _build(spec, values, 'Parámetros de la etapa', guidance, ())
