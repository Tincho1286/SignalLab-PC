"""Desktop reception and recording workspace for SDR and verified replay."""

from dataclasses import replace
from pathlib import Path
from threading import Event

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QTabWidget, QVBoxLayout, QWidget,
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
from .sdr_acquisition import AcquisitionOptions, DisplayMailbox, DisplayOptions, acquire, virtual_tone_source
from .sdr_device import SdrConfiguration, SdrError
from .sdr_isolation import IsolatedSoapySdr, discover_isolated_soapy
from .driver_settings import choose_driver_python, configured_driver_python
from .sdr_view import SdrView
from .sdr_virtual import VirtualSdr
from .sigmf_storage import open_sigmf, verify_sigmf_reference
from .tool_workspace import ToolWorkspace
from .wrapping_row import WrappingRow


class SdrPanel(QWidget):
    calculation_title = 'Iniciar recepción'

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.fields = {}
        self._stop = None
        self._job = None
        self._mailbox = None
        self._result = None
        self._replay_path = None
        self._archive_path = None
        self._last_path = None
        self._reference_id = None
        self._tx_device = None
        inputs = QWidget()
        self.form = QFormLayout(inputs)
        self.form.setProperty('stackFields', True)
        self.source_mode = self._choice('source', 'Fuente', (('SDR virtual', 'virtual'), ('Grabación SigMF', 'replay'), ('Equipo físico', 'hardware')))
        self.devices = self._choice('device', 'Dispositivo detectado', ())
        self.find_devices = QPushButton('Buscar dispositivos…')
        self.form.addRow(self.find_devices)
        self.find_devices.clicked.connect(self.detect_devices)
        self.driver_button=QPushButton('Elegir Python de controladores…')
        self.driver_button.setToolTip(configured_driver_python() or 'Elegí el entorno con SoapySDR instalado.')
        self.driver_button.clicked.connect(self.select_driver)
        self.form.addRow(self.driver_button)
        self.replay_button = QPushButton('Abrir grabación SigMF…')
        self.form.addRow(self.replay_button)
        self.replay_button.clicked.connect(self.choose_replay)
        self.replay_speed = self._choice('playback', 'Reproducción', (('Reloj nominal', 'nominal'), ('Acelerada', 'accelerated')))
        self.center = self._field('center_hz', 'Frecuencia central (Hz)', '0')
        self.rate = self._field('sample_rate_hz', 'Tasa solicitada (muestras/s)', '48000')
        self.capture_mode = self._choice('capture_mode', 'Capturar por', (
            ('Cantidad de muestras', 'samples'), ('Duración', 'duration'), ('Hasta detener', 'continuous')))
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
        self.bandwidth = self._field('bandwidth_hz', 'Ancho de banda solicitado (Hz)', '')
        self.channel = self._field('channel', 'Canal RX', '0')
        self.antenna = self._field('antenna', 'Antena anunciada', '')
        self.fft = self._field('nfft', 'Longitud FFT', '1024')
        self.windowing = self._choice('window', 'Ventana', (
            ('Hann', 'hann'), ('Hamming', 'hamming'), ('Rectangular', 'boxcar'), ('Blackman', 'blackman')))
        self.overlap = self._field('overlap_percent', 'Solapamiento (%)', '50')
        self.waterfall = self._field('waterfall_rows', 'Filas del waterfall', '64')
        self.average = self._field('average_windows', 'Ventanas para promediar PSD', '')
        self.average.setPlaceholderText('Todo el segmento')
        self.fps = self._field('fps', 'Actualización visual (Hz)', '15')
        self.wall = self._field('wall_s', 'Límite de tiempo de captura (s)', '15')
        self.buffer = self._field('buffer_samples', 'Muestras por bloque', '4096')
        self.processing = self._choice('processing', 'Procesamiento de la vista', (
            ('Sin procesar', 'raw'), ('Mezcla y diezmado (DDC)', 'ddc'), ('Filtro digital causal', 'filter')))
        self.offset = self._field('offset_hz', 'Trasladar a banda base el tono en (Hz)', '')
        self.decimate = self._field('decimation', 'Factor de diezmado de la vista', '1')
        self.numerator = self._field('numerator', 'Coeficientes del numerador b[k]', '1')
        self.denominator = self._field('denominator', 'Coeficientes del denominador a[k]', '1')
        advanced = (self.gain, self.agc, self.bandwidth, self.channel, self.antenna, self.fft, self.windowing,
                    self.overlap, self.waterfall, self.average, self.fps, self.wall, self.buffer, self.processing,
                    self.offset, self.decimate, self.numerator, self.denominator)
        self.advanced = AdvancedOptions(self.form, advanced)
        self.calculate_button = QPushButton('Iniciar recepción')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)
        self.tx_button=QPushButton('Ráfaga TX / loopback…')
        self.tx_button.clicked.connect(self.open_burst)
        self.form.addRow(self.tx_button)

        output = QWidget()
        results = QVBoxLayout(output)
        self.status = QLabel('Configurá la fuente e iniciá la recepción.')
        self.status.setObjectName('muted')
        self.status.setWordWrap(True)
        results.addWidget(self.status)
        actions = WrappingRow(output)
        self.stop_button = QPushButton('Detener y guardar')
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop)
        actions.flow.addWidget(self.stop_button)
        results.addWidget(actions)
        self.tabs = QTabWidget()
        results.addWidget(self.tabs, 1)
        self.sdr_view = SdrView()
        self.tabs.addTab(self.sdr_view, 'Vista RX')
        self.report = ReportView()
        self.tabs.addTab(report_panel(self.report), 'Informe')
        capture = QWidget()
        capture_layout = QVBoxLayout(capture)
        self.segments = QComboBox()
        self.segments.setAccessibleName('Segmento de recepción')
        capture_layout.addWidget(self.segments)
        self.load_archive = QPushButton('Cargar un intervalo grabado…')
        self.load_archive.hide()
        self.load_archive.clicked.connect(self.select_archived_interval)
        capture_layout.addWidget(self.load_archive)
        from .toolbox import ResultView
        self.record = ResultView()
        capture_layout.addWidget(self.record, 1)
        self.tabs.addTab(capture, 'Registro')
        self.segments.currentIndexChanged.connect(self.show_record)
        self.workspace = ToolWorkspace(inputs, output, self, titles=('Recepción', 'Monitor y registros'))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.workspace)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.pull_frame)
        self.source_mode.currentIndexChanged.connect(self.update_controls)
        self.capture_mode.currentIndexChanged.connect(self.update_controls)
        self.destination.currentIndexChanged.connect(self.update_controls)
        self.processing.currentIndexChanged.connect(self.update_controls)
        self.update_controls()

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
        archive = self.destination.currentData() == 'archive' or capture == 'continuous'
        for field, visible in ((self.devices, source == 'hardware'), (self.find_devices, source == 'hardware'),
                               (self.driver_button, source=='hardware'),
                               (self.replay_button, source == 'replay'), (self.replay_speed, source != 'hardware'),
                               (self.center, source != 'replay'), (self.rate, source != 'replay'),
                               (self.samples, capture == 'samples'), (self.duration, capture == 'duration'),
                               (self.archive_button, archive), (self.datatype, archive)):
            self.form.setRowVisible(field, visible)
        self.destination.setEnabled(capture != 'continuous')
        for field in (self.gain, self.agc, self.bandwidth, self.channel, self.antenna):
            self.advanced.set_relevant(field, source == 'hardware')
        processing = self.processing.currentData()
        for field in (self.offset, self.decimate):
            self.advanced.set_relevant(field, processing == 'ddc')
        for field in (self.numerator, self.denominator):
            self.advanced.set_relevant(field, processing == 'filter')
        notes = {'virtual': 'Genera un tono de prueba I/Q y permite medir sin equipo físico.',
                 'replay': 'La reproducción conserva Fs, frecuencia central e índices del archivo.',
                 'hardware': 'Elegí el Python con SoapySDR, buscá el equipo y revisá su configuración efectiva en el informe.'}
        self.config_note.setText(notes[source])

    def detect_devices(self):
        python=configured_driver_python()
        def lookup():
            try:
                return discover_isolated_soapy(python=python),''
            except SdrError as error:
                return (),str(error)

        def accepted(receipt):
            devices,error=receipt
            if self.source_mode.currentData()!='hardware':return
            self.devices.clear()
            if error:
                self.workspace.show_input_issue(error)
                return
            for device in devices:
                self.devices.addItem(device.label, device)
            self.config_note.setText(f'{len(devices)} equipos detectados. Elegí uno y ajustá la recepción.')
        self.window._run_view_operation('Detectando los equipos SDR…',lookup,accepted)

    def select_driver(self):
        if (selected:=choose_driver_python(self)):
            self.driver_button.setToolTip(selected)
            self.devices.clear()
            self.workspace.clear_input_issue()

    def choose_replay(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir grabación SigMF', '', 'SigMF (*.sigmf *.sigmf-meta)')
        if path:
            self._replay_path = Path(path)
            self.replay_button.setText(self._replay_path.name)

    def choose_archive(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Grabar recepción SigMF', 'recepcion.sigmf', 'SigMF (*.sigmf)')
        if path:
            self._archive_path = Path(path if path.lower().endswith('.sigmf') else path+'.sigmf')
            self.archive_button.setText(self._archive_path.name)

    @staticmethod
    def optional(field):
        return real_field(field) if field.text().strip() else None

    def processor(self):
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
            playback = self.replay_speed.currentData()
            source = self._replay_path if mode == 'replay' else None
            if mode == 'hardware' and descriptor is None:
                raise ValueError('Buscá y elegí un equipo SDR.')
            if mode == 'replay' and source is None:
                raise ValueError('Elegí el archivo SigMF para reproducir.')
            capture_mode = self.capture_mode.currentData()
            target = self.destination.currentData() == 'archive' or capture_mode == 'continuous'
            if target and self._archive_path is None:
                raise ValueError('Elegí el archivo donde querés grabar la recepción.')
            path = self._archive_path if target else None
            n = integer_field(self.samples, minimum=1) if capture_mode == 'samples' else None
            duration = real_field(self.duration, minimum=0, strict=True) if capture_mode == 'duration' else None
            max_secs = real_field(self.wall, minimum=0, strict=True)
            options = AcquisitionOptions(n, duration, max_secs)
            rate = real_field(self.rate, minimum=0, strict=True) if source is None else 1.
            center = real_field(self.center) if source is None else 0.
            hardware = mode == 'hardware'
            request = SdrConfiguration(center, rate,
                                       bandwidth_hz=self.optional(self.bandwidth) if hardware else None,
                                       gain_db=self.optional(self.gain) if hardware and not self.agc.isChecked() else None,
                                       agc=hardware and self.agc.isChecked(),
                                       antenna=(self.antenna.text().strip() or None) if hardware else None,
                                       channel=integer_field(self.channel, minimum=0) if hardware else 0,
                                       buffer_samples=integer_field(self.buffer, minimum=1))
            length = integer_field(self.fft, minimum=2, maximum=65_536)
            overlap = int(length*real_field(self.overlap, minimum=0, maximum=99.999)/100)
            spectrum = StreamingSpectrumPlan(length, overlap, length, self.windowing.currentData())
            fps = real_field(self.fps, minimum=1, maximum=60)
            average = integer_field(self.average, minimum=1) if self.average.text().strip() else None
            view = DisplayOptions(spectrum, frames_per_second=fps, average_windows=average,
                                  waterfall_rows=integer_field(self.waterfall, minimum=1), processor=self.processor())
            file_precision = self.datatype.currentData()
            python=configured_driver_python() if hardware else None
        except (ValueError, TypeError, MemoryError) as error:
            self.workspace.show_input_issue(str(error))
            return

        self._stop = Event()
        self._mailbox = DisplayMailbox()
        mailbox, stop = self._mailbox, self._stop
        self.sdr_view.clear_frame()
        self.status.setText('Preparando RX…')
        self.stop_button.setEnabled(True)
        self.calculate_button.setEnabled(False)
        self.tx_button.setEnabled(False)
        self.tabs.setCurrentIndex(0)
        self.workspace.show_results()

        def run():
            effective = request
            representation = 'iq'
            if descriptor is not None:
                device = IsolatedSoapySdr(descriptor,python=python)
            elif source is not None:
                recording = open_sigmf(source)
                if path is not None and path.resolve() in (recording.path, recording.data_path):
                    raise ValueError('Elegí otra salida para conservar el archivo que estás reproduciendo.')
                context = recording.index.captures[0].context
                representation = context.representation
                effective = replace(request, sample_rate_hz=context.clock.sample_rate_hz, center_hz=context.center_hz or 0.)
                device = VirtualSdr(recording, playback=playback)
            else:
                device = virtual_tone_source(request, options, playback=playback)
            encoding = IQEncoding(('c' if representation == 'iq' else 'r')+file_precision) if path is not None else None
            try:
                return acquire(device,effective,options,path=path,encoding=encoding,display=view,mailbox=mailbox,stop=stop)
            except SdrError as error:
                raise ValueError(str(error)) from error

        self.window._run_operation('Recibiendo muestras SDR…', run, lambda value: self.accept(value, path))
        self._job = self.window._workers[-1] if self.window._workers else None
        self.timer.start(max(16, round(1000/fps)))

    def open_burst(self):
        if self._job is not None or self.window._workers:return
        from .sdr_burst_dialog import SdrBurstDialog
        descriptor=self.devices.currentData() if self.source_mode.currentData()=='hardware' else None
        dialog=SdrBurstDialog(self.window,descriptor)
        try:
            if dialog.exec() and dialog.draft is not None:self.start_burst(dialog.draft)
        finally:
            dialog.deleteLater()

    def start_burst(self,draft):
        if self._job is not None or self.window._workers:return
        from .sdr_transmission import transmit_record
        from .execution import ExecutionContext
        self._stop=Event();stop=self._stop
        self._mailbox=None
        device=VirtualSdr() if draft.descriptor is None else IsolatedSoapySdr(draft.descriptor,python=configured_driver_python())
        self._tx_device=device
        label='Loopback digital' if device.descriptor.virtual else 'TX FÍSICO AUTORIZADO'
        self.status.setText(label+' · preparando ráfaga…')
        self.calculate_button.setEnabled(False);self.tx_button.setEnabled(False)
        self.stop_button.setText('Detener ráfaga');self.stop_button.setEnabled(True)
        self.workspace.show_results()

        def run():
            try:
                return transmit_record(device,draft.source,draft.request,confirmed=True,
                                       maximum_seconds=draft.maximum_seconds,stop=stop,execution=ExecutionContext())
            except SdrError as error:
                raise ValueError(str(error)) from error
        self.window._run_operation(label+' · ráfaga en curso…',run,lambda result:self.accept_burst(result,draft.source_id))
        self._job=self.window._workers[-1] if self.window._workers else None
        self.timer.start(50)

    def accept_burst(self,result,source_id):
        self.pull_frame(success=True)
        receipt=result.receipt
        key=self.window.publish(receipt,title='Comprobante SDR de ráfaga',operation='Ráfaga SDR',parents=[source_id])
        if result.loopback is not None:
            record=self.window.publish(result.loopback,operation='RX de loopback digital',parents=[source_id,key])
            self.segments.addItem(result.loopback.name,record)
            self.segments.setCurrentIndex(self.segments.count()-1)
        journal=getattr(self.window,'_result_journal',None)
        if journal is not None:journal.reported(result,outputs_registered=True)
        settings=receipt['configuration']['effective']
        label='Loopback digital' if receipt['mode']=='digital_loopback' else 'Ráfaga TX física'
        self.report.set_readable(Summary(label,[Section('Comprobante de la ráfaga',rows=[
            ('Modo',label),('Estado','Completada' if receipt['finish']=='completed' else 'Detenida'),
            ('Muestras solicitadas',receipt['requested_samples']),('Muestras aceptadas',receipt['accepted_samples']),
            ('Frecuencia central (Hz)',settings['center_hz']),('Fs (Hz)',settings['sample_rate_hz']),
            ('Ganancia efectiva (dB)',settings['gain_db']),('Duración límite (s)',receipt['maximum_seconds'])
        ],paragraphs=['En TX físico el conteo es el informado por el controlador. La medición de RF requiere una verificación física.'])]))
        self.status.setText(f"{label} finalizada · {receipt['accepted_samples']:,} muestras aceptadas")
        self.tabs.setCurrentIndex(1)

    def stop(self):
        if self._stop is not None:
            self._stop.set()
            self.stop_button.setEnabled(False)
            self.status.setText('Deteniendo la ráfaga…' if self._tx_device is not None else 'Guardando las muestras recibidas…')

    def pull_frame(self, *, success=False):
        tx=self._tx_device
        if tx is not None and tx.telemetry.state=='transmitting' and self._stop is not None and not self._stop.is_set():
            self.status.setText(('Loopback digital activo' if tx.descriptor.virtual else 'TX FÍSICO ACTIVO')+
                                f' · {tx.telemetry.transmitted_samples:,} muestras aceptadas')
        frame = self._mailbox.take() if self._mailbox is not None else None
        if frame is not None:
            self.sdr_view.update_frame(frame)
        status = self._mailbox.status if self._mailbox is not None else None
        if status is not None and self._stop is not None and not self._stop.is_set():
            telemetry, continuity, queue = status
            self.status.setText(f'RX activo · {continuity.received_samples:,} muestras · '
                                f'{telemetry.known_lost_samples:,} pérdidas conocidas · '
                                f'{telemetry.unknown_loss_events} pérdidas sin conteo · {queue.queued_blocks} bloques en búfer')
        if self._job is not None and self._job not in self.window._workers:
            self.timer.stop()
            self._job = None
            self._stop = None
            self._tx_device=None
            self.calculate_button.setEnabled(True)
            self.tx_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.stop_button.setText('Detener y guardar')
            if not success:
                self.status.setText('Ráfaga interrumpida. Consultá el estado del cálculo.' if tx is not None else 'Recepción interrumpida. Consultá el estado del cálculo.')

    def accept(self, result, path):
        self.pull_frame(success=True)
        self._result = result
        self._last_path = path
        self._reference_id = None
        self.record.clear_result()
        self.segments.clear()
        for record in result.records:
            key = self.window.publish(record, operation='Captura SDR')
            self.segments.addItem(f'{record.name} · {len(record.values):,} muestras', key)
        if result.reference is not None:
            self._reference_id = self.window.publish(result.reference, title='Referencia SigMF de recepción', operation='Grabación SDR')
        self.load_archive.setVisible(path is not None)
        timing = result.configuration.effective
        reason = {'source_end': 'Fin de la fuente', 'sample_limit': 'Cantidad solicitada recibida',
                  'wall_limit': 'Límite de tiempo', 'user_stop': 'Detención manual'}[result.finish_reason]
        rows = [('Estado', reason), ('Muestras guardadas', result.continuity.received_samples),
                ('Muestras solicitadas', result.requested_samples if result.requested_samples is not None else 'Según límite de tiempo'),
                ('Tasa solicitada (muestras/s)', result.configuration.requested.sample_rate_hz),
                ('Tasa efectiva (muestras/s)', timing.sample_rate_hz), ('Centro efectivo (Hz)', timing.center_hz),
                ('Pérdidas conocidas', result.continuity.known_lost_samples),
                ('Eventos de pérdida sin conteo', result.continuity.unknown_loss_events),
                ('Desbordamientos del dispositivo', result.telemetry.overflows),
                ('Cuadros visuales reemplazados', result.display_replacements),
                ('Pico de búfer (bytes)', result.queue.peak_bytes), ('Tiempo de recepción (s)', result.elapsed_s)]
        details = []
        if self.sdr_view.frame is not None:
            values = self.sdr_view.frame.measurements
            details = [(label, values[key]) for key, label in (
                ('peak_offset_hz', 'Pico en banda base (Hz)'), ('peak_rf_hz', 'Pico RF (Hz)'),
                ('digital_power', 'Potencia digital media'), ('digital_power_dbfs', 'Potencia respecto de escala completa (dBFS)'),
                ('power_dbm', 'Potencia calibrada (dBm)'), ('fft_bin_spacing_hz', 'Separación de bins (Hz)'),
                ('occupied_bandwidth_99_hz', 'Ancho ocupado al 99 % (Hz)'),
                ('average_windows', 'Ventanas promediadas')) if values.get(key) is not None]
        sections = [Section('Configuración y recepción', rows=rows)]
        if details:
            sections.append(Section('Mediciones del visor', rows=details))
        self.report.set_readable(Summary('Recepción SDR', sections))
        self.status.setText(f'{reason} · {result.continuity.received_samples:,} muestras guardadas')
        self.tabs.setCurrentIndex(1)

    def show_record(self, *_):
        key = self.segments.currentData()
        if key:
            self.record.show_result(self.window.project.get(key))
            self.record.result_ids = [key]

    def select_archived_interval(self):
        if self._last_path is None or self._result is None or self._result.reference is None:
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
            self.tabs.setCurrentIndex(2)
        self.window._run_operation('Verificando el intervalo grabado…',
                                   lambda: verify_sigmf_reference(reference, path).read_signal(start=start, stop=stop),
                                   accepted)
