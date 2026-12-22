"""Explicit MATLAB variable/axis selection without flattening channels."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QFormLayout,QComboBox,QSpinBox,QLineEdit,QLabel,QPushButton,QMessageBox,QPlainTextEdit
from .matlab_import import MatlabFile
from .matlab_channels import dimensions, inspect_matlab, read_channels, suggest
from .numeric_input import real_field,integer_field

class MatlabImportDialog(QDialog):
    def __init__(self,path,kind='import',parent=None):
        super().__init__(parent)
        self.data = path if isinstance(path, MatlabFile) else inspect_matlab(path)
        info=getattr(self.data,'suggestion',None) or suggest(self.data)
        self.result_signal = None
        self.setWindowTitle('Importar señal de MATLAB');self.resize(680,610)
        from PySide6.QtWidgets import QWidget,QScrollArea
        outer=QVBoxLayout(self)
        scroll=QScrollArea();scroll.setWidgetResizable(True);outer.addWidget(scroll)
        body=QWidget();scroll.setWidget(body)
        layout=QVBoxLayout(body);form=QFormLayout();layout.addLayout(form)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.domain=QComboBox()
        for label,value in [('Secuencia discreta · índices n','discrete'),('Señal continua muestreada · segundos','continuous'),('Espectro angular','frequency')]:self.domain.addItem(label,value)
        if kind in ('discrete','continuous','frequency'):self.domain.setCurrentIndex(['discrete','continuous','frequency'].index(kind));self.domain.setEnabled(False)
        form.addRow('Interpretación de la señal',self.domain)
        self.variable=QComboBox();self.axis=QComboBox();self.axis.addItem('Generar eje con inicio y paso',None)
        for name,shape in self.data.entries.items():
            self.variable.addItem(name+' · '+(' × '.join(map(str,shape)) or 'escalar'),name)
            if len(shape)<=1 or 1 in shape:self.axis.addItem(name,name)
        form.addRow('Variable de la señal',self.variable)
        self.variable.setCurrentIndex(self.variable.findData(info.variable) if info.variable else -1)
        self.variable.setPlaceholderText('Elegí una variable')
        self.orientation=QComboBox()
        self.orientation.addItem('Muestras × canales',False)
        self.orientation.addItem('Canales × muestras',True)
        self.orientation.setPlaceholderText('Elegí la orientación')
        form.addRow('Matriz',self.orientation)
        self.selection=QComboBox()
        self.selection.addItems(['Un canal','Todos los canales','Elegir varios'])
        form.addRow('Importar',self.selection)
        self.column=QSpinBox();self.column.setMinimum(1);form.addRow('Canal',self.column)
        self.subset=QLineEdit();self.subset.setPlaceholderText('Ejemplo 1, 3, 4')
        form.addRow('Canales separados por comas',self.subset)
        form.addRow('Variable del eje',self.axis)
        self.axis_kind=QComboBox();self.axis_kind.addItems(['Índices enteros','Tiempo en segundos'])
        form.addRow('Interpretar eje como',self.axis_kind)
        self.rate=QLineEdit()
        self.rate.setPlaceholderText('Opcional para secuencias sin reloj')
        if info.rate and not info.time:self.rate.setText(str(info.rate))
        form.addRow('Frecuencia de muestreo (Hz)',self.rate)
        from .data_import import bind_axis_step
        self.origin = QLineEdit('0')
        self.step = QLineEdit()
        bind_axis_step(self.domain, self.step,
                       continuous_step=str(1/info.rate) if info.rate else '0.01')
        form.addRow('Inicio del eje generado', self.origin)
        form.addRow('Paso del eje generado (o eje de un punto)', self.step)
        self.amplitude=QLineEdit()
        self.amplitude.setPlaceholderText('Por ejemplo V, A o Pa')
        form.addRow('Unidad de amplitud',self.amplitude)
        self.first=QSpinBox();self.last=QSpinBox()
        for field in (self.first,self.last):field.setMinimum(1)
        form.addRow('Primera muestra del archivo',self.first)
        form.addRow('Última muestra incluida',self.last)
        self.origin.setToolTip('Coordenada de la primera muestra si no seleccionás una variable de eje.')
        self.units=QComboBox();self.units.addItems(['rad/s','rad/muestra']);form.addRow('Unidad del espectro',self.units)
        self.summary=QLabel();self.summary.setWordWrap(True);layout.addWidget(self.summary)
        note=QLabel('Importá archivos MAT solo de fuentes confiables. El tiempo debe ser uniforme y creciente. En modo discreto, conservás índices enteros y el reloj físico.');note.setWordWrap(True);layout.addWidget(note)
        self.help=QPlainTextEdit();self.help.setReadOnly(True);self.help.setPlainText('MAT: vectores y matrices numéricos, incluidos complejos, versiones clásicas y 7.3. No se interpretan objetos, celdas ni tablas MATLAB.\n\nM: asignaciones numéricas, vectores/matrices, rangos inicio:paso:fin, linspace, zeros, ones, pi, i/j y funciones sin, cos, exp, sqrt, abs, real, imag, conj, log, log10, sinc. Se admiten operaciones escalares y .*, ./, .^. Para expresiones dentro de [ ], separá los elementos con comas.\n\nNo se ejecuta el script: bucles, funciones propias, indexación, gráficos y otras instrucciones requieren guardar las variables en MATLAB como .mat.\n\nImportar no normaliza ni remuestrea la señal. Para una señal continua sin variable de tiempo, ingresá el paso en segundos (por ejemplo 1/Fs, reemplazando Fs por su valor).');layout.addWidget(self.help,1)
        self.help.setMinimumHeight(110)
        button=QPushButton('Importar selección');button.clicked.connect(self.load);outer.addWidget(button)
        def update(*_):
            name=self.variable.currentData()
            shape=self.data.entries.get(name,())
            matrix=dimensions(shape)[1]>1
            rows=self.orientation.currentData()
            count,total=dimensions(shape,rows)
            form.setRowVisible(self.orientation,matrix)
            many=matrix and getattr(self.data,'allow_multiple',False)
            form.setRowVisible(self.selection,many)
            self.column.setMaximum(total);form.setRowVisible(self.column,matrix and (not many or self.selection.currentIndex()==0))
            form.setRowVisible(self.subset,many and self.selection.currentIndex()==2)
            axis=self.axis.currentData()
            discrete=self.domain.currentData()=='discrete'
            form.setRowVisible(self.axis_kind,axis is not None and discrete)
            timed=bool(axis and (discrete and self.axis_kind.currentIndex()==1 or
                                self.domain.currentData()=='continuous' and dimensions(self.data.entries[axis])[0]>1))
            self.rate.setPlaceholderText('Opcional · se verifica cada tiempo' if timed else 'Opcional para secuencias sin reloj')
            form.setRowVisible(self.rate,discrete or timed)
            form.setRowVisible(self.origin,axis is None or (discrete and self.axis_kind.currentIndex()==1))
            form.setRowVisible(self.step,axis is None or dimensions(self.data.entries[axis])[0]==1)
            form.setRowVisible(self.units,self.domain.currentData()=='frequency')
            if self.last.maximum()!=count:
                self.first.setMaximum(count);self.first.setValue(1)
                self.last.setMaximum(count);self.last.setValue(count)
            valid=name is not None and (not matrix or rows is not None) and self.axis.currentIndex()>=0
            button.setEnabled(valid)
            text=f'{count} muestras por canal · {total} {"canal" if total==1 else "canales"}' if valid else 'Revisá la variable, la orientación y el eje.'
            if valid:
                text+=f' · matriz en complex128 de {count*total*16/2**20:.3g} MiB'
            if valid and axis is None and info.rate and self.domain.currentData()=='continuous':
                text+=f'\nReloj del archivo de {info.rate:.10g} Hz · paso sugerido {1/info.rate:.10g} s. Si editás el paso, se usa tu valor.'
            if valid and timed and info.time and axis==info.time and info.rate:
                label='Fs del archivo' if info.rate_declared else 'Fs estimada'
                text+=f'\n{label} de {info.rate:.10g} Hz · inicio {info.start:.17g} s · duración nominal {count/info.rate:.6g} s'
            elif valid and discrete and axis and axis==info.time and not timed:
                text+='\nEl eje está configurado como índices. Si contiene segundos, elegí «Tiempo en segundos» para conservar el reloj.'
            self.summary.setText(text+('\n'+info.note if info.note else ''))
        def change_axis():
            key=self.axis.currentData()
            self.axis_kind.setCurrentIndex(int(bool(key and key.split('/')[-1].lower() in ('t','time','time_s','tiempo'))))
            update()
        def change_variable():
            original=self.variable.currentData()==info.variable
            rows=info.rows if original else None
            self.orientation.setCurrentIndex(-1 if rows is None else int(rows))
            self.axis.setCurrentIndex(self.axis.findData(info.time) if original and info.time and self.domain.currentData()!='frequency' else 0)
            if original and info.note and self.domain.currentData()!='frequency':
                self.axis.setPlaceholderText('Confirmá el eje para resolver la ambigüedad')
                self.axis.setCurrentIndex(-1)
            self.selection.setCurrentIndex(0)
            update()
        self.last.setRange(1,1)
        self.last.setValue(1)
        self.variable.currentIndexChanged.connect(change_variable)
        self.axis.currentIndexChanged.connect(change_axis)
        for combo in (self.orientation,self.selection,self.domain,self.axis_kind):combo.currentIndexChanged.connect(update)
        from .import_progress import read_with_progress
        from .matlab_channels import sample_preview
        preview=QPushButton('Ver primeras muestras del intervalo')
        excerpt=QPlainTextEdit();excerpt.setReadOnly(True);excerpt.setMinimumHeight(125);excerpt.hide()
        def show_preview():
            try:
                text=read_with_progress(self,sample_preview,self.data,self.variable.currentData(),
                                        self.orientation.currentData(),self.first.value()-1,self.last.value())
                if text is not None:
                    excerpt.setPlainText(text);excerpt.show()
            except Exception as exc:
                QMessageBox.warning(self,'Vista previa',str(exc))
        def reset_preview():
            preview.setEnabled(button.isEnabled())
            excerpt.hide()
        preview.clicked.connect(show_preview)
        self.variable.currentIndexChanged.connect(reset_preview)
        self.orientation.currentIndexChanged.connect(reset_preview)
        self.first.valueChanged.connect(reset_preview)
        self.last.valueChanged.connect(reset_preview)
        layout.insertWidget(2,preview);layout.insertWidget(3,excerpt)
        change_variable()
        reset_preview()
    def load(self):
        try:
            domain=self.domain.currentData();axis=self.axis.currentData()
            if self.axis.currentIndex()<0:
                raise ValueError('Elegí explícitamente un eje o generá uno manualmente.')
            # Hidden inputs do not block import of a complete axis.
            physical=bool(axis and (domain=='continuous' and dimensions(self.data.entries[axis])[0]>1
                                   or domain=='discrete' and self.axis_kind.currentIndex()==1))
            origin=(integer_field(self.origin) if domain=='discrete' else real_field(self.origin)) if axis is None or (domain=='discrete' and physical) else 0
            step=real_field(self.step) if domain!='discrete' and (axis is None or __import__('math').prod(self.data.entries[axis])==1) else 1
            from .import_progress import read_with_progress
            rate=real_field(self.rate,minimum=0,strict=True) if (domain=='discrete' or physical) and self.rate.text().strip() else None
            multiple=getattr(self.data,'allow_multiple',False) and self.selection.currentIndex()!=0 and self.column.maximum()>1
            channels=[self.column.value()-1]
            if multiple:
                channels=None if self.selection.currentIndex()==1 else [int(s.strip())-1 for s in self.subset.text().split(',')]
            self.result_signal = read_with_progress(
                self, read_channels, self.data, self.variable.currentData(), channels,
                domain, axis, origin, step, self.units.currentText() if domain=='frequency' else None,
                rows=self.orientation.currentData(),time_axis=physical,rate=rate,amplitude_units=self.amplitude.text().strip(),
                interval=(self.first.value()-1,self.last.value()),project=multiple)
            if self.result_signal is not None:
                self.accept()
        except Exception as exc:QMessageBox.warning(self,'Revisá la selección',str(exc))
