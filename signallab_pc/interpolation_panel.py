"""A shared workspace for interpolation and polynomial fitting."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import (QApplication,QCheckBox,QComboBox,QFormLayout,QLineEdit,
                               QMenu,QPushButton,QSpinBox,QVBoxLayout,QWidget)

from .active_stack import ActiveTabs
from .form_options import AdvancedOptions, automatic_entry
from .matrix_editor import MatrixEditor
from .numeric_input import integer_field,real_field
from .numerical_application import NumericalRequest
from .numerical_desktop import run_numerical_tool
from .numerical_interpolation import INTERPOLATION_METHODS,MAX_INLINE_PIECES,MAX_INTERPOLATION_NODES
from .operation_guides import bind_operation_help
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .result_summary import Formula,Section,Summary
from .result_toolbar import ResultActionBar,attach
from .signal_plot import plot_samples
from .tool_workspace import ToolWorkspace
from .validation import invalid,show_input_error


class InterpolationPanel(QWidget):
    def __init__(self,window):
        super().__init__()
        self.window=window
        inputs,outputs=QWidget(),QWidget()
        self.form=QFormLayout(inputs)
        self.method=QComboBox()
        for key,label in INTERPOLATION_METHODS.items():self.method.addItem(label,key)
        self.form.addRow('Método',self.method)
        self.data=MatrixEditor(fixed_columns=('x (nodo)','y (valor)'),initial_rows=2,maximum_rows=MAX_INTERPOLATION_NODES,
                               hint='Completá ambas celdas de cada fila. Usá x reales crecientes e ingresá y real o compleja.')
        self.form.addRow('Pares de datos',self.data)
        self.start=automatic_entry('la cuadrícula empieza en el primer nodo.')
        self.stop=automatic_entry('la cuadrícula termina en el último nodo.')
        self.count=automatic_entry('se evalúa la curva en 501 puntos.')
        self.start.setPlaceholderText('Primer nodo');self.stop.setPlaceholderText('Último nodo')
        self.form.addRow('Evaluar desde x',self.start)
        self.form.addRow('Evaluar hasta x',self.stop)
        self.form.addRow('Puntos de consulta',self.count)
        self.extrapolate=QCheckBox('Permitir extrapolación')
        self.form.addRow(self.extrapolate)
        self.degree,self.penalty=QLineEdit('3'),QLineEdit('0')
        self.form.addRow('Grado del ajuste',self.degree)
        self.form.addRow('Regularización',self.penalty)
        self.grid_options=AdvancedOptions(self.form,(self.start,self.stop,self.count,self.extrapolate))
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
        report_page=report_panel(self.report)
        self.tabs.addTab(report_page,'Informe')
        self.segment=QSpinBox();self.segment.setPrefix('Tramo ');self.segment.setAccessibleName('Tramo de la fórmula')
        self.segment.setHidden(True)
        self.segment.valueChanged.connect(self.show_formula)
        report_page.layout().insertWidget(1,self.segment)
        page=QWidget();layout=QVBoxLayout(page)
        self.canvas=FigureCanvasQTAgg(Figure(figsize=(7,4)))
        layout.addWidget(NavigationToolbar2QT(self.canvas,self));layout.addWidget(self.canvas)
        self.tabs.addTab(page,'Datos y curva')
        self.tabs.setTabVisible(1,False)
        output_layout=QVBoxLayout(outputs)
        actions=ResultActionBar();output_layout.addWidget(actions);output_layout.addWidget(self.tabs);attach(self.tabs,actions)
        self.reuse=QPushButton('Usar función en…');menu=QMenu(self.reuse);self.reuse.setMenu(menu)
        menu.addAction('Copiar fórmula completa',lambda:self.copy_formula())
        self.copy_segment=menu.addAction('Copiar fórmula de este tramo',lambda:self.copy_formula(self.segment.value()-1))
        self.cas=QPushButton('Enviar a CAS');self.cas.clicked.connect(self.send_to_cas)
        for button,role in ((self.reuse,'reuse'),(self.cas,'cas')):
            button.setEnabled(False);actions.add_action(button,role)
        self.model=None
        self.result_key=None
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
            try:data=matrix(self.data.text())
            except ValueError as error:invalid(self.data,str(error),'Completá ambos valores de cada fila: nodo x y valor y.')
            if data.ndim!=2 or data.shape[1]!=2 or np.any(data[:,0].imag):
                invalid(self.data,'Cargá dos columnas con los nodos reales y sus valores.')
            method=self.method.currentData()
            options={'nodes':data[:,0].real.tolist(),'samples':[[v.real,v.imag] for v in data[:,1].tolist()],
                     'extrapolate':self.extrapolate.isChecked()}
            if self.count.text().strip():options['count']=integer_field(self.count)
            if self.start.text().strip():options['start']=real_field(self.start)
            if self.stop.text().strip():options['stop']=real_field(self.stop)
            if method=='polynomial':options.update(degree=integer_field(self.degree),penalty=real_field(self.penalty))
            request=NumericalRequest('interpolate',method,(),tuple(options.items()))
            snapshot=self.state.snapshot()

            def accept(execution,key):
                analysis=execution.result
                self.model=analysis.model
                self.result_key=key
                self.diagnostic=execution.document['report']
                large=self.model.piece_count>MAX_INLINE_PIECES
                self.segment.blockSignals(True)
                self.segment.setRange(1,max(1,self.model.piece_count));self.segment.setValue(1)
                self.segment.blockSignals(False)
                self.segment.setVisible(large);self.copy_segment.setVisible(large)
                self.cas.setToolTip('Enviar el tramo seleccionado a CAS.' if large else 'Enviar f(x) con su dominio a CAS.')
                self.reuse.setEnabled(True);self.cas.setEnabled(True)
                self.show_formula()
                self.draw(data,analysis)
                self.state.accept(snapshot)
                self.workspace.show_results()

            run_numerical_tool(self.window,request,'Evaluando la curva…',accept,with_key=True)
        except Exception as error:show_input_error(self,'Revisá los datos y la cuadrícula',error)

    def show_formula(self,*_):
        if self.model is None:return
        model=self.model
        segment=None if self.segment.isHidden() else self.segment.value()-1
        definition=model.formula(segment,normalized=True)
        formulas=[Formula('u = '+model.coordinate,'u = '+model.coordinate),
                  Formula('f(x) = '+definition,'f(x) = '+definition,numeric=True)]
        notes=[model.scope(segment)]
        if model.method=='polynomial':notes.append('Tₖ es el polinomio de Chebyshev de grado k.')
        if segment is not None:notes.append('Elegí el tramo en el selector. Usar función en… permite copiar la definición completa.')
        self.report.set_readable(Summary(INTERPOLATION_METHODS[model.method],[
            Section('Función resultante',notes,formulas=formulas),
            Section('Diagnóstico',self.diagnostic.split('\n\n')[1:]),
        ]))

    def copy_formula(self,segment=None):
        QApplication.clipboard().setText(self.model.formula(segment))

    def send_to_cas(self):
        from .cas_transfer import send_to_cas
        if self.segment.isHidden():
            send_to_cas(self.window,self.result_key)
        else:
            segment=self.segment.value()-1
            send_to_cas(self.window,self.result_key,value={'result':self.model.expression_fields(segment)},
                        label=f'Interpolación · tramo {segment+1}')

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
