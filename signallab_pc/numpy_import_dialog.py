"""Configure bounded WAV and NPY reads without retaining sample buffers."""

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                              QLineEdit, QMessageBox, QPushButton, QPlainTextEdit)

from .numeric_input import integer_field, real_field
from .sample_file import SampleFile,inspect_samples,read_samples,working_bytes
from .import_progress import read_with_progress


class NumpyImportDialog(QDialog):
    def __init__(self, path, kind, parent=None, *, multiple=False):
        super().__init__(parent)
        src=self.source=path if isinstance(path,SampleFile) else inspect_samples(path)
        if src.rate and kind=='frequency':
            raise ValueError('El WAV contiene muestras temporales. Calculá primero su espectro.')
        self.path=src.path
        self.multiple=multiple
        self.result_signal = None
        self.setWindowTitle('Importar audio WAV' if src.rate else 'Importar muestras NumPy')
        form = QFormLayout(self)
        description=f'{src.rate} Hz · {src.bits} bits · ' + (
            'amplitud flotante original' if src.dtype.kind=='f' else 'cuentas PCM sin normalizar'
            ) if src.rate else str(src.dtype)
        if src.bits==8:
            description+=' · silencio en 128, centrado en cero'
        note = QLabel(' × '.join(map(str,src.shape))+' · '+description)
        note.setWordWrap(True)
        form.addRow(note)
        self.orientation=QComboBox()
        self.orientation.addItem('Muestras × canales',False)
        self.orientation.addItem('Canales × muestras',True)
        matrix=not src.rate and len(src.shape)==2 and min(src.shape)>1
        if matrix:
            self.orientation.setPlaceholderText('Elegí dónde están los canales')
            self.orientation.setCurrentIndex(-1)
        elif not src.rate and len(src.shape)==2 and src.shape[0]==1:
            self.orientation.setCurrentIndex(1)
        form.addRow('Orientación',self.orientation)
        form.setRowVisible(self.orientation,bool(matrix))
        self.summary=QLabel()
        self.summary.setWordWrap(True)
        form.addRow(self.summary)
        self.channels=QLineEdit()
        self.channels.setPlaceholderText('Todos o lista, por ejemplo 1,3' if multiple else 'Número de canal')
        form.addRow('Canales desde 1',self.channels)
        self.first,self.last=QLineEdit('1'),QLineEdit()
        form.addRow('Primera muestra',self.first)
        form.addRow('Última incluida',self.last)
        self.domain = QComboBox()
        for name, domain in (('Secuencia discreta · n', 'discrete'),
                             ('Señal continua muestreada · s', 'continuous'),
                             ('Espectro angular', 'frequency')):
            if not src.rate or domain!='frequency':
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
        form.addRow('Origen del archivo', self.origin)
        form.addRow('Paso', self.step)
        self.rate=QLineEdit()
        self.rate.setPlaceholderText('Opcional · Hz')
        form.addRow('Muestreo (Hz)',self.rate)
        self.amplitude=QLineEdit()
        self.amplitude.setPlaceholderText('Opcional · por ejemplo V')
        form.addRow('Unidad de amplitud',self.amplitude)
        form.setRowVisible(self.amplitude,not src.rate)
        self.estimate=QLabel()
        self.estimate.setWordWrap(True)
        form.addRow(self.estimate)
        form.addRow('Unidad del espectro', self.units)
        preview=QPushButton('Ver primeras muestras del intervalo')
        preview.clicked.connect(self.preview)
        form.addRow(preview)
        self.excerpt=QPlainTextEdit()
        self.excerpt.setReadOnly(True)
        self.excerpt.setMaximumHeight(100)
        form.addRow(self.excerpt)
        self.excerpt.hide()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Importar')
        buttons.accepted.connect(self.load)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

        def sync():
            domain = self.domain.currentData()
            form.setRowVisible(self.step, domain != 'discrete' and not src.rate)
            form.setRowVisible(self.rate, domain=='discrete' and not src.rate)
            form.setRowVisible(self.units, domain == 'frequency')

        def dimensions():
            ready=self.orientation.currentIndex()>=0
            preview.setEnabled(ready)
            buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(ready)
            if not ready:
                self.summary.setText('Confirmá la orientación antes de elegir los canales.')
                return
            n,c=src.dimensions(self.orientation.currentData())
            duration=f' · {n/src.rate:.6g} s' if src.rate else ''
            self.summary.setText(f'{n} muestras por canal · {c} canales{duration}')
            self.first.setText('1')
            self.last.setText(str(n))
            self.channels.setText('1' if c==1 else ('Todos' if multiple else ''))
            form.setRowVisible(self.channels,c!=1)
        self.orientation.currentIndexChanged.connect(dimensions)
        def estimate():
            try:
                _,indices,start,stop=self.selection()
                amount=working_bytes(stop-start,len(indices))
                self.estimate.setText(f'{stop-start} muestras × {len(indices)} canales · '
                                      f'memoria de trabajo estimada {amount/1048576:.2f} MiB')
            except (ValueError,ArithmeticError):
                self.estimate.clear()
        for edit in (self.channels,self.first,self.last):
            edit.textChanged.connect(self.excerpt.hide)
            edit.textChanged.connect(self.estimate.clear)
            edit.editingFinished.connect(estimate)
        self.domain.currentIndexChanged.connect(sync)
        self.orientation.currentIndexChanged.connect(estimate)
        dimensions()
        estimate()
        sync()

    def selection(self):
        rows=self.orientation.currentData()
        n,c=self.source.dimensions(rows)
        start=integer_field(self.first,minimum=1)-1
        stop=integer_field(self.last,minimum=1)
        if not start<stop<=n:
            raise ValueError('Revisá el intervalo de muestras.')
        text=self.channels.text().strip()
        if self.multiple and text.lower()=='todos':
            indices=range(c)
        else:
            try:
                indices=[int(s)-1 for s in text.split(',')]
            except ValueError:
                raise ValueError('Indicá los números de canal desde 1.') from None
            if len(set(indices))!=len(indices) or any(not 0<=i<c for i in indices):
                raise ValueError('Elegí canales válidos sin repetirlos.')
        if not self.multiple and len(indices)!=1:
            raise ValueError('Esta entrada requiere un solo canal.')
        return rows,indices,start,stop

    def preview(self):
        try:
            rows,indices,start,stop=self.selection()
            end=min(start+5,stop)
            shown=indices[:6]
            result=read_with_progress(self,read_samples,self.source,rows=rows,channels=shown,
                                      project=True,interval=(start,end))
            if result is None:return
            columns=[result.get(r['id']).values for r in result.headers()]
            lines=['Muestra · '+' | '.join(f'Canal {i+1}' for i in shown)]
            for i,values in enumerate(zip(*columns,strict=True),start+1):
                lines.append(f'{i} · '+' | '.join(f'{v:.7g}' for v in values))
            self.excerpt.setPlainText('\n'.join(lines))
            self.excerpt.show()
        except (ValueError,OSError,MemoryError,OverflowError) as error:
            QMessageBox.warning(self,'Vista previa',str(error))

    def load(self):
        domain = self.domain.currentData()
        try:
            rows,indices,start,stop=self.selection()
            origin = integer_field(self.origin) if domain == 'discrete' else real_field(self.origin)
            step = None if domain == 'discrete' or self.source.rate else real_field(self.step)
            rate=real_field(self.rate,minimum=0,strict=True) if domain=='discrete' and self.rate.text().strip() else None
            units = self.units.currentText() if domain == 'frequency' else None
            self.result_signal=read_with_progress(self,read_samples,self.source,domain=domain,rows=rows,
                channels=None if isinstance(indices,range) else indices,project=len(indices)>1,
                interval=(start,stop),rate=rate,amplitude_units=self.amplitude.text().strip(),
                origin=origin,step=step,units=units)
        except (ValueError, OSError, MemoryError, OverflowError) as error:
            QMessageBox.warning(self, 'Revisá las muestras y su eje', str(error))
        else:
            if self.result_signal is not None:
                self.accept()
