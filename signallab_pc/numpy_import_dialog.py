"""Ask for the axis of a NumPy vector before using it as a signal."""

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QMessageBox

from .numeric_input import integer_field, real_field
from .numpy_exchange import load_numpy_signal


class NumpyImportDialog(QDialog):
    def __init__(self, path, kind, parent=None):
        super().__init__(parent)
        self.path = path
        self.result_signal = None
        self.setWindowTitle('Importar vector NumPy')
        form = QFormLayout(self)
        note = QLabel('El archivo aporta las muestras. Indicá qué representa el eje.')
        note.setWordWrap(True)
        form.addRow(note)
        self.domain = QComboBox()
        for name, domain in (('Secuencia discreta · n', 'discrete'),
                             ('Señal continua muestreada · s', 'continuous'),
                             ('Espectro angular', 'frequency')):
            self.domain.addItem(name, domain)
        allowed = self.domain.findData(kind)
        if allowed >= 0:
            self.domain.setCurrentIndex(allowed)
            self.domain.setEnabled(False)
        self.origin, self.step = QLineEdit('0'), QLineEdit()
        self.step.setPlaceholderText('Paso entre muestras')
        self.units = QComboBox()
        self.units.addItems(('rad/s', 'rad/muestra'))
        form.addRow('Interpretación', self.domain)
        form.addRow('Origen', self.origin)
        form.addRow('Paso', self.step)
        form.addRow('Unidad del espectro', self.units)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Importar')
        buttons.accepted.connect(self.load)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

        def sync():
            domain = self.domain.currentData()
            form.setRowVisible(self.step, domain != 'discrete')
            form.setRowVisible(self.units, domain == 'frequency')

        self.domain.currentIndexChanged.connect(sync)
        sync()

    def load(self):
        domain = self.domain.currentData()
        try:
            origin = integer_field(self.origin) if domain == 'discrete' else real_field(self.origin)
            step = None if domain == 'discrete' else real_field(self.step)
            units = self.units.currentText() if domain == 'frequency' else None
            from .import_progress import read_with_progress
            self.result_signal = read_with_progress(self, load_numpy_signal, self.path, domain=domain,
                                                    origin=origin, step=step, units=units)
        except (ValueError, OSError, MemoryError, OverflowError) as error:
            QMessageBox.warning(self, 'Revisá el vector y su eje', str(error))
        else:
            if self.result_signal is not None:
                self.accept()
