"""Read a captured trace and reuse the measured signal in the workbench."""

from PySide6.QtWidgets import QComboBox, QFormLayout, QInputDialog, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from .form_options import AdvancedOptions
from .instrument_application import ScopeRequest, read_scope
from .instrument_scpi import InstrumentError
from .instrument_scope import MAX_TRACE_POINTS
from .instrument_isolation import discover_isolated_visa
from .driver_settings import choose_driver_python, configured_driver_python
from .numeric_input import integer_field
from .resources import ResourceLimitError
from .result_state import ResultState
from .result_summary import Section, Summary, number
from .tool_workspace import ToolWorkspace


class InstrumentPanel(QWidget):
    calculation_title = 'Leer traza del osciloscopio'

    def __init__(self, window):
        super().__init__()
        self.window = window
        inputs = QWidget()
        self.form = QFormLayout(inputs)
        self.form.setProperty('stackFields', True)
        self.source = QComboBox()
        self.source.addItem('Osciloscopio virtual', 'virtual')
        self.source.addItem('Tektronix MDO3000 por VISA', 'visa')
        self.form.addRow('Origen de la traza', self.source)

        self.address = QLineEdit()
        self.address.setAccessibleName('Recurso VISA')
        self.address.setPlaceholderText('Recurso USB, ASRL o TCPIP')
        self.address.setMaxLength(255)
        self.address.setProperty('sessionTransient', True)
        self.form.addRow('Recurso VISA', self.address)
        self.find_devices = QPushButton('Buscar recursos VISA…')
        self.find_devices.clicked.connect(self.find)
        self.form.addRow(self.find_devices)
        self.driver_button=QPushButton('Elegir Python de controladores…')
        self.driver_button.clicked.connect(self.select_driver)
        self.driver_button.setToolTip(configured_driver_python() or 'Elegí el intérprete con PyVISA y el backend instalado.')
        self.form.addRow(self.driver_button)

        self.channel = QComboBox()
        self.channel.addItem('Canal activo en el instrumento', None)
        for channel in ('CH1', 'CH2', 'CH3', 'CH4'):
            self.channel.addItem(channel, channel)
        self.form.addRow('Canal esperado', self.channel)
        self.preparation = QLabel()
        self.preparation.setObjectName('muted')
        self.preparation.setWordWrap(True)
        self.form.addRow(self.preparation)

        self.backend = QComboBox()
        self.backend.addItem('VISA del fabricante (IVI)', 'ivi')
        self.backend.addItem('PyVISA-py', 'py')
        self.form.addRow('Backend', self.backend)
        self.max_points = QLineEdit()
        self.max_points.setPlaceholderText(f'Automático · hasta {MAX_TRACE_POINTS:,}')
        self.form.addRow('Máximo de puntos', self.max_points)
        self.timeout_ms = QLineEdit()
        self.timeout_ms.setPlaceholderText('Automático · 3000 ms')
        self.form.addRow('Plazo por consulta (ms)', self.timeout_ms)
        self.advanced = AdvancedOptions(self.form, (self.backend, self.max_points, self.timeout_ms))
        self.calculate_button = QPushButton('Leer traza')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)

        from .toolbox import ResultView
        self.view = ResultView(physical_samples=True)
        self.view.canvas._signallab_explicit_plot = True
        self.report = self.view.text
        self.result_state = ResultState((self.source, self.address, self.channel, self.backend,
                                         self.max_points, self.timeout_ms), self.calculate_button)
        results = QWidget()
        output = QVBoxLayout(results)
        output.addWidget(self.result_state)
        output.addWidget(self.view, 1)
        self.workspace = ToolWorkspace(inputs, results, self, titles=('Instrumento', 'Traza e informe'))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.workspace)
        self.source.currentIndexChanged.connect(self.update_source)
        self.update_source()

    def update_source(self):
        physical = self.source.currentData() == 'visa'
        for field in (self.address, self.find_devices, self.driver_button, self.channel, self.backend):
            self.advanced.set_relevant(field, physical)
        self.preparation.setText(
            'Detené la adquisición en el osciloscopio. Elegí un canal analógico, salida binaria y encabezados desactivados.'
            if physical else 'El osciloscopio virtual genera una traza de seis muestras en voltios.')
        self.result_state.refresh()

    def select_driver(self):
        if (selected:=choose_driver_python(self)):
            self.driver_button.setToolTip(selected)
            self.workspace.clear_input_issue()

    def find(self):
        backend = self.backend.currentData()
        python = configured_driver_python()

        def lookup():
            try:
                return discover_isolated_visa(backend=backend,python=python), ''
            except (InstrumentError, ResourceLimitError) as error:
                return (), str(error)

        def select(result):
            if self.source.currentData() != 'visa' or self.backend.currentData() != backend:
                return
            addresses, error = result
            if not addresses:
                self.workspace.show_input_issue(error or 'No se encontraron recursos VISA. Podés ingresar uno manualmente.')
                return
            address, accepted = QInputDialog.getItem(self, 'Elegir recurso VISA', 'Recurso', addresses, editable=False)
            if accepted:
                self.address.setText(address)
                self.workspace.clear_input_issue()

        self.window._run_view_operation('Buscando recursos VISA…', lookup, select)

    def calculate(self):
        if self.window._workers:
            return
        physical = self.source.currentData() == 'visa'
        try:
            request = ScopeRequest(
                channel=self.channel.currentData() if physical else None,
                max_points=integer_field(self.max_points, minimum=1, maximum=MAX_TRACE_POINTS, default=MAX_TRACE_POINTS),
                timeout_ms=integer_field(self.timeout_ms, minimum=1, maximum=30000, default=3000),
                visa_resource=self.address.text().strip() if physical else None, backend=self.backend.currentData(),
            )
        except ValueError as error:
            self.workspace.show_input_issue(str(error))
            return
        snapshot = self.result_state.snapshot()
        python = configured_driver_python() if physical else None

        def run():
            try:
                return read_scope(request,driver_python=python) if physical else read_scope(request)
            except (InstrumentError, ResourceLimitError) as error:
                raise ValueError(str(error)) from error

        self.window._run_operation('Leyendo traza del osciloscopio…', run, lambda result: self.accept(result, snapshot))

    def accept(self, result, snapshot):
        signal = result.signal
        context = signal.metadata['experimental']
        config = context['configuration']
        time = signal.metadata['time_start_s']
        rate = signal.metadata['sample_rate_hz']
        report = Summary('Traza instrumental', [
            Section('Origen', rows=[
                ('Fuente', 'Simulada' if result.simulated else 'Equipo físico'),
                ('Modelo', result.identity.model), ('Canal', result.channel), ('Perfil', result.profile),
            ]),
            Section('Ejes y escalas', rows=[
                ('Muestras', len(signal.values)), ('Tasa de muestreo (Hz)', number(rate)),
                ('Primera muestra respecto del disparo (s)', number(time)),
                ('Última muestra (s)', number(time+(len(signal.values)-1)/rate)),
                ('Unidad de amplitud', context['amplitude_units']),
                ('Escala por código', config['preamble']['multiplier']), ('Desplazamiento', config['preamble']['offset']),
            ]),
            Section('Procedencia', rows=[
                ('Recepción UTC', config['received_utc']), ('SHA-256 de las muestras codificadas', result.data_sha256),
            ]),
        ])
        key = self.window.publish(signal, operation='Capturar traza instrumental')
        self.view.show_result(signal, summary=report)
        self.view.result_ids = [key]
        self.result_state.accept(snapshot)
