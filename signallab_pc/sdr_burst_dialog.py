"""Explicit preparation and per-burst confirmation, defaulting to digital loopback."""

from dataclasses import dataclass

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
        self.form.addRow('Destino',self.mode)
        self.pick=QPushButton('Elegir registro temporal…');self.pick.clicked.connect(self.choose_source)
        self.form.addRow(self.pick)
        self.info=QLabel('Elegí una secuencia con Fs registrada.');self.info.setWordWrap(True);self.form.addRow(self.info)
        self.center=self.field('Frecuencia central (Hz)','')
        self.maximum=self.field('Duración máxima (s)','0.25')
        self.gain=self.field('Ganancia TX manual (dB)','')
        self.bandwidth=self.field('Ancho de banda (Hz, opcional)','')
        self.antenna=self.field('Antena (opcional)','')
        self.channel=self.field('Canal TX','0')
        self.issue=QLabel();self.issue.setWordWrap(True);layout.addWidget(self.issue)
        from .wrapping_row import WrappingRow
        actions=WrappingRow();layout.addWidget(actions)
        self.run=QPushButton();self.run.setObjectName('primary');self.run.clicked.connect(self.confirm)
        cancel=QPushButton('Cancelar');cancel.clicked.connect(self.reject)
        for button in (self.run,cancel):
            button.setAutoDefault(False);actions.flow.addWidget(button)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def field(self,label,text):
        widget=QLineEdit(text);widget.setAccessibleName(label);self.form.addRow(label,widget);return widget

    def refresh(self):
        physical=self.mode.currentData() is not None
        for widget in (self.gain,self.bandwidth,self.antenna,self.channel):self.form.setRowVisible(widget,physical)
        self.run.setText('Revisar y autorizar TX…' if physical else 'Ejecutar loopback digital')
        self.run.setEnabled(self.source is not None)
        self.issue.clear()

    def choose_source(self):
        key=self.window.choose_record('signal',{'discrete'},data_kinds={'temporal'})
        if not key:return
        try:self.set_source(key,self.window.project.get(key))
        except (ValueError,TypeError) as error:self.issue.setText(str(error))

    def set_source(self,key,source):
        context=SampleBlock.from_signal(source,stop=1).context
        if not 1<=len(source.values)<=1_000_000:raise ValueError('Elegí hasta 1.000.000 de muestras.')
        self.source_id,self.source,self.context=key,source,context
        self.center.setText(str(context.center_hz) if context.center_hz is not None else '')
        self.pick.setText(source.name)
        self.info.setText(f'{len(source.values):,} muestras · Fs = {context.clock.sample_rate_hz:g} Hz · '
                          f'duración = {len(source.values)/context.clock.sample_rate_hz:g} s')
        self.refresh()

    def confirm(self):
        if self.source is None:return
        descriptor=self.mode.currentData();physical=descriptor is not None
        try:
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
