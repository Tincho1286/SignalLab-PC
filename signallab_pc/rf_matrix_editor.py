"""Edit one square matrix per frequency using the shared cell editor."""

from dataclasses import dataclass, field
from math import isqrt

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QComboBox, QFormLayout, QGridLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QWidget

from .matrix_editor import MatrixEditor
from .resources import ensure_working_set
from .rf_storage import MAX_RF_CELLS, MAX_RF_FREQUENCIES, MAX_RF_PORTS
from .scalar_expression import constant_value, real_value
from .validation import clear_field, invalid


@dataclass
class FrequencyMatrix:
    frequency: str = ''
    cells: dict = field(default_factory=dict)


class RFMatrixEditor(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.matrices = [FrequencyMatrix()]
        layout = QFormLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)

        self.setup = QWidget()
        setup = QGridLayout(self.setup)
        setup.setContentsMargins(0, 0, 0, 0)
        setup.setColumnStretch(1, 1)
        self.ports = QSpinBox()
        self.ports.setRange(1, MAX_RF_PORTS)
        self.ports.setValue(2)
        self.ports.setKeyboardTracking(False)
        self.ports.setAccessibleName('Cantidad de puertos')
        self.ports.setToolTip('Fija el número de filas y columnas de todas las matrices.')
        setup.addWidget(QLabel('Puertos'), 0, 0)
        setup.addWidget(self.ports, 1, 0)
        self.frequency = QLineEdit()
        self.frequency.setAccessibleName('Frecuencia de esta matriz (Hz)')
        self.frequency.setPlaceholderText('Ej.: 100e6')
        self.frequency.setToolTip('Una frecuencia distinta por matriz, en Hz. Se admite 0 Hz. Por ejemplo, 100e6 equivale a 100 MHz.')
        setup.addWidget(QLabel('Frecuencia (Hz)'), 0, 1)
        setup.addWidget(self.frequency, 1, 1)
        layout.addRow(self.setup)

        self.selector = QComboBox()
        self.selector.setAccessibleName('Matriz seleccionada')
        self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.addItem('Matriz 1')
        layout.addRow(self.selector)

        self.matrix = MatrixEditor(editable_dimensions=False)
        self.matrix.table.setAccessibleName('Coeficientes de la red')
        self.matrix.table.setMinimumHeight(150)
        self.matrix.table.horizontalHeader().setDefaultSectionSize(94)
        layout.addRow(self.matrix)

        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName('muted')
        layout.addRow(self.note)

        from .figure_controls import WrappedControls
        controls = QWidget()
        actions = WrappedControls(controls)
        actions.setContentsMargins(0, 0, 0, 0)
        policy = controls.sizePolicy()
        policy.setHeightForWidth(True)
        controls.setSizePolicy(policy)
        self.add_button = QPushButton('Agregar matriz')
        self.remove_button = QPushButton('Quitar matriz')
        actions.addWidget(self.add_button)
        actions.addWidget(self.remove_button)
        layout.addRow(controls)

        self.selector.currentIndexChanged.connect(self._load)
        self.frequency.textChanged.connect(self._frequency_changed)
        self.ports.valueChanged.connect(self._ports_changed)
        self.matrix.model.dataChanged.connect(self._cells_changed)
        self.add_button.clicked.connect(self._add)
        self.remove_button.clicked.connect(self._remove)
        self._load(0)
        self._update_limits()
        self.set_representation('S')

    def set_representation(self, kind):
        abcd = kind == 'ABCD'
        self.kind = kind
        if abcd:
            self.ports.setValue(2)
        self.ports.setEnabled(not abcd)
        self.matrix.model.set_header_prefix('' if abcd else 'Puerto ')
        details = {
            'S': 'Fila: puerto de salida. Columna: puerto excitado. S₂₁ va en la fila 2, columna 1 y mide la transmisión de 1 a 2. Sin unidades.',
            'Z': 'Fila: puerto donde se mide la tensión. Columna: puerto donde se aplica la corriente. Los valores están en Ω.',
            'Y': 'Fila: puerto donde se mide la corriente. Columna: puerto donde se aplica la tensión. Los valores están en siemens (S).',
            'ABCD': 'Primera fila: A, B. Segunda fila: C, D. B se ingresa en Ω y C en siemens. A y D no tienen unidad.',
        }
        self.note.setText(details[kind])

    def _label(self, index):
        frequency = self.matrices[index].frequency.strip()
        return f'Matriz {index+1} · {frequency[:32]} Hz' if frequency else f'Matriz {index+1}'

    def _load(self, index):
        if index < 0:
            return
        draft = self.matrices[index]
        with QSignalBlocker(self.frequency):
            self.frequency.setText(draft.frequency)
        clear_field(self.frequency)
        clear_field(self.matrix.table)
        ports = self.ports.value()
        self.matrix.replace_cells(ports, ports, draft.cells)

    def _frequency_changed(self, value):
        index = self.selector.currentIndex()
        self.matrices[index].frequency = value
        self.selector.setItemText(index, self._label(index))
        self.changed.emit()

    def _cells_changed(self, *_):
        clear_field(self.matrix.table)
        self.changed.emit()

    def _ports_changed(self, *_):
        self._load(self.selector.currentIndex())
        self._update_limits()
        self.changed.emit()

    def _update_limits(self):
        count = len(self.matrices)
        self.ports.setMaximum(min(MAX_RF_PORTS, isqrt(MAX_RF_CELLS // count)))
        self.add_button.setEnabled(count < MAX_RF_FREQUENCIES and (count+1)*self.ports.value()**2 <= MAX_RF_CELLS)
        self.remove_button.setVisible(count > 1)
        self.selector.setVisible(count > 1)

    def _add(self):
        self.matrices.append(FrequencyMatrix())
        index = len(self.matrices)-1
        self.selector.addItem(self._label(index))
        self.selector.setCurrentIndex(index)
        self._update_limits()
        self.frequency.setFocus()
        self.changed.emit()

    def _remove(self):
        index = self.selector.currentIndex()
        self.matrices.pop(index)
        next_index = min(index, len(self.matrices)-1)
        with QSignalBlocker(self.selector):
            self.selector.removeItem(index)
            for row in range(index, len(self.matrices)):
                self.selector.setItemText(row, self._label(row))
            self.selector.setCurrentIndex(next_index)
        self._load(next_index)
        self._update_limits()
        self.changed.emit()

    def draft(self):
        return {'ports': self.ports.value(), 'selected': self.selector.currentIndex(),
                'matrices': [{'frequency': item.frequency,
                              'cells': [[row, column, text] for (row, column), text in sorted(item.cells.items())]}
                             for item in self.matrices]}

    def restore_draft(self, value):
        if not isinstance(value, dict) or value.keys() != {'ports', 'selected', 'matrices'}:
            raise ValueError('El borrador RF requiere puertos, matrices y la posición seleccionada.')
        ports, selected, matrices = (value[name] for name in ('ports', 'selected', 'matrices'))
        if (type(ports) is not int or not 1 <= ports <= MAX_RF_PORTS or (self.kind == 'ABCD' and ports != 2)
                or not isinstance(matrices, list) or not 1 <= len(matrices) <= MAX_RF_FREQUENCIES
                or len(matrices) * ports**2 > MAX_RF_CELLS
                or type(selected) is not int or not 0 <= selected < len(matrices)):
            raise ValueError('La cantidad de matrices, los puertos o la selección del borrador RF son inválidos.')
        drafts = []
        cell_count = 0
        for item in matrices:
            if (not isinstance(item, dict) or item.keys() != {'frequency', 'cells'}
                    or not isinstance(item['frequency'], str) or not isinstance(item['cells'], list)):
                raise ValueError('Cada matriz del borrador requiere una frecuencia y una lista de celdas.')
            cell_count += len(item['cells'])
            ensure_working_set(cell_count + len(matrices), bytes_per_sample=128, live_arrays=3)
            cells = {}
            for cell in item['cells']:
                if not isinstance(cell, list) or len(cell) != 3:
                    raise ValueError('Hay una celda inválida en el borrador RF.')
                row, column, text = cell
                if (type(row) is not int or type(column) is not int or not 0 <= row < MAX_RF_PORTS
                        or not 0 <= column < MAX_RF_PORTS or not isinstance(text, str) or (row, column) in cells):
                    raise ValueError('Hay una celda fuera de la matriz o repetida en el borrador RF.')
                cells[row, column] = text
            drafts.append(FrequencyMatrix(item['frequency'], cells))
        self.matrices = drafts
        with QSignalBlocker(self.selector), QSignalBlocker(self.ports):
            self._update_limits()
            self.ports.setValue(ports)
            self.selector.clear()
            self.selector.addItems([self._label(index) for index in range(len(drafts))])
            self.selector.setCurrentIndex(selected)
        self._load(selected)
        self._update_limits()
        self.changed.emit()

    def definition(self):
        frequencies = {}
        for index, draft in enumerate(self.matrices):
            try:
                frequency = real_value(draft.frequency)
            except (ValueError, TypeError, SyntaxError):
                self.selector.setCurrentIndex(index)
                invalid(self.frequency, 'ingresá una frecuencia real en Hz.')
            if frequency < 0 or frequency in frequencies:
                self.selector.setCurrentIndex(index)
                detail = 'la frecuencia ya está cargada en otra matriz.' if frequency in frequencies else 'la frecuencia debe ser mayor o igual a cero.'
                invalid(self.frequency, detail)
            frequencies[frequency] = index
        ports = self.ports.value()
        grid = sorted(frequencies)
        parsed = {'0': [0.0, 0.0]}
        values = [self._values(frequencies[frequency], ports, parsed) for frequency in grid]
        return grid, values

    def _values(self, index, ports, parsed):
        cells = self.matrices[index].cells
        values = []
        for row in range(ports):
            output = []
            for column in range(ports):
                text = cells.get((row, column)) or '0'
                if text not in parsed:
                    try:
                        value = constant_value(text)
                    except (ValueError, TypeError, SyntaxError):
                        self.selector.setCurrentIndex(index)
                        self.matrix.table.setCurrentIndex(self.matrix.model.index(row, column))
                        invalid(self.matrix.table, 'ingresá un número real o complejo válido.',
                                name=f'Matriz {index+1} · fila {row+1}, columna {column+1}')
                    parsed[text] = [float(value.real), float(value.imag)]
                output.append(parsed[text])
            values.append(output)
        return values
