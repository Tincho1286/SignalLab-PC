"""Instrument selection and explicit acquisition of RF measurements."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout,
)

from .assets.native_rf import BAUD_RATES, validate
from .driver_runtime import DriverError
from .numeric_input import integer_field
from .rf_usb import discover, measure


class RfUsbDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle('Instrumentos RF · USB y serie')
        self.resize(480, 450)
        body = QVBoxLayout(self)
        self.form = QFormLayout()
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        body.addLayout(self.form)
        self.model = QComboBox()
        self.model.addItem('tinySA · entrada LOW', 'tinysa')
        self.model.addItem('NanoVNA-H / H4 · consola', 'nanovna')
        self.model.addItem('NanoVNA V2 / LiteVNA · protocolo V2', 'v2')
        self.form.addRow('Instrumento', self.model)
        self.ports = QComboBox()
        self.ports.setPlaceholderText('Buscá los puertos serie')
        self.ports.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.form.addRow('Puerto', self.ports)
        self.search = QPushButton('Buscar puertos')
        self.search.clicked.connect(self.find_ports)
        self.form.addRow(self.search)
        self.baud = QComboBox()
        for rate in BAUD_RATES:
            self.baud.addItem(str(rate), rate)
        self.baud.setCurrentIndex(self.baud.findData(115200))
        self.baud.setToolTip('Para USB dejá 115200. En UART elegí la velocidad configurada en el equipo.')
        self.form.addRow('Velocidad serie (baudios)', self.baud)
        self.start = QLineEdit('1000000')
        self.stop = QLineEdit('10000000')
        self.points = QSpinBox()
        self.points.setRange(2, 290)
        self.points.setValue(101)
        self.form.addRow('Inicio (Hz)', self.start)
        self.form.addRow('Final (Hz)', self.stop)
        self.form.addRow('Puntos', self.points)
        self.note = QLabel()
        self.note.setWordWrap(True)
        body.addWidget(self.note)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        body.addWidget(self.status)
        self.run = QPushButton('Medir y guardar en Resultados')
        self.run.setObjectName('primary')
        self.run.clicked.connect(self.acquire)
        body.addWidget(self.run)
        self.results = QComboBox()
        self.view = QPushButton('Abrir resultado')
        self.view.clicked.connect(self.open_result)
        body.addWidget(self.results)
        body.addWidget(self.view)
        self.results.hide()
        self.view.hide()
        self.ports.currentIndexChanged.connect(lambda: self.run.setEnabled(self.ports.currentIndex() >= 0))
        self.model.currentIndexChanged.connect(self.configure)
        self.configure()
        self.run.setEnabled(False)

    def configure(self):
        model = self.model.currentData()
        self.points.setMaximum({'tinysa': 290, 'nanovna': 101, 'v2': 401}[model])
        self.note.setText({
            'tinysa': 'El barrido selecciona la entrada LOW y guarda el nivel en dBm.',
            'nanovna': 'El VNA genera una señal de prueba. Guardá S11 y S21 con la configuración de calibración del equipo.',
            'v2': 'El VNA pasa a control USB y genera una señal de prueba. S11 y S21 son datos sin calibrar. Reiniciá el equipo para volver a su pantalla.',
        }[model])

    def execute(self, message, job, deliver):
        if self.window._workers:
            self.status.setText('Esperá a que termine la operación actual.')
            return
        self.status.setText(message)

        def run():
            try:
                return job(), ''
            except (DriverError, ValueError) as error:
                return None, str(error)

        def finish(response):
            data, error = response
            self.status.setText(error)
            if not error:
                deliver(data)

        self.window._run_view_operation(message, run, finish)

    def find_ports(self):
        if self.window._workers:
            return
        self.ports.clear()

        def show_ports(ports):
            for port, description in ports:
                self.ports.addItem(f'{port} · {description}', port)
            self.ports.setCurrentIndex(-1)
            self.status.setText('Elegí el puerto del instrumento. Para USB dejá 115200.' if ports else
                                'No se encontraron puertos serie. Conectá el equipo en modo consola y volvé a buscar.')

        self.execute('Buscando puertos serie…', discover, show_ports)

    def acquire(self):
        port = self.ports.currentData()
        if not port:
            return
        try:
            args = (self.model.currentData(), integer_field(self.start), integer_field(self.stop), self.points.value())
            validate(*args)
        except ValueError as error:
            self.status.setText(str(error))
            return
        baud = self.baud.currentData()
        self.execute('Midiendo por puerto serie…', lambda: measure(port, *args, baud=baud), self.save)

    def save(self, sweep):
        keys = sweep.save(self.window.project)
        self.window.refresh_project()
        self.results.clear()
        for name, key in zip(('S11 · Reflexión', 'S21 · Transmisión') if len(keys) == 2 else ('Espectro (dBm)',), keys):
            self.results.addItem(name, key)
        self.results.show()
        self.view.show()
        calibration = ' · sin calibrar' if sweep.metadata['calibration'] == 'raw' else ''
        self.status.setText(f'{len(sweep.frequencies)} puntos guardados · {sweep.metadata["instrument"]}{calibration}')

    def open_result(self):
        key = self.results.currentData()
        if self.results.currentIndex() == 0 and self.results.count() == 2:
            self.window.send_rf_network(key)
        else:
            self.window.focus_result(key)
