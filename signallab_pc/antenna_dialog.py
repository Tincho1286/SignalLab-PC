"""Wire cutting list and scaled assembly diagram."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from .antenna import TYPES, design
from .numeric_input import real_field


class Diagram(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(156)
        self.plan = None

    def paintEvent(self, event):
        if self.plan is None:
            return
        xs, ys = zip(*self.plan.segments)
        scale = min((self.width() - 32) / (max(xs) - min(xs)), (self.height() - 32) / (max(ys) - min(ys) or 1e-12))
        center = QPointF(self.width() / 2, self.height() / 2 + scale * (max(ys) + min(ys)) / 2)
        points = QPolygonF([center + QPointF(x * scale, -y * scale) for x, y in self.plan.segments])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.palette().text().color(), 3))
        painter.drawPolyline(points)
        painter.setBrush(self.palette().highlight())
        painter.drawEllipse(center, 6, 6)


class AntennaDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle('Calculadora de antenas')
        self.resize(510, 610)
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)
        content = QWidget()
        scroll.setWidget(content)
        body = QVBoxLayout(content)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        body.addLayout(form)
        self.kind = QComboBox()
        for key, title in TYPES.items():
            self.kind.addItem(title, key)
        form.addRow('Antena', self.kind)
        self.frequency = QLineEdit('145')
        self.frequency.setAccessibleName('Frecuencia')
        self.unit = QComboBox()
        for name, scale in (('kHz', 1e3), ('MHz', 1e6), ('GHz', 1e9)):
            self.unit.addItem(name, scale)
        self.unit.setCurrentIndex(1)
        row = QHBoxLayout()
        row.addWidget(self.frequency)
        row.addWidget(self.unit)
        form.addRow('Frecuencia', row)
        self.factor = QLineEdit()
        form.addRow('Factor de longitud', self.factor)
        self.angle = QLineEdit()
        form.addRow('Abertura entre brazos (°)', self.angle)
        self.radials = QSpinBox()
        self.radials.setRange(2, 8)
        self.radials.setValue(4)
        form.addRow('Radiales', self.radials)
        self.diagram = Diagram()
        body.addWidget(self.diagram, 1)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.addWidget(self.summary)
        self.copy = QPushButton('Copiar dimensiones')
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.summary.text()))
        body.addWidget(self.copy)
        hint = QLabel('Longitudes iniciales en aire. Ajustá el corte según el material, el montaje y la resonancia medida.')
        hint.setWordWrap(True)
        body.addWidget(hint)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.unit.currentIndexChanged.connect(self.refresh)
        self.radials.valueChanged.connect(self.refresh)
        for field in (self.frequency, self.factor, self.angle):
            field.textChanged.connect(self.refresh)
        self.form = form
        self.refresh()

    def refresh(self, *_):
        kind = self.kind.currentData()
        vertical = kind == 'vertical'
        self.form.setRowVisible(self.radials, vertical)
        self.form.setRowVisible(self.angle, vertical or kind == 'vee')
        self.form.labelForField(self.angle).setText('Caída de los radiales (°)' if vertical else 'Abertura entre brazos (°)')
        self.angle.setPlaceholderText('Automático · 45°' if vertical else 'Automático · 120°')
        self.factor.setPlaceholderText('Automático · 1' if kind in ('square', 'triangle') else 'Automático · 0,95')
        self.diagram.plan = None
        self.copy.setEnabled(False)
        try:
            hz = real_field(self.frequency) * self.unit.currentData()
            factor = real_field(self.factor) if self.factor.text().strip() else None
            angle = real_field(self.angle) if not self.angle.isHidden() and self.angle.text().strip() else None
            plan = design(kind, hz, factor=factor, angle=angle, radials=self.radials.value())
        except ValueError as error:
            self.summary.setText(str(error))
        else:
            self.diagram.plan = plan
            self.diagram.setAccessibleName(plan.instructions)
            unit, scale = ('mm', 1000) if plan.total < .1 else ('cm', 100) if plan.total < 2 else ('m', 1)
            cuts = [f'{name} × {count} · {length * scale:.5g} {unit} cada uno' for name, count, length in plan.cuts]
            header = f'{TYPES[kind]} · {hz / self.unit.currentData():g} {self.unit.currentText()}'
            self.summary.setText('\n'.join([header, f'λ = {plan.wavelength:.6g} m · Factor {plan.factor:g}', *cuts,
                                             f'Total de conductor · {plan.total * scale:.5g} {unit}',
                                             'El punto marca la alimentación. ' + plan.instructions]))
            self.copy.setEnabled(True)
        self.diagram.update()
