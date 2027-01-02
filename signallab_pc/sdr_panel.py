"""Desktop reception and recording workspace for SDR and verified replay."""

from dataclasses import replace
from pathlib import Path
from threading import Event
from time import monotonic

from PySide6.QtCore import QSignalBlocker, QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from .experimental_dsp import ConversionPlan, StreamingFilter
from .experimental_stream_analysis import StreamingSpectrumPlan
from .filters import Transfer
from .form_options import AdvancedOptions
from .iq_encoding import IQEncoding
from .multirate_stream import PolyphasePlan
from .numeric_input import integer_field, real_field, real_list
from .report_view import ReportView, report_panel
from .result_summary import Section, Summary
from .sdr_acquisition import AcquisitionOptions, DisplayMailbox, DisplayOptions, WIDEBAND_MONITOR_RATE, acquire, virtual_noise_source
from .sdr_device import SdrConfiguration, SdrError
from .sdr_isolation import IsolatedSoapySdr, discover_isolated_soapy
from .sdr_soapy import pluto_network_descriptor, remote_network_descriptor
from .driver_runtime import managed_sdr_root
from .driver_settings import choose_driver_python, configured_driver_python, reset_sdr_driver_python
from .sdr_view import SdrView
from .sdr_virtual import PlaybackClock, VirtualSdr
from .sigmf_player import PlaybackBar
from .sigmf_storage import copy_sigmf,open_sigmf,save_sigmf,verify_sigmf_reference
from .tool_workspace import ToolWorkspace
from .wrapping_row import WrappingRow


DEFAULT_RF_CENTER_HZ = 433_920_000.


