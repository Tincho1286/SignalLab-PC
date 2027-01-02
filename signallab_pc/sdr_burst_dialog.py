"""Explicit preparation and per-burst confirmation, defaulting to digital loopback."""

from dataclasses import dataclass

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QComboBox,QDialog,QFormLayout,QLabel,QLineEdit,QMessageBox,QPushButton,QScrollArea,QVBoxLayout,QWidget

from .experimental_signal import SampleBlock
from .numeric_input import integer_field,real_field
from .sdr_device import DeviceDescriptor,SdrConfiguration
from .model import Signal
from .sdr_transmission import validate_burst


@dataclass(frozen=True,slots=True)
class BurstDraft:
    source_id: str
    source: Signal
    descriptor: DeviceDescriptor | None
    request: SdrConfiguration
    maximum_seconds: float


class SdrBurstDialog(QDialog):
    def __init__(self,window,descriptor=None):
        super().__init__(window)
        self.window=window;self.source_id=None;self.source=None;self.context=None;self.draft=None
        self.setWindowTitle('Ráfaga SDR')
        self.resize(490,420)
        layout=QVBoxLayout(self);self.form=QFormLayout()
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form_page=QWidget();form_page.setLayout(self.form)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(form_page);layout.addWidget(scroll)
        self.mode=QComboBox();self.mode.addItem('Loopback digital (virtual)',None)
        if descriptor is not None:self.mode.addItem('TX físico · '+descriptor.label,descriptor)
        self.mode.addItem('Equipo detectado (USB / UHD)','usb')
        self.mode.addItem('Equipo por IP / red','network')
        self.form.addRow('Destino',self.mode)
        self.hardware=QComboBox();self.hardware.setAccessibleName('Equipo TX USB');self.form.addRow('Equipo USB',self.hardware)
        self.hardware.setPlaceholderText('Elegí el equipo TX')
        self.detect=QPushButton('Buscar equipos…');self.detect.clicked.connect(self.discover);self.form.addRow(self.detect)
        self.find_uhd = QPushButton('Buscar USRP con UHD…')
        self.find_uhd.clicked.connect(lambda: self.discover(driver='uhd'))
        self.form.addRow(self.find_uhd)
        self.network_type=QComboBox();self.network_type.addItem('PlutoSDR / PlutoSky','pluto');self.network_type.addItem('SoapyRemote','remote')
        self.form.addRow('Equipo de red',self.network_type)
        self.hardware.currentIndexChanged.connect(self.refresh)
        self.network_host=self.field('IP o nombre','192.168.2.1')
        self.network_port=self.field('Puerto SoapyRemote','55132')
        self.network_driver=self.field('Controlador remoto (opcional)','')
        self.network_type.currentIndexChanged.connect(self.refresh)
        for field in (self.network_host,self.network_port,self.network_driver):field.editingFinished.connect(self.refresh)
        self.pick=QPushButton('Elegir registro temporal…');self.pick.clicked.connect(self.choose_source)
        self.form.addRow(self.pick)
        self.info=QLabel('Elegí una secuencia con Fs registrada.');self.info.setWordWrap(True);self.form.addRow(self.info)
        self.center=self.field('Frecuencia central (Hz)','')
        self.maximum=self.field('Duración máxima (s)','0.25')
        self.gain=self.field('Ganancia TX manual (dB)','')
        self.bandwidth=self.field('Ancho de banda (Hz, opcional)','')
        self.antenna=self.field('Antena (opcional)','')
        self.channel=self.field('Índice TX (0 = TX1, 1 = TX2)','0')
        self.channel_choices=QComboBox();self.channel_choices.setAccessibleName('Canal TX anunciado')
        self.channel_choices.setPlaceholderText('Elegí el canal TX')
        self.form.addRow('Canal TX disponible',self.channel_choices)
        self.channel_choices.currentIndexChanged.connect(lambda _:self.channel.setText(str(self.channel_choices.currentData())) if self.channel_choices.currentData() is not None else None)
        self.probe=QPushButton('Consultar canales TX disponibles');self.probe.clicked.connect(self.probe_channels);self.form.addRow(self.probe)
        self.issue=QLabel();self.issue.setWordWrap(True);layout.addWidget(self.issue)
        from .wrapping_row import WrappingRow
        actions=WrappingRow();layout.addWidget(actions)
        self.run=QPushButton();self.run.setObjectName('primary');self.run.clicked.connect(self.confirm)
        cancel=QPushButton('Cancelar');cancel.clicked.connect(self.reject)
        for button in (self.run,cancel):
            button.setAutoDefault(False);actions.flow.addWidget(button)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.help_fields = {
            'tx_destination': self.mode, 'tx_hardware': self.hardware, 'tx_network_type': self.network_type,
            'tx_host': self.network_host, 'tx_port': self.network_port, 'tx_driver': self.network_driver,
            'tx_source': self.pick, 'tx_center': self.center, 'tx_max': self.maximum, 'tx_gain': self.gain,
            'tx_bandwidth': self.bandwidth, 'tx_antenna': self.antenna, 'tx_channel': self.channel,
            'tx_channel_choice': self.channel_choices,
        }
        from .operation_guides import operation_guides

        guide, = operation_guides()['sdr_capture', 0]
        guide.describe_controls(self.help_fields)
        self.refresh()

    def field(self,label,text):
        widget=QLineEdit(text);widget.setAccessibleName(label);self.form.addRow(label,widget);return widget

    def refresh(self):
        mode=self.mode.currentData();physical=mode is not None
        self._unavailable_destination=None
        self.channel_choices.clear()
        self.form.setRowVisible(self.channel_choices,False)
        for widget in (self.gain,self.bandwidth,self.antenna,self.channel,self.probe):self.form.setRowVisible(widget,physical)
        for widget in (self.hardware,self.detect,self.find_uhd):self.form.setRowVisible(widget,mode=='usb')
        for widget in (self.network_type,self.network_host):self.form.setRowVisible(widget,mode=='network')
        for widget in (self.network_port,self.network_driver):self.form.setRowVisible(widget,mode=='network' and self.network_type.currentData()=='remote')
        self.run.setText('Revisar y autorizar TX…' if physical else 'Ejecutar loopback digital')
        self.run.setEnabled(self.source is not None)
        self.issue.clear()

    def destination(self):
        mode=self.mode.currentData()
        if mode=='usb':
            descriptor=self.hardware.currentData()
            if descriptor is None:raise ValueError('Buscá y elegí un equipo USB para transmitir.')
            return descriptor
        if mode=='network':
            from .sdr_soapy import pluto_network_descriptor,remote_network_descriptor
            if self.network_type.currentData()=='pluto':return pluto_network_descriptor(self.network_host.text())
            return remote_network_descriptor(self.network_host.text(),integer_field(self.network_port,minimum=1,maximum=65535),self.network_driver.text().strip() or None)
        return mode

    def discover(self, *, driver=None):
        from .driver_settings import configured_driver_python
        from .sdr_isolation import discover_isolated_soapy
        from .sdr_device import SdrError
        python=configured_driver_python(sdr=True)
        def lookup():
            try:return discover_isolated_soapy(driver=driver,python=python),''
            except SdrError as error:return (),str(error)
        def accepted(result):
            from shiboken6 import isValid
            if not isValid(self) or self.mode.currentData()!='usb':return
            devices,error=result
            previous=self.hardware.currentData()
            with QSignalBlocker(self.hardware):
                self.hardware.clear()
                for device in devices:self.hardware.addItem(device.label,device)
                self.hardware.setCurrentIndex(next((i for i,row in enumerate(devices) if row==previous),-1))
            self.refresh()
            empty = 'Revisá la conexión del USRP y el módulo SoapyUHD.' if driver == 'uhd' else 'No se detectaron equipos.'
            self.issue.setText(error or (empty if not devices else 'Elegí el equipo y consultá sus canales TX.'))
        self.window._run_view_operation('Buscando equipos para TX…',lookup,accepted)

    def probe_channels(self):
        from .driver_settings import configured_driver_python
        from .sdr_isolation import IsolatedSoapySdr
        from .sdr_device import SdrError
        try:descriptor=self.destination()
        except ValueError as error:self.issue.setText(str(error));return
        if descriptor is None:return
        from .sdr_soapy import tx_descriptor
        python=configured_driver_python(sdr=True)
        def lookup():
            device=IsolatedSoapySdr(tx_descriptor(descriptor),python=python)
            try:
                device.open();return tuple(row.index for row in device.capabilities.tx),''
            except SdrError as error:return (),str(error)
            finally:device.close()
        def accepted(result):
            from shiboken6 import isValid
            if not isValid(self):return
            channels,error=result
            try:
                if self.destination()!=descriptor:return
            except ValueError:return
            self._unavailable_destination=None if channels else descriptor
            with QSignalBlocker(self.channel_choices):
                self.channel_choices.clear()
                for channel in channels:self.channel_choices.addItem(f'TX{channel+1} ({channel})',channel)
                current=self.channel.text().strip()
                self.channel_choices.setCurrentIndex(next((i for i,ch in enumerate(channels) if str(ch)==current),-1))
            self.form.setRowVisible(self.channel_choices,bool(channels))
            self.form.setRowVisible(self.channel,not channels)
            self.issue.setText(error or ('Canales TX anunciados: '+', '.join(f'TX{i+1} ({i})' for i in channels) if channels else 'El controlador no anuncia transmisión TX.'))
        self.window._run_view_operation('Consultando canales TX sin activar transmisión…',lookup,accepted)

    def choose_source(self):
        key=self.window.choose_record('signal',{'discrete'},data_kinds={'temporal'})
        if not key:return
        try:self.set_source(key,self.window.project.get(key))
        except KeyError:self.issue.setText('El registro ya no está en el proyecto. Volvé a elegir la fuente.')
        except (ValueError,TypeError) as error:self.issue.setText(str(error))

    def set_source(self,key,source):
        context=SampleBlock.from_signal(source,stop=1).context
        if not 1<=len(source.values)<=1_000_000:raise ValueError('Elegí hasta 1.000.000 de muestras.')
        self.source_id,self.source,self.context=key,source,context
        self.center.setText(str(context.center_hz) if context.center_hz is not None else '')
        self.pick.setText(source.name)
        self.info.setText(f'{len(source.values):,} muestras · Fs = {context.clock.sample_rate_hz:g} Hz · '
                          f'duración = {len(source.values)/context.clock.sample_rate_hz:g} s')
        self.run.setEnabled(True)
        self.issue.clear()

    def confirm(self):
        if self.source is None:return
        try:
            descriptor=self.destination();physical=descriptor is not None
            if physical and descriptor==self._unavailable_destination:
                raise ValueError('No se encontró un canal TX disponible. Volvé a consultar el equipo.')
            if physical and self.channel_choices.count() and self.channel_choices.currentData() is None:
                raise ValueError('Elegí uno de los canales TX anunciados para este equipo.')
            center=real_field(self.center) if physical or self.center.text().strip() else None
            maximum=real_field(self.maximum,minimum=0,strict=True,maximum=1.)
            request=SdrConfiguration(center,self.context.clock.sample_rate_hz,
                bandwidth_hz=real_field(self.bandwidth,minimum=0,strict=True) if physical and self.bandwidth.text().strip() else None,
                gain_db=real_field(self.gain) if physical else 0.,
                antenna=(self.antenna.text().strip() or None) if physical else None,
                channel=integer_field(self.channel,minimum=0) if physical else 0)
            count,_=validate_burst(self.source,request,maximum,physical=physical)
        except (ValueError,TypeError,MemoryError) as error:
            self.issue.setText(str(error));return
        if physical:
            description=(f'Dispositivo: {descriptor.label}\nCanal TX: {request.channel}\n'
                         f'Frecuencia central: {request.center_hz:g} Hz\nFs: {request.sample_rate_hz:g} Hz\n'
                         f'Ganancia máxima: {request.gain_db:g} dB\n'
                         f'Ancho de banda: {request.bandwidth_hz if request.bandwidth_hz is not None else "según equipo"} Hz\n'
                         f'Antena: {request.antenna or "según equipo"}\nMuestras: {count:,}\n'
                         f'Duración nominal: {count/request.sample_rate_hz:g} s (límite {maximum:g} s).\n\n'
                         'Confirmá que la conexión y la frecuencia están autorizadas para esta única ráfaga.')
            if QMessageBox.question(self,'Autorizar una ráfaga TX física',description,
                                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
        self.draft=BurstDraft(self.source_id,self.source,descriptor,request,maximum)
        self.accept()
