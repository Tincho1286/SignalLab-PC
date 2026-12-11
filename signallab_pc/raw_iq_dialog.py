"""Desktop metadata form for importing raw I/Q without guessing its interpretation."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,QDialog,QFileDialog,QFormLayout,QLabel,QLineEdit,QMessageBox,QPushButton,QScrollArea,QVBoxLayout,QWidget,
)

from .numeric_input import integer_field,real_field
from .raw_iq_application import RawIqRequest
from .wrapping_row import WrappingRow


@dataclass(frozen=True,slots=True)
class RawIqDraft:
    source: Path
    destination: Path
    request: RawIqRequest


class RawIqDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle('Importar archivo binario I/Q')
        self.resize(500,570)
        self.source=None
        self.destination=None
        self.draft=None
        layout=QVBoxLayout(self)
        introduction=QLabel('Ingresá la codificación, el orden de bytes y Fs del archivo.')
        introduction.setWordWrap(True);layout.addWidget(introduction)
        form_page=QWidget()
        form=QFormLayout(form_page);self.form=form
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(form_page);layout.addWidget(scroll,1)
        self.input=QPushButton('Elegir archivo binario…');self.input.clicked.connect(self.choose_input);form.addRow(self.input)
        self.output=QPushButton('Elegir destino SigMF…');self.output.clicked.connect(self.choose_output);form.addRow(self.output)
        self.representation=QComboBox();self.representation.addItem('I/Q complejo (I, Q intercalados)','c')
        self.representation.addItem('Una componente real','r');form.addRow('Representación',self.representation)
        self.code=QComboBox();self.code.addItem('Elegí el tipo de código',None)
        for label,code in (('Entero 8 bits con signo','i8'),('Entero 8 bits sin signo','u8'),
                           ('Entero 16 bits con signo','i16'),('Entero 16 bits sin signo','u16'),
                           ('Entero 32 bits con signo','i32'),('Entero 32 bits sin signo','u32'),
                           ('Flotante IEEE 754 de 32 bits','f32'),('Flotante IEEE 754 de 64 bits','f64')):
            self.code.addItem(label,code)
        form.addRow('Código por componente',self.code)
        self.endian=QComboBox();self.endian.addItem('Elegí el orden de bytes',None)
        self.endian.addItem('Little-endian (LSB primero)','le');self.endian.addItem('Big-endian (MSB primero)','be')
        form.addRow('Orden de bytes',self.endian)
        self.rate=self.field('Fs conocida (Hz)','')
        self.center=self.field('Frecuencia central (Hz)','',placeholder='Desconocida si queda vacío')
        self.scale=self.field('Escala por código','1')
        self.offset=self.field('Desplazamiento de código','0')
        detail=QLabel('Valor = (código − desplazamiento) × escala. Los bytes originales se conservan.')
        detail.setWordWrap(True);form.addRow(detail)
        self.units=self.field('Unidad de amplitud','',placeholder='Automática según escala y formato')
        self.first=self.field('Primer índice n','0')
        self.time=self.field('Tiempo de primera muestra (s)','',placeholder='Desconocido si queda vacío')
        self.code.currentIndexChanged.connect(self.refresh)
        self.representation.currentIndexChanged.connect(self.refresh)
        self.summary=QLabel();self.summary.setWordWrap(True);form.addRow(self.summary)
        self.issue=QLabel();self.issue.setWordWrap(True);layout.addWidget(self.issue)
        actions=WrappingRow();layout.addWidget(actions)
        import_button=QPushButton('Importar y verificar');import_button.setObjectName('primary')
        import_button.clicked.connect(self.confirm);cancel=QPushButton('Cancelar');cancel.clicked.connect(self.reject)
        for button in (import_button,cancel):
            button.setAutoDefault(False);actions.flow.addWidget(button)
        self.help_fields = {
            'raw_input': self.input, 'raw_output': self.output, 'raw_representation': self.representation,
            'raw_code': self.code, 'raw_endian': self.endian, 'raw_rate': self.rate,
            'raw_center': self.center, 'raw_scale': self.scale, 'raw_offset': self.offset,
            'raw_units': self.units, 'raw_first': self.first, 'raw_time': self.time,
        }
        from .operation_guides import operation_guides

        guide, = operation_guides()['sdr_capture', 0]
        guide.describe_controls(self.help_fields)
        self.refresh()

    def field(self,label,value,*,placeholder=''):
        widget=QLineEdit(value);widget.setAccessibleName(label);widget.setPlaceholderText(placeholder)
        self.form.addRow(label,widget);return widget

    def refresh(self,*_):
        code=self.code.currentData()
        self.form.setRowVisible(self.endian,code not in (None,'i8','u8'))
        if code is None:
            self.summary.setText('Seleccioná el tipo que utilizó el equipo o el programa de origen.')
        else:
            size=int(code[1:])//8*(2 if self.representation.currentData()=='c' else 1)
            self.summary.setText(f'{size} bytes por muestra completa.')

    def choose_input(self):
        path,_=QFileDialog.getOpenFileName(self,'Abrir datos binarios','','Binario (*.iq *.bin *.raw *.dat *.cf32 *.cf64);;Todos los archivos (*)')
        if path:self.source=Path(path);self.input.setText(self.source.name)

    def choose_output(self):
        proposed=str(self.source.with_suffix('.sigmf')) if self.source else 'registro.sigmf'
        path,_=QFileDialog.getSaveFileName(self,'Guardar registro SigMF',proposed,'SigMF (*.sigmf)')
        if path:
            destination=Path(path if path.lower().endswith('.sigmf') else path+'.sigmf')
            if not path.lower().endswith('.sigmf') and destination.exists() and QMessageBox.question(
                self,'Reemplazar archivo SigMF',f'¿Reemplazar {destination.name} al finalizar?',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
            self.destination=destination
            self.output.setText(self.destination.name)

    def optional(self,widget):
        return real_field(widget) if widget.text().strip() else None

    def confirm(self):
        try:
            if self.source is None or self.destination is None:
                raise ValueError('Elegí el archivo binario y el destino SigMF.')
            if self.source.resolve()==self.destination.resolve():
                raise ValueError('La salida debe ser distinta del archivo de entrada.')
            code=self.code.currentData()
            if code is None:raise ValueError('Elegí explícitamente el tipo de código.')
            order=self.endian.currentData()
            if code not in ('i8','u8') and order is None:
                raise ValueError('Elegí el orden de bytes del archivo.')
            datatype=self.representation.currentData()+code+('' if code in ('i8','u8') else '_'+order)
            request=RawIqRequest(datatype,real_field(self.rate,minimum=0,strict=True),self.optional(self.center),
                real_field(self.scale,minimum=0,strict=True),real_field(self.offset),integer_field(self.first),
                self.optional(self.time),self.units.text().strip() or None)
            request.describe()
        except (ValueError,TypeError,OSError) as error:
            self.issue.setText(str(error));return
        self.draft=RawIqDraft(self.source,self.destination,request)
        self.accept()
