from .validation import show_input_error
from .numeric_input import real_field,integer_field
from .report_view import ReportView
"""Cambio racional de tasa con filtro antialias y reloj físico explícitos."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,QComboBox,QPushButton,QLabel,QScrollArea,QMessageBox,QCheckBox
from .sampling import resample_rational
from .cic import MAX_CIC_RATE
from .field_section import FieldSection
from .form_options import AdvancedOptions, automatic_entry

class RationalResamplingPanel(QWidget):
    def __init__(self,window):
        super().__init__()
        from .toolbox import LocalInput,ResultView
        self.window=window;root=QHBoxLayout(self);controls=QWidget();layout=QVBoxLayout(controls)
        self.source=LocalInput('Señal de entrada');self.source.bind_project(window);layout.addWidget(self.source)
        self.help_fields={**self.source.guide_controls(),'source_expression':self.source.expression}
        form=QFormLayout();form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows);layout.addLayout(form)
        self.implementation=QComboBox()
        for label,key in [('FIR centrado · registro completo','offline'),('FIR polifásico · por bloques','polyphase'),
                          ('CIC · por bloques','cic'),('FIR multietapa · por bloques','multistage')]:
            self.implementation.addItem(label,key)
        form.addRow('Realización',self.implementation)
        self.start=QLineEdit();self.start.setPlaceholderText('Opcional · sin origen físico');self.rate=QLineEdit('48000');self.up=QLineEdit('147');self.down=QLineEdit('160');self.width=QLineEdit('10');self.beta=QLineEdit('5')
        for label,field in [('Fs de entrada (muestras/s)',self.rate),('Tiempo de la primera muestra (s)',self.start),('Multiplicador L',self.up),('Divisor M',self.down)]:form.addRow(label,field)
        self.mode=QComboBox();self.mode.addItems(['Relación L/M','Frecuencia de salida']);form.insertRow(2,'Definir conversión',self.mode)
        self.target=QLineEdit('44100');form.insertRow(3,'Fs de salida deseada (muestras/s)',self.target)
        self.cic_target=automatic_entry('la tasa de salida es Fs de entrada / 2.')
        self.cic_up,self.cic_down=QLineEdit('1'),QLineEdit('2')
        form.insertRow(4,'Fs de salida deseada (muestras/s)',self.cic_target)
        form.addRow('Multiplicador L',self.cic_up)
        form.addRow('Divisor M',self.cic_down)
        for field in (self.cic_up,self.cic_down):
            field.setToolTip(f'En la razón reducida, uno de los factores debe ser 1 y el otro debe estar entre 2 y {MAX_CIC_RATE}.')
        def mode_changed(*_):
            method=self.implementation.currentData()
            single=method!='multistage'
            is_cic=method=='cic'
            target=self.mode.currentIndex()==1 and single
            ratio=single and not target
            for field,visible in ((self.mode,single),(self.target,target and not is_cic),(self.cic_target,target and is_cic),
                                  (self.up,ratio and not is_cic),(self.down,ratio and not is_cic),
                                  (self.cic_up,ratio and is_cic),(self.cic_down,ratio and is_cic)):
                form.setRowVisible(field,visible)
                field.setProperty('calculationInput',visible)
        self.mode.currentIndexChanged.connect(mode_changed);mode_changed()
        self.boundary=QComboBox();self.boundary.addItems(['Cero fuera del registro','Continuación lineal de los extremos'])
        self.override=QCheckBox('Usar el reloj indicado');self.override.setToolTip('Reinterpretar los mismos valores de entrada con Fs y el tiempo inicial de este formulario.');form.addRow(self.override)
        self.read_clock_button=QPushButton('Restaurar reloj registrado')
        self.read_clock_button.clicked.connect(self.read_clock);form.addRow(self.read_clock_button)
        note=QLabel('Fs de salida = Fs de entrada × L/M.');note.setWordWrap(True);form.addRow(note)
        self.filter_settings=FieldSection('Filtro antialias y extremos')
        settings=self.filter_settings.form
        settings.addRow('Semilongitud FIR por fase',self.width)
        settings.addRow('β de la ventana Kaiser',self.beta)
        settings.addRow('Fuera del registro',self.boundary)
        self.stream_filter_mode=QComboBox()
        self.stream_filter_mode.addItem('Diseñar con ventana Kaiser','kaiser')
        self.stream_filter_mode.addItem('Cargar un FIR del proyecto','project')
        settings.addRow('Coeficientes del FIR',self.stream_filter_mode)
        self.stream_filter_button=QPushButton('Elegir filtro FIR…')
        self.stream_filter_button.clicked.connect(self.choose_stream_filter)
        self.stream_filter_id=QLineEdit(self)
        self.stream_filter_id.hide()
        self.stream_filter_id.textChanged.connect(self.update_stream_filter_label)
        settings.addRow(self.stream_filter_button)
        form.addRow(self.filter_settings)
        self.blocks=automatic_entry('se usan hasta 512 muestras de la entrada por bloque.');form.addRow('Muestras por bloque',self.blocks)
        self.phase=QLineEdit('0');form.addRow('Fase en la rejilla rápida',self.phase)
        self.cic_phase=QLineEdit('0');form.addRow('Fase en la rejilla rápida',self.cic_phase)
        self.cic_phase.setToolTip('Índice del grupo en la rejilla rápida, desde 0 hasta el factor menos uno.')
        self.ratios=QLineEdit('2/3, 3/4');form.addRow('Etapas L/M separadas por coma',self.ratios)
        self.flush=QCheckBox('Incluir la cola del FIR');self.flush.setToolTip('Continuar la respuesta de las memorias del FIR cuando termina la entrada.');self.flush.setChecked(True);form.addRow(self.flush)
        self.cic_settings=FieldSection('Parámetros del CIC')
        self.cic_settings.toggle.setToolTip('Etapas, longitud de palabra y compensación del CIC.')
        cic=self.cic_settings.form
        self.cic_stages=QLineEdit('3');self.differential=QLineEdit('1');self.cic_word=QLineEdit()
        self.cic_word.setPlaceholderText('Vacío · acumulación entera exacta')
        self.cic_fraction=QLineEdit('14')
        for label,field in [('Integradores y peines',self.cic_stages),('Retardo diferencial',self.differential),
                            ('Bits del acumulador modular',self.cic_word),('Bits fraccionarios de entrada',self.cic_fraction)]:
            cic.addRow(label,field)
        self.cic_normalize=QCheckBox('Normalizar ganancia en continua');self.cic_normalize.setChecked(True);cic.addRow(self.cic_normalize)
        self.cic_compensate=QCheckBox('Compensar la caída del CIC con un FIR');cic.addRow(self.cic_compensate)
        self.cic_pass=QLineEdit('0.4*pi');self.cic_stop=QLineEdit('0.7*pi');self.cic_taps=QLineEdit('63')
        for title,field in [('Fin de paso a la tasa baja (rad/muestra)',self.cic_pass),
                            ('Inicio de rechazo a la tasa baja (rad/muestra)',self.cic_stop),
                            ('Coeficientes del compensador',self.cic_taps)]:cic.addRow(title,field)
        form.addRow(self.cic_settings)
        self.advanced_options=AdvancedOptions(form,(self.blocks,))

        def update_implementation(*_):
            method=self.implementation.currentData()
            stream=method!='offline';is_cic=method=='cic'
            compensation=is_cic and self.cic_compensate.isChecked()
            self.advanced_options.set_relevant(self.blocks,stream)
            for widget,shown in ((self.phase,method=='polyphase'),(self.cic_phase,is_cic),
                                 (self.ratios,method=='multistage'),(self.filter_settings,not is_cic),
                                 (self.flush,stream and (not is_cic or compensation)),(self.cic_settings,is_cic)):
                form.setRowVisible(widget,shown);widget.setProperty('calculationInput',shown)
            settings.setRowVisible(self.boundary,not stream);self.boundary.setProperty('calculationInput',not stream)
            custom=method=='polyphase' and self.stream_filter_mode.currentData()=='project'
            settings.setRowVisible(self.stream_filter_mode,method=='polyphase')
            self.stream_filter_mode.setProperty('calculationInput',method=='polyphase')
            settings.setRowVisible(self.stream_filter_button,custom)
            self.stream_filter_id.setProperty('calculationInput',custom)
            for field in (self.width,self.beta):
                settings.setRowVisible(field,not custom);field.setProperty('calculationInput',not custom and not is_cic)
            for field in (self.cic_pass,self.cic_stop,self.cic_taps):
                cic.setRowVisible(field,compensation);field.setProperty('calculationInput',compensation)
            mode_changed()

        self.implementation.currentIndexChanged.connect(update_implementation)
        self.stream_filter_mode.currentIndexChanged.connect(update_implementation)
        self.cic_compensate.toggled.connect(update_implementation);update_implementation()
        self.calculate_button=QPushButton('Convertir tasa con filtro');self.calculate_button.setObjectName('primary');self.calculate_button.clicked.connect(self.calculate);layout.insertWidget(0,self.calculate_button)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);root.addWidget(scroll,1)
        self.result=ResultView();root.addWidget(self.result,2)
        from .system_result_actions import SystemResultActions
        from .design_frequency import DesignFrequency
        self.filter_page=QWidget();filter_layout=QVBoxLayout(self.filter_page)
        self.filter_actions=SystemResultActions(window);filter_layout.addWidget(self.filter_actions)
        self.filter_view=DesignFrequency(window);filter_layout.addWidget(self.filter_view,1)
        self.filter_index=self.result.views.addTab(self.filter_page,'Filtro antialias');self.result.views.setTabVisible(self.filter_index,False)
        from .input_clock import bind_clock
        from .result_state import ResultState
        form.addRow(bind_clock(self.source,self.rate,self.start,self.override,optional_start=True))
        self.result_state=ResultState([self.rate,self.start,self.up,self.down,self.width,self.beta,self.boundary,self.override,self.mode,self.target,
                                      self.cic_up,self.cic_down,self.cic_target,self.cic_phase,
                                      self.implementation,self.phase,self.blocks,self.ratios,self.flush,self.cic_stages,self.differential,
                                      self.stream_filter_mode,self.stream_filter_id,self.cic_word,self.cic_fraction,self.cic_normalize,self.cic_compensate,self.cic_pass,self.cic_stop,
                                      self.cic_taps],self.calculate_button,[self.source]);layout.insertWidget(1,self.result_state)
        from .operation_guides import bind_operation_help
        bind_operation_help(('rational_resampling', 0), self)

    def choose_stream_filter(self):
        key=self.window.choose_record('system',['digital'],allow_advance=False)
        if key is None:return
        system=self.window.project.get(key)
        if system.advance or len(system.a)!=1:
            show_input_error(self,'Elegí un FIR causal',ValueError('El filtro de bloques debe tener denominador constante.'))
            return
        self.stream_filter_id.setText(key)

    def update_stream_filter_label(self,key):
        try:
            name=self.window.project.get(key).name if key else ''
        except (KeyError,AttributeError):
            name=''
        self.stream_filter_button.setText(name or 'Elegir filtro FIR…')

    def read_clock(self):
        try:
            source=self.source.read(register=False)
            clock=source.metadata
            if 'sample_rate_hz' not in clock and 'time_start_s' not in clock:raise ValueError('La entrada no tiene reloj registrado.')
            self.override.setChecked(False)
            for key,field in (('sample_rate_hz',self.rate),('time_start_s',self.start)):
                if key in clock:field.setText(str(clock[key]))
        except Exception as exc:QMessageBox.warning(self,'Reloj de entrada',str(exc))
    def calculate(self):
        try:
            if self.implementation.currentData()!='offline':
                self.calculate_stream()
                return
            source,register_source=self.source.capture_input()
            override=self.override.isChecked()
            rate=real_field(self.rate) if override or source.metadata.get('sample_rate_hz') is None else None
            start=real_field(self.start) if self.start.text().strip() and (override or source.metadata.get('time_start_s') is None) else None
            arguments=dict(rate=rate,start=start,override_clock=override,half_width=integer_field(self.width),beta=real_field(self.beta),boundary='zero' if self.boundary.currentIndex()==0 else 'line')
            target=self.target.text() if self.mode.currentIndex()==1 else None
            up,down=(1,1) if target is not None else (integer_field(self.up),integer_field(self.down));calculated_inputs=self.result_state.snapshot()
            def accept(calculated):
                parent=register_source()
                result=calculated['signal'];system=calculated['filter'];parents=[parent] if parent else []
                filter_key=self.window.publish(system,operation='Filtro antialias de conversión',parents=parents) if system is not None else None
                key=self.window.publish(result,operation='Cambio racional de tasa con antialias',parents=parents+([filter_key] if filter_key else []))
                self.result.show_result(result);self.result.result_ids=[key]
                from .finite_formula import publish
                self.result.expression_key=publish(self.window,result,parent=key,operation='Cambio racional de tasa con antialias')
                from .resampling_tools import summary
                self.result.text.set_readable(summary(result,system,calculated['filter_note']))
                self.filter_actions.set_result(system,filter_key);self.result.views.setTabVisible(self.filter_index,system is not None)
                if system is not None:
                    self.filter_view.clear_result(system)
                    self.filter_view.note.setText('FIR de la rejilla intermedia: Fs intermedia = Fs de entrada × L. Actualizar respuesta muestra módulo, fase y retardo. El cambio de tasa compensa ese retardo al generar la salida.')
                self.result_state.accept(calculated_inputs)
            from .resampling_tools import convert
            self.window._run_operation('Convirtiendo tasa con filtro polifásico…',lambda:convert(source,up,down,target=target,**arguments),accept)
        except Exception as exc:show_input_error(self,'Revisá los parámetros',exc)

    def calculate_stream(self):
        import math
        import re
        from .cic import CICPlan,compensator
        from .multirate_application import CICStage,RatePipelineRequest,process_rates,store_rates
        from .multirate_stream import PolyphasePlan
        from .precision import Encoding
        from .project import encode
        from .resampling_tools import rate_ratio
        from .result_summary import Section,number,signal_summary
        from .validation import invalid

        source=self.source.read(register=False)
        key,signature,parents=self.source.input_registration(source)
        rate=source.metadata.get('sample_rate_hz')
        start=source.metadata.get('time_start_s')
        if self.override.isChecked() or rate is None:rate=real_field(self.rate,minimum=0,strict=True)
        if self.start.text().strip() and (self.override.isChecked() or start is None):start=real_field(self.start)
        clock=dict(source.metadata,sample_rate_hz=rate)
        if start is not None:clock['time_start_s']=start
        owned=source.copy_with(metadata=clock)
        if key and encode(self.window.project.get(key))!=encode(owned):
            parents=(key,);key=None
        method=self.implementation.currentData()
        if method=='multistage':
            ratios=self.ratios.text().split(',')
            if not 1<=len(ratios)<=8 or not all(re.fullmatch(r'\s*[0-9]{1,4}\s*/\s*[0-9]{1,4}\s*',value) for value in ratios):
                invalid(self.ratios,'ingresá hasta ocho relaciones L/M.','Separá las etapas por coma.')
            pairs=[tuple(map(int,value.split('/'))) for value in ratios]
            phase=0
        else:
            cic=method=='cic'
            up_field,down_field=(self.cic_up,self.cic_down) if cic else (self.up,self.down)
            target_field=self.cic_target if cic else self.target
            phase_field=self.cic_phase if cic else self.phase
            by_frequency=self.mode.currentIndex()==1
            if by_frequency:
                text=target_field.text().strip()
                try:
                    pairs=[(1,2) if cic and not text else rate_ratio(rate,text)]
                except ValueError as error:
                    invalid(target_field,str(error),'Ingresá una frecuencia positiva de salida en Hz.',value=text)
            else:
                pairs=[(integer_field(up_field,minimum=1),integer_field(down_field,minimum=1))]
            phase=integer_field(phase_field,minimum=0)
        stages=[]
        filter_key=None
        if method=='cic':
            (up,down),=pairs
            divisor=math.gcd(up,down)
            up,down=up//divisor,down//divisor
            if min(up,down)!=1 or up==down:
                invalid(target_field if by_frequency else up_field,'el CIC requiere un cambio de tasa entero.',
                        f'La relación reducida es {up}/{down}. Usá L=1 para decimar o M=1 para interpolar.')
            factor=max(up,down)
            if factor>MAX_CIC_RATE:
                field=target_field if by_frequency else up_field if up>down else down_field
                invalid(field,f'el factor reducido es {factor}.',f'El CIC admite factores entre 2 y {MAX_CIC_RATE}.',value=field.text())
            if phase>=factor:
                invalid(self.cic_phase,'la fase excede el grupo de muestras.',f'Ingresá un entero entre 0 y {factor-1}.',value=self.cic_phase.text())
            direction='decimate' if down>1 else 'interpolate'
            word=integer_field(self.cic_word,minimum=2,maximum=256) if self.cic_word.text().strip() else None
            plan=CICPlan(direction,factor,integer_field(self.cic_stages,minimum=1,maximum=8),
                         integer_field(self.differential,minimum=1,maximum=16),phase,word)
            fractional=integer_field(self.cic_fraction,minimum=0,maximum=126)
            stage=CICStage(plan,Encoding('fixed',2,fractional,'nearest_even'),self.cic_normalize.isChecked())
            stages.append(stage)
            if self.cic_compensate.isChecked():
                fixed=compensator(plan,integer_field(self.cic_taps),real_field(self.cic_pass),real_field(self.cic_stop))
                stages.insert(0 if direction=='interpolate' else 1,PolyphasePlan(1,1,tuple(fixed.b)))
        elif method=='polyphase' and self.stream_filter_mode.currentData()=='project':
            from .filters import Transfer
            filter_key=self.stream_filter_id.text()
            try:
                model=self.window.project.get(filter_key) if filter_key else None
            except KeyError:
                model=None
            if not isinstance(model,Transfer) or model.domain!='digital' or model.advance or len(model.a)!=1:
                invalid(self.stream_filter_button,'elegí un FIR del proyecto actual.')
            (up,down),=pairs
            factor=math.gcd(up,down)
            plan=PolyphasePlan(up//factor,down//factor,tuple(model.b),phase)
            if model.sample_period_s is not None and not math.isclose(model.sample_period_s,1/(rate*plan.up),rel_tol=1e-12):
                invalid(self.stream_filter_button,'el período del FIR debe coincidir con el de la rejilla intermedia.',
                        'Diseñá el FIR con Fs intermedia = Fs de entrada × L, o usá un diseño en radianes por muestra sin reloj físico.')
            stages.append(plan)
        else:
            width=integer_field(self.width,minimum=1)
            beta=real_field(self.beta,minimum=0)
            stages=[PolyphasePlan.antialias(up,down,half_width=width,beta=beta,phase=phase) for up,down in pairs]
        request=RatePipelineRequest(tuple(stages),integer_field(self.blocks,minimum=1,default=min(512,len(source.values))),self.flush.isChecked())
        snapshot=self.result_state.snapshot();project=self.window.project
        revision=self.source.source_revision
        route=getattr(self.window,'current_operation',None)
        tool={'title':route[0],'route':list(route)} if route else None

        def accept(result):
            if project is not self.window.project:return
            ids=store_rates(project,owned,result,source_id=key,source_parents=parents,filter_source_id=filter_key,tool=tool)
            if self.source.source_revision==revision and self.result_state.snapshot()==snapshot and encode(source)==encode(owned):
                self.source.remember_registration(ids['source_id'],signature)
            self.window.refresh_project()
            self.result.show_result(result.output);self.result.bind_action_result(result.output,[ids['result_id']])
            summary=signal_summary(result.output)
            for index,row in enumerate(result.report['stages'],1):
                details=[('Fs de entrada',number(row['input_rate_hz'])+' Hz'),('Fs de salida',number(row['output_rate_hz'])+' Hz'),
                         ('Muestras de salida',row['output_samples']),('Operaciones por muestra',number(row['operations_per_output'])),
                         ('Retardo de grupo',number(row['group_delay_seconds'])+' s' if row['group_delay_seconds'] is not None else 'Depende de la frecuencia')]
                if row['kind']=='cic':
                    details.extend([('Ganancia en continua del CIC',row['gain']),
                                    ('Normalizar la salida','Sí' if row['dc_normalized'] else 'No'),
                                    ('Ganancia nominal de salida en continua',row['spectral_profile']['gain_at_dc']),
                                    ('Crecimiento teórico',str(row['growth_bits'])+' bits'),
                                    ('Memoria de estados',row['state_words']),
                                    ('Muestras saturadas al cuantizar',row['input_saturations']),
                                    ('Desbordes modulares',sum(row['wraps'].values()))])
                    if row['direction']=='interpolate':
                        details.extend([('Retardo por inserción',number(row['phase_offset_seconds'])+' s'),
                                        ('Retardo total de la señal',number(row['signal_delay_seconds'])+' s')])
                    else:
                        details.append(('Desplazamiento del primer instante de salida',number(row['phase_offset_seconds'])+' s'))
                else:details.append(('Memoria de estados',row['state_samples']))
                profile=row['spectral_profile']
                details.append(('Banda común de evaluación','0 a '+number(profile['reference_band_hz'])+' Hz'))
                for label,name in [('Mínimo en banda relativo a continua','passband_minimum_relative_to_dc'),
                                   ('Pico de imágenes relativo a continua','image_peak_db_relative_to_dc'),
                                   ('Pico de alias relativo a continua','alias_peak_db_relative_to_dc')]:
                    if (value:=profile[name]) is not None:
                        details.append((label,number(value)+(' dB' if '_db_' in name else '')))
                summary.sections.append(Section(f'Etapa {index} · '+('CIC' if row['kind']=='cic' else 'FIR polifásico'),rows=details))
            self.result.text.set_readable(summary)
            system=result.filters[-1] if result.filters else None
            self.result.views.setTabVisible(self.filter_index,system is not None)
            self.filter_actions.set_result(system,ids['filter_ids'][-1] if system is not None else None)
            if system is not None:
                self.filter_view.clear_result(system)
                self.filter_view.note.setText('Último FIR de la cadena, sobre su rejilla intermedia. El resultado causal conserva el retardo de las etapas.')
            self.result_state.accept(snapshot)

        self.window._run_operation('Convirtiendo tasa por bloques…',lambda:process_rates(owned,request),accept)
