"""Workbench editor for small optimization problems and their diagnostics."""

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QComboBox,QFormLayout,QLineEdit,QPlainTextEdit,QPushButton,QToolButton,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .matrix_editor import MatrixEditor
from .numeric_input import integer_field,real_field,real_list
from .numerical_application import NumericalRequest
from .numerical_desktop import run_numerical_tool
from .numerical_optimization import OPTIMIZATION_METHODS
from .operation_guides import bind_operation_help
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .signal_plot import plot_samples
from .tool_workspace import ToolWorkspace
from .validation import show_input_error


def _lines(editor):
    return tuple(line.strip() for line in editor.toPlainText().splitlines() if line.strip())


def _cells(editor):
    model=editor.model
    return tuple(tuple(model.data(model.index(i,j)) for j in range(model.columns)) for i in range(model.rows))


class OptimizationPanel(QWidget):
    def __init__(self,window):
        super().__init__()
        self.window=window
        inputs,outputs=QWidget(),QWidget()
        self.form=QFormLayout(inputs)
        self.method=QComboBox()
        for key,label in OPTIMIZATION_METHODS.items():self.method.addItem(label,key)
        self.form.addRow('Método',self.method)
        self.objective=self.edit_form('Función objetivo')
        self.initial=QLineEdit()
        self.initial.setPlaceholderText('Un valor por variable')
        self.form.addRow('Estimación inicial',self.initial)
        self.bounds=MatrixEditor(fixed_columns=('Inferior','Superior'),
                                 hint='Una fila por variable. Usá −inf e inf para un extremo sin límite.')
        self.form.addRow('Límites',self.bounds)
        self.equal=self.edit_form('Igualdades f(x) = 0')
        self.inequal=self.edit_form('Desigualdades g(x) ≥ 0')
        self.advanced=QToolButton()
        self.advanced.setText('Opciones avanzadas')
        self.advanced.setCheckable(True)
        self.form.addRow(self.advanced)
        self.gradient=self.edit_form('Gradiente',placeholder='Una expresión por variable')
        self.hessian=MatrixEditor(hint='Una fórmula por celda del Hessiano.')
        self.form.addRow('Hessiano',self.hessian)
        self.fields={}
        for key,label,value in (('tolerance','Tolerancia del método','1e-7'),
                                ('feasibility_tolerance','Tolerancia de factibilidad','1e-8'),
                                ('max_iterations','Iteraciones máximas','500'),
                                ('max_evaluations','Evaluaciones máximas','20000')):
            self.fields[key]=QLineEdit(value)
            self.form.addRow(label,self.fields[key])
        example=QPushButton('Cargar ejemplo')
        example.clicked.connect(self.load_example)
        self.form.addRow(example)
        self.calculate_button=QPushButton('Minimizar')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)
        self.state=ResultState([self.method,self.objective,self.initial,self.bounds,self.equal,self.inequal,
                                self.gradient,self.hessian,*self.fields.values()],self.calculate_button)
        self.form.addRow(self.state)
        self.report=ReportView()
        self.report.setReadOnly(True)
        self.report.setPlainText('Cargá una función objetivo o uno o más residuos.')
        self.tabs=ActiveTabs()
        self.tabs.addTab(report_panel(self.report),'Informe')
        page=QWidget();view=QVBoxLayout(page)
        self.canvas=FigureCanvasQTAgg(Figure(figsize=(7,4)))
        view.addWidget(NavigationToolbar2QT(self.canvas,self));view.addWidget(self.canvas)
        self.tabs.addTab(page,'Evolución del objetivo')
        self.tabs.setTabVisible(1,False)
        QVBoxLayout(outputs).addWidget(self.tabs)
        self.workspace=ToolWorkspace(inputs,outputs,self,titles=('Objetivo y condiciones','Candidato y diagnóstico'))
        QVBoxLayout(self).addWidget(self.workspace)
        self.method.currentIndexChanged.connect(self.update_form)
        self.advanced.toggled.connect(self.update_form)
        self.update_form()
        bind_operation_help(('numerical_optimization',0),self)

    def edit_form(self,label,placeholder='Usá x, y o x1, x2, …'):
        editor=QPlainTextEdit()
        editor.setProperty('sessionFormulaDraft',True)
        editor.setPlaceholderText(placeholder)
        editor.setMinimumHeight(67);editor.setMaximumHeight(130)
        self.form.addRow(label,editor)
        return editor

    def update_form(self,*_):
        method=self.method.currentData()
        advanced=self.advanced.isChecked()
        variables=((self.initial,method!='bounded',True),(self.bounds,method not in ('bfgs','newton'),True),
                   (self.equal,method=='slsqp',True),(self.inequal,method=='slsqp',True),
                   (self.gradient,method not in ('bounded','least_squares'),advanced or method=='newton'),
                   (self.hessian,method=='newton',True))
        for control,active,shown in variables:
            control.setProperty('calculationInput',active)
            self.form.setRowVisible(control,active and shown)
        for field in self.fields.values():self.form.setRowVisible(field,advanced)
        self.form.labelForField(self.objective).setText('Residuos, uno por línea' if method=='least_squares' else 'Función objetivo')
        self.state.refresh()

    def load_example(self):
        method=self.method.currentData()
        self.bounds.setText('')
        self.equal.clear();self.inequal.clear();self.gradient.clear();self.hessian.setText('')
        if method=='bounded':
            self.objective.setPlainText('(x-0.3)^2')
            self.bounds.setText('-2, 3')
        elif method=='slsqp':
            self.objective.setPlainText('x^2+y^2')
            self.initial.setText('0.5, 0.5')
            self.equal.setPlainText('x+y-1')
            self.inequal.setPlainText('x-0.8')
        elif method=='least_squares':
            self.objective.setPlainText('x-1\nx-3')
            self.initial.setText('0')
        else:
            self.objective.setPlainText('(x-1)^2+2*(y+2)^2')
            self.initial.setText('3, 4')
            if method=='newton':
                self.gradient.setPlainText('2*(x-1)\n4*(y+2)')
                self.hessian.setText('2,0;0,4')

    def request(self):
        from .scalar_expression import real_value

        method=self.method.currentData()
        options={key:(integer_field(field) if key.startswith('max_') else real_field(field))
                 for key,field in self.fields.items()}
        if method!='bounded':options['initial']=real_list(self.initial.text())
        if method not in ('bfgs','newton'):
            def bound(text):
                token=text.strip().casefold().replace('−','-').replace('∞','inf').replace('oo','inf')
                return token.lstrip('+') if token in ('-inf','+inf','inf') else real_value(text)
            cells=_cells(self.bounds)
            if cells:options['bounds'] = tuple(tuple(bound(value) for value in row) for row in cells)
        if method=='slsqp':
            options['constraints']=[(key,expression) for key,editor in (('eq',self.equal),('ineq',self.inequal))
                                    for expression in _lines(editor)]
        if method not in ('bounded','least_squares') and _lines(self.gradient):
            options['gradient']=_lines(self.gradient)
        if method=='newton':options['hessian']=_cells(self.hessian)
        return NumericalRequest('optimize',method,_lines(self.objective),tuple(options.items()))

    def calculate(self):
        try:
            request=self.request()
            draft=self.state.snapshot()

            def accept(execution):
                study=execution.result
                self.report.setPlainText(execution.document['report'])
                self.tabs.setTabVisible(1,bool(study.history.size))
                if study.history.size:
                    from .ui import SignalLabWindow
                    chosen=SignalLabWindow._plot_indices(study.history[:,1],budget=2000)
                    self.canvas.figure.clear();axis=self.canvas.figure.add_subplot(111)
                    plot_samples(axis,study.history[chosen,0],study.history[chosen,1])
                    axis.set(xlabel='Evaluación' if study.history_kind=='evaluation' else 'Iteración',ylabel='Objetivo')
                    axis.grid(alpha=.2);self.canvas.figure.tight_layout();self.canvas.draw_idle()
                self.state.accept(draft)
                self.workspace.show_results()

            run_numerical_tool(self.window,request,'Buscando un mínimo…',accept)
        except Exception as error:
            show_input_error(self,'Revisá el objetivo y sus condiciones',error)
