"""Workbench interface for reproducible numerical initial-value problems."""

import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from .active_stack import ActiveTabs
from .form_options import AdvancedOptions
from .jobs import checkpoint
from .numeric_input import integer_field, real_field
from .ode_application import OdeRequest, run_ode, store_ode
from .ode_numerical import FIXED_ORDERS
from .operation_guides import bind_operation_help
from .project import Project
from .report_view import ReportView, report_panel
from .result_state import ResultState
from .result_toolbar import ResultActionBar
from .signal_plot import plot_samples
from .tool_workspace import ToolWorkspace
from .validation import show_input_error


class OdePanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        inputs, outputs = QWidget(), QWidget()
        self.form = QFormLayout(inputs)
        self.method = QComboBox()
        for key,label in [('rk45','Runge–Kutta adaptativo (RK45)'),('radau','Radau · rígidas'),('bdf','BDF · rígidas'),
                          ('euler','Euler explícito'),('heun','Heun'),('rk4','Runge–Kutta 4 (paso fijo)')]:
            self.method.addItem(label,key)
        self.form.addRow('Método',self.method)
        self.equations = QPlainTextEdit()
        self.equations.setProperty('sessionFormulaDraft',True)
        self.equations.setPlaceholderText('y2\n-y1')
        self.equations.setMinimumHeight(95)
        self.equations.setMaximumHeight(155)
        note = QLabel('Una derivada por línea. Usá t para el tiempo y y1, y2, … para los estados.')
        note.setWordWrap(True)
        self.form.addRow(note)
        self.form.addRow('Derivadas',self.equations)
        self.fields = {}
        for key,label,value in (
            ('initial','Estado inicial',''),('start','Inicio (s)','0'),('stop','Fin (s)','5'),
            ('steps','Pasos','100'),('rtol','Tolerancia relativa','1e-7'),('atol','Tolerancia absoluta','1e-9'),
            ('max_step','Paso máximo (s)',''),('event','Detener cuando la expresión cruce cero',''),
        ):
            field = QLineEdit(value)
            self.fields[key] = field
            self.form.addRow(label,field)
        self.fields['initial'].setPlaceholderText('Un valor por estado, separado por coma')
        self.fields['max_step'].setPlaceholderText('Automático')
        self.direction = QComboBox()
        for key,label in [(0,'Cualquier dirección'),(1,'Ascendente'),(-1,'Descendente')]:
            self.direction.addItem(label,key)
        self.form.addRow('Dirección del cruce',self.direction)
        self.complex_state = QCheckBox('Estados complejos')
        self.form.addRow(self.complex_state)
        self.refinement = QCheckBox('Estimar error por refinamiento')
        self.refinement.setToolTip('Compara la solución final al reducir el tamaño del paso.')
        self.form.addRow(self.refinement)
        for key,label,value in (('max_steps','Pasos aceptados máximos','5000'),
                                ('max_evaluations','Evaluaciones máximas','100000')):
            field = QLineEdit(value)
            self.fields[key] = field
            self.form.addRow(label,field)
        self.advanced_options = AdvancedOptions(self.form, (self.fields['max_steps'],self.fields['max_evaluations']))
        self.advanced = self.advanced_options.button
        self.advanced.setText('Límites de ejecución')
        example = QPushButton('Cargar oscilador')
        example.clicked.connect(self.load_example)
        self.form.addRow(example)
        self.calculate_button = QPushButton('Integrar')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)
        fields = [self.method,self.equations,*self.fields.values(),self.direction,self.complex_state,self.refinement]
        self.state = ResultState(fields,self.calculate_button)
        self.form.addRow(self.state)
        output_layout = QVBoxLayout(outputs)
        self.reuse = QPushButton('Usar señal en…')
        self.reuse_menu = QMenu(self.reuse)
        self.reuse.setMenu(self.reuse_menu)
        self.reuse.setVisible(False)
        actions = ResultActionBar()
        actions.add_action(self.reuse,'reuse')
        self.formula_cas = QPushButton('Fórmula al CAS')
        self.formula_cas.setEnabled(False)
        self.formula_cas.clicked.connect(self.send_formula)
        actions.add_action(self.formula_cas,'cas')
        output_layout.addWidget(actions)
        self.tabs = ActiveTabs()
        output_layout.addWidget(self.tabs)
        self.report = ReportView()
        self.report.setReadOnly(True)
        self.report.setPlainText('Calculá la trayectoria desde el estado inicial.')
        formula_output = QWidget()
        output_form = QVBoxLayout(formula_output)
        selectors = QHBoxLayout()
        self.formula_state = QComboBox()
        self.formula_state.setProperty('sessionTransient',True)
        self.formula_segment = QSpinBox()
        self.formula_segment.setProperty('sessionTransient',True)
        self.formula_segment.setAccessibleName('Tramo de la interpolación')
        self.formula_segment.setPrefix('Tramo ')
        selectors.addWidget(self.formula_state,1)
        selectors.addWidget(self.formula_segment)
        output_form.addLayout(selectors)
        output_form.addWidget(report_panel(self.report),1)
        self.tabs.addTab(formula_output,'Informe')
        self.formula_state.currentIndexChanged.connect(self.show_formula)
        self.formula_segment.valueChanged.connect(self.show_formula)
        self.plots = []
        for title in ('Estados en el tiempo','Plano de fase','Tamaño de paso'):
            page = QWidget()
            layout = QVBoxLayout(page)
            canvas = FigureCanvasQTAgg(Figure(figsize=(7,4)))
            layout.addWidget(NavigationToolbar2QT(canvas,self))
            layout.addWidget(canvas)
            index = self.tabs.addTab(page,title)
            self.tabs.setTabVisible(index,False)
            self.plots.append((canvas,index))
            if index == 1:
                self.component = QComboBox()
                self.component.setAccessibleName('Estado que se muestra')
                self.component.setProperty('sessionTransient',True)
                layout.insertWidget(0,self.component)
        self.component.currentIndexChanged.connect(self.draw_time_curve)
        from .figure_representation import register_choices
        register_choices(self.plots[0][0], ('Estado', self.component))
        self.workspace = ToolWorkspace(inputs,outputs,self,titles=('Problema de valor inicial','Resultado'))
        QVBoxLayout(self).addWidget(self.workspace)
        self.method.currentIndexChanged.connect(self.update_form)
        self.fields['event'].textChanged.connect(self.update_form)
        self.update_form()
        bind_operation_help(('numerical_ode',0),self)

    def update_form(self,*_):
        method = self.method.currentData()
        fixed = method in FIXED_ORDERS
        enabled = {key:not fixed for key in ('rtol','atol','max_step','event')}
        enabled['steps'] = fixed
        for key,visible in enabled.items():
            field = self.fields[key]
            field.setProperty('calculationInput',visible)
            self.form.setRowVisible(field,visible)
        for field,visible in ((self.direction,not fixed and bool(self.fields['event'].text().strip())),
                              (self.refinement,fixed),(self.complex_state,method!='radau')):
            field.setProperty('calculationInput',visible)
            self.form.setRowVisible(field,visible)
        self.state.refresh()

    def load_example(self):
        self.equations.setPlainText('y2\n-y1')
        self.fields['initial'].setText('1, 0')
        self.fields['start'].setText('0')
        self.fields['stop'].setText('2*pi')
        self.fields['event'].clear()

    def request(self):
        from .systems_panel import parse_list

        fields = self.fields
        method = self.method.currentData()
        settings = {'complex_state':method != 'radau' and self.complex_state.isChecked(),
                    'max_steps':integer_field(fields['max_steps']),
                    'max_evaluations':integer_field(fields['max_evaluations'])}
        event = None
        if method in FIXED_ORDERS:
            settings.update(steps=integer_field(fields['steps']),estimate_error=self.refinement.isChecked())
        else:
            settings.update(rtol=real_field(fields['rtol']),atol=real_field(fields['atol']))
            if fields['max_step'].text().strip():
                settings['max_step'] = real_field(fields['max_step'])
            event = fields['event'].text().strip() or None
        return OdeRequest(tuple(line.strip() for line in self.equations.toPlainText().splitlines() if line.strip()),
                          tuple(parse_list(fields['initial'].text())),
                          (real_field(fields['start']),real_field(fields['stop'])),method,tuple(settings.items()),
                          event,self.direction.currentData() if event is not None else 0)

    def calculate(self):
        try:
            request = self.request()
            draft = self.state.snapshot()
            project = self.window.project
            route = getattr(self.window,'current_operation',None)
            tool = {'title':route[0],'route':list(route)} if route else None

            def work():
                execution = run_ode(request)
                prepared = Project()
                return execution,prepared,store_ode(prepared,execution,tool=tool)

            def accept(result):
                execution,prepared,receipt = result
                journal = getattr(self.window,'_result_journal',None)
                if journal is not None:
                    journal.reported(result,outputs_registered=True)
                if self.window.project is not project:
                    return
                project.publish_prepared(prepared,before_commit=checkpoint)
                self.set_reuse(project,receipt['signal_ids'])
                self.formula_key = receipt['result_id']
                self.formula_diagnostic = execution.document['report']
                self.set_formula_trajectory(execution.trajectory)
                self.draw(execution.trajectory)
                self.state.accept(draft)
                self.workspace.show_results()

            self.window._run_operation('Integrando ecuaciones…',work,accept)
        except Exception as error:
            show_input_error(self,'Revisá las ecuaciones y su intervalo',error)

    def set_formula_trajectory(self,trajectory):
        times,states = trajectory.time,trajectory.states
        self.formula_times,self.formula_states = (times,states) if times[-1]>=times[0] else (times[::-1],states[::-1])
        self.formula_state.blockSignals(True)
        self.formula_state.clear()
        self.formula_state.addItems([f'Estado y{i+1}(t)' for i in range(states.shape[1])])
        self.formula_state.blockSignals(False)
        self.formula_segment.blockSignals(True)
        self.formula_segment.setRange(1,max(1,len(times)-1))
        self.formula_segment.setValue(1)
        self.formula_segment.setVisible(len(times)>13)
        self.formula_segment.blockSignals(False)
        self.show_formula()

    def show_formula(self,*_):
        if not hasattr(self,'formula_times'):
            return
        from .sampled_formulas import linear_record
        from .result_summary import Formula,Section,Summary
        index = self.formula_state.currentIndex()
        segment = self.formula_segment.value()-1 if len(self.formula_times)>13 else None
        self.formula_source = linear_record(self.formula_times,self.formula_states[:,index],variable='t',only_segment=segment)
        label = f'y{index+1}(t)'
        text = label+' = '+self.formula_source
        scope = 'Interpolación lineal de los estados calculados. La fórmula vale en los intervalos indicados.'
        self.report.set_readable(Summary('Integración numérica de EDO',[
            Section('Estado calculado',paragraphs=[scope],formulas=[Formula(text,text,numeric=True)]),
            Section('Diagnóstico',paragraphs=self.formula_diagnostic.split('\n\n'))]))
        self.formula_cas.setEnabled(True)

    def send_formula(self):
        from .cas_transfer import send_to_cas
        send_to_cas(self.window,self.formula_key,value={'result':{
            'result':self.formula_source,'output_variable':'t','evaluated':True,'display_numeric':True,
            'calculation_status':'approximate','scope':'Interpolación de la trayectoria numérica en el intervalo mostrado.'}},
            label=self.formula_state.currentText())

    def set_reuse(self,project,keys):
        from .workspaces import ROUTES

        self.reuse_menu.clear()
        self.reuse.setVisible(bool(keys))
        for index,key in enumerate(keys,1):
            submenu = self.reuse_menu.addMenu(f'Estado y{index}(t)')
            for route in (ROUTES['basic','generate'],ROUTES['fourier',1],ROUTES['systems',9]):
                submenu.addAction(route[0],lambda _=False,saved=key,destination=route:
                                  self.window.send_signal(project.get(saved),saved,destination))

    def draw(self,trajectory):
        self.trajectory = trajectory
        self.component.blockSignals(True)
        self.component.clear()
        self.component.addItem('Primeros 8 estados' if trajectory.states.shape[1]>8 else 'Todos los estados',-1)
        for index in range(trajectory.states.shape[1]):
            self.component.addItem(f'Estado y{index+1}',index)
        self.component.blockSignals(False)
        self.tabs.setTabVisible(self.plots[0][1],True)
        self.draw_time_curve()
        time,states = trajectory.time,trajectory.states
        for mode,(canvas,index) in enumerate(self.plots[1:],1):
            enabled = states.shape[1] >= 2 if mode == 1 else len(time) > 1
            self.tabs.setTabVisible(index,enabled)
            if not enabled:
                continue
            canvas.figure.clear()
            axis = canvas.figure.add_subplot(111)
            if mode == 1:
                plot_samples(axis,states[:,0].real,states[:,1].real)
                axis.set(xlabel='Re y1',ylabel='Re y2')
            else:
                plot_samples(axis,time[1:],abs(np.diff(time)))
                axis.set(xlabel='t (s)',ylabel='Magnitud del paso (s)')
            axis.grid(alpha=.2)
            canvas.figure.tight_layout()
            canvas.draw_idle()

    def draw_time_curve(self):
        time,states = self.trajectory.time,self.trajectory.states
        canvas,_ = self.plots[0]
        canvas.figure.clear()
        axis = canvas.figure.add_subplot(111)
        from .ui import SignalLabWindow
        index = self.component.currentData()
        for component in range(min(8,states.shape[1])) if index == -1 else (index,):
            values = states[:,component]
            chosen = SignalLabWindow._plot_indices(values,budget=6000)
            label = f'y{component+1}'
            plot_samples(axis,time[chosen],values.real[chosen],label=f'Re {label}' if np.iscomplexobj(values) else label)
            if np.iscomplexobj(values) and np.any(values.imag):
                plot_samples(axis,time[chosen],values.imag[chosen],label=f'Im {label}')
        axis.set(xlabel='t (s)',ylabel='Estado')
        axis.legend()
        axis.grid(alpha=.2)
        canvas.figure.tight_layout()
        canvas.draw_idle()
