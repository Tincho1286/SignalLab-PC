"""Asignación explícita de columnas para archivos de laboratorio."""
import csv
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea,QWidget,QTableWidget,QTableWidgetItem,QHBoxLayout
from PySide6.QtWidgets import QDialog,QVBoxLayout,QFormLayout,QComboBox,QSpinBox,QLineEdit,QCheckBox,QPushButton,QLabel,QMessageBox,QPlainTextEdit
from .storage import load_csv

class CsvImportDialog(QDialog):
    def __init__(self,path,kind,parent=None,*,multiple=False):
        super().__init__(parent);self.path=path;self.result_signal=None;self.setWindowTitle('Importar tabla CSV o TSV')
        area=self.screen().availableGeometry()
        self.resize(min(680,area.width()-40),min(720,area.height()-70))
        outer=QVBoxLayout(self)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        panel=QWidget()
        scroll.setWidget(panel)
        outer.addWidget(scroll)
        layout=QVBoxLayout(panel);form=QFormLayout();layout.addLayout(form)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.domain=QComboBox()
        for title,value in [('Secuencia discreta','discrete'),('Señal continua muestreada','continuous'),('Espectro angular','frequency')]:self.domain.addItem(title,value)
        if kind in ('discrete','continuous','frequency'):self.domain.setCurrentIndex(['discrete','continuous','frequency'].index(kind));self.domain.setEnabled(False)
        form.addRow('Interpretación',self.domain)
        self.units=QComboBox();form.addRow('Unidades del eje del archivo',self.units)
        self.domain.currentIndexChanged.connect(self.update_units);self.update_units()
        self.delimiter=QComboBox()
        for label,value in [('Coma',','),('Punto y coma',';'),('Tabulación','\t')]:self.delimiter.addItem(label,value)
        form.addRow('Separador',self.delimiter);self.decimal=QCheckBox('Coma decimal');form.addRow(self.decimal)
        self.skip=QSpinBox();self.skip.setRange(0,1000000);self.skip.setValue(1);form.addRow('Filas de encabezado que se omiten',self.skip)
        self.axis=QSpinBox();self.axis.setRange(0,1000000);self.axis.setSpecialValueText('Sin columna: generar eje');self.axis.setValue(1)
        self.real=QSpinBox();self.real.setRange(1,1000000);self.real.setValue(2)
        self.imag=QSpinBox();self.imag.setRange(0,1000000);self.imag.setSpecialValueText('Sin parte imaginaria')
        form.addRow('Columna del eje (desde 1)',self.axis);form.addRow('Columna real',self.real);form.addRow('Columna imaginaria',self.imag)
        from .data_import import bind_axis_step
        self.origin = QLineEdit('0')
        self.step = QLineEdit()
        bind_axis_step(self.domain, self.step)
        form.addRow('Origen del archivo', self.origin)
        form.addRow('Paso si se genera el eje o hay un solo punto', self.step)
        self.origin.setToolTip('Coordenada de la primera muestra cuando el archivo solo contiene valores.')
        self.rate=QLineEdit()
        self.rate.setPlaceholderText('Opcional · se deduce si hay tiempos')
        self.amplitude=QLineEdit()
        self.amplitude.setPlaceholderText('Por ejemplo V')
        form.addRow('Muestreo (Hz)',self.rate)
        form.addRow('Unidad de amplitud',self.amplitude)
        self.first,self.last=QLineEdit('1'),QLineEdit()
        self.last.setPlaceholderText('Hasta el final')
        region=QHBoxLayout()
        region.addWidget(self.first)
        region.addWidget(QLabel('a'))
        region.addWidget(self.last)
        self.first.setAccessibleName('Primera muestra desde 1')
        self.last.setAccessibleName('Última muestra incluida')
        form.addRow('Muestras desde 1, inclusive',region)
        self.multi=QCheckBox('Importar varios canales')
        self.multi.setVisible(multiple)
        layout.addWidget(self.multi)
        self.grid=QTableWidget(0,4)
        self.grid.setHorizontalHeaderLabels(['Columna real','Imaginaria','Nombre','Unidad'])
        self.grid.setAccessibleName('Canales de la tabla')
        self.grid.setMinimumHeight(145)
        self.grid.horizontalHeader().setStretchLastSection(True)
        self.grid.setToolTip('Marcá las columnas reales. Para un canal complejo escribí el número de la columna imaginaria en su fila y desmarcá esa columna como canal independiente.')
        layout.addWidget(self.grid)
        self.guide=QLabel('Marcá una fila por canal. Si tiene parte imaginaria, escribí el número de esa columna en «Imaginaria» y desmarcala como canal independiente.')
        self.guide.setWordWrap(True)
        layout.addWidget(self.guide)
        note=QLabel('Primeras líneas del archivo. El eje debe ser uniforme y creciente. Las muestras se conservan sin interpolar.')
        note.setWordWrap(True);layout.addWidget(note)
        preview=QPlainTextEdit();preview.setReadOnly(True);preview.setMinimumHeight(95)
        self.stamp=self.file_stamp()
        with Path(path).open(encoding='utf-8-sig') as stream:
            lines=[]
            for _ in range(10):
                line=stream.readline(2000)
                if not line:break
                lines.append(line)
        preview.setPlainText(''.join(lines));layout.addWidget(preview,1)
        try:
            guessed=csv.Sniffer().sniff(''.join(lines),delimiters=',;\t').delimiter;self.delimiter.setCurrentIndex([',',';','\t'].index(guessed))
        except csv.Error:
            if Path(path).suffix.lower()=='.tsv':self.delimiter.setCurrentIndex(2)
        from .table_channels import axis_hint,numeric_header,clock_hint
        def headers():
            try:
                sample=list(csv.reader(lines,delimiter=self.delimiter.currentData()))
            except csv.Error:
                return []
            i=self.skip.value()-1
            if 0<=i<len(sample):return sample[i]
            return ['']*max(map(len,sample),default=0)
        fields=headers()
        if self.delimiter.currentData()!=',' and any(',' in line for line in lines[1:]):
            records=list(csv.reader(lines[1:3],delimiter=self.delimiter.currentData()))
            if records and all(numeric_header(row,True) for row in records):
                self.decimal.setChecked(True)
        if numeric_header(fields,self.decimal.isChecked()):
            self.skip.setValue(0)
            fields=headers()
        hints=axis_hint(fields)
        if len(hints)==1:
            index,unit=hints[0]
            if unit=='rad/s' and kind=='import':
                self.domain.setCurrentIndex(self.domain.findData('frequency'))
            self.axis.setValue(index+1)
            self.real.setValue(1 if index else 2)
            if self.units.findData(unit)>=0:self.units.setCurrentIndex(self.units.findData(unit))
        elif len(fields)==1:
            self.axis.setValue(0)
            self.real.setValue(1)
        elif not hints:
            self.axis.setValue(0)
            self.real.setValue(1)
        if len(hints)>1:
            self.axis.setValue(0)
            self.real.setValue(next((i+1 for i in range(len(fields)) if i not in dict(hints)),1))
            note.setText('Hay varias columnas de eje posibles. Elegí explícitamente la que corresponde antes de importar.')
        self.clock=QLabel()
        self.clock.setWordWrap(True)
        form.addRow(self.clock)
        def update_clock():
            message=clock_hint(lines,self.delimiter.currentData(),self.skip.value(),
                               self.axis.value()-1,self.units.currentData(),self.decimal.isChecked())
            self.clock.setText(message)
            form.setRowVisible(self.clock,bool(message))
        self.confirm_generated=QCheckBox('Ignorar las columnas de eje y generar uno nuevo')
        layout.addWidget(self.confirm_generated)
        self.ambiguous=len(hints)>1
        def populate():
            if not self.multi.isChecked():return
            labels=headers()
            excluded_indices={i for i,_ in axis_hint(labels)}
            self.grid.setRowCount(len(labels))
            for index,label in enumerate(labels):
                col=QTableWidgetItem(str(index+1))
                col.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsUserCheckable)
                excluded=index+1==self.axis.value() or index in excluded_indices
                col.setCheckState(Qt.CheckState.Unchecked if excluded else Qt.CheckState.Checked)
                self.grid.setItem(index,0,col)
                for j,text in enumerate(('',label.strip(),''),1):
                    self.grid.setItem(index,j,QTableWidgetItem(text))
        def sync():
            discrete=self.domain.currentData()=='discrete'
            multi=self.multi.isChecked()
            self.confirm_generated.setVisible(self.ambiguous and not self.axis.value())
            self.origin.setEnabled(not self.axis.value() or (discrete and self.units.currentData() in ('s','ms','us')))
            form.setRowVisible(self.rate,discrete)
            form.setRowVisible(self.step,not discrete)
            for widget in (self.real,self.imag,self.amplitude):
                form.setRowVisible(widget,not multi)
            self.grid.setVisible(multi)
            self.guide.setVisible(multi)
        self.axis.valueChanged.connect(sync)
        self.units.currentIndexChanged.connect(sync)
        self.multi.toggled.connect(sync)
        self.multi.toggled.connect(populate)
        self.delimiter.currentIndexChanged.connect(populate)
        self.skip.valueChanged.connect(populate)
        def axis_changed(index):
            unit=dict(axis_hint(headers())).get(index-1)
            if unit and self.units.findData(unit)>=0:
                self.units.setCurrentIndex(self.units.findData(unit))
            elif not index and self.domain.currentData()=='discrete':
                self.units.setCurrentIndex(0)
            if self.multi.isChecked() and 0<index<=self.grid.rowCount():
                self.grid.item(index-1,0).setCheckState(Qt.CheckState.Unchecked)
        self.axis.valueChanged.connect(axis_changed)
        for signal in (self.axis.valueChanged,self.units.currentIndexChanged,self.delimiter.currentIndexChanged,
                       self.skip.valueChanged,self.decimal.toggled):
            signal.connect(update_clock)
        sync()
        update_clock()
        apply=QPushButton('Importar');apply.setObjectName('primary');apply.clicked.connect(self.load);outer.addWidget(apply)

    def file_stamp(self):
        info=Path(self.path).stat()
        return info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns
    def update_units(self):
        self.units.clear()
        choices={'discrete':[('Índice n','n')],'continuous':[('Segundos','s'),('Milisegundos → segundos','ms'),('Microsegundos → segundos','us')],'frequency':[('Radianes por segundo','rad/s'),('Radianes por muestra','rad/muestra')]}
        choices['discrete'] += [('Tiempo (s)','s'),('Tiempo (ms)','ms'),('Tiempo (µs)','us')]
        for title,value in choices[self.domain.currentData()]:self.units.addItem(title,value)

    def load(self):
        try:
            from .import_progress import read_with_progress
            from .numeric_input import integer_field,real_field
            if self.file_stamp()!=self.stamp:
                raise ValueError('La tabla cambió desde la vista previa. Volvé a abrirla para revisar las columnas.')
            if self.ambiguous and not self.axis.value() and not self.confirm_generated.isChecked():
                raise ValueError('Elegí una de las columnas de eje o confirmá que querés generar un eje nuevo.')
            channels=None
            if self.multi.isChecked():
                channels=[]
                for i in range(self.grid.rowCount()):
                    if self.grid.item(i,0).checkState()!=Qt.CheckState.Checked:continue
                    imag,title,unit=(self.grid.item(i,j).text().strip() for j in (1,2,3))
                    if imag and not imag.isdecimal():
                        raise ValueError(f'Canal {i+1} · escribí el número de columna imaginaria o dejalo vacío.')
                    channels.append((i,int(imag)-1 if imag else None,title,unit))
            rate=real_field(self.rate,minimum=0,strict=True) if self.domain.currentData()=='discrete' and self.rate.text().strip() else None
            start=integer_field(self.first,minimum=1)-1
            stop=integer_field(self.last,minimum=start+1) if self.last.text().strip() else None
            self.result_signal = read_with_progress(
                self, load_csv, self.path, domain=self.domain.currentData(),
                channels=channels,rate=rate,interval=(start,stop),
                amplitude_units=self.amplitude.text().strip() if channels is None else '',
                delimiter=self.delimiter.currentData(), skip_rows=self.skip.value(),
                axis_column=self.axis.value()-1 if self.axis.value() else None,
                real_column=self.real.value()-1, imag_column=self.imag.value()-1 if self.imag.value() else None,
                decimal_comma=self.decimal.isChecked(), origin=self.origin.text(),
                step=self.step.text(), axis_units=self.units.currentData())
            if self.result_signal is not None:
                if self.file_stamp()!=self.stamp:
                    self.result_signal=None
                    raise ValueError('La tabla cambió durante la importación. Volvé a abrirla.')
                self.accept()
        except Exception as exc:QMessageBox.warning(self,'No se pudo importar',str(exc))
