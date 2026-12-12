"""Input, closed solution and sample window for a discrete recurrence."""
from PySide6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QFormLayout,QLineEdit,QCheckBox,QPushButton,QScrollArea,QLabel,QTabWidget,QMenu
from .expression_editor import ExpressionEditor
from .coefficient_editor import split_coefficients
from .numeric_input import integer_field,constant_value
from .validation import passive_fields, show_input_error
from .result_state import ResultState
from .report_view import ReportView,report_panel
from .symbolic_process import run_request
from .model import Signal
from .calculation_mode import CalculationMode, resolve
from .calculation_mode_input import method_selector, selected_method


class DifferencePanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.result=None;self.result_key=None;self.transfer_key=None
        from .toolbox import ResultView
        root=QHBoxLayout(self);root.setContentsMargins(6,6,6,6);controls=QWidget();form=QFormLayout(controls);form.setProperty('stackFields',True);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        note=QLabel('a₀·y[n] + a₁·y[n−1] + … + aₚ·y[n−p] = f[n]');note.setWordWrap(True);form.addRow(note)
        self.method=method_selector();form.addRow('Método de cálculo',self.method)
        self.coefficients=QLineEdit('1, -0.5');form.addRow('Coeficientes a₀, a₁, …, aₚ',self.coefficients)
        self.coefficients.setToolTip('Orden por retardos: a₀ multiplica y[n], a₁ multiplica y[n−1]. Se admiten pi, fracciones y 10^(-3). a₀ debe ser distinto de cero.')
        self.expression=ExpressionEditor('1');self.expression.symbolic=True;form.addRow('Entrada f[n]',self.expression)
        self.help_fields = self.expression.guide_controls()
        self.expression.setProperty('variableHint', 'n')
        from .expression_import import install_expression_import
        install_expression_import(self.expression,window,['n'])
        self.start=QLineEdit('0');form.addRow('Resolver desde n₀',self.start)
        self.rest=QCheckBox('Reposo antes de n₀');self.rest.setChecked(True);form.addRow(self.rest)
        self.initial=QLineEdit('0');form.addRow('Valores anteriores de y',self.initial)
        self.initial_note=QLabel();self.initial_note.setWordWrap(True);form.addRow(self.initial_note)
        self.count=QLineEdit('64');form.addRow('Muestras para gráfico y tabla',self.count)
        self.count.setToolTip('Desde n₀ hasta n₀+N−1. Este número no limita ni trunca la solución algebraica.')
        self.button=QPushButton('Resolver ecuación en diferencias');self.button.setObjectName('primary');self.button.clicked.connect(self.calculate);form.addRow(self.button)
        self.state=ResultState([self.method,self.coefficients,self.expression,self.start,self.rest,self.initial,self.count],self.button);form.insertRow(0,self.state)
        @passive_fields()
        def configure(*_):
            rest=self.rest.isChecked();form.setRowVisible(self.initial,not rest);self.initial.setProperty('calculationInput',not rest)
            try:
                start=integer_field(self.start);coefficients=split_coefficients(self.coefficients.text())
                while len(coefficients)>1:
                    try:
                        if constant_value(coefficients[-1])!=0:break
                    except ValueError:break
                    coefficients.pop()
                order=len(coefficients)-1
                indices=', '.join('y['+str(start-k)+']' for k in range(1,min(order,4)+1))+(', …' if order>4 else '')
                if order==0:
                    form.setRowVisible(self.initial,False);self.initial.setProperty('calculationInput',False)
                    self.initial_note.setText('Sin memoria: y[n]=f[n]/a₀. No se necesitan valores anteriores.');return
                self.initial_note.setText('Se toman '+str(max(0,order))+' valores anteriores iguales a cero.' if rest else 'Cargá '+str(max(0,order))+' valores en este orden: '+indices+'. El primero es el más cercano a n₀.')
            except ValueError:self.initial_note.setText('Indicá coeficientes y un índice inicial entero.')
        self.rest.toggled.connect(configure);self.start.textChanged.connect(configure);self.coefficients.textChanged.connect(configure);configure()
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);root.addWidget(scroll,1)
        right=QWidget();box=QVBoxLayout(right);box.setContentsMargins(0,0,0,0);root.addWidget(right,2)
        from .result_toolbar import ResultActionBar,attach
        self.result_actions=ResultActionBar();actions=self.result_actions.layout();box.addWidget(self.result_actions)
        self.use_button=QPushButton('Usar resultado en…');self.use_button.setProperty('actionRole','reuse');self.use_button.setEnabled(False);actions.addWidget(self.use_button)
        self.use_menu=QMenu(self.use_button);self.use_button.setMenu(self.use_menu);self.use_menu.aboutToShow.connect(self.prepare_reuse)
        self.cas_button=QPushButton('Enviar a CAS');self.cas_button.setProperty('actionRole','cas');self.cas_button.setEnabled(False);actions.addWidget(self.cas_button);actions.addStretch()
        self.cas_menu=QMenu(self.cas_button);self.cas_button.setMenu(self.cas_menu);self.cas_menu.aboutToShow.connect(self.prepare_cas)
        self.tabs=QTabWidget();box.addWidget(self.tabs,1);attach(self.tabs,self.result_actions);self.report=ReportView();self.tabs.addTab(report_panel(self.report),'Solución');self.result_actions.use_report(self.report)
        self.output=ResultView();self.tabs.addTab(self.output,'Muestras de y[n]');self.tabs.setTabVisible(1,False)
        from .recurrence_inspector import RecurrenceInspector
        self.inspector=RecurrenceInspector();self.inspector_index=self.tabs.addTab(self.inspector,'Paso a paso');self.tabs.setTabVisible(self.inspector_index,False)
        self.steps=ReportView();self.steps_index=self.tabs.addTab(report_panel(self.steps),'Desarrollo');self.tabs.setTabVisible(self.steps_index,False)

    def prepare_reuse(self):
        self.use_menu.clear()
        if self.result is None:return
        from .result_expressions import populate_reuse_menu
        if getattr(self,'numeric_key',None) is not None:
            from .toolbox import populate_signal_menu
            populate_signal_menu(self.use_menu,self.window,self.window.project.get(self.numeric_key),self.numeric_key)
            return
        for title,key in [('Usar señal y[n] en…',self.result_key),('Usar sistema H(z) en…',self.transfer_key)]:
            if key is not None and self.window.project.expression(key):
                populate_reuse_menu(self.use_menu.addMenu(title),self.window,key)

    def prepare_cas(self):
        self.cas_menu.clear()
        from .cas_transfer import can_send,send_to_cas
        if getattr(self,'numeric_key',None) is not None:
            self.cas_menu.addAction('Muestras de y[n]',lambda:send_to_cas(self.window,self.numeric_key))
            return
        for title,key in [('Solución y[n]',self.result_key),('H(z) · condiciones iniciales nulas',self.transfer_key)]:
            if key is not None and can_send(self.window.project.get(key)):
                self.cas_menu.addAction(title,lambda checked=False,record=key:send_to_cas(self.window,record))

    def calculate(self):
        try:
            from .scalar_expression import exact_constant
            coefficients=split_coefficients(self.coefficients.text())
            active=[exact_constant(v,parameters=True) for v in coefficients]
            while active and active[-1]==0:active.pop()
            needs_history=len(active)>1 and not self.rest.isChecked()
            request={'operation':'difference_equation','expression':self.expression.text(),'coefficients':coefficients,'initial':split_coefficients(self.initial.text()) if needs_history else [],'rest':self.rest.isChecked(),'start':integer_field(self.start),'count':integer_field(self.count)}
            from .expression_import import expression_context
            parents,conditions=expression_context(self.expression);request['input_conditions']=conditions
            if parents:
                from .temporal_domain import validate_forcing
                validate_forcing(self.window,parents,self.expression,self.start,request['start'],'n')
            snapshot=self.state.snapshot()
            method=selected_method(self.method)
            def numeric():
                return run_request({**request,'operation':'difference_equation_numerical'})

            def accept(outcome):
                if outcome.method is CalculationMode.NUMERIC:
                    self.accept_numeric(request,outcome,parents,snapshot)
                    return
                self.numeric_key=None
                result=outcome.value
                from .difference_equations import summary
                self.result={'request':request,'result':result};self.result_key=self.window.publish(self.result,title='Solución de ecuación en diferencias',operation='Ecuación en diferencias',parents=parents)
                transfer={'request':{'operation':'difference_equation_transfer','domain':'digital'},'result':{'operation':'Transferencia de ecuación en diferencias','result':result['system_expression'],'output_variable':'z','evaluated':True,'scope':'Transferencia desde f[n] hacia y[n] bajo condiciones iniciales nulas; no incluye la respuesta del historial.'}}
                self.transfer_key=self.window.publish(transfer,title='H(z) de ecuación en diferencias',operation='Transferencia desde f[n]',parents=[self.result_key])
                self.report.set_readable(summary(request,result));self.use_button.setEnabled(True);self.cas_button.setEnabled(True)
                self.inspector.set_result(result);self.tabs.setTabVisible(self.inspector_index,result.get('recurrence_trace') is not None)
                from .transform_steps import summary as steps_summary
                self.steps.set_readable(steps_summary(result.get('derivation',[])));self.tabs.setTabVisible(self.steps_index,bool(result.get('derivation')))
                values=result.get('numeric_samples');self.tabs.setTabVisible(1,values is not None)
                if values is not None:
                    signal=Signal([complex(*v) for v in values],result['origin'],1,'n','Solución y[n] de ecuación en diferencias','discrete',result['display_result'],{'operation':'difference_equation_samples','equation_start':result['origin'],'source_condition':result['condition'],'scope':result['scope']})
                    key=self.window.publish(signal,operation='Muestras de solución en diferencias',parents=[self.result_key]);self.output.show_result(signal);self.output.result_ids=[key]
                self.tabs.setCurrentIndex(0);self.state.accept(snapshot)
            self.window._run_operation('Resolviendo ecuación en diferencias…',
                lambda:resolve(method,lambda check:run_request(request,check=check),numeric),accept)
        except Exception as exc:show_input_error(self,'Revisá la ecuación en diferencias',exc)

    def accept_numeric(self, request, outcome, parents, snapshot):
        from .result_summary import Section, Summary
        data=outcome.value
        signal=Signal([complex(*value) for value in data['numeric_samples']],data['origin'],
            1,'n','Solución numérica y[n]','discrete',metadata={'operation':'difference_equation_numeric',
            'source_expression':request['expression'],'equation_start':data['origin'],
            'calculation_status':'approximate','automatic_fallback':outcome.fallback,'scope':data['scope']})
        self.numeric_key=self.window.publish(signal,operation='Ecuación en diferencias numérica',parents=parents)
        if journal:=getattr(self.window,'_result_journal',None):
            journal.reported(data,outputs_registered=True)
        self.result={'request':request,'result':data};self.result_key=None;self.transfer_key=None
        self.report.set_readable(Summary('Ecuación en diferencias numérica',[
            Section('Método de cálculo',paragraphs=[outcome.notice,data['scope']]),
            Section('Resultado',rows=[('Muestras',str(len(signal.values))),('Primer índice',str(signal.origin))],
                    paragraphs=[data['residual_check'].get('status','Se comprobó el residuo de la ecuación.')]),
        ]))
        self.output.show_result(signal);self.output.result_ids=[self.numeric_key]
        self.inspector.set_result(data)
        self.tabs.setTabVisible(1,True);self.tabs.setTabVisible(self.inspector_index,True)
        self.tabs.setTabVisible(self.steps_index,False);self.tabs.setCurrentIndex(0)
        self.use_button.setEnabled(True);self.cas_button.setEnabled(True);self.state.accept(snapshot)
