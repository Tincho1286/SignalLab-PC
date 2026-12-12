from .numeric_input import real_field,integer_field
from .report_view import ReportView,report_panel
from .expression_editor import ExpressionEditor
"""Fourier algebraica angular y registro numérico derivado de su resultado."""
from PySide6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QFormLayout,QLineEdit,QPushButton,QLabel,QPlainTextEdit,QScrollArea,QMessageBox,QTabWidget,QMenu
from .symbolic_process import run_request
from .model import Signal
from .calculation_mode import CalculationMode, resolve
from .calculation_mode_input import method_selector, selected_method
from .plot_actions import FormulaPlotButton, install_result_button

class SymbolicFourierPanel(QWidget):
    def __init__(self,window,inverse=False,discrete=False):
        super().__init__();self.window=window;self.inverse=inverse;self.discrete=discrete;self.input_id=None;self.last=None
        from .toolbox import ResultView
        root=QHBoxLayout(self);controls=QWidget();form=QFormLayout(controls);form.setProperty("stackFields",True);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.expression=ExpressionEditor('1/(1-0.5*exp(-i*w))' if discrete and inverse else '(1/2)^n*Step(n)' if discrete else 'sqrt(pi)*exp(-w^2/4)' if inverse else 'exp(-t^2)')
        self.expression.setProperty('variableHint', 'w' if inverse else 'n' if discrete else 't')
        form.addRow('X(w), con w en rad/muestra' if discrete and inverse else 'x[n]' if discrete else 'X(w), con w en rad/s' if inverse else 'x(t), con t en segundos',self.expression)
        self.expression.symbolic=True
        self.method=method_selector()
        form.insertRow(0,'Método de cálculo',self.method)
        self.lower=QLineEdit('-oo');self.upper=QLineEdit('oo')
        if discrete and not inverse:
            form.addRow('Índice inicial (entero o -oo)',self.lower);form.addRow('Índice final (entero u oo)',self.upper)
        note=QLabel('DTFT inversa: x[n] = ∫ de −π a π X(w) exp(iwn) dw / (2π), con n entero.' if discrete and inverse else 'DTFT: X(w) = Σ x[n] exp(−iwn). w en rad/muestra; espectro periódico cada 2π.' if discrete else 'Inversa: x(t) = ∫ X(w) exp(iwt) dw / (2π).' if inverse else 'Directa: X(w) = ∫ x(t) exp(−iwt) dt.');note.setWordWrap(True);form.addRow(note)
        choose=QPushButton('Copiar un resultado algebraico…');choose.clicked.connect(self.choose);form.addRow(choose)
        self.help_fields = {**self.expression.guide_controls(), 'choose_expression': choose}
        self.source_note=QLabel();self.source_note.setWordWrap(True);self.source_note.setObjectName('muted');form.addRow(self.source_note);self.source_note.hide()
        self._expression_origin=None;self._input_conditions=();self._frequency_condition='True';self._frequency_origin=None;self.expression.textChanged.connect(self.refresh_origin)
        self.calculate_button=QPushButton('Calcular transformada');self.calculate_button.setObjectName('primary');self.calculate_button.clicked.connect(self.calculate);form.addRow(self.calculate_button)
        scope = ('Los índices del gráfico son consecutivos a partir del primero. La fórmula describe la secuencia completa.'
                 if discrete and inverse else 'El intervalo solo afecta los valores del gráfico. Los impulsos se dibujan aparte, por posición y área.')
        self.sample_button = FormulaPlotButton(self, scope)
        numeric_form = self.sample_button.form
        self.start=QLineEdit('-16' if discrete and inverse else '-pi' if discrete else '-5');self.stop=QLineEdit('pi' if discrete else '5');self.count=QLineEdit('33' if discrete and inverse else '501')
        grid_fields=[('Primer índice n' if discrete and inverse else 'Inicio (rad/muestra)' if discrete else 'Inicio (s)' if inverse else 'Inicio (rad/s)',self.start),('Cantidad de muestras' if discrete and inverse else 'Cantidad de puntos',self.count)]
        if not (discrete and inverse):
            grid_fields.insert(1,('Final (rad/muestra)' if discrete else 'Final (s)' if inverse else 'Final (rad/s)',self.stop))
        self.numeric_view_fields=[]
        for name,(title,field) in zip(('numeric_start','numeric_stop','numeric_count') if len(grid_fields)==3
                                       else ('numeric_start','numeric_count'),grid_fields):
            numeric_form.addRow(title,field)
            numerical=QLineEdit(field.text())
            setattr(self,name,numerical)
            form.insertRow(form.rowCount()-1,title,numerical)
            self.numeric_view_fields.append(numerical)
        numerical_note=QLabel('El método numérico entrega valores en el eje indicado.')
        numerical_note.setWordWrap(True)
        form.insertRow(form.rowCount()-1,numerical_note)
        from .result_state import ResultState
        fields=[self.method,self.expression,*self.numeric_view_fields]
        if discrete and not inverse: fields.extend((self.lower,self.upper))
        self.result_state=ResultState(fields,self.calculate_button);form.insertRow(0,self.result_state)
        def update_method(*_):
            numerical=selected_method(self.method) is not CalculationMode.ALGEBRAIC
            for field in [*self.numeric_view_fields,numerical_note]:
                form.setRowVisible(field,numerical)
            for field in self.numeric_view_fields:
                field.setProperty('calculationInput',numerical)
            self.result_state.refresh()
            self.refresh_sample_action()
        self.method.currentIndexChanged.connect(update_method)
        self.sample_button.clicked.connect(self.sample)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);root.addWidget(scroll,1)
        right=QWidget();layout=QVBoxLayout(right);layout.setContentsMargins(0,0,0,0);root.addWidget(right,2)
        from .result_toolbar import ResultActionBar,attach
        self.result_actions=ResultActionBar();actions=self.result_actions.layout()
        self.reuse_button=QPushButton('Usar señal en…' if inverse else 'Usar espectro en…')
        self.reuse_button.setProperty('actionRole','reuse');self.reuse_button.setEnabled(False)
        menu=QMenu(self.reuse_button);self.reuse_button.setMenu(menu)
        menu.aboutToShow.connect(self.prepare_reuse);actions.addWidget(self.reuse_button)
        self.to_cas_button=QPushButton('Enviar a CAS');self.to_cas_button.setProperty('actionRole','cas');self.to_cas_button.setToolTip('Envía la última expresión calculada y sus condiciones. El menú también permite enviar las muestras si generaste un registro.');self.to_cas_button.setEnabled(False);self.to_cas_button.setMenu(QMenu(self.to_cas_button));self.to_cas_button.menu().aboutToShow.connect(self.prepare_cas);actions.addWidget(self.to_cas_button);layout.addWidget(self.result_actions)
        self.tabs=QTabWidget();layout.addWidget(self.tabs,1);self.report=ReportView();self.report.setReadOnly(True);self.tabs.addTab(report_panel(self.report),'Expresión y condiciones');attach(self.tabs,self.result_actions);self.result_actions.use_report(self.report)
        install_result_button(self.tabs,self.sample_button)
        self.report.setPlainText('Ingresá la expresión y calculá. Si el resultado admite valores numéricos, podés abrir el gráfico y ajustar su intervalo desde la flecha.')
        self.output=ResultView();self.output.show_action_bar=False;self.tabs.addTab(self.output,'Registro numérico');self.tabs.setTabVisible(1,False)
        from .expression_grid_view import ExpressionGridView
        self.masked=ExpressionGridView();self.masked_index=self.tabs.addTab(self.masked,'Valores condicionados');self.tabs.setTabVisible(self.masked_index,False)
        self.steps=ReportView();self.steps_index=self.tabs.addTab(report_panel(self.steps),'Desarrollo');self.tabs.setTabVisible(self.steps_index,False)
        self._sampled_plot = None
        self._numeric_key = None
        for field in (self.expression,self.lower,self.upper,*self.numeric_view_fields):
            field.textChanged.connect(self.refresh_sample_action)
        update_method()

    def refresh_sample_action(self, *_):
        current = (self.last is not None and self.last[1]['evaluated'] and
                   self.result_state.completed == self.result_state.snapshot())
        current_record=(self._numeric_key is not None and
                        self.result_state.completed==self.result_state.snapshot())
        self.sample_button.setEnabled(current or current_record)
        if not (current or current_record):
            from .plot_view import hide_plot
            hide_plot(self.output.canvas)
            hide_plot(self.masked.canvas)

    def reopen_plot(self, key, request):
        if self._sampled_plot is None or self._sampled_plot[:2] != (key, request):
            return False
        from .plot_view import enlarge_plot
        enlarge_plot(self._sampled_plot[2], self)
        return True
    def prepare_reuse(self):
        from .result_expressions import populate_reuse_menu
        menu=self.reuse_button.menu();menu.clear()
        if self.last is not None:populate_reuse_menu(menu,self.window,self.last[0])
        if self.tabs.isTabVisible(1) and self.output.result_ids:
            from .toolbox import populate_signal_menu
            if self.output.result.data_kind!='spectral_lines':
                samples=menu.addMenu('Muestras del registro numérico')
                self._sample_routes=populate_signal_menu(samples,self.window,self.output.result,self.output.result_ids[0])
    def prepare_cas(self):
        menu=self.to_cas_button.menu();menu.clear()
        if self.last is not None:menu.addAction('Fórmula del resultado',self.to_cas)
        if self.tabs.isTabVisible(1) and self.output.result_ids:
            from .cas_transfer import send_to_cas
            key=self.output.result_ids[0]
            menu.addAction('Registro de la ventana',lambda:send_to_cas(self.window,key))
    def to_cas(self):
        if self.last is not None:
            from .cas_transfer import send_to_cas
            send_to_cas(self.window,self.last[0])
    def choose(self):
        expected='w' if self.inverse else 'n' if self.discrete else 't'
        key=self.window.choose_record('expression',variables=[expected,None],units=['rad/muestra' if self.discrete else 'rad/s'] if self.inverse else None)
        if not key:return
        self.load_expression(self.window.project.expression(key),key)
    def refresh_origin(self,*_):
        current=self._expression_origin and self._expression_origin[0]==self.expression.text()
        self.source_note.setVisible(bool(current));self.source_note.setText(('Expresión cargada desde Resultados. Sus condiciones acompañan al cálculo.' if self._expression_origin[1] else 'Definición copiada de otra variante. Su soporte y condiciones acompañan al cálculo.') if current else '')
    def load_expression(self,result,key=None):
        expected='w' if self.inverse else 'n' if self.discrete else 't'
        if result is None or result.variable not in (expected,None):
            QMessageBox.information(self,'Variable incompatible','Esta herramienta espera una expresión en '+expected+'.');return
        if self.inverse and result.units and result.units!=('rad/muestra' if self.discrete else 'rad/s'):
            QMessageBox.information(self,'Unidad incompatible','No se convierte automáticamente entre rad/s y rad/muestra.');return
        text=result.numerical_source or result.source
        self.expression.setText(text);self.input_id=key;self._expression_origin=(self.expression.text(),key);self._input_conditions=result.conditions
        from .result_expressions import frequency_validity
        self._frequency_condition=frequency_validity(self.window.project.get(key)) if key and self.inverse else 'True'
        self._frequency_origin=None
        if self.discrete and not self.inverse:self.lower.setText('-oo');self.upper.setText('oo')
        self.refresh_origin()
    def calculate(self):
        request=dict(operation='inverse_dtft_expression' if self.discrete and self.inverse else 'dtft_expression' if self.discrete else 'inverse_fourier_angular' if self.inverse else 'fourier_angular',expression=self.expression.text())
        intact=self._expression_origin and self._expression_origin[0]==request['expression'];parent=self._expression_origin[1] if intact else None
        request['input_conditions']=list(self._input_conditions) if intact else []
        if intact and self.inverse:
            request['input_frequency_condition']=self._frequency_condition
            if self._frequency_origin is not None:request['period_origin']=self._frequency_origin
            if parent and not self.discrete:
                record=self.window.project.get(parent)
                source=record.get('result',{}).get('periodic_fourier_source') if isinstance(record,dict) else None
                if not source and isinstance(record,dict):
                    source=(record.get('cas_answer',{}).get('provenance') or {}).get('periodic_fourier_source')
                if source:request['periodic_fourier_source']=source
        if self.discrete and not self.inverse:request.update(lower=self.lower.text(),upper=self.upper.text())
        snapshot=self.result_state.snapshot()
        method=selected_method(self.method)
        grid_inputs=tuple(field.text() for field in self.numeric_view_fields)

        def numeric():
            return run_request({**request,'operation':'fourier_numerical',
                                'transform':request['operation'],'grid':grid_inputs})

        def accept(outcome):
            if outcome.method is CalculationMode.NUMERIC:
                self.accept_numeric(request,outcome,snapshot,parent)
                return
            self._numeric_key=None
            result=outcome.value
            key=self.window.publish({'request':request,'result':result},title='DTFT inversa algebraica' if self.discrete and self.inverse else 'DTFT algebraica' if self.discrete else 'Fourier inversa algebraica' if self.inverse else 'Fourier algebraica',operation=request['operation'],parents=[parent] if parent else [])
            from .plot_view import hide_plot
            hide_plot(self.output.canvas)
            hide_plot(self.masked.canvas)
            self._sampled_plot = None
            self.tabs.setTabVisible(1, False)
            self.tabs.setTabVisible(self.masked_index, False)
            self.last = (key, result)
            self.to_cas_button.setEnabled(result['evaluated']);self.reuse_button.setEnabled(result['evaluated'])
            self.tabs.setCurrentIndex(0)
            self.result_state.accept(snapshot)
            self.refresh_sample_action()
            if self.discrete and self.inverse:
                from .inverse_dtft_summary import inverse_dtft_summary
                summary=inverse_dtft_summary(request,result)
            else:
                from .result_summary import Summary,Section,Formula
                title='DTFT algebraica' if self.discrete else 'Fourier inversa algebraica' if self.inverse else 'Fourier continua algebraica'
                formula=('x(t) = ' if self.inverse else 'X(w) = ')+result['result']
                sections=[Section('Definición de entrada',formulas=[Formula(request['expression'],request['expression'])])]
                if not result['evaluated']:sections.append(Section('Cálculo pendiente',paragraphs=['El motor conserva términos sin evaluar; no se presenta una solución cerrada.']))
                sections.append(Section('Expresión obtenida' if result['evaluated'] else 'Expresión sin resolver',formulas=[Formula(formula,formula)]))
                sections.append(Section('Condiciones y alcance',rows=([('Estado del cálculo',result['calculation_status']['label'])] if result.get('calculation_status') else [])+([('Condición',result['condition'])] if result['condition']!='True' else []),paragraphs=[result['scope']]))
                summary=Summary(title,sections)
            if request['input_conditions']:
                from .result_summary import Section
                summary.sections.append(Section('Condiciones de la expresión de entrada',paragraphs=request['input_conditions']))
            self.report.set_readable(summary)
            from .transform_steps import summary as steps_summary
            self.steps.set_readable(steps_summary(result.get('derivation',[])));self.tabs.setTabVisible(self.steps_index,bool(result.get('derivation')))
        self.window._run_operation('Calculando transformada de Fourier…',
            lambda:resolve(method,lambda check:run_request(request,check=check),numeric),accept)

    def accept_numeric(self, request, outcome, snapshot, parent):
        from .plot_view import hide_plot
        from .result_summary import Formula, Section, Summary, sampled_values_section
        data=outcome.value
        self.last=None
        hide_plot(self.masked.canvas)
        self.tabs.setTabVisible(self.masked_index,False)
        self.tabs.setTabVisible(self.steps_index,False)
        name='x[n]' if self.discrete and self.inverse else 'x(t)' if self.inverse else 'X(w)'
        units=('n' if self.discrete else 's') if self.inverse else ('rad/muestra' if self.discrete else 'rad/s')
        domain=('discrete' if self.discrete else 'continuous') if self.inverse else 'frequency'
        signal=Signal([complex(*v) for v in data['samples']],data['origin'],data['step'],units,name,domain,metadata={
            'operation':request['operation']+'_numeric','source_expression':request['expression'],
            'calculation_status':'approximate','automatic_fallback':outcome.fallback,'scope':data['scope'],
        })
        self._numeric_key=self.window.publish(signal,operation='Fourier numérica',parents=[parent] if parent else [])
        if journal:=getattr(self.window,'_result_journal',None):
            journal.reported(data,outputs_registered=True)
        self.output.show_result(signal);self.output.result_ids=[self._numeric_key]
        self.output.views.setCurrentIndex(self.output.table_index)
        self.tabs.setTabText(1,'Valores y gráfico')
        self.tabs.setTabVisible(1,True);self.tabs.setCurrentIndex(0)
        self.result_state.accept(snapshot);self.refresh_sample_action()
        self._sampled_plot=None
        self.reuse_button.setEnabled(True);self.to_cas_button.setEnabled(True)
        self.report.set_readable(Summary('Transformada de Fourier numérica',[
            Section('Método de cálculo',paragraphs=[outcome.notice,data['scope']]),
            Section('Definición de entrada',formulas=[Formula(request['expression'],request['expression'])]),
            Section('Registro obtenido',rows=[('Puntos',str(len(data['samples']))),('Eje',units)]),
            sampled_values_section(signal),
        ]))
    def sample(self):
        from .plot_view import hide_plot, open_result_plot
        if self.result_state.completed != self.result_state.snapshot():
            return
        if self._numeric_key is not None:
            self.tabs.setCurrentIndex(1)
            open_result_plot(self.output,self)
            return
        if self.last is None:
            return
        key,result=self.last
        if not result['evaluated']:return
        if self.discrete and self.inverse:
            try:request=dict(operation='inverse_dtft_samples',expression=result['input_expression'],solved=result,start=integer_field(self.start),count=integer_field(self.count, minimum=1))
            except ValueError as exc:self.sample_button.invalid_interval(exc);return
            self.sample_button.settings.hide()
            if self.reopen_plot(key, request):
                return
            def accept(data):
                if self.last[0] != key or not self.sample_button.isEnabled():
                    return
                signal=Signal([complex(*v) for v in data['samples']],data['origin'],1,'n','DTFT inversa','discrete','',{'operation':'inverse_dtft_expression_samples','scope':result['scope'],'source_expression':result['input_expression']})
                from .temporal_formula import attach_temporal_formula
                attach_temporal_formula(signal,result)
                output_id=self.window.publish(signal,operation='Muestras de DTFT inversa',parents=[key]);self.output.show_result(signal);self.output.result_ids=[output_id];self.tabs.setTabVisible(1,True);self.tabs.setCurrentIndex(1)
                open_result_plot(self.output, self)
                self._sampled_plot = (key, request, self.output.canvas)
            self.window._run_operation('Evaluando DTFT inversa…',lambda:run_request(request),accept);return
        try:
            from .validation import ordered_interval
            start, stop = real_field(self.start), real_field(self.stop)
            ordered_interval(self.start, self.stop, start, stop)
            request=dict(operation='expression_grid',expression=result['result'],variable=result['output_variable'],condition=result['condition'],encoded=result.get('cas_encoded'),allow_undefined=True,allow_distribution=True,periodic_frequency=self.discrete,start=start,stop=stop,start_exact=self.start.text(),stop_exact=self.stop.text(),count=integer_field(self.count, minimum=2))
        except ValueError as exc:self.sample_button.invalid_interval(exc);return
        self.sample_button.settings.hide()
        if self.reopen_plot(key, request):
            return
        def accept(data):
            if self.last[0] != key or not self.sample_button.isEnabled():
                return
            if data.get('undefined_count') or data.get('principal_value_poles'):
                hide_plot(self.output.canvas)
                units='s' if data['variable']=='t' else result['frequency_units']
                self.window.publish({'request':request,'result':{**data,'units':units}},operation='Valores condicionados del resultado algebraico',parents=[key])
                self.tabs.setTabVisible(1,False);self.tabs.setTabVisible(self.masked_index,True);self.tabs.setCurrentIndex(self.masked_index);self.masked.set_grid(data,units)
                self._sampled_plot = (key, request, self.masked.canvas)
                return
            temporal=data['variable']=='t'
            signal=Signal([complex(*v) for v in data['samples']],data['origin'],data['step'],'s' if temporal else result['frequency_units'],'x(t)' if temporal else 'X(w)','continuous' if temporal else 'frequency',data['expression'],
                {'operation':'fourier_expression_samples','scope':data['scope'],'source_condition':result['condition'],'convention':result['convention'],
                 **{field:data[field] for field in ('distribution','lines_only','dirac_terms','dirac_at_zero') if field in data}})
            if temporal:
                from .temporal_formula import attach_temporal_formula
                attach_temporal_formula(signal,result)
            hide_plot(self.masked.canvas)
            self.tabs.setTabVisible(self.masked_index,False)
            output_id=self.window.publish(signal,operation='Muestreo de resultado Fourier algebraico',parents=[key]);self.output.show_result(signal);self.output.result_ids=[output_id];self.tabs.setTabVisible(1,True);self.tabs.setCurrentIndex(1)
            open_result_plot(self.output, self)
            self._sampled_plot = (key, request, self.output.canvas)
        self.window._run_operation('Evaluando expresión resuelta…',lambda:run_request(request),accept)
