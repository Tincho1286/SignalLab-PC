"""Settings of an RX input block; no receiver is opened by selecting a node."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QFileDialog, QFormLayout, QLabel, QLineEdit, QPushButton, QWidget

from .driver_settings import configured_driver_python
from .sdr_isolation import discover_isolated_soapy
from .sdr_device import SdrError
from .validation import clear_field
from .workflow_parameter_editor import bind_row


_DEFAULTS = dict(device=None, sigmf_path='', network_device='pluto', pluto_host='192.168.2.1', remote_host='',
                 remote_port='55132', remote_driver='', pluto_transport=None, rf_center='', rf_rate='',
                 center='0', rate='48000', channel='0', agc=False, agc_mode=None, gain='',
                 bandwidth='', antenna='', buffer='')

_RECEIVER_HELP = {'rf_center': 'rf_center_hz', 'rf_rate': 'rf_sample_rate_hz', 'center': 'center_hz',
                  'rate': 'sample_rate_hz', 'gain': 'gain_db', 'bandwidth': 'bandwidth_hz',
                  'buffer': 'buffer_samples', 'sigmf_path': 'replay_button'}


def default_settings():
    return dict(_DEFAULTS)


class RxBlockEditor(QWidget):
    def __init__(self, window, kind, settings, devices):
        super().__init__()
        self.settings, self.devices, self.window = settings, devices, window
        form=QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.form=form
        self.widgets={}
        self.notice=QLabel('');self.notice.setWordWrap(True)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        if kind=='sigmf':
            from pathlib import Path
            label=QLabel(Path(settings['sigmf_path']).name if settings['sigmf_path'] else 'Sin grabación seleccionada')
            label.setWordWrap(True)
            button=QPushButton('Elegir grabación SigMF…')
            def choose_sigmf():
                path,_=QFileDialog.getOpenFileName(self,'Elegir grabación SigMF','','SigMF (*.sigmf *.sigmf-meta)')
                if path:
                    settings['sigmf_path']=path
                    label.setText(Path(path).name)
                    clear_field(button)
            button.clicked.connect(choose_sigmf)
            form.addRow(label, button)
            bind_row(form, button)
            button.setProperty('workflowRowKey', 'sigmf_path')
            self.widgets['sigmf_path'] = button
            self.describe_fields()
            form.addRow(QLabel('Se reproduce al ritmo de Fs del archivo.'))
            return
        if kind=='hardware':
            self.device=self.choice('device','Equipo USB',[(row.label,row) for row in devices],empty='Seleccioná el dispositivo')
            button=QPushButton('Buscar dispositivos…');button.clicked.connect(self.detect);form.addRow(button)
        if kind=='network':
            self.network=self.choice('network_device','Equipo de red',[('PlutoSDR / PlutoSky','pluto'),('SoapyRemote','remote')])
            self.field('pluto_host','IP o nombre del Pluto')
            self.field('remote_host','IP o nombre del servidor')
            self.field('remote_port','Puerto SoapyRemote')
            self.field('remote_driver','Controlador remoto (opcional)')
            self.network.currentIndexChanged.connect(self.update_visibility)
            self.update_visibility()
        if kind=='virtual':
            self.field('center','Frecuencia central (Hz)')
            self.field('rate','Tasa de muestreo (muestras/s)')
        else:
            self.field('rf_center','Frecuencia central RF (Hz)','433920000 · automático')
            self.field('rf_rate','Tasa de muestreo (muestras/s)','Vacío: Fs actual del Pluto / automática en otros SDR')
            self.field('channel','Canal RX (0 = RX1, 1 = RX2)')
            self.choice('pluto_transport','Formato IQ',[('Automático',None),*[(name,name) for name in ('CS8','CS12','CS16','CS32','CF32')]])
            self.agc=QCheckBox('Ganancia automática (AGC)');self.agc.setChecked(settings['agc'])
            self.widgets['agc'] = self.agc
            self.agc.toggled.connect(lambda checked:settings.__setitem__('agc',checked));form.addRow(self.agc)
            gain=self.field('gain','Ganancia manual (dB)','Automática si está vacío')
            mode=self.choice('agc_mode','Modo AGC · Pluto',[('Predeterminado',None),('Lento','slow_attack'),('Rápido','fast_attack'),('Híbrido','hybrid')])
            def agc_changed(checked):
                gain.setEnabled(not checked);mode.setEnabled(checked)
            self.agc.toggled.connect(agc_changed);agc_changed(self.agc.isChecked())
            self.field('bandwidth','Ancho de banda RF (Hz)','Automático')
            self.field('antenna','Antena (opcional)')
            self.field('buffer','Muestras por bloque','Automático')
        form.addRow(self.notice)
        self.describe_fields()

    def describe_fields(self):
        from .operation_guides import operation_guides

        guide, = operation_guides()['sdr_capture', 0]
        for name, widget in self.widgets.items():
            key = _RECEIVER_HELP.get(name, name)
            widget.setToolTip(guide.fields[key])
            widget.setProperty('sdrHelpField', guide.field_labels[key])

    def field(self,key,label,placeholder=''):
        field=QLineEdit(str(self.settings[key]));field.setPlaceholderText(placeholder);field.setAccessibleName(label)
        field.textChanged.connect(lambda value:self.settings.__setitem__(key,value))
        self.form.addRow(label,field);self.widgets[key]=field
        bind_row(self.form, field)
        field.setProperty('workflowRowKey', key)
        return field

    def choice(self,key,label,entries,*,empty=None):
        field=QComboBox();field.setAccessibleName(label)
        if empty is not None:field.addItem(empty,None)
        for title,value in entries:field.addItem(title,value)
        # Python device descriptors may be reconstructed by the isolated driver.
        index = next((i for i in range(field.count()) if field.itemData(i)==self.settings[key]),0)
        field.setCurrentIndex(index)
        field.currentIndexChanged.connect(lambda _:self.settings.__setitem__(key,field.currentData()))
        self.form.addRow(label,field);self.widgets[key]=field
        bind_row(self.form, field)
        field.setProperty('workflowRowKey', key)
        return field

    def update_visibility(self,*_):
        pluto=self.network.currentData()=='pluto'
        self.form.setRowVisible(self.widgets['pluto_host'],pluto)
        for key in ('remote_host','remote_port','remote_driver'):
            self.form.setRowVisible(self.widgets[key],not pluto)

    def detect(self):
        python=configured_driver_python(sdr=True)
        def lookup():
            try:return discover_isolated_soapy(python=python),''
            except SdrError as error:return (),str(error)
        self.notice.setObjectName('')
        self.notice.setText('Buscando equipos…')
        def accepted(result):
            from shiboken6 import isValid
            devices,error=result
            if not isValid(self):return
            self.devices[:]=devices
            prior=self.settings['device'];self.device.clear();self.device.addItem('Seleccioná el dispositivo',None)
            for row in devices:self.device.addItem(row.label,row)
            index=next((i for i,row in enumerate(devices,1) if row==prior),0)
            if prior is None and len(devices)==1:
                index=1
            self.device.setCurrentIndex(index)
            missing = prior is not None and not index and devices
            self.notice.setObjectName('workflowFieldIssue' if error or missing or not devices else '')
            self.notice.setText(error or ('El equipo anterior ya no está disponible. Seleccioná otro.' if missing
                                          else '' if devices else 'No se detectaron equipos. Revisá la conexión USB y volvé a buscar.'))
            self.notice.style().unpolish(self.notice)
            self.notice.style().polish(self.notice)
        self.window._run_view_operation('Detectando los equipos SDR…',lookup,accepted)


def apply_rx_settings(panel, kind, settings):
    """Transfer block settings to the existing receiver boundary (same validation/lifecycle)."""
    mode={'record':'virtual','generator':'virtual','sigmf':'replay'}.get(kind,kind)
    panel.source_mode.setCurrentIndex(panel.source_mode.findData(mode))
    panel.source_mode.setEnabled(False)
    if kind=='hardware' and settings['device'] is not None:
        descriptor=settings['device']
        panel.devices.clear();panel.devices.addItem(descriptor.label,descriptor)
    for key in ('network_device','pluto_transport','agc_mode'):
        field=getattr(panel,key);field.setCurrentIndex(max(0,field.findData(settings[key])))
    for key in ('pluto_host','remote_host','remote_port','remote_driver','rf_center','rf_rate','center','rate',
                'channel','gain','bandwidth','antenna','buffer'):
        getattr(panel,key).setText(settings[key])
    panel.agc.setChecked(settings['agc'])
    if kind=='sigmf':
        from pathlib import Path
        panel.set_replay_path(Path(settings['sigmf_path']))
    panel.update_controls()
