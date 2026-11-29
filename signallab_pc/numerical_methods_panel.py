"""Workbench controls for numerical calculus and nonlinear equations."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QLineEdit, QPlainTextEdit,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from .active_stack import ActiveTabs
from .jobs import checkpoint
from .matrix_editor import MatrixEditor
from .numeric_input import integer_field, real_field
from .numerical_application import NumericalRequest, run_numerical, store_numerical
from .operation_guides import bind_operation_help
from .project import Project
from .report_view import ReportView, report_panel
from .result_state import ResultState
from .signal_plot import plot_samples
from .tool_workspace import ToolWorkspace
from .validation import show_input_error

_DERIVATIVES = {'gradient':'Gradiente o derivada', 'jacobian':'Jacobiano',
                'hessian':'Hessiano', 'directional':'Derivada direccional'}
_INTEGRALS = {'adaptive':'Cuadratura adaptativa','trapezoid':'Trapecio compuesto',
              'simpson':'Simpson compuesto','gauss':'Gauss–Legendre'}
_ROOTS = {'brent':'Método de Brent','bisection':'Bisección','secant':'Secante',
          'newton':'Newton–Raphson','fixedpoint':'Punto fijo','hybrid':'Sistema no lineal'}


def _real_list(text):
    from .systems_panel import parse_list

    values = parse_list(text)
    if any(complex(value).imag for value in values):
        raise ValueError('Ingresá coordenadas reales.')
    return tuple(float(complex(value).real) for value in values)


def _bound(field):
    literal = field.text().strip().casefold().replace('−','-').replace('∞','inf').replace('oo','inf')
    if literal in ('inf','+inf','-inf'):
        return literal.lstrip('+')
    return real_field(field)


class NumericalMethodsPanel(QWidget):
    def __init__(self, window, family):
        super().__init__()
        self.window,self.family = window,family
        inputs,outputs = QWidget(),QWidget()
        self.form = QFormLayout(inputs)
        self.operation = QComboBox()
        for key,label in ({**_DERIVATIVES,**_INTEGRALS} if family=='calculus' else _ROOTS).items():
            self.operation.addItem(label,key)
        self.form.addRow('Operación',self.operation)
        self.expression = QPlainTextEdit()
        self.expression.setProperty('sessionFormulaDraft',True)
        self.expression.setMinimumHeight(88)
        self.expression.setMaximumHeight(140)
        self.expression.setPlaceholderText('Variables x, y o x1, x2, …')
        self.form.addRow('Expresión',self.expression)
        self.advanced = QToolButton()
        self.advanced.setText('Opciones avanzadas')
        self.advanced.setCheckable(True)
        self.fields = {}
        self.derivative_method = None
        self.jacobian = None
        self.second_axis = None
        if family == 'calculus':
            self.derivative_method = QComboBox()
            self.derivative_method.addItem('Richardson','richardson')
            self.derivative_method.addItem('Diferencia central','central')
            self.form.addRow('Método de derivación',self.derivative_method)
            self.field('point','Punto de evaluación')
            self.field('direction','Vector dirección')
            self.field('start','Límite inicial','0')
            self.field('stop','Límite final','1')
            self.second_axis = QCheckBox('Integrar una segunda variable')
            self.form.addRow(self.second_axis)
            self.field('start2','Límite inicial de y','0')
            self.field('stop2','Límite final de y','1')
            self.field('size','Subdivisiones o nodos','16')
            self.form.addRow(self.advanced)
            self.field('step','Paso de derivación').setPlaceholderText('Automático')
            self.field('points','Puntos de división (opcional)')
            self.field('atol','Tolerancia absoluta','1e-9')
            self.field('rtol','Tolerancia relativa','1e-7')
            self.second_axis.toggled.connect(self.update_form)
        else:
            self.field('start','Extremo inicial','0')
            self.field('stop','Extremo final','2')
            self.field('initial','Estimación inicial','1')
            self.form.addRow(self.advanced)
            self.field('derivative','Derivada (opcional)')
            self.jacobian = MatrixEditor(hint='Una derivada parcial por celda. Dejá la matriz vacía para calcularla numéricamente.')
            self.form.addRow('Jacobiano (opcional)',self.jacobian)
            self.field('xtol','Tolerancia absoluta de paso','1e-12')
            self.field('rtol','Tolerancia relativa de paso','1e-10')
            self.field('ftol','Tolerancia de residuo','1e-9')
            self.field('max_iterations','Límite de iteraciones o evaluaciones','200')
        example = QPushButton('Cargar ejemplo')
        example.clicked.connect(self.load_example)
        self.form.addRow(example)
        self.calculate_button = QPushButton('Calcular')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)
        selectors = ([self.derivative_method,self.second_axis] if family=='calculus' else [self.jacobian])
        self.state = ResultState([self.operation,self.expression,*self.fields.values(),*selectors],self.calculate_button)
        self.form.addRow(self.state)
        output = QVBoxLayout(outputs)
        self.report = ReportView()
        self.report.setReadOnly(True)
        self.report.setPlainText('Elegí una operación y cargá los datos.')
        self.tabs = ActiveTabs()
        self.tabs.addTab(report_panel(self.report),'Informe')
        graph = QWidget()
        layout = QVBoxLayout(graph)
        self.canvas = FigureCanvasQTAgg(Figure(figsize=(7,4)))
        layout.addWidget(NavigationToolbar2QT(self.canvas,self))
        layout.addWidget(self.canvas)
        self.tabs.addTab(graph,'Convergencia')
        self.tabs.setTabVisible(1,False)
        output.addWidget(self.tabs)
        self.workspace = ToolWorkspace(inputs,outputs,self,titles=('Expresión y método','Resultado'))
        QVBoxLayout(self).addWidget(self.workspace)
        self.operation.currentIndexChanged.connect(self.update_form)
        self.advanced.toggled.connect(self.update_form)
        self.update_form()
        bind_operation_help(('numerical_methods',family),self)

    def field(self,name,label,text=''):
        control = QLineEdit(text)
        self.fields[name] = control
        self.form.addRow(label,control)
        return control

    def update_form(self,*_):
        mode = self.operation.currentData()
        expanded = self.advanced.isChecked()
        if self.family == 'calculus':
            derivation = mode in _DERIVATIVES
            fixed_integral = mode in _INTEGRALS and mode!='adaptive'
            double = fixed_integral and self.second_axis.isChecked()
            visible = {
                'point':derivation,'direction':mode=='directional','step':derivation,
                'start':not derivation,'stop':not derivation,'size':fixed_integral,
                'start2':double,'stop2':double,'points':mode=='adaptive',
                'atol':mode=='adaptive','rtol':mode=='adaptive',
            }
            advanced_fields = {'step','points','atol','rtol'}
            selectors = ((self.derivative_method,derivation,False),(self.second_axis,fixed_integral,False))
        else:
            bracket = mode in ('bisection','brent')
            visible = {'start':bracket,'stop':bracket,'initial':not bracket,'derivative':mode=='newton',
                       'xtol':True,'rtol':mode!='hybrid','ftol':True,'max_iterations':True}
            advanced_fields = {'derivative','xtol','rtol','ftol','max_iterations'}
            selectors = ((self.jacobian,mode=='hybrid',True),)
        for name,active in visible.items():
            control = self.fields[name]
            self.form.setRowVisible(control,active and (expanded or name not in advanced_fields))
            control.setProperty('calculationInput',active)
        for control,active,requires_advanced in selectors:
            control.setProperty('calculationInput',active)
            self.form.setRowVisible(control,active and (expanded or not requires_advanced))
        title = 'Iteración x = g(x)' if mode=='fixedpoint' else 'Ecuaciones, una por línea' if mode in ('hybrid','jacobian') else 'Expresión'
        self.form.labelForField(self.expression).setText(title)
        self.state.refresh()

    def load_example(self):
        mode = self.operation.currentData()
        if mode in _DERIVATIVES:
            self.expression.setPlainText('x*y\nx^2+y^2' if mode=='jacobian' else 'x^2*y + y^2 + 3*x')
            self.fields['point'].setText('2, 3')
            self.fields['direction'].setText('3, 4')
        elif mode in _INTEGRALS:
            double = mode!='adaptive' and self.second_axis.isChecked()
            self.expression.setPlainText('x^2*y' if double else 'exp(-x)' if mode=='adaptive' else 'x^2')
            self.fields['start'].setText('0')
            self.fields['stop'].setText('inf' if mode=='adaptive' else '1')
        else:
            self.expression.setPlainText('x^2+y-2\nx+y^2-2' if mode=='hybrid' else 'cos(x)' if mode=='fixedpoint' else 'x^2-2')
            self.fields['initial'].setText('0.8, 1.2' if mode=='hybrid' else '1, 2' if mode=='secant' else '1')
            self.fields['start'].setText('0')
            self.fields['stop'].setText('2')

    def request(self):
        fields = self.fields
        mode = self.operation.currentData()
        method = mode
        expressions = tuple(line.strip() for line in self.expression.toPlainText().splitlines() if line.strip())
        if mode in _DERIVATIVES:
            operation,method = 'differentiate',self.derivative_method.currentData()
            options = {'kind':mode,'point':_real_list(fields['point'].text())}
            if fields['step'].text().strip():
                options['step'] = real_field(fields['step'])
            if mode=='directional':
                options['direction'] = _real_list(fields['direction'].text())
        elif mode in _INTEGRALS:
            operation = 'integrate'
            bounds = [(_bound(fields['start']),_bound(fields['stop']))]
            options = {'bounds':bounds}
            if mode=='adaptive':
                options.update(atol=real_field(fields['atol']),rtol=real_field(fields['rtol']))
                if fields['points'].text().strip():
                    options['points'] = _real_list(fields['points'].text())
            else:
                options['size'] = integer_field(fields['size'])
                if self.second_axis.isChecked():
                    bounds.append((_bound(fields['start2']),_bound(fields['stop2'])))
        else:
            operation = 'system' if mode=='hybrid' else 'root'
            options = {'xtol':real_field(fields['xtol']),'ftol':real_field(fields['ftol'])}
            limit = integer_field(fields['max_iterations'])
            if operation=='system':
                options.update(initial=_real_list(fields['initial'].text()),max_evaluations=limit)
                cells=self.jacobian.model
                if cells.rows or cells.columns:
                    options['jacobian'] = [[cells.data(cells.index(i,j)) for j in range(cells.columns)] for i in range(cells.rows)]
            else:
                options.update(rtol=real_field(fields['rtol']),max_iterations=limit)
                if mode in ('bisection','brent'):
                    options['interval'] = (real_field(fields['start']),real_field(fields['stop']))
                elif mode=='secant':
                    options['initial'] = _real_list(fields['initial'].text())
                else:
                    options['initial'] = real_field(fields['initial'])
                    if mode=='newton' and fields['derivative'].text().strip():
                        options['derivative'] = fields['derivative'].text().strip()
        return NumericalRequest(operation,method,expressions,tuple(options.items()))

    def calculate(self):
        try:
            request = self.request()
            draft = self.state.snapshot()
            project = self.window.project
            route = getattr(self.window,'current_operation',None)
            tool = {'title':route[0],'route':list(route)} if route else None

            def work():
                execution = run_numerical(request)
                prepared = Project()
                store_numerical(prepared,execution,tool=tool)
                return execution,prepared

            def accept(result):
                execution,prepared = result
                journal = getattr(self.window,'_result_journal',None)
                if journal is not None:
                    journal.reported(result,outputs_registered=True)
                if self.window.project is not project:
                    return
                project.publish_prepared(prepared,before_commit=checkpoint)
                self.show_result(request.operation,execution)
                self.state.accept(draft)
                self.workspace.show_results()

            self.window._run_operation('Evaluando el método numérico…',work,accept)
        except Exception as error:
            show_input_error(self,'Revisá la expresión y los parámetros',error)

    def show_result(self,operation,execution):
        result = execution.result
        text = execution.document['report']
        if operation=='differentiate':
            self.report.set_matrices(text,{'Derivada':np.atleast_2d(result.value),
                                           'Indicador de error':np.atleast_2d(result.indicator)})
        else:
            self.report.setPlainText(text)
        root = operation in ('root','system')
        fixed_integral = operation=='integrate' and result.coarse_value is not None
        self.tabs.setTabVisible(1,root or fixed_integral)
        if root or fixed_integral:
            self.canvas.figure.clear()
            axis = self.canvas.figure.add_subplot(111)
            if root:
                indices=np.arange(1,result.evaluations+1)
                plot_samples(axis,indices,result.residual_norms,discrete=True)
                axis.set(xlabel='Evaluación',ylabel='Magnitud máxima del residuo')
            else:
                x=np.array([result.final_resolution//2,result.final_resolution])
                values=np.array([result.coarse_value,result.value])
                plot_samples(axis,x,values.real,label='Parte real')
                if np.any(values.imag):
                    plot_samples(axis,x,values.imag,label='Parte imaginaria')
                axis.set(xlabel='Resolución por eje',ylabel='Integral aproximada')
                axis.legend()
            axis.grid(alpha=.2)
            self.canvas.figure.tight_layout()
            self.canvas.draw_idle()
