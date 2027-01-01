"""Local inputs for Hilbert, reversible STFT and inspected block convolution."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QComboBox,QLineEdit,QScrollArea,QPushButton,QLabel,QCheckBox
from .validation import show_input_error
from .numeric_input import integer_field,real_field
from .form_options import AdvancedOptions, automatic_entry
from .result_state import ResultState
from .operation_guides import bind_operation_help
from . import dsp_extensions as calc


class DspExtensionsPanel(QWidget):
    def __init__(self,window,action):
        super().__init__();self.window=window;self.action=action;self.result=None;self.outputs=[]
        from .toolbox import LocalInput,ResultView
        root=QHBoxLayout(self);left=QWidget();column=QVBoxLayout(left);controls=QWidget();form=QFormLayout(controls);self.form=form
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.domain=QComboBox();self.domain.addItems(['Secuencia discreta x[n]','Registro continuo x(t)'])
        self.sources=[LocalInput('Entrada x[n]','discrete')]
        if action!='blocks':self.sources.append(LocalInput('Entrada x(t)','continuous'));form.addRow('Dominio',self.domain)
        if action == 'stft' and hasattr(window, 'open_channels'):
            self.multichannel = QPushButton('Varios canales…')
            self.multichannel.setToolTip('Elegí señales del proyecto para comparar espectrogramas sincronizados.')
            self.multichannel.clicked.connect(self.open_spectrograms)
            form.addRow(self.multichannel)
        for source in self.sources:source.bind_project(window);form.addRow(source)
        if len(self.sources)>1:
            def domain_changed(*_):
                for i,source in enumerate(self.sources):form.setRowVisible(source,i==self.domain.currentIndex())
            self.domain.currentIndexChanged.connect(domain_changed);domain_changed()
        self.kernel=None;self.fields={}
        def field(key,label,value,*,automatic=False):
            edit=automatic_entry(value) if automatic else QLineEdit(value)
            self.fields[key]=edit;form.addRow(label,edit)
        if action=='blocks':
            self.kernel=LocalInput('Respuesta al impulso h[n]','discrete');self.kernel.bind_project(window);form.addRow(self.kernel)
            self.method=QComboBox();self.method.addItems(['Solapamiento-suma · overlap-add','Solapamiento-almacenamiento · overlap-save']);form.addRow('Método',self.method)
            field('length','Muestras nuevas por bloque L','se usan hasta 32 muestras del registro por bloque.',automatic=True)
            AdvancedOptions(form,(self.fields['length'],))
        elif action=='stft':
            from .stft_profiles import PROFILES
            self.profile=QComboBox()
            for key,label in PROFILES.items():self.profile.addItem(label,key)
            form.addRow('Perfil de análisis',self.profile)
            self.profile.setToolTip('El perfil propone valores para los campos vacíos. Borrá un valor escrito para volver a la sugerencia.')
            field('length','Muestras de cada ventana','el perfil adapta la ventana a la duración del registro y su reloj.',automatic=True)
            field('overlap','Muestras compartidas entre ventanas','depende del perfil. En DTMF a 48 kHz se comparten 3616 de 4096 muestras para avanzar 10 ms.',automatic=True)
            field('nfft','Puntos de FFT por ventana','se usa la longitud de ventana. En registros de hasta 32 muestras el modo automático usa 128 puntos.',automatic=True)
            self.taper=QComboBox()
            for label,value in [('Rectangular','boxcar'),('Hann','hann'),('Hamming','hamming'),('Blackman','blackman'),('Bartlett','bartlett'),('Kaiser','kaiser')]:self.taper.addItem(label,value)
            self.taper.setCurrentIndex(1);form.addRow('Ventana',self.taper)
            field('beta','β de Kaiser','se usa β = 5.',automatic=True)
            self.padding=QCheckBox('Ceros en ambos extremos');self.padding.setChecked(True);form.addRow(self.padding)
            self.padding.setToolTip('Completá ambos extremos del registro con ceros para cubrir todas las muestras.')
            settings=AdvancedOptions(form,self.fields.values())
            self.preview=QLabel()
            self.preview.setWordWrap(True)
            self.preview.setAccessibleName('Estimación de la STFT antes de calcular')
            form.addRow(self.preview)
            def select_profile():
                if self.profile.currentData()=='custom':
                    settings.button.setChecked(True)
            self.profile.currentIndexChanged.connect(select_profile)
            def update_window(*_):
                settings.set_relevant(self.fields['beta'],self.taper.currentData()=='kaiser')
            self.taper.currentIndexChanged.connect(update_window);update_window()
        note=QLabel({'hilbert':'La entrada debe ser real. La FFT supone repetición periódica del registro; los bordes pueden verse afectados.','blocks':'La salida incluye la cola de la convolución. El inspector permite comprobar qué muestras se suman o descartan por bloque.','stft':'Para reconstruir por STFT inversa, elegí completar ambos extremos si la ventana tiene ceros en sus bordes.'}[action]);note.setWordWrap(True);form.addRow(note)
        self.example_fields={source.kind+'_input':source for source in self.sources}
        named_sources=[(source.kind,source) for source in self.sources]
        if self.kernel is not None:
            named_sources.append(('kernel',self.kernel))
        self.help_fields={f'{prefix}_{name}':control for prefix,source in named_sources
                          for name,control in source.guide_controls().items()}
        self.button=QPushButton('Calcular');self.button.setObjectName('primary');self.button.clicked.connect(self.calculate);column.addWidget(self.button)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);column.addWidget(scroll,1);root.addWidget(left,1)
        right=QWidget();out=QVBoxLayout(right);root.addWidget(right,2)
        watched=list(self.fields.values())+[self.domain]+([self.method] if action=='blocks' else [self.taper,self.padding,self.profile] if action=='stft' else [])
        if action=='stft':bind_operation_help(('dsp_extensions','stft'),self)
        self.state=ResultState(watched,self.button,self.sources+([self.kernel] if self.kernel else []));out.addWidget(self.state)
        if action=='stft':
            from .stft_view import StftExplorer
            self.explorer=StftExplorer(window);out.addWidget(self.explorer,1);self.explorer.hide();self.empty_output=QLabel('El espectrograma aparecerá después de calcular.');out.addWidget(self.empty_output)
            if hasattr(self, 'multichannel'):
                self.explorer.toolbar.addAction('Varios canales…', self.open_spectrograms)
            self.view=self.explorer.frame_view;self.report=self.explorer.report;self.tabs=self.explorer.tabs;self.frame=self.explorer.frame;self.figure=self.explorer.figure;self.canvas=self.explorer.canvas
            from PySide6.QtCore import QTimer
            self._plan_timer=QTimer(self)
            self._plan_timer.setSingleShot(True)
            self._plan_timer.setInterval(180)
            self._plan_timer.timeout.connect(self.refresh_stft_plan)
            for widget in self.state.widgets:
                if isinstance(widget,QComboBox):signal=widget.currentIndexChanged
                elif isinstance(widget,QCheckBox):signal=widget.toggled
                elif hasattr(widget,'textChanged'):signal=widget.textChanged
                else:continue
                signal.connect(self.schedule_stft_plan)
            for source in self.sources:
                source.sourceChanged.connect(self.schedule_stft_plan)
                if hasattr(source,'repeat_period'):source.repeat_period.toggled.connect(self.schedule_stft_plan)
            self.schedule_stft_plan()
        else:
            self.selector=QComboBox();self.selector.setProperty('sessionTransient',True);self.selector.currentIndexChanged.connect(self.display);out.addWidget(self.selector);self.selector.hide()
            self.view=ResultView();self.report=self.view.text;out.addWidget(self.view,1)
            from .figure_representation import register_choices
            register_choices(self.view.canvas, ('Resultado', self.selector))
            if action=='blocks':
                from .block_inspection_view import BlockInspector
                self.inspector=BlockInspector(window);self.inspector_index=self.view.views.addTab(self.inspector,'Inspeccionar bloques');self.view.views.setTabVisible(self.inspector_index,False)

    def open_spectrograms(self):
        source = self.sources[self.domain.currentIndex()]
        manager = self.window.open_channels()
        settings = {key: self.fields[key].text() for key in manager.settings}
        profile = self.profile.currentData()
        if any(settings.values()) and profile != 'dtmf':
            profile = 'custom'
        manager.prepare_spectrograms(source.reference_id, profile, settings)

    def schedule_stft_plan(self,*_):
        self._plan_timer.start()

    def stft_plan(self,count,rate):
        from .stft_profiles import plan_stft
        def optional(name,minimum):
            field=self.fields[name]
            return integer_field(field,minimum=minimum) if field.text().strip() else None
        taper=self.taper.currentData()
        beta=real_field(self.fields['beta'],minimum=0,default=5) if taper=='kaiser' else 5
        boundary='centered' if self.padding.isChecked() else 'tail'
        plan=plan_stft(count,rate=rate,profile=self.profile.currentData(),length=optional('length',2),
                       overlap=optional('overlap',0),nfft=optional('nfft',2),window=taper,beta=beta,boundary=boundary)
        self.preview.setText(plan.describe())
        return plan,taper,beta,boundary

    def refresh_stft_plan(self):
        from .engine import sequence_parts
        from .stft_profiles import sample_rate
        from .validation import passive_fields
        local=self.sources[self.domain.currentIndex()]
        try:
            with passive_fields():
                if local.mode.currentIndex()==2:
                    if local.loaded is None:
                        self.preview.setText('Elegí un registro para estimar la STFT.')
                        return
                    count,rate=len(local.loaded.values),sample_rate(local.loaded)
                else:
                    listed=local.mode.currentIndex()==1 and not (
                        hasattr(local,'repeat_period') and local.repeat_period.isChecked())
                    count=len(sequence_parts(local.samples.text())) if listed else integer_field(local.count,minimum=2)
                    rate=1/real_field(local.step,minimum=0,strict=True) if local.kind=='continuous' else None
                self.stft_plan(count,rate)
        except (ValueError,MemoryError,ArithmeticError,OSError) as exc:
            self.preview.setText(str(exc))

    def receive(self,source,key=None):
        index={'discrete':0,'continuous':1}[source.domain];self.domain.setCurrentIndex(index);self.sources[index].set_source(source,key)
        return self.sources[index]

    def restore_stft(self, result, source_id, report_id):
        """Restore the saved coefficients and the exact analysis settings."""
        metadata = result['metadata']
        self.profile.setCurrentIndex(self.profile.findData('dtmf' if metadata.get('analysis_profile')=='dtmf' else 'custom'))
        self.receive(result['source'], source_id)
        for field, key in (('length', 'window_length'), ('overlap', 'overlap'), ('nfft', 'nfft')):
            self.fields[field].setText(str(metadata[key]))
        self.taper.setCurrentIndex(self.taper.findData(metadata['window']))
        self.fields['beta'].setText('' if metadata['beta'] is None else str(metadata['beta']))
        self.padding.setChecked(metadata['boundary'] == 'centered')
        self.parents = [source_id, report_id]
        self.result = result
        self.empty_output.hide()
        self.explorer.show()
        self.explorer.set_data(result, self.parents, restoring=True)
        self.state.accept(self.state.snapshot())

    def calculate(self):
        try:
            local=self.sources[self.domain.currentIndex() if len(self.sources)>1 else 0];source,register_source=local.capture_input();registrations=[register_source];snapshot=self.state.snapshot()
            if self.action=='hilbert':job=lambda:calc.analytic_signal(source)
            elif self.action=='blocks':
                kernel,register_kernel=self.kernel.capture_input();registrations.append(register_kernel)
                length=integer_field(self.fields['length'],minimum=1,default=min(32,len(source.values)))
                method='ola' if self.method.currentIndex()==0 else 'ols'
                def job():
                    from .block_inspection import capture
                    result=calc.block_convolution(source,kernel,length,method);return result,capture(source,kernel,result)
            else:
                from .stft_profiles import sample_rate
                plan,taper,beta,boundary=self.stft_plan(len(source.values),sample_rate(source))
                args=(source,plan.length,plan.overlap,plan.nfft,taper,beta)
                from .stft_storage import pack, attach
                def job():
                    result = calc.time_frequency(*args, boundary=boundary)
                    result['metadata']['analysis_profile']=plan.profile
                    return result, pack(result)
            def accept(calculated):
                if self.action == 'stft':
                    journal = getattr(self.window, '_result_journal', None)
                    if journal is not None:
                        journal.reported(calculated, outputs_registered=True)
                parents=[key for register in registrations if (key:=register())]
                self.parents=parents
                if self.action=='stft':
                    result, packed = calculated
                    if not parents:
                        parents.append(self.window.publish(source, operation='Entrada STFT'))
                    calculated = result
                    self.result=calculated;self.explorer.show();self.empty_output.hide()
                    self.explorer.set_data(calculated,parents,profile=plan.profile)
                    report = attach(packed, parents[0], self.report.toPlainText())
                    report_key=self.window.publish(report, operation='STFT', parents=parents)
                    self.explorer.parents=parents+[report_key]
                    self.explorer.band_power.parents=parents+[report_key]
                else:
                    if self.action=='hilbert':
                        self.result=calculated;self.outputs=calculated
                        report='Transformada de Hilbert y señal analítica\n\nz = x + j·H{x}\nEnvolvente = |z|\n\nSe conservan el eje y la longitud. La FFT presupone extensión periódica: los extremos del registro afectan al resultado. En continuo se transforma el registro muestreado, no una expresión sobre todo el eje.'
                    else:
                        result,trace=calculated;self.result=result;self.outputs=[result];m=result.metadata
                        report=f"Convolución por bloques · {m['method']}\n\nMuestras nuevas L: {m['block_new_samples']}\nLongitud de h: {m['kernel_length']}\nSolapamiento: {m['overlap']}\nPuntos FFT: {m['fft_length']}\nBloques: {m['blocks']}\nMuestras de salida: {len(result.values)}\n\nEl inspector permite recorrer entradas, salidas FFT y contribuciones. OLA suma las colas; OLS descarta las primeras M−1 salidas circulares. La salida completa tiene N+M−1 muestras y supone extensión por ceros."
                    from .finite_formula import publish
                    keys=[self.window.publish(value,operation=value.name,parents=parents) for value in self.outputs]
                    self.output_keys=keys
                    self.formula_keys=[publish(self.window,value,parent=key,operation=value.name)
                                       for value,key in zip(self.outputs,keys,strict=True)]
                    self.result_description=report
                    self.selector.blockSignals(True);self.selector.clear();self.selector.addItems([v.name for v in self.outputs]);self.selector.blockSignals(False);self.selector.setVisible(len(self.outputs)>1);self.display()
                    self.window.publish({'report':report},operation='Hilbert' if self.action=='hilbert' else 'Convolución por bloques',parents=parents)
                    if self.action=='blocks':
                        self.view.views.setCurrentIndex(1)
                        self._block_trace=trace;self._block_parents=parents+keys;self.view.views.setTabVisible(self.inspector_index,True)
                        # Start the optional inspection after the current calculation releases its worker.
                        self.inspector.trace=None;self.inspector.data=None
                        self.inspector.view.clear_result()
                        self.view.views.currentChanged.connect(self.prepare_inspector) if not hasattr(self,'_inspector_connected') else None;self._inspector_connected=True
                self.state.accept(snapshot)
            self.window._run_operation('Calculando '+self.action+'…',job,accept)
        except Exception as exc:show_input_error(self,'Revisá los datos',exc)

    def prepare_inspector(self,index):
        if index==self.inspector_index and self.inspector.trace is None:self.inspector.set_trace(self._block_trace,self._block_parents)

    def display(self,*_):
        index=self.selector.currentIndex()
        if 0<=index<len(self.outputs):
            from .result_summary import Section, signal_summary
            value = self.outputs[index]
            summary = signal_summary(value)
            summary.sections.append(Section('Método',paragraphs=[self.result_description]))
            self.view.show_result(value,summary=summary)
            self.view.result_ids=[self.output_keys[index]]
            self.view.expression_key=self.formula_keys[index]

    def export_matrix(self):
        if self.action=='stft':self.explorer.export_matrix()
