from .validation import show_input_error
from .numeric_input import real_field,integer_field
"""Medidas algebraicas y aproximaciones de una misma definición de señal."""
import json
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QFormLayout,QLineEdit,QComboBox,QPushButton,QLabel,QScrollArea,QSplitter,QTabWidget,QMessageBox,QFileDialog,QMenu,QHBoxLayout
from .report_view import ReportView,report_panel
from .expression_editor import ExpressionEditor
from .symbolic_process import run_request
from .calculation_mode import CalculationMode, resolve
from .calculation_mode_input import method_selector, selected_method
from .model import Signal
from .plot_actions import FormulaPlotButton, install_result_button

STATES={'finite':'Finito','divergent':'Divergente (+∞)','conditional':'Sujeto a parámetros o condiciones','unevaluated':'Pendiente de evaluación','undetermined':'No determinado','undefined':'No definido'}
class ExpressionMeasuresPanel(QWidget):
    def __init__(self,window,mode):
        super().__init__();self.window=window;self.mode=mode;self.parent_id=None;self.last=None
        from .toolbox import ResultView
        root=QVBoxLayout(self);split=QSplitter(Qt.Orientation.Horizontal);split.setChildrenCollapsible(False);root.addWidget(split)
        controls=QWidget();form=QFormLayout(controls)
        self.method=None if mode=='global' else method_selector()
        if self.method is not None:
            form.addRow('Método de cálculo',self.method)
        self.domain=QComboBox();self.domain.addItems(['Continua · x(t)','Discreta · x[n]']);form.addRow('Dominio',self.domain)
        self.expression=ExpressionEditor('sin(t)' if mode=='periodic' else 'exp(-abs(t))');self.expression.symbolic=True;form.addRow('Expresión',self.expression)
        self.help_fields = self.expression.guide_controls()
        self.expression.setProperty('variableHint', 't')
        initial,final=('-5','5') if mode=='interval' else ('-oo','oo')
        self.lower=QLineEdit(initial);self.upper=QLineEdit(final);self.period=QLineEdit()
        if mode=='interval':form.addRow('Límite inicial',self.lower);form.addRow('Límite final',self.upper)
        if mode=='periodic':form.addRow('Periodo',self.period)
        descriptions={'interval':'Energía y promedio cuadrático del intervalo. No se clasifica toda la señal a partir de esa ventana.',
            'global':'Energía en todo el eje y potencia mediante un límite de ventanas simétricas. Las integrales o sumas no resueltas se muestran como pendientes.',
            'periodic':'Se detecta el período si la fórmula permite determinarlo. También podés ingresarlo. La potencia se obtiene promediando un período.'}
        note=QLabel(descriptions[mode]);note.setWordWrap(True);form.addRow(note)
        choose=QPushButton('Reutilizar una definición de señal…');choose.clicked.connect(self.choose);form.addRow(choose)
        from .expression_import import install_expression_import
        install_expression_import(self.expression,window,lambda:['t' if self.domain.currentIndex()==0 else 'n'],receiver=self.load_expression)
        self._expression_origin=None;self._input_conditions=()
        self.source_note=QLabel();self.source_note.setWordWrap(True);self.source_note.setObjectName('muted');form.addRow(self.source_note);self.source_note.hide();self.expression.textChanged.connect(self.refresh_origin)
        self.calculate_button=QPushButton('Calcular energía y potencia');self.calculate_button.setObjectName('primary');self.calculate_button.clicked.connect(self.calculate);form.addRow(self.calculate_button)
        self.sample_button = FormulaPlotButton(self, 'La ventana genera una señal reutilizable. Las medidas de esa ventana describen solo el tramo de la señal que estás graficando.')
        interval = self.sample_button.form
        self.start=QLineEdit('-5');self.stop=QLineEdit('5');self.count=QLineEdit('501')
        interval.addRow('Inicio (s)',self.start);interval.addRow('Final (s)',self.stop);interval.addRow('Puntos',self.count)
        self.sample_button.clicked.connect(self.sample)
        self.save_report=QPushButton('Guardar informe…');self.save_report.clicked.connect(self.save)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);scroll.setMinimumWidth(300);split.addWidget(scroll)
        results=QWidget();result_layout=QVBoxLayout(results);result_layout.setContentsMargins(0,0,0,0)
        from .result_toolbar import ResultActionBar,attach
        self.result_actions=ResultActionBar();actions=self.result_actions.layout();result_layout.addWidget(self.result_actions)
        self.measure_window_key=None;self.sample_key=None
        self.reuse_signal=QPushButton('Usar señal en…');self.reuse_signal.setProperty('actionRole','reuse')
        self.signal_menu=QMenu(self.reuse_signal);self.reuse_signal.setMenu(self.signal_menu)
        self.signal_menu.aboutToShow.connect(self.prepare_signal_reuse);self.reuse_signal.setEnabled(False);actions.addWidget(self.reuse_signal)
        self.cas_button=QPushButton('Enviar a CAS');self.cas_button.setProperty('actionRole','cas')
        self.cas_menu=QMenu(self.cas_button);self.cas_button.setMenu(self.cas_menu)
        self.cas_menu.aboutToShow.connect(self.prepare_cas);self.cas_button.setEnabled(False);actions.addWidget(self.cas_button)
        self.save_report.setProperty('actionRole','export');actions.addWidget(self.save_report);actions.addStretch()
        self.tabs=QTabWidget();result_layout.addWidget(self.tabs,1);attach(self.tabs,self.result_actions);split.addWidget(results);split.setSizes([350,740]);split.setStretchFactor(1,1)
        install_result_button(self.tabs,self.sample_button)
        self.report=ReportView();self.numeric_report=ReportView();self.output=ResultView(details=False);self.tabs.addTab(report_panel(self.report),'Informe');self.tabs.addTab(report_panel(self.numeric_report),'Ventana numérica');self.tabs.addTab(self.output,'Gráfico')
        self.report.setPlainText('Ingresá una expresión con t o n. Se conservan los valores exactos, sus condiciones y las aproximaciones disponibles. Los parámetros sin asignar permanecen simbólicos.')
        self.numeric_report.setPlainText('Después del cálculo podés crear una ventana de muestras y consultar sus medidas aquí.')
        self._sampled_plot = None
        self.tabs.setTabVisible(1, False)
        self.tabs.setTabVisible(2, False)
        for field in (self.expression, self.lower, self.upper, self.period):
            field.textChanged.connect(self.refresh_sample_action)
        if self.method is not None:
            self.method.currentIndexChanged.connect(self.refresh_sample_action)
        self.domain.currentIndexChanged.connect(self.change_domain);self.domain.currentIndexChanged.connect(self.refresh_origin)
        if mode=='periodic':
            from .period_input import PeriodInput
            self.period_input=PeriodInput.for_formula(self.period,self.expression.text,self.signal_domain,
                                                      self.expression.textChanged,self.domain.currentIndexChanged)
            def period_units(*_):
                form.labelForField(self.period).setText('Período N (muestras)' if self.domain.currentIndex() else 'Período T (s)')
            self.domain.currentIndexChanged.connect(period_units)
            period_units()
    def prepare_signal_reuse(self):
        from .toolbox import populate_signal_menu
        self.signal_menu.clear()
        if self.sample_key:
            populate_signal_menu(self.signal_menu,self.window,self.window.project.get(self.sample_key),self.sample_key)

    def prepare_cas(self):
        from .cas_transfer import send_to_cas,can_send
        self.cas_menu.clear()
        for label,key in (('Medidas calculadas',self.last[2] if self.last else None),
                          ('Medidas de la ventana',self.measure_window_key),
                          ('Muestras de la ventana',self.sample_key)):
            if key and can_send(self.window.project.get(key)):
                self.cas_menu.addAction(label,lambda checked=False,k=key:send_to_cas(self.window,k))

    def refresh_sample_action(self, *_):
        current = self.last is not None and self.last[0] == self.request()
        self.sample_button.setEnabled(current)
        if not current:
            from .plot_view import hide_plot
            hide_plot(self.output.canvas)

    def change_domain(self,index):
        self.expression.setProperty('variableHint', 'n' if index else 't')
        interval = self.sample_button.form
        interval.setRowVisible(self.count,index==0)
        interval.labelForField(self.start).setText('Primer índice n' if index else 'Inicio (s)')
        interval.labelForField(self.stop).setText('Último índice n' if index else 'Final (s)')
        defaults={'exp(-abs(t))':'(1/2)^abs(n)','sin(t)':'sin(pi*n/2)'}
        current=self.expression.text()
        if index and current in defaults:self.expression.setText(defaults[current])
        elif not index and current in defaults.values():self.expression.setText(next(k for k,v in defaults.items() if v==current))
        self.refresh_sample_action()
    def signal_domain(self):
        return 'discrete' if self.domain.currentIndex() else 'continuous'
    def request(self):
        intact=self._expression_origin and self._expression_origin[0]==self.expression.text() and self._expression_origin[2]==self.domain.currentIndex()
        method=selected_method(self.method) if self.method is not None else CalculationMode.ALGEBRAIC
        return dict(method=method.value,input_conditions=list(self._input_conditions) if intact else [],operation='signal_measures_expression',expression=self.expression.text(),domain=self.signal_domain(),mode=self.mode,lower=self.lower.text(),upper=self.upper.text(),period=self.period.text())
    def refresh_origin(self,*_):
        current=self._expression_origin and self._expression_origin[0]==self.expression.text() and self._expression_origin[2]==self.domain.currentIndex()
        self.source_note.setVisible(bool(current));self.source_note.setText('Definición cargada desde Resultados. Sus condiciones acompañan al cálculo.' if current else '')
    def load_expression(self,expression,key=None):
        if expression is None or expression.variable not in ('t','n',None):raise ValueError('Elegí una expresión temporal en t o n.')
        if expression.variable is not None:self.domain.setCurrentIndex(0 if expression.variable=='t' else 1)
        text=expression.numerical_source or expression.source
        self.expression.setText(text);self.parent_id=key;self._expression_origin=(self.expression.text(),key,self.domain.currentIndex());self._input_conditions=expression.conditions;self.refresh_origin();self.refresh_sample_action()
    def choose(self):
        key=self.window.choose_record('temporal_expression')
        if not key:return
        from .reuse_sources import temporal_expression
        self.load_expression(temporal_expression(self.window.project,key),key)
    def calculate(self):
        if self.mode=='periodic':
            from .validation import FieldError
            try:
                self.period_input.text()
            except FieldError as exc:
                QMessageBox.warning(self,'Completá el período',str(exc))
                return
        request=self.request();intact=self._expression_origin and self._expression_origin[0]==request['expression'] and self._expression_origin[2]==self.domain.currentIndex();parent=self._expression_origin[1] if intact else None;parents=[parent] if parent else []
        def numeric():
            return run_request({**request,'operation':'signal_measures_numerical'})

        def accept(outcome):
            result=outcome.value
            numerical=outcome.method is CalculationMode.NUMERIC
            operation='Medidas aproximadas de señal' if numerical else 'Medidas algebraicas de señal'
            if numerical:
                result.update(operation='signal_measures_numerical',calculation_status='approximate',automatic_fallback=outcome.fallback)
            key=self.window.publish({'request':request,'result':result},title='Energía y potencia · '+request['expression'],operation=operation,parents=parents)
            from .plot_view import hide_plot
            hide_plot(self.output.canvas)
            self._sampled_plot = None
            self.numeric_report.clear()
            self.tabs.setTabVisible(1, False)
            self.tabs.setTabVisible(2, False)
            self.last=(request,result,key);self.sample_button.setEnabled(request==self.request())
            self.measure_window_key=None;self.sample_key=None
            self.reuse_signal.setEnabled(False);self.cas_button.setEnabled(True)
            if numerical:
                from .result_summary import Formula, Section, Summary, number
                self.report.set_readable(Summary('Energía y potencia numéricas',[
                    Section('Método de cálculo',paragraphs=[outcome.notice,result['scope']]),
                    Section('Entrada',formulas=[Formula(request['expression'],request['expression'])]),
                    Section('Medidas',rows=[('Desde',result['bounds'][0]),('Hasta',result['bounds'][1]),
                        ('Energía del período' if self.mode=='periodic' else 'Energía del intervalo',number(result['energy'])),
                        ('Promedio cuadrático',number(result['mean_square'])),('RMS',number(result['rms']))]),
                ]))
            else:
                from .result_summary import expression_measure_summary
                self.report.set_readable(expression_measure_summary(request,result))
            self.tabs.setCurrentIndex(0)
        method=CalculationMode(request['method'])
        def algebraic(check):
            if method is CalculationMode.AUTOMATIC:
                return run_request(request,check=check)
            return run_request(request)

        self.window._run_operation('Calculando medidas de la señal…',
            lambda:resolve(method,algebraic,numeric),accept)
    def sample(self):
        if not self.last or self.last[0] != self.request():
            return
        from .plot_view import enlarge_plot, open_result_plot
        from .validation import FieldError, ordered_interval, invalid
        definition,_,parent=self.last
        try:
            continuous = definition['domain']=='continuous'
            if continuous:
                ordered_interval(self.start, self.stop, real_field(self.start), real_field(self.stop))
            elif integer_field(self.stop) < integer_field(self.start):
                invalid(self.stop,'debe ser mayor o igual al primer índice.')
            request=dict(operation='signal_measures_window',expression=definition['expression'],domain=definition['domain'],start=self.start.text(),stop=self.stop.text(),count=integer_field(self.count, minimum=2) if continuous else None)
            self.sample_button.settings.hide()
            if self._sampled_plot == (parent, request):
                enlarge_plot(self.output.canvas, self)
                return
            def accept(data):
                if self.last[2] != parent or definition != self.request():
                    return
                summary={k:v for k,v in data.items() if k!='samples'}
                report_id=self.window.publish({'request':request,'result':summary},title='Medidas de ventana · '+definition['expression'],operation='Aproximación de energía y potencia',parents=[parent])
                signal=Signal([complex(*v) for v in data['samples']],data['origin'],data['step'],'s' if data['domain']=='continuous' else 'n',definition['expression'],data['domain'],definition['expression'],{'operation':'expression_measure_window','energy':data['energy'],'mean_square':data['mean_square'],'rms':data['rms'],'scope':data['scope'],'method':data['method']})
                self.measure_window_key=report_id
                self.sample_key=self.window.publish(signal,operation='Muestras de expresión analizada',parents=[report_id])
                self.output.show_result(signal);self.output.result_ids=[self.sample_key]
                self.output.send.hide();self.output.cas_button.hide();self.reuse_signal.setEnabled(True);self.cas_button.setEnabled(True)
                self.tabs.setTabVisible(1, True)
                self.tabs.setTabVisible(2, True)
                self.numeric_report.setPlainText('Medidas de la ventana\n\nEnergía: '+str(data['energy'])+'\nPromedio cuadrático: '+str(data['mean_square'])+'\nRMS: '+str(data['rms'])+'\nMétodo: '+data['method']+'\n\n'+data['scope'])
                self.tabs.setCurrentIndex(2)
                open_result_plot(self.output, self)
                self._sampled_plot = (parent, request)
            self.window._run_operation('Evaluando ventana numérica…',lambda:run_request(request),accept)
        except FieldError as exc:self.sample_button.invalid_interval(exc)
        except Exception as exc:show_input_error(self,'Revisá la ventana',exc)
    def save(self):
        path,_=QFileDialog.getSaveFileName(self,'Guardar informe','energia-potencia.txt','Texto (*.txt)')
        if path:
            try:Path(path).write_text(self.report.toPlainText()+'\n\nVENTANA NUMÉRICA\n\n'+self.numeric_report.toPlainText(),encoding='utf-8')
            except OSError as exc:QMessageBox.warning(self,'No se pudo guardar',str(exc))
