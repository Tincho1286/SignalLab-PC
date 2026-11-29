"""A shared workspace for interpolation and polynomial fitting."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QCheckBox,QComboBox,QFormLayout,QLineEdit,QPushButton,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .jobs import checkpoint
from .matrix_editor import MatrixEditor
from .numeric_input import integer_field,real_field
from .numerical_application import NumericalRequest,run_numerical,store_numerical
from .numerical_interpolation import INTERPOLATION_METHODS
from .operation_guides import bind_operation_help
from .project import Project
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .result_summary import number
from .signal_plot import plot_samples
from .tool_workspace import ToolWorkspace
from .validation import show_input_error


class InterpolationPanel(QWidget):
    def __init__(self,window):
        super().__init__()
        self.window=window
        inputs,outputs=QWidget(),QWidget()
        self.form=QFormLayout(inputs)
        self.method=QComboBox()
        for key,label in INTERPOLATION_METHODS.items():self.method.addItem(label,key)
        self.form.addRow('Método',self.method)
        self.data=MatrixEditor(hint='Una fila por observación. Primera columna x real y segunda columna y real o compleja.')
        self.form.addRow('Pares de datos',self.data)
        self.start,self.stop,self.count=QLineEdit(),QLineEdit(),QLineEdit('501')
        self.start.setPlaceholderText('Primer nodo');self.stop.setPlaceholderText('Último nodo')
        self.form.addRow('Evaluar desde x',self.start)
        self.form.addRow('Evaluar hasta x',self.stop)
        self.form.addRow('Puntos de consulta',self.count)
        self.extrapolate=QCheckBox('Permitir extrapolación')
        self.form.addRow(self.extrapolate)
        self.degree,self.penalty=QLineEdit('3'),QLineEdit('0')
        self.form.addRow('Grado del ajuste',self.degree)
        self.form.addRow('Regularización',self.penalty)
        example=QPushButton('Cargar ejemplo')
        example.clicked.connect(self.load_example)
        self.form.addRow(example)
        self.calculate_button=QPushButton('Calcular')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)
        self.state=ResultState([self.method,self.data,self.start,self.stop,self.count,self.extrapolate,
                                self.degree,self.penalty],self.calculate_button)
        self.form.addRow(self.state)
        self.report=ReportView()
        self.report.setReadOnly(True)
        self.report.setPlainText('Cargá los pares x, y ordenados por x y seleccioná el método.')
        self.tabs=ActiveTabs()
        self.tabs.addTab(report_panel(self.report),'Informe')
        page=QWidget();layout=QVBoxLayout(page)
        self.canvas=FigureCanvasQTAgg(Figure(figsize=(7,4)))
        layout.addWidget(NavigationToolbar2QT(self.canvas,self));layout.addWidget(self.canvas)
        self.tabs.addTab(page,'Datos y curva')
        self.tabs.setTabVisible(1,False)
        QVBoxLayout(outputs).addWidget(self.tabs)
        self.workspace=ToolWorkspace(inputs,outputs,self,titles=('Datos observados','Curva y diagnóstico'))
        QVBoxLayout(self).addWidget(self.workspace)
        self.method.currentIndexChanged.connect(self.update_form)
        self.update_form()
        bind_operation_help(('numerical_interpolation',0),self)

    def update_form(self,*_):
        polynomial=self.method.currentData()=='polynomial'
        for field in (self.degree,self.penalty):
            field.setProperty('calculationInput',polynomial)
            self.form.setRowVisible(field,polynomial)
        self.state.refresh()

    def load_example(self):
        self.data.setText('0, 0; 1, 1; 2, 4; 3, 9; 4, 16')
        self.start.clear()
        self.stop.clear()
        self.degree.setText('2')
        self.penalty.setText('0')
        self.extrapolate.setChecked(False)

    def calculate(self):
        try:
            from .state_space_panel import matrix
            data=matrix(self.data.text())
            if data.ndim!=2 or data.shape[1]!=2 or np.any(data[:,0].imag):
                raise ValueError('Cargá dos columnas con los nodos reales y sus valores.')
            method=self.method.currentData()
            options={'nodes':data[:,0].real.tolist(),'samples':[[v.real,v.imag] for v in data[:,1].tolist()],
                     'count':integer_field(self.count),'extrapolate':self.extrapolate.isChecked()}
            if self.start.text().strip():options['start']=real_field(self.start)
            if self.stop.text().strip():options['stop']=real_field(self.stop)
            if method=='polynomial':options.update(degree=integer_field(self.degree),penalty=real_field(self.penalty))
            request=NumericalRequest('interpolate',method,(),tuple(options.items()))
            snapshot=self.state.snapshot()
            project=self.window.project
            route=getattr(self.window,'current_operation',None)
            tool={'title':route[0],'route':list(route)} if route else None

            def work():
                execution=run_numerical(request)
                prepared=Project()
                store_numerical(prepared,execution,tool=tool)
                return execution,prepared

            def accept(result):
                execution,prepared=result
                journal=getattr(self.window,'_result_journal',None)
                if journal is not None:journal.reported(result,outputs_registered=True)
                if self.window.project is not project:return
                project.publish_prepared(prepared,before_commit=checkpoint)
                report=execution.document['report']
                analysis=execution.result
                if analysis.coefficients is None:self.report.setPlainText(report)
                else:
                    center,scale=analysis.normalization
                    label='Coeficientes de Chebyshev' if method=='polynomial' else 'Diferencias divididas'
                    self.report.set_matrices(report+'\n\nCoordenada z = (x − '+number(center)+') / '+number(scale),
                                             {label:analysis.coefficients[None,:]})
                self.draw(data,analysis)
                self.state.accept(snapshot)
                self.workspace.show_results()

            self.window._run_operation('Evaluando la curva…',work,accept)
        except Exception as error:show_input_error(self,'Revisá los datos y la cuadrícula',error)

    def draw(self,data,analysis):
        self.tabs.setTabVisible(1,True)
        count=2 if np.any(data[:,1].imag) else 1
        self.canvas.figure.clear()
        axes=self.canvas.figure.subplots(count,1,sharex=True,squeeze=False)[:,0]
        x=analysis.coordinates
        from .ui import SignalLabWindow
        for i,axis in enumerate(axes):
            component='real' if i==0 else 'imag'
            values=getattr(analysis.values,component)
            chosen=SignalLabWindow._plot_indices(values,budget=6000)
            interior=np.where(analysis.extrapolated,np.nan,values)
            plot_samples(axis,x[chosen],interior[chosen],label='Curva en los datos')
            outside=np.where(analysis.extrapolated,values,np.nan)
            if np.isfinite(outside).any():
                axis.plot(x[chosen],outside[chosen],linestyle='--',label='Extrapolación')
            axis.scatter(data[:,0].real,getattr(data[:,1],component),s=15,label='Nodos')
            axis.set_ylabel('Parte real' if i==0 else 'Parte imaginaria')
            axis.legend()
            axis.grid(alpha=.2)
        axes[-1].set_xlabel('x')
        self.canvas.figure.tight_layout()
        self.canvas.draw_idle()