class SdrPanel(QWidget):
    calculation_title = 'Iniciar recepción'

    def __init__(self, window, *, live_workflow=None, live_record=None):
        super().__init__()
        self.window = window
        self.live_workflow = live_workflow
        self.live_record = live_record
        self.fields = {}
        self._stop = None
        self._job = None
        self._monitoring = False
        self._cancelling_rx = False
        self._rx_rate_anchor = None
        self._display_rate = None
        self._mailbox = None
        self._monitor_views = {}
        self.monitor_pair = None
        self._result = None
        self._replay_path = None
        self._replay_reference = None
        self._replay_reference_id = None
        self._archive_path = None
        self._last_path = None
        self._reference_id = None
        self._tx_device = None
        inputs = QWidget()
        self.form = QFormLayout(inputs)
        self.form.setProperty('stackFields', True)
        source_heading = QLabel('Fuente y dispositivo')
        source_heading.setObjectName('workspaceSection')
        self.form.addRow(source_heading)
        self.source_mode = self._choice('source', 'Fuente', (('SDR virtual · ruido I/Q', 'virtual'), ('Grabación SigMF', 'replay'),
                                            ('Equipo detectado', 'hardware'), ('Red', 'network')))
        self.devices = self._choice('device', 'Dispositivo detectado', ())
        self.devices.setPlaceholderText('Elegí el receptor')
        self._scan_generation = 0
        self._last_device = None
        self.devices.setProperty('sessionTransient',True)
        self.find_devices = QPushButton('Buscar dispositivos…')
        self.form.addRow(self.find_devices)
        self.find_devices.clicked.connect(self.detect_devices)
        self.find_uhd = QPushButton('Buscar USRP con UHD…')
        self.find_uhd.setToolTip('Requiere SoapySDR y SoapyUHD en el entorno de controladores SDR.')
        self.form.addRow(self.find_uhd)
        self.find_uhd.clicked.connect(lambda: self.detect_devices(driver='uhd'))
        self.network_device = self._choice('network_device', 'Dispositivo por red', (
            ('PlutoSDR / PlutoSky', 'pluto'), ('Servidor SoapyRemote', 'remote')))
        self.pluto_host = self._field('pluto_host', 'Dirección IP o nombre', '192.168.2.1')
        self.remote_host = self._field('remote_host', 'Dirección IP o nombre del servidor', '')
        self.remote_port = self._field('remote_port', 'Puerto del servidor', '55132')
        self.remote_driver = self._field('remote_driver', 'Controlador del SDR remoto (opcional)', '')
        self.remote_driver.setPlaceholderText('Por ejemplo rtlsdr, hackrf o uhd')
        self.pluto_transport = self._choice('pluto_transport', 'Formato I/Q de recepción', (
            ('Automático', None), ('CS8', 'CS8'), ('CS12', 'CS12'), ('CS16', 'CS16'),
            ('CS32', 'CS32'), ('CF32', 'CF32')))
        self.pluto_transport.setToolTip('El controlador indica qué formatos admite. En Pluto con Tezuka, «CS8 por libiio (Tezuka)» confirma IQ8 en el transporte. En los demás casos, el formato describe las muestras que entrega el controlador a la aplicación.')
        self.driver_button=QPushButton('Usar un entorno SDR externo…')
        self.driver_button.clicked.connect(self.select_driver)
        self.form.addRow(self.driver_button)
        self.reset_driver_button=QPushButton('Volver al entorno del instalador')
        self.reset_driver_button.clicked.connect(self.use_managed_driver)
        self.form.addRow(self.reset_driver_button)
        self.replay_button = QPushButton('Abrir grabación SigMF…')
        self.form.addRow(self.replay_button)
        self.replay_button.clicked.connect(self.choose_replay)
        self.play_recording = QPushButton('Reproducir grabación')
        self.play_recording.clicked.connect(self.play_replay)
        self.form.addRow(self.play_recording)
        self.raw_button=QPushButton('Importar binario I/Q…')
        self.raw_button.clicked.connect(self.choose_raw);self.form.addRow(self.raw_button)
        self.saved_reference=QPushButton('Abrir referencia del proyecto…')
        self.saved_reference.clicked.connect(self.choose_reference);self.form.addRow(self.saved_reference)
        self.replay_rate=self._field('replay_rate','Fs si falta en el archivo (Hz)','')
        self.replay_rate.setPlaceholderText('Usar metadata de SigMF')
        replay_actions=WrappingRow()
        self.replay_actions=replay_actions
        self.read_replay=QPushButton('Cargar intervalo…');self.read_replay.clicked.connect(self.select_replay_interval)
        self.copy_replay=QPushButton('Copiar grabación…');self.copy_replay.clicked.connect(self.copy_replay_archive)
        replay_actions.flow.addWidget(self.read_replay);replay_actions.flow.addWidget(self.copy_replay)
        self.form.addRow(replay_actions)
        self.replay_speed = self._choice('playback', 'Reproducción', (('Reloj nominal', 'nominal'), ('Acelerada', 'accelerated')))
        self.center = self._field('center_hz', 'Frecuencia central (Hz)', '0')
        self.rate = self._field('sample_rate_hz', 'Tasa solicitada (muestras/s)', '48000')
        self.rf_center = self._field('rf_center_hz', 'Frecuencia central RF (Hz)', '')
        self.rf_center.setPlaceholderText('433,92 MHz si lo dejás vacío')
        self.rf_rate = self._field('rf_sample_rate_hz', 'Tasa de recepción (muestras/s)', '')
        acquisition_heading = QLabel('Adquisición')
        acquisition_heading.setObjectName('workspaceSection')
        self.form.addRow(acquisition_heading)
        self.capture_mode = self._choice('capture_mode', 'Modo de recepción', (
            ('Por número de muestras', 'samples'), ('Por duración', 'duration'),
            ('Grabar hasta detener', 'continuous'), ('Ver en vivo sin guardar', 'monitor')))
        self.samples = self._field('samples', 'Muestras', '65536')
        self.duration = self._field('duration_s', 'Duración de señal (s)', '2')
        self.destination = self._choice('destination', 'Guardar en', (('Proyecto', 'memory'), ('Archivo SigMF', 'archive')))
        self.archive_button = QPushButton('Elegir archivo de grabación…')
        self.form.addRow(self.archive_button)
        self.archive_button.clicked.connect(self.choose_archive)
        self.datatype = self._choice('datatype', 'Precisión del archivo', (
            ('Flotante de 32 bits', 'f32_le'), ('Flotante de 64 bits', 'f64_le')))
        self.config_note = QLabel('')
        self.config_note.setObjectName('muted')
        self.config_note.setWordWrap(True)
        self.form.addRow(self.config_note)
        self.gain = self._field('gain_db', 'Ganancia manual (dB)', '')
        self.agc=QCheckBox('Activar ganancia automática (AGC)')
        self.fields['agc']=self.agc
        self.form.addRow(self.agc)
        self.agc.toggled.connect(self.gain.setDisabled)
        self.agc_mode = self._choice('agc_mode','Modo AGC del Pluto',(
            ('Predeterminado del equipo',None),('Lento · Slow','slow_attack'),
            ('Rápido · Fast','fast_attack'),('Híbrido · Hybrid','hybrid')))
        self.agc_mode.setToolTip('Se aplica al iniciar la recepción. Los modos disponibles dependen del equipo.')
        self.agc.toggled.connect(self.update_controls)
        self.bandwidth = self._field('bandwidth_hz', 'Ancho de banda del filtro RF (Hz)', '')
        self.bandwidth.setPlaceholderText('Automático · ajuste del receptor')
        self.bandwidth.setToolTip('Se aplica al iniciar RX. La ventana del espectro depende de la tasa de muestreo efectiva.')
        self.channel = self._field('channel', 'Canal RX', '0')
        self.channel.setToolTip('En Pluto, 0 selecciona RX1 y 1 selecciona RX2. Cambiá el canal con la recepción detenida.')
        self.antenna = self._field('antenna', 'Antena / puerto RF (opcional)', '')
        self.fft = self._field('nfft', 'Longitud FFT', '')
        self.windowing = self._choice('window', 'Ventana', (
            ('Hann', 'hann'), ('Hamming', 'hamming'), ('Rectangular', 'boxcar'), ('Blackman', 'blackman'),
            ('Blackman-Harris · cuatro términos', 'blackmanharris')))
        self.overlap = self._field('overlap_percent', 'Solapamiento (%)', '50')
        self.waterfall = self._field('waterfall_rows', 'Filas del waterfall', '64')
        self.average = self._field('average_windows', 'Ventanas para promediar PSD', '')
        self.average.setPlaceholderText('Todo el segmento')
        self.fps = self._field('fps', 'Actualización visual (Hz)', '30')
        self.live_spectrum = self._choice('live_spectrum','Ventanas del análisis en vivo',(
            ('Por intervalos · menor carga',False),('Todas · mayor carga',True)))
        self.live_spectrum.setToolTip('Por intervalos conserva el ancho completo de la FFT y evalúa menos ventanas por segundo.')
        self.remove_dc = QCheckBox('Quitar la media de cada ventana FFT')
        self.fields['remove_mean'] = self.remove_dc
        self.form.addRow(self.remove_dc)
        self.wall = self._field('wall_s', 'Límite de tiempo de captura (s)', '15')
        self.buffer = self._field('buffer_samples', 'Muestras por bloque', '')
        self.buffer.setPlaceholderText('Automático')
        self.processing = self._choice('processing', 'Procesamiento de la vista', (
            ('Sin procesar', 'raw'), ('Mezcla y diezmado (DDC)', 'ddc'), ('Filtro digital causal', 'filter')))
        self.offset = self._field('offset_hz', 'Trasladar a banda base el tono en (Hz)', '')
        self.decimate = self._field('decimation', 'Factor de diezmado de la vista', '1')
        self.numerator = self._field('numerator', 'Coeficientes del numerador b[k]', '1')
        self.denominator = self._field('denominator', 'Coeficientes del denominador a[k]', '1')
        advanced = (self.gain, self.bandwidth, self.antenna, self.fft, self.windowing,
                    self.overlap, self.waterfall, self.average, self.fps, self.live_spectrum, self.remove_dc, self.wall, self.buffer, self.processing,
                    self.offset, self.decimate, self.numerator, self.denominator,
                    self.driver_button, self.reset_driver_button)
        self.advanced = AdvancedOptions(self.form, advanced)
        self.calculate_button = QPushButton('Iniciar monitoreo' if live_workflow is not None else 'Iniciar recepción')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)
        self.tx_button=QPushButton('Abrir Transmisión SDR (TX) ↗')
        self.tx_button.clicked.connect(lambda: self.window.command_actions['sdr-tx'].trigger())
        self.form.addRow(self.tx_button)

        output = QWidget()
        results = QVBoxLayout(output)
        self.status = QLabel('Elegí la fuente y pulsá Iniciar monitoreo.' if live_workflow is not None else 'Configurá la fuente e iniciá la recepción.')
        self.status.setObjectName('instrumentStatus')
        self.status.setWordWrap(True)
        results.addWidget(self.status)
        actions = WrappingRow(output)
        self.stop_button = QPushButton('Detener y guardar')
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop)
        actions.flow.addWidget(self.stop_button)
        self.cancel_rx_button = QPushButton('Cancelar recepción')
        self.cancel_rx_button.setToolTip('Descarta esta recepción y conserva el resultado anterior.')
        self.cancel_rx_button.setEnabled(False)
        self.cancel_rx_button.clicked.connect(self.cancel_reception)
        actions.flow.addWidget(self.cancel_rx_button)
        self.pause_view = QPushButton('Pausar visor')
        self.pause_view.setCheckable(True)
        self.pause_view.setEnabled(False)
        self.pause_view.setToolTip('Congela la imagen. La recepción, el análisis y la grabación continúan.')
        self.pause_view.toggled.connect(self.toggle_view_pause)
        actions.flow.addWidget(self.pause_view)
        results.addWidget(actions)
        self.player = PlaybackBar(output)
        self.player.play.connect(self.play_replay)
        self.player.pause.connect(self.pause_replay)
        self.player.seek.connect(self.seek_replay)
        self.resume_after_seek = False
        results.addWidget(self.player)
        self.tabs = QTabWidget()
        results.addWidget(self.tabs, 1)
        self.sdr_view = SdrView(embedded=live_workflow is not None)
        self.help_fields = {**self.sdr_view.help_fields, 'replay_button': self.replay_button}
        if live_workflow is not None and live_workflow.monitors:
            for index, monitor in enumerate(live_workflow.monitors):
                view = self.sdr_view if index == 0 else SdrView(embedded=True)
                view.configure_monitor(monitor.view)
                self.tabs.addTab(view, monitor.name)
                self.tabs.setTabToolTip(index, f'{monitor.name} · salida de {monitor.source}')
                self._monitor_views[view] = (monitor.name, DisplayMailbox())
            if len(self._monitor_views) >= 2:
                compare = QPushButton('Comparar visores')
                names = [monitor.name for monitor in live_workflow.monitors[:2]]
                compare.setToolTip(f'Mostrar {names[0]} y {names[1]} mientras continúa la recepción.')
                compare.clicked.connect(self.show_monitor_pair)
                actions.flow.addWidget(compare)
        else:
            self.tabs.addTab(self.sdr_view, 'Vista RX')
            self.sdr_view.frequency.setCurrentIndex(self.sdr_view.frequency.findData('absolute'))
        self.report = ReportView()
        self.report_index = self.tabs.addTab(report_panel(self.report), 'Informe')
        capture = QWidget()
        capture_layout = QVBoxLayout(capture)
        self.segments = QComboBox()
        self.segments.setAccessibleName('Segmento de recepción')
        capture_layout.addWidget(self.segments)
        self.load_archive = QPushButton('Cargar un intervalo grabado…')
        self.load_archive.hide()
        self.load_archive.clicked.connect(self.select_archived_interval)
        capture_layout.addWidget(self.load_archive)
        self.export_record=QPushButton('Exportar intervalo SigMF…')
        self.export_record.setEnabled(False);self.export_record.clicked.connect(self.export_interval)
        capture_layout.addWidget(self.export_record)
        from .toolbox import ResultView
        self.record = ResultView()
        from .figure_representation import register_choices
        register_choices(self.record.canvas, ('Segmento de recepción', self.segments))
        capture_layout.addWidget(self.record, 1)
        self.record_index = self.tabs.addTab(capture, 'Registro')
        self.segments.currentIndexChanged.connect(self.show_record)
        titles = ('Fuente SDR','Salida del flujo') if live_workflow is not None else ('Recepción','Monitor y registros')
        self.workspace = ToolWorkspace(inputs, output, self, titles=titles)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.workspace)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.pull_frame)
        self.source_mode.currentIndexChanged.connect(self.update_controls)
        self.network_device.currentIndexChanged.connect(self.update_controls)
        self.devices.currentIndexChanged.connect(self.update_controls)
        self.devices.currentIndexChanged.connect(self._remember_device)
        self.pluto_transport.currentIndexChanged.connect(self.update_controls)
        self.capture_mode.currentIndexChanged.connect(self.update_controls)
        self.destination.currentIndexChanged.connect(self.update_controls)
        self.processing.currentIndexChanged.connect(self.update_controls)
        if live_workflow is not None:
            self.capture_mode.setCurrentIndex(self.capture_mode.findData('monitor'))
            self.form.setRowVisible(self.capture_mode,False)
            self.form.setRowVisible(self.tx_button,False)
            self.tabs.setTabVisible(self.record_index,False)
        self.update_controls()

    def show_monitor_pair(self):
        if self.monitor_pair is None:
            self.monitor_pair = QSplitter(Qt.Orientation.Horizontal)
            self.monitor_pair.setChildrenCollapsible(False)
            self.pair_views = {}
            self.pair_pending = {}
            self.pair_waiting = False
            self.pair_coordinates = {}
            for original, monitor in zip(self._monitor_views, self.live_workflow.monitors[:2]):
                panel = QWidget()
                layout = QVBoxLayout(panel)
                layout.setContentsMargins(4, 0, 4, 0)
                title = QLabel(f'{monitor.name} · {monitor.source}')
                title.setObjectName('surfaceTitle')
                title.setWordWrap(True)
                layout.addWidget(title)
                coordinates = QLabel('Esperando muestras…')
                coordinates.setObjectName('muted')
                coordinates.setAccessibleName('Intervalo de la señal del visor')
                layout.addWidget(coordinates)
                self.pair_coordinates[original] = coordinates
                view = SdrView(embedded=True)
                view.configure_monitor(monitor.view)
                layout.addWidget(view, 1)
                self.monitor_pair.addWidget(panel)
                self.pair_views[original] = view
            self.tabs.addTab(self.monitor_pair, 'Comparación')
        self.tabs.setCurrentWidget(self.monitor_pair)

    def _field(self, key, label, value):
        field = QLineEdit(value)
        field.setAccessibleName(label)
        self.fields[key] = field
        self.form.addRow(label, field)
        return field

    def _choice(self, key, label, choices):
        field = QComboBox()
        field.setAccessibleName(label)
        for name, value in choices:
            field.addItem(name, value)
        self.fields[key] = field
        self.form.addRow(label, field)
        return field

    def update_controls(self, *_):
        source, capture = self.source_mode.currentData(), self.capture_mode.currentData()
        network = source == 'network'
        physical = source == 'hardware' or network
        remote = network and self.network_device.currentData() == 'remote'
        selected = self.devices.currentData() if source=='hardware' else None
        direct_pluto = network and not remote or (selected is not None and selected.driver in ('plutosdr','tezuka')
                                                  and dict(selected.address).get('uri','').startswith(('usb:','ip:')))
        self.rf_rate.setPlaceholderText('Usar Fs actual del Pluto' if direct_pluto else f'{self.default_hardware_rate(selected):.4g} muestras/s si lo dejás vacío')
        monitoring = capture == 'monitor'
        self.fft.setPlaceholderText('Automática · según la tasa efectiva' if physical and monitoring and self.live_workflow is None
                                    else 'Automática · 1024 puntos')
        archive = not monitoring and (self.destination.currentData() == 'archive' or capture == 'continuous')
        for field, visible in ((self.devices, source == 'hardware'), (self.find_devices, source == 'hardware'),
                               (self.play_recording, source == 'replay' and self.live_workflow is None),
                               (self.find_uhd, source == 'hardware'),
                               (self.replay_button, source == 'replay'),(self.raw_button,source=='replay' and self.live_workflow is None),
                               (self.saved_reference,source=='replay' and self.live_workflow is None),(self.replay_rate,source=='replay'),
                               (self.replay_actions,source=='replay' and self.live_workflow is None),(self.replay_speed, not physical),
                               (self.center, source == 'virtual'), (self.rate, source == 'virtual'),
                               (self.rf_center, physical), (self.rf_rate, physical),
                               (self.network_device,network),(self.pluto_host,network and not remote),
                               (self.remote_host,remote),(self.remote_port,remote),(self.remote_driver,remote),
                               (self.pluto_transport,physical),(self.channel,physical),
                               (self.agc,physical),(self.agc_mode,direct_pluto and self.agc.isChecked()),
                               (self.samples, capture == 'samples'), (self.duration, capture == 'duration'),
                               (self.destination, not monitoring),
                               (self.archive_button, archive), (self.datatype, archive)):
            self.form.setRowVisible(field, visible)
        for field in (self.read_replay,self.copy_replay):
            field.setEnabled(self._replay_path is not None)
        self.play_recording.setEnabled(self._replay_path is not None and self._job is None)
        self.player.setVisible(source == 'replay' and monitoring and self.player.recording is not None)
        self.replay_rate.setEnabled(self._replay_reference is None)
        self.destination.setEnabled(capture != 'continuous')
        self.advanced.set_relevant(self.wall, not monitoring)
        self.advanced.set_relevant(self.live_spectrum,monitoring and physical)
        override = configured_driver_python(sdr=True)
        managed = managed_sdr_root() is not None
        self.form.setRowVisible(self.tx_button,self.live_workflow is None)
        self.advanced.set_relevant(self.driver_button, physical)
        self.advanced.set_relevant(self.reset_driver_button, physical and bool(override) and managed)
        self.driver_button.setToolTip(override or 'Opción avanzada para un entorno propio con SoapySDR.')
        for field in (self.gain, self.bandwidth, self.antenna):
            self.advanced.set_relevant(field, physical)
        processing = self.processing.currentData()
        self.advanced.set_relevant(self.processing, self.live_workflow is None)
        for field in (self.offset, self.decimate):
            self.advanced.set_relevant(field, processing == 'ddc')
        for field in (self.numerator, self.denominator):
            self.advanced.set_relevant(field, processing == 'filter')
        note = ''
        if source == 'hardware' and not self.devices.count():
            note = ('Conectá el receptor y pulsá Buscar dispositivos.' if managed or override else
                    'Para detectar equipos, elegí un entorno SoapySDR en Opciones avanzadas o usá la edición instalable.')
        elif source == 'hardware' and selected is None:
            note = ('El receptor anterior ya no está disponible. Elegí otro equipo.' if self._last_device
                    else 'Elegí el receptor que querés usar antes de iniciar la recepción.')
        elif network and not remote and self.pluto_transport.currentData() == 'CS8':
            note = 'Para tasas altas con PlutoSky y Tezuka, conectá el puerto Ethernet gigabit y usá su IP.'
        elif source == 'replay' and self._replay_path is not None:
            note = 'Reproducí con el reloj del archivo o cargá un intervalo para analizarlo.'
        self.config_note.setText(note)
        self.form.setRowVisible(self.config_note,bool(note))

    @staticmethod
    def default_hardware_rate(descriptor):
        driver=descriptor.driver if descriptor is not None else 'plutosdr'
        return {'rtlsdr':2.4e6,'hackrf':8e6}.get(driver,2.5e6)

    def _remember_device(self, *_):
        if self.devices.currentData() is not None:
            self._last_device = self.devices.currentData()

    def detect_devices(self, *, driver=None):
        if self._job is not None or self.window._workers:return
        self._scan_generation += 1
        generation = self._scan_generation
        python=configured_driver_python(sdr=True)
        def lookup():
            try:
                return discover_isolated_soapy(driver=driver, python=python),''
            except SdrError as error:
                return (),str(error)

        def accepted(receipt):
            from shiboken6 import isValid
            devices,error=receipt
            if (not isValid(self) or generation != self._scan_generation
                    or self.source_mode.currentData()!='hardware'):return
            previous = self._last_device
            with QSignalBlocker(self.devices):
                self.devices.clear()
                for device in devices:
                    self.devices.addItem(device.label, device)
                index = next((i for i,device in enumerate(devices) if device==previous),-1)
                self.devices.setCurrentIndex(0 if previous is None and len(devices)==1 else index)
            self._remember_device()
            self.update_controls()
            if error:
                self.workspace.show_input_issue(error)
                return
            self.workspace.clear_input_issue()
            if not devices:
                self.config_note.setText('Revisá la conexión del USRP y el módulo SoapyUHD del Python de controladores.'
                                         if driver == 'uhd' else 'No se encontraron receptores. Revisá la conexión USB y volvé a buscar.')
        self.window._run_view_operation('Detectando los equipos SDR…',lookup,accepted)

    def select_driver(self):
        if choose_driver_python(self,sdr=True):
            self._scan_generation += 1
            self.devices.clear()
            self.workspace.clear_input_issue()
            self.update_controls()

    def use_managed_driver(self):
        reset_sdr_driver_python()
        self._scan_generation += 1
        self.devices.clear()
        self.workspace.clear_input_issue()
        self.update_controls()

    def choose_replay(self):
        if self.window._workers:return
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir grabación SigMF', '', 'SigMF (*.sigmf *.sigmf-meta)')
        if path:
            self.set_replay_path(Path(path))
            self.capture_mode.setCurrentIndex(self.capture_mode.findData('monitor'))
            try:
                self.prepare_replay()
            except (ValueError, OSError, MemoryError) as error:
                self.workspace.show_input_issue(str(error))

    def set_replay_path(self,path,reference=None,reference_id=None):
        self.player.recording = None
        self.player.hide()
        self._replay_path=Path(path)
        self._replay_reference=reference
        self._replay_reference_id=reference_id
        self.replay_rate.clear()
        self.replay_button.setText(self._replay_path.name)
        self.source_mode.setCurrentIndex(self.source_mode.findData('replay'))
        self.update_controls()

    def prepare_replay(self):
        from .import_progress import read_with_progress
        source, reference, rate = self.replay_settings()
        recording = read_with_progress(self, self.open_replay, source, reference, rate,
                                       title='Verificando grabación SigMF…')
        if recording is not None:
            self.player.load(recording)
            self.workspace.show_results()
            self.tabs.setCurrentIndex(0)
            self.sdr_view.clear_frame()
            self.status.setText('Elegí el tramo y pulsá Reproducir.')
        return recording

    def play_replay(self):
        if self._job is not None or self.window._workers or self._replay_path is None:
            return
        self.capture_mode.setCurrentIndex(self.capture_mode.findData('monitor'))
        self.calculate()

    def pause_replay(self):
        if not self.player.active or self.player.clock is None:
            return
        if self.player.paused:
            self.player.clock.resume()
        else:
            self.player.clock.pause()
        self.player.set_state(True, not self.player.paused)

    def seek_replay(self, position):
        if self.player.recording is None:
            return
        self.player.place(position)
        self.sdr_view.clear_frame()
        if self.player.active:
            self.resume_after_seek = not self.player.paused and position < self.player.end
            self.cancel_reception()

    def resume_seek(self):
        if self.resume_after_seek:
            self.resume_after_seek = False
            self.play_replay()

    def choose_raw(self):
        if self.window._workers:return
        from .raw_iq_dialog import RawIqDialog
        dialog=RawIqDialog(self.window)
        try:
            if dialog.exec() and dialog.draft is not None:
                self.import_raw(dialog.draft)
        finally:
            dialog.deleteLater()

    def import_raw(self,draft):
        from .raw_iq_application import archive_raw_record
        def accepted(reference):
            key=self.window.publish(reference,title='Referencia de archivo I/Q importado',operation='Importar I/Q binario')
            self.set_replay_path(draft.destination,reference,key)
            self.status.setText('Archivo binario importado y verificado. Podés cargar un intervalo o reproducirlo.')
            self.report.set_readable(Summary('Importación binaria I/Q',[Section('Registro SigMF',rows=[
                ('Archivo',reference['path_hint']),('Muestras',reference['samples']),('Fs (Hz)',reference['sample_rate_hz']),
                ('Formato',draft.request.datatype),('Escala',draft.request.scale),('Desplazamiento de código',draft.request.code_offset),
                ('Centro (Hz)',draft.request.center_hz if draft.request.center_hz is not None else 'No declarado')],
                paragraphs=['Los códigos originales se conservaron y su SHA-512 se verificó.'])]))
            self.tabs.setCurrentIndex(self.report_index)
        self.window._run_operation('Verificando e importando I/Q binario…',
                                   lambda:archive_raw_record(draft.source,draft.destination,draft.request),accepted)

    def choose_reference(self,key=None):
        if self.window._workers:return
        if key is None or isinstance(key,bool):
            key=self.window.choose_record('calculation',data_kinds={'sigmf_recording'})
        if not key:return
        try:reference=self.window.project.get(key)
        except KeyError:
            self.workspace.show_input_issue('La referencia SigMF ya no está en el proyecto. Volvé a elegirla.')
            return
        path,_=QFileDialog.getOpenFileName(self,'Ubicar la grabación de la referencia','','SigMF (*.sigmf *.sigmf-meta)')
        if not path:return
        def accepted(recording):
            self.set_replay_path(Path(path),recording.reference(),key)
            self.capture_mode.setCurrentIndex(self.capture_mode.findData('monitor'))
            self.player.load(recording)
            self.workspace.show_results()
            self.status.setText('Referencia SigMF verificada. Podés recuperar intervalos o reproducirla.')
        self.window._run_view_operation('Verificando las huellas de la referencia…',
                                        lambda:verify_sigmf_reference(reference,path),accepted)

    def replay_settings(self):
        source=self._replay_path
        if source is None:raise ValueError('Elegí el archivo SigMF de entrada.')
        reference=self._replay_reference
        rate=self.optional(self.replay_rate) if reference is None else None
        return source,reference,rate

    @staticmethod
    def open_replay(source,reference,rate):
        return (verify_sigmf_reference(reference,source) if reference is not None
                else open_sigmf(source,rate_override=rate))

    def replay_parent(self,reference):
        key=self._replay_reference_id
        if key:
            try:
                original=self.window.project.get(key)
                if all(original.get(field)==value for field,value in reference.items() if field!='path_hint'):
                    return key
            except (KeyError,AttributeError):pass
        key=self.window.publish(reference,title='Referencia SigMF de origen',operation='Abrir grabación SigMF')
        self._replay_reference_id=key
        return key

    def select_replay_interval(self):
        if self.window._workers:return
        try:source,reference,rate=self.replay_settings()
        except (ValueError,TypeError) as error:self.workspace.show_input_issue(str(error));return
        def verified(recording):
            from PySide6.QtWidgets import QInputDialog
            ref=recording.reference()
            first_end=recording.index.captures[1].offset if len(recording.index.captures)>1 else ref['samples']
            value,ok=QInputDialog.getText(self,'Cargar intervalo SigMF',
                f"{ref['samples']:,} muestras · {len(recording.index.captures)} segmento(s).\n"
                'Desplazamientos inicio:fin (fin excluido; dentro de un único segmento):',
                text=f'0:{min(4096,first_end)}')
            if not ok:return
            try:start,stop=(int(part.strip()) for part in value.split(':'))
            except ValueError:
                self.workspace.show_input_issue('Indicá dos enteros separados por dos puntos.');return
            def accepted(signal):
                parent=self.replay_parent(ref)
                self._replay_reference=ref
                self.update_controls()
                key=self.window.publish(signal,operation='Importar intervalo SigMF',parents=[parent])
                self.segments.addItem(signal.name,key);self.segments.setCurrentIndex(self.segments.count()-1)
                self.tabs.setCurrentIndex(self.record_index)
                self.status.setText(f'Intervalo verificado · {len(signal.values):,} muestras')
            self.window._run_operation('Leyendo muestras del intervalo…',
                                       lambda:recording.read_signal(start=start,stop=stop),accepted)
        self.window._run_view_operation('Verificando grabación SigMF…',
                                        lambda:self.open_replay(source,reference,rate),verified)

    def output_sigmf(self,title,suggestion):
        selected,_=QFileDialog.getSaveFileName(self,title,suggestion,'SigMF (*.sigmf)')
        if not selected:return None
        if selected.lower().endswith('.sigmf'):return Path(selected)
        path=Path(selected+'.sigmf')
        if path.exists() and QMessageBox.question(self,'Reemplazar archivo SigMF',
                f'¿Reemplazar {path.name} al finalizar la operación?',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            return None
        return path

    def copy_replay_archive(self):
        if self.window._workers:return
        try:source,reference,rate=self.replay_settings()
        except (ValueError,TypeError) as error:self.workspace.show_input_issue(str(error));return
        output=self.output_sigmf('Copiar grabación sin recodificar',source.stem+'-copia.sigmf')
        if output is None:return
        def run():
            recording=self.open_replay(source,reference,rate)
            return recording.reference(),copy_sigmf(recording,output)
        def accepted(result):
            original,copied=result
            parent=self.replay_parent(original)
            self._replay_reference=original
            self.update_controls()
            self.window.publish(copied,title='Copia de grabación SigMF',operation='Copiar SigMF',parents=[parent])
            journal=getattr(self.window,'_result_journal',None)
            if journal is not None:journal.reported(result,outputs_registered=True)
            self.status.setText('Grabación copiada con las mismas muestras, capturas y anotaciones.')
        self.window._run_operation('Copiando SigMF con integridad…',run,accepted)

    def choose_archive(self):
        if self.window._workers:return
        path=self.output_sigmf('Grabar recepción SigMF','recepcion.sigmf')
        if path:
            self._archive_path = path
            self.archive_button.setText(self._archive_path.name)

    @staticmethod
    def optional(field):
        return real_field(field) if field.text().strip() else None

    def processor(self):
        if self.live_workflow is not None:
            return self.live_workflow
        processing = self.processing.currentData()
        if processing == 'filter':
            transfer = Transfer(real_list(self.numerator.text()), real_list(self.denominator.text()), domain='digital')
            return StreamingFilter(transfer)
        if processing == 'ddc':
            ratio = integer_field(self.decimate, minimum=1, maximum=128)
            return ConversionPlan('ddc', self.optional(self.offset) or 0., PolyphasePlan.antialias(1, ratio))
        return None

    def calculate(self):
        if self._job is not None or getattr(self.window, '_workers', ()):
            return
        try:
            mode = self.source_mode.currentData()
            descriptor = self.devices.currentData() if mode == 'hardware' else None
            if mode=='network':
                if self.network_device.currentData()=='pluto':
                    descriptor=pluto_network_descriptor(self.pluto_host.text())
                else:
                    descriptor=remote_network_descriptor(self.remote_host.text(),
                        integer_field(self.remote_port,minimum=1,maximum=65535,default=55132),
                        self.remote_driver.text().strip() or None)
            playback = self.replay_speed.currentData()
            source = self._replay_path if mode == 'replay' else None
            replay_reference=replay_rate=None
            if mode == 'hardware' and descriptor is None:
                raise ValueError('Buscá y elegí un equipo SDR.')
            encoding=self.pluto_transport.currentData()
            if descriptor is not None and encoding:
                descriptor=replace(descriptor,address=tuple(sorted({**dict(descriptor.address),'signallab_rx_format':encoding}.items())))
            if mode == 'replay' and source is None:
                raise ValueError('Elegí el archivo SigMF para reproducir.')
            if mode=='replay':
                source,replay_reference,replay_rate=self.replay_settings()
            capture_mode = self.capture_mode.currentData()
            monitoring = capture_mode == 'monitor'
            track = source is not None and monitoring and self.live_workflow is None
            interval = recording = clock = None
            if track:
                recording = self.player.recording
                if recording is None:
                    recording = self.prepare_replay()
                    if recording is None:
                        return
                if self.player.position >= self.player.end:
                    self.player.place(self.player.start)
                interval = self.player.position, self.player.end
                clock = PlaybackClock()
            target = not monitoring and (self.destination.currentData() == 'archive' or capture_mode == 'continuous')
            if target and self._archive_path is None:
                raise ValueError('Elegí el archivo donde querés grabar la recepción.')
            path = self._archive_path if target else None
            n = integer_field(self.samples, minimum=1) if capture_mode == 'samples' else None
            duration = real_field(self.duration, minimum=0, strict=True) if capture_mode == 'duration' else None
            max_secs = None if monitoring else real_field(self.wall, minimum=0, strict=True)
            hardware = descriptor is not None
            options = AcquisitionOptions(n,duration,max_secs,first_sample_timeout_s=8. if hardware else None)
            if self.live_record is not None:
                from .experimental_signal import SampleBlock
                from .experimental_generation import GeneratorPlan
                from .stream_generation import ContinuousGenerator
                record_context=(self.live_record.context if isinstance(self.live_record,(GeneratorPlan,ContinuousGenerator)) else
                                SampleBlock.from_signal(self.live_record,stop=1).context)
                rate,center=record_context.clock.sample_rate_hz,record_context.center_hz
            elif hardware:
                rate=real_field(self.rf_rate,minimum=0,strict=True,default=self.default_hardware_rate(descriptor))
                center=real_field(self.rf_center,default=DEFAULT_RF_CENTER_HZ)
            else:
                rate = real_field(self.rate, minimum=0, strict=True) if source is None else 1.
                center = real_field(self.center) if source is None else 0.
            pluto_iio = bool(hardware and descriptor.driver in ('plutosdr','tezuka')
                             and dict(descriptor.address).get('uri','').startswith(('usb:','ip:')))
            block_size = (262_144 if pluto_iio and (rate>=WIDEBAND_MONITOR_RATE or not self.rf_rate.text().strip()) else 65_536 if pluto_iio
                          else 32_768 if hardware else 4096)
            flow_limit = self.live_workflow.input_limit if self.live_workflow else None
            buffer = integer_field(self.buffer, minimum=1, maximum=flow_limit,
                                   default=min(block_size, flow_limit) if flow_limit is not None else block_size)
            request = SdrConfiguration(center, rate,
                                       bandwidth_hz=self.optional(self.bandwidth) if hardware else None,
                                       gain_db=self.optional(self.gain) if hardware and not self.agc.isChecked() else None,
                                       agc=hardware and self.agc.isChecked(),
                                       antenna=(self.antenna.text().strip() or None) if hardware else None,
                                       channel=integer_field(self.channel, minimum=0) if hardware else 0,
                                       buffer_samples=buffer,
                                       agc_mode=self.agc_mode.currentData() if pluto_iio and self.agc.isChecked() else None)
            if pluto_iio:
                options=replace(options,follow_device_rate=not self.rf_rate.text().strip())
                if monitoring and request.buffer_samples >= 262_144:
                    options = replace(options, queue_blocks=32, queue_bytes=128*1024**2)
                address = dict(descriptor.address)
                if encoding in (None,'CF32','CS16'):
                    address['signallab_pluto_iio'] = '1'
                if request.channel==1:
                    address['signallab_second_rx'] = '1'
                descriptor = replace(descriptor,address=tuple(sorted(address.items())))
            automatic_fft = hardware and monitoring and self.live_workflow is None and not self.fft.text().strip()
            length = integer_field(self.fft, minimum=2, maximum=65_536, default=1024)
            overlap = int(length*real_field(self.overlap, minimum=0, maximum=99.999)/100)
            spectrum = StreamingSpectrumPlan(length, overlap, length, self.windowing.currentData(),
                                             remove_mean=self.remove_dc.isChecked())
            analysis=self.live_workflow.analysis if self.live_workflow is not None else None
            if analysis is not None and analysis.spectrum is not None:
                spectrum=analysis.spectrum
            fps = real_field(self.fps, minimum=1, maximum=60)
            if track:
                fps = min(fps, 20)
            average = integer_field(self.average, minimum=1) if self.average.text().strip() else None
            view = DisplayOptions(spectrum, frames_per_second=fps, average_windows=average,
                                  waterfall_rows=min(integer_field(self.waterfall, minimum=1),2_097_152//spectrum.nfft),processor=self.processor(),
                                  full_live_spectrum=self.live_spectrum.currentData(), automatic_fft=automatic_fft)
            file_precision = self.datatype.currentData()
            python=configured_driver_python(sdr=True) if hardware else None
        except (ValueError, TypeError, MemoryError, OSError) as error:
            self.workspace.show_input_issue(str(error))
            return

        self._stop = Event()
        self._rx_rate_anchor = self._display_rate = None
        self._monitoring = monitoring
        if track:
            self.resume_after_seek = False
            self._playback_start = interval[0]
            self.player.clock = clock
            self.player.set_state(True)
            self.play_recording.setEnabled(False)
        self._cancelling_rx = False
        self._mailbox = DisplayMailbox()
        mailbox, stop = self._mailbox, self._stop
        for monitor_view,(name,_) in self._monitor_views.items():
            self._monitor_views[monitor_view] = (name,DisplayMailbox())
            monitor_view.clear_frame()
        if self.monitor_pair is not None:
            self.pair_pending.clear()
            self.pair_waiting = False
            for coordinates in self.pair_coordinates.values():
                coordinates.setText('Esperando muestras…')
            for pair_view in self.pair_views.values():
                pair_view.clear_frame()
        monitor_mailboxes = {name: box for name, box in self._monitor_views.values()}
        if monitoring and self.live_workflow is None:
            self.window.set_calculation_elapsed(self.window.desktop_keys.active_page(), None)
        if self.sdr_view not in self._monitor_views:
            self.sdr_view.clear_frame()
        self.status.setText('Preparando RX…')
        self.pause_view.setChecked(False)
        self.pause_view.setEnabled(not track)
        self.stop_button.setText('Detener flujo' if self.live_workflow is not None else
                                 'Detener recepción' if monitoring else 'Detener y guardar')
        self.stop_button.setEnabled(True)
        self.cancel_rx_button.setEnabled(True)
        self.calculate_button.setEnabled(False)
        self.tx_button.setEnabled(False)
        self.bandwidth.setEnabled(False)
        self.channel.setEnabled(False)
        self.agc.setEnabled(False)
        self.agc_mode.setEnabled(False)
        self.tabs.setCurrentIndex(0)
        self.workspace.show_results()
        if self.live_workflow is not None:
            self.workspace.set_output_expanded(True)

        def run():
            effective = request
            representation = 'iq'
            if descriptor is not None:
                device = IsolatedSoapySdr(descriptor,python=python)
            elif self.live_record is not None:
                device=VirtualSdr(self.live_record,playback='nominal')
            elif source is not None:
                replay = recording or self.open_replay(source,replay_reference,replay_rate)
                if path is not None and path.resolve() in (replay.path, replay.data_path):
                    raise ValueError('Elegí otra salida para conservar el archivo que estás reproduciendo.')
                offset = interval[0] if interval else 0
                context = next(c.context for c in reversed(replay.index.captures) if c.offset <= offset)
                representation = context.representation
                effective = replace(request, sample_rate_hz=context.clock.sample_rate_hz, center_hz=context.center_hz)
                device = VirtualSdr(replay, playback=playback, interval=interval, clock=clock)
            else:
                device = virtual_noise_source(request, playback=playback)
            encoding = IQEncoding(('c' if representation == 'iq' else 'r')+file_precision) if path is not None else None
            try:
                return acquire(device,effective,options,path=path,encoding=encoding,display=view,
                               mailbox=mailbox,stop=stop,monitor=monitoring,monitor_mailboxes=monitor_mailboxes)
            except SdrError as error:
                raise ValueError(str(error)) from error

        launch = self.window._run_view_operation if monitoring else self.window._run_operation
        launch('Recibiendo muestras SDR…',run,
               lambda value: self.accept(value,path,monitoring=monitoring), on_start=self.bind_transfer)
        self.timer.start(max(16, round(1000/fps)))

    def bind_transfer(self, worker):
        self._job = worker
        worker.signals.finished.connect(self.finish_transfer, Qt.ConnectionType.QueuedConnection)
        worker.signals.failed.connect(self.finish_transfer, Qt.ConnectionType.QueuedConnection)

    def open_burst(self, source_id=None):
        if self._job is not None or self.window._workers:return
        from .sdr_burst_dialog import SdrBurstDialog
        mode=self.source_mode.currentData()
        descriptor=self.devices.currentData() if mode=='hardware' else None
        if mode=='network':
            try:
                descriptor=(pluto_network_descriptor(self.pluto_host.text()) if self.network_device.currentData()=='pluto'
                            else remote_network_descriptor(self.remote_host.text(),integer_field(self.remote_port,minimum=1,maximum=65535,default=55132),self.remote_driver.text().strip() or None))
            except ValueError as error:
                self.workspace.show_input_issue(str(error));return
        dialog=SdrBurstDialog(self.window,descriptor)
        try:
            if source_id and not isinstance(source_id,bool):
                try:dialog.set_source(source_id,self.window.project.get(source_id))
                except (ValueError,TypeError,KeyError) as error:dialog.issue.setText(str(error))
            if dialog.exec() and dialog.draft is not None:self.start_burst(dialog.draft)
        finally:
            dialog.deleteLater()

    def start_burst(self,draft):
        if self._job is not None or self.window._workers:return
        from .sdr_tx import prepare_burst
        self._stop=Event();stop=self._stop
        self._mailbox=None
        device, run = prepare_burst(draft, stop)
        self._tx_device=device
        label='Loopback digital' if device.descriptor.virtual else 'TX FÍSICO AUTORIZADO'
        self.status.setText(label+' · preparando ráfaga…')
        self.calculate_button.setEnabled(False);self.tx_button.setEnabled(False)
        self.stop_button.setText('Detener ráfaga');self.stop_button.setEnabled(True)
        self.workspace.show_results()

        self.window._run_operation(label+' · ráfaga en curso…',run,lambda result:self.accept_burst(result,draft.source_id),
                                   on_start=self.bind_transfer)
        self.timer.start(50)

    def accept_burst(self,result,source_id):
        self.pull_frame(success=True)
        receipt=result.receipt
        from .sdr_tx import publish_burst
        _, record = publish_burst(self.window, result, source_id)
        if record is not None:
            self.segments.addItem(result.loopback.name,record)
            self.segments.setCurrentIndex(self.segments.count()-1)
        settings=receipt['configuration']['effective']
        label='Loopback digital' if receipt['mode']=='digital_loopback' else 'Ráfaga TX física'
        self.report.set_readable(Summary(label,[Section('Comprobante de la ráfaga',rows=[
            ('Modo',label),('Estado','Completada' if receipt['finish']=='completed' else 'Detenida'),
            ('Muestras solicitadas',receipt['requested_samples']),('Muestras aceptadas',receipt['accepted_samples']),
            ('Canal TX',settings['channel']+1 if receipt['mode']=='physical' else 'Loopback'),
            ('Frecuencia central (Hz)',settings['center_hz']),('Fs (Hz)',settings['sample_rate_hz']),
            ('Ganancia efectiva (dB)',settings['gain_db']),('Duración límite (s)',receipt['maximum_seconds'])
        ],paragraphs=['En TX físico el conteo es el informado por el controlador. La medición de RF requiere una verificación física.'])]))
        self.status.setText(f"{label} finalizada · {receipt['accepted_samples']:,} muestras aceptadas")
        self.tabs.setCurrentIndex(self.report_index)

    def stop(self):
        if self._stop is not None:
            if self.player.active:
                self.player.clock.resume()
            self._stop.set()
            self.stop_button.setEnabled(False)
            if self._tx_device is not None:
                message = 'Deteniendo la ráfaga…'
            else:
                message = 'Deteniendo la recepción…' if self._monitoring else 'Guardando las muestras recibidas…'
            self.status.setText(message)

    def cancel_reception(self):
        if self._job not in self.window._workers or self._tx_device is not None:
            return
        self._cancelling_rx = True
        self._job.cancel_event.set()
        self._stop.set()
        self.stop_button.setEnabled(False)
        self.cancel_rx_button.setEnabled(False)
        self.status.setText('Cancelando recepción…')

    def finish_transfer(self, worker, _):
        if worker is self._job:
            self.pull_frame()

    def toggle_view_pause(self, paused):
        self.pause_view.setText('Reanudar visor' if paused else 'Pausar visor')
        self._rx_rate_anchor = None
        if self._job is not None:
            self.pull_frame()

    def pull_frame(self, *, success=False):
        tx=self._tx_device
        if tx is not None and tx.telemetry.state=='transmitting' and self._stop is not None and not self._stop.is_set():
            self.status.setText(('Loopback digital activo' if tx.descriptor.virtual else 'TX FÍSICO ACTIVO')+
                                f' · {tx.telemetry.transmitted_samples:,} muestras aceptadas')
        # While paused, leave the latest frame in the bounded mailbox. The
        # acquisition worker and the telemetry path continue independently.
        paused = self.pause_view.isChecked() and not success and self._job in self.window._workers
        frame = self._mailbox.take() if self._mailbox is not None and not paused else None
        if frame is not None and not self._cancelling_rx:
            self.sdr_view.update_frame(frame)
        if self._monitor_views and not self._cancelling_rx and not paused:
            self.update_visible_monitors()
        status = self._mailbox.status if self._mailbox is not None else None
        if self.player.active and status is not None and not self._cancelling_rx:
            self.player.place(self._playback_start + status[0].samples)
        if self.player.active and self.player.paused:
            self.status.setText('Reproducción en pausa · ' + self.player.elapsed.text())
        if status is not None and not self._cancelling_rx and not self.player.paused and self._stop is not None and not self._stop.is_set():
            telemetry, continuity, queue = status
            now = monotonic()
            refresh_status = self._rx_rate_anchor is None or now-self._rx_rate_anchor[0]>=.5
            if self._rx_rate_anchor is None:
                self._rx_rate_anchor = (now,telemetry.samples)
            elif now-self._rx_rate_anchor[0] >= .5:
                then,previous = self._rx_rate_anchor
                self._display_rate = (telemetry.samples-previous)/(now-then)
                self._rx_rate_anchor = (now,telemetry.samples)
            rate = f' · {self._display_rate/1e6:.2f} MS/s' if self._display_rate is not None else ''
            if refresh_status:
                display = 'Visor en pausa · ' if paused else ''
                self.status.setText(f'{display}RX activo{rate} · {telemetry.samples:,} recibidas · {continuity.received_samples:,} procesadas · '
                                    f'{telemetry.known_lost_samples:,} perdidas en recepción · '
                                    f'{queue.rejected_samples:,} descartadas por la cola · '
                                    f'{telemetry.unknown_loss_events} eventos RX sin conteo · {continuity.restarts} reinicios · '
                                    f'{self._mailbox.replaced:,} cuadros sustituidos en el visor')
        if self._job is not None and self._job not in self.window._workers:
            self.timer.stop()
            cancelled = self._cancelling_rx
            self._cancelling_rx = False
            self._job = None
            if self.resume_after_seek:
                QTimer.singleShot(0, self.resume_seek)
            self.pause_view.setChecked(False)
            self.pause_view.setEnabled(False)
            self._stop = None
            self._monitoring = False
            if self.player.active:
                self.player.set_state(False)
                self.player.clock = None
                self.play_recording.setEnabled(True)
            self._tx_device=None
            self.calculate_button.setEnabled(True)
            self.tx_button.setEnabled(True)
            self.bandwidth.setEnabled(True)
            self.channel.setEnabled(True)
            self.agc.setEnabled(True)
            self.agc_mode.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.cancel_rx_button.setEnabled(False)
            self.stop_button.setText('Detener y guardar')
            if cancelled:
                self.status.setText('Recepción cancelada. Se conservó la captura anterior.')
            elif not success:
                self.status.setText('Ráfaga interrumpida. Consultá el estado del cálculo.' if tx is not None else 'Recepción interrumpida. Consultá el estado del cálculo.')

    def accept(self, result, path, *, monitoring=False):
        replaying = self.player.active
        self.pull_frame(success=True)
        if monitoring:
            journal = getattr(self.window, '_result_journal', None)
            if journal is not None:
                journal.reported(result, outputs_registered=True)
        else:
            self.store_capture(result, path)
        timing = result.configuration.effective
        reason = {'source_end': 'Fin de la fuente', 'sample_limit': 'Cantidad solicitada recibida',
                  'wall_limit': 'Límite de tiempo', 'user_stop': 'Detención manual'}[result.finish_reason]
        sample_label = 'Muestras procesadas' if monitoring else 'Muestras guardadas'
        target = 'Monitoreo sin límite de tiempo' if monitoring else 'Según límite de tiempo'
        rows = [('Estado', reason), ('Muestras recibidas del controlador', result.telemetry.samples),
                (sample_label, result.continuity.received_samples),
                ('Muestras solicitadas', result.requested_samples if result.requested_samples is not None else target),
                ('Tasa solicitada (muestras/s)', result.configuration.requested.sample_rate_hz),
                ('Tasa efectiva (muestras/s)', timing.sample_rate_hz), ('Centro efectivo (Hz)', timing.center_hz if timing.center_hz is not None else 'No declarado en el archivo'),
                ('Filtro RF solicitado (Hz)', result.configuration.requested.bandwidth_hz or 'Automático'),
                ('Filtro RF efectivo (Hz)', timing.bandwidth_hz or 'Sin lectura del equipo'),
                ('Pérdidas conocidas informadas por la fuente RX', result.telemetry.known_lost_samples),
                ('Eventos de pérdida RX sin conteo', result.telemetry.unknown_loss_events),
                ('Desbordamientos informados por el controlador', result.telemetry.overflows),
                ('Lecturas vencidas del controlador', result.telemetry.timeouts),
                ('Reconexiones recuperadas',result.recoveries),('Reinicios de segmento',result.continuity.restarts),
                ('Muestras descartadas por la cola de análisis', result.queue.rejected_samples),
                ('Cuadros sustituidos antes de dibujarse', result.display_replacements),
                ('Pico de la cola (bytes)', result.queue.peak_bytes), ('Tiempo de recepción (s)', result.elapsed_s)]
        if monitoring:
            rows.append(('Grabación', 'Sin guardar'))
        if result.input_encoding:
            rows.append(('Canal RX efectivo (índice)',timing.channel))
            rows.append(('Formato I/Q de recepción',result.input_encoding))
            rows.append(('Antena / puerto RF efectivo',timing.antenna or 'Sin lectura del equipo'))
            rows.append(('Ganancia', 'Automática (AGC)' if timing.agc else f'{timing.gain_db:g} dB' if timing.gain_db is not None else 'Sin lectura del equipo'))
        if (refill := result.rx_refill) is not None:
            if refill['reading_ns']:
                rows.append(('Lectura de libiio en el último tramo (MB/s)', f"{1000*refill['bytes']/refill['reading_ns']:.2f}"))
            rows.append(('Tiempo de espera por espacio en el anillo (s)', f"{refill['waiting_ns']/1e9:.3f}"))
        if timing.agc_mode:
            rows.append(('Modo AGC efectivo',timing.agc_mode))
        if self.live_workflow is not None:
            rows.append(('Salida del flujo', self.live_workflow.output))
        details = []
        if self.sdr_view.frame is not None:
            receiver = self.sdr_view.frame.receiver_context or self.sdr_view.frame.context
            ipc = receiver.configuration.get('driver_runtime',{}).get('rx_ipc')
            if ipc is not None:
                rows.append(('Transporte de muestras al proceso principal',
                             {'shared-ring':'Anillo de memoria compartida', 'shared-memory':'Memoria compartida',
                              'pipe':'Canal binario'}.get(ipc, ipc)))
            values = self.sdr_view.frame.measurements
            details = [(label, values[key]) for key, label in (
                ('peak_offset_hz', 'Pico de la última FFT en banda base (Hz)'), ('peak_rf_hz', 'Pico de la última FFT en RF (Hz)'),
                ('digital_power', 'Potencia digital media'), ('digital_power_dbfs', 'Potencia respecto de escala completa (dBFS)'),
                ('median_density_dbfs_hz', 'Mediana de densidad espectral (dBFS/Hz)'),
                ('median_bin_dbfs', 'Mediana de potencia por bin (dBFS)'),
                ('power_dbm', 'Potencia calibrada (dBm)'), ('fft_length', 'Longitud FFT'), ('fft_window', 'Ventana'),
                ('fft_bin_spacing_hz', 'Separación de bins (Hz)'), ('fft_enbw_hz', 'Ancho equivalente de ruido de la ventana (Hz)'),
                ('occupied_bandwidth_99_hz', 'Ancho ocupado al 99 % (Hz)'),
                ('average_windows', 'Ventanas promediadas'), ('samples','Muestras medidas'), ('energy','Energía acumulada'), ('power','Potencia media'), ('rms','Valor RMS')) if values.get(key) is not None]
        sections = [Section('Configuración y recepción', rows=rows)]
        if result.monitor_replacements:
            sections.append(Section('Cuadros sustituidos por visor', rows=list(result.monitor_replacements)))
        if details:
            paragraphs = (['La PSD y el waterfall usan ventanas tomadas a intervalos del flujo.']
                          if values.get('sampled_spectrum') else [])
            sections.append(Section('Mediciones del visor', rows=details, paragraphs=paragraphs))
        if self.sdr_view.frame is not None and (window:=self.sdr_view.frame.measurements.get('window_measurements')):
            rows=[('Primer índice',window['first_index']),('Muestras de la ventana',window['sample_count']),
                  ('RMS',window['rms']['text']),('Energía',window['record_energy']['text']),
                  ('Potencia media',window['average_power']['text']),('Pico',window['peak_amplitude']['text']),
                  ('Factor de cresta',window['crest_factor']),('PAPR',window['papr'])]
            sections.append(Section('Medidas de la última ventana',rows=rows))
            if window['peaks']:
                sections.append(Section('Picos locales de la ventana',rows=[(f"n = {peak['index']}",peak['amplitude']['text']) for peak in window['peaks']]))
            if 'zero_crossings' in window:
                events=window['zero_crossings']
                sections.append(Section('Cruces por cero de la ventana',rows=[('Eventos',len(events)),
                    *((f"n = {row['start']}" if row['start']==row['end'] else f"{row['start']} a {row['end']}",row['kind']) for row in events[:20])]))
        if self.sdr_view.frame is not None and (fit:=self.sdr_view.frame.measurements.get('window_fit')):
            estimated=fit['estimated_distribution']
            parameters=estimated.get('parameters',{})
            sections.append(Section('Ajuste de la última ventana',rows=[('Muestras',fit['sample_counts'][0]),
                ('Familia',estimated.get('family','')), *((key,str(value)) for key,value in parameters.items())]))
        elif self.sdr_view.frame is not None and (issue:=self.sdr_view.frame.measurements.get('window_fit_issue')):
            sections.append(Section('Ajuste de la última ventana',paragraphs=[issue]))
        self.report.set_readable(Summary('Monitoreo SDR en vivo' if monitoring else 'Recepción SDR', sections))
        samples_state = 'procesadas' if monitoring else 'guardadas'
        self.status.setText(f'{reason} · {result.continuity.received_samples:,} muestras {samples_state}')
        if not replaying:
            self.tabs.setCurrentIndex(self.report_index)

    def update_visible_monitors(self):
        current = self.tabs.currentWidget()
        if current is self.monitor_pair:
            self.update_monitor_pair()
        elif current in self._monitor_views:
            frame = self._monitor_views[current][1].take()
            if frame is not None:
                current.update_frame(frame)

    def update_monitor_pair(self):
        boxes = [self._monitor_views[original][1] for original in self.pair_views]
        for original, frame in zip(self.pair_views, DisplayMailbox.take_group(boxes)):
            if frame is not None:
                self.pair_pending[original] = frame
        if len(self.pair_pending) < 2:
            return
        first, second = self.pair_pending.values()
        if first.context.clock == second.context.clock and first.block_index != second.block_index:
            if not self.pair_waiting:
                self.pair_waiting = True
                return
        self.pair_waiting = False
        for original, frame in self.pair_pending.items():
            self.pair_views[original].update_frame(frame)
            start = frame.block_index
            end = start + len(frame.values) - 1
            rate = frame.context.clock.sample_rate_hz
            self.pair_coordinates[original].setText(f'n = {start:,} a {end:,} · Fs = {rate:g} Hz')
        self.pair_pending.clear()

    def store_capture(self, result, path):
        self._result = result
        self._last_path = path
        self._reference_id = None
        self.record.clear_result()
        self.segments.clear()
        parents=[]
        if result.source_reference is not None:
            parents=[self.replay_parent(result.source_reference)]
            self._replay_reference=result.source_reference
            self.update_controls()
        for record in result.records:
            key = self.window.publish(record, operation='Captura SDR',parents=parents)
            self.segments.addItem(f'{record.name} · {len(record.values):,} muestras', key)
        if result.reference is not None:
            self._reference_id = self.window.publish(result.reference, title='Referencia SigMF de recepción', operation='Grabación SDR',parents=parents)
        self.load_archive.setVisible(path is not None)

    def show_record(self, *_):
        key = self.segments.currentData()
        self.export_record.setEnabled(bool(key))
        if key:
            source=self.segment_record(key)
            if source is None:return
            self.record.show_result(source)
            self.record.result_ids = [key]

    def segment_record(self, key):
        try:return self.window.project.get(key)
        except KeyError:
            self.export_record.setEnabled(False)
            self.record.clear_result()
            self.record.result_ids = []
            self.workspace.show_input_issue('El segmento ya no está en el proyecto. Elegí otro registro.')
            return None

    def export_interval(self):
        if self.window._workers:return
        key=self.segments.currentData()
        if not key:return
        from .experimental_signal import SampleBlock
        from PySide6.QtWidgets import QInputDialog
        source=self.segment_record(key)
        if source is None:return
        try:context=SampleBlock.from_signal(source,stop=1).context
        except (ValueError,TypeError) as error:self.workspace.show_input_issue(str(error));return
        labels=['Flotante de 64 bits (preservar precisión)','Flotante de 32 bits']
        choice,ok=QInputDialog.getItem(self,'Exportar un intervalo SigMF','Formato de salida:',labels,0,False)
        if not ok:return
        output=self.output_sigmf('Exportar intervalo a SigMF','intervalo.sigmf')
        if output is None:return
        if any(output.resolve()==path.resolve() for path in (self._replay_path,self._last_path) if path is not None):
            self.workspace.show_input_issue('Elegí otro archivo para conservar las grabaciones de origen.');return
        encoding=IQEncoding(('c' if context.representation=='iq' else 'r')+('f64_le' if choice==labels[0] else 'f32_le'))
        def accepted(reference):
            self.window.publish(reference,title='Referencia de intervalo SigMF exportado',operation='Exportar intervalo SigMF',parents=[key])
            self.status.setText(f'Intervalo guardado · {reference["samples"]:,} muestras · {encoding.datatype}')
        self.window._run_operation('Guardando intervalo con huella SHA-512…',lambda:save_sigmf(source,output,encoding),accepted)

    def select_archived_interval(self):
        if self.window._workers or self._last_path is None or self._result is None or self._result.reference is None:
            return
        from PySide6.QtWidgets import QInputDialog
        reference = self._result.reference
        value, ok = QInputDialog.getText(self, 'Intervalo de SigMF', 'Desplazamientos desde:hasta (hasta excluido)',
                                         text=f'0:{min(4096, reference["samples"])}')
        if not ok:
            return
        try:
            start, stop = (int(part.strip()) for part in value.split(':'))
        except ValueError:
            QMessageBox.warning(self, 'Intervalo de SigMF', 'Indicá dos enteros separados por dos puntos.')
            return
        path = self._last_path
        parents = (self._reference_id,) if self._reference_id else ()
        def accepted(record):
            key = self.window.publish(record, operation='Intervalo de recepción SigMF', parents=parents)
            self.segments.addItem(record.name, key)
            self.segments.setCurrentIndex(self.segments.count()-1)
            self.tabs.setCurrentIndex(self.record_index)
        self.window._run_operation('Verificando el intervalo grabado…',
                                   lambda: verify_sigmf_reference(reference, path).read_signal(start=start, stop=stop),
                                   accepted)
