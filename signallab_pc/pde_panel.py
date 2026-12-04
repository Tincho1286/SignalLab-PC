"""Regular-grid field studies in the numerical methods workspace."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QComboBox,QFormLayout,QLabel,QLineEdit,QPushButton,QSpinBox,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .numeric_input import integer_field,real_field
from .numerical_application import NumericalRequest
from .numerical_desktop import run_numerical_tool
from .numerical_pde import FieldEvolution
from .operation_guides import bind_operation_help
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .result_summary import number
from .signal_plot import plot_samples
from .tool_workspace import ToolWorkspace
from .validation import show_input_error


class FieldPanel(QWidget):
    def __init__(self,window):
        super().__init__()
        self.window = window
        inputs,outputs = QWidget(),QWidget()
        self.form = QFormLayout(inputs)
        self.equation = QComboBox()
        for key,label in [('heat','Calor en 1D'),('wave','Onda en 1D'),
                          ('poisson','Poisson en 2D'),('laplace','Laplace en 2D')]:
            self.equation.addItem(label,key)
        self.form.addRow('Ecuación',self.equation)
        self.fields = {}
        for key,label,value in (
            ('width','Longitud del eje x','1'),('height','Longitud del eje y','1'),
            ('nodes','Nodos en x','51'),('nodes_y','Nodos en y','51'),
            ('initial','Campo inicial o fuente',''),('velocity','Velocidad inicial','0'),
            ('boundary_formula','Contorno Dirichlet g(x,y)','0'),
            ('coefficient','Coeficiente','0.2'),('dt','Paso temporal (s)','0.0005'),
            ('steps','Pasos temporales','200'),('record_every','Guardar un cuadro cada','5'),
        ):
            field = QLineEdit(value)
            self.fields[key]=field
            self.form.addRow(label,field)
        self.boundary = QComboBox()
        self.boundary.addItem('Dirichlet · extremos fijos','dirichlet')
        self.boundary.addItem('Neumann · flujo nulo','neumann')
        self.form.addRow('Contorno',self.boundary)
        for key,label in [('left','Valor del extremo x = 0'),('right','Valor del extremo x = L')]:
            self.fields[key]=QLineEdit('0')
            self.form.addRow(label,self.fields[key])
        example=QPushButton('Cargar ejemplo')
        example.clicked.connect(self.load_example)
        self.form.addRow(example)
        self.calculate_button=QPushButton('Resolver campo')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)
        self.state=ResultState([self.equation,self.boundary,*self.fields.values()],self.calculate_button)
        self.form.addRow(self.state)
        self.report=ReportView()
        self.report.setReadOnly(True)
        self.report.setPlainText('Elegí una ecuación y completá las condiciones de la malla.')
        self.tabs=ActiveTabs()
        report_page = QWidget()
        report_layout = QVBoxLayout(report_page)
        cell_form = QFormLayout()
        self.cell_column,self.cell_row = QSpinBox(),QSpinBox()
        self.cell_form = QWidget()
        self.cell_form.setLayout(cell_form)
        for text, selector in (('Celda en x',self.cell_column),('Celda en y o en t',self.cell_row)):
            cell_form.addRow(text,selector)
            selector.setProperty('sessionTransient',True)
            selector.valueChanged.connect(self.show_formula)
        self.formula_cas = QPushButton('Fórmula de la celda al CAS')
        self.formula_cas.clicked.connect(self.send_formula)
        cell_form.addRow(self.formula_cas)
        self.cell_form.hide()
        report_layout.addWidget(self.cell_form)
        report_layout.addWidget(report_panel(self.report),1)
        self.tabs.addTab(report_page,'Informe')
        self.profile,self.profile_tab,layout=self._plot('Perfil espacial')
        self.map,self.map_tab,_=self._plot('Mapa del campo')
        self.frame=QSpinBox()
        self.frame.setAccessibleName('Cuadro temporal')
        self.frame.setProperty('sessionTransient',True)
        self.frame.valueChanged.connect(self.draw_profile)
        self.frame_time=QLabel()
        layout.insertWidget(0,self.frame_time);layout.insertWidget(0,self.frame)
        QVBoxLayout(outputs).addWidget(self.tabs)
        self.workspace=ToolWorkspace(inputs,outputs,self,titles=('Malla y condiciones','Solución'))
        QVBoxLayout(self).addWidget(self.workspace)
        self.equation.currentIndexChanged.connect(self.update_form)
        self.boundary.currentIndexChanged.connect(self.update_form)
        self.update_form()
        bind_operation_help(('numerical_field',0),self)

    def _plot(self,title):
        page=QWidget()
        layout=QVBoxLayout(page)
        canvas=FigureCanvasQTAgg(Figure(figsize=(7,4),layout='constrained'))
        layout.addWidget(NavigationToolbar2QT(canvas,self))
        layout.addWidget(canvas,1)
        index=self.tabs.addTab(page,title)
        self.tabs.setTabVisible(index,False)
        return canvas,index,layout

    def update_form(self,*_):
        equation=self.equation.currentData()
        evolve=equation in ('heat','wave')
        endpoints=evolve and self.boundary.currentData()=='dirichlet'
        visible={'height':not evolve,'nodes_y':not evolve,'initial':equation!='laplace',
                 'velocity':equation=='wave','boundary_formula':not evolve,
                 'coefficient':evolve,'dt':evolve,'steps':evolve,'record_every':evolve,
                 'left':endpoints,'right':endpoints}
        for key,shown in visible.items():
            field=self.fields[key]
            field.setProperty('calculationInput',shown)
            self.form.setRowVisible(field,shown)
        self.form.labelForField(self.fields['initial']).setText('Campo inicial u(x,0)' if evolve else 'Fuente f(x,y)')
        self.form.labelForField(self.fields['coefficient']).setText('Difusividad α (m²/s)' if equation=='heat' else 'Velocidad c (m/s)')
        self.boundary.setProperty('calculationInput',evolve)
        self.form.setRowVisible(self.boundary,evolve)
        self.state.refresh()

    def load_example(self):
        equation=self.equation.currentData()
        for key,value in {'width':'1','height':'1','nodes':'51','nodes_y':'51','velocity':'0',
                          'left':'0','right':'0','steps':'200','record_every':'5'}.items():
            self.fields[key].setText(value)
        self.boundary.setCurrentIndex(0)
        self.fields['initial'].setText('-2*pi^2*sin(pi*x)*sin(pi*y)' if equation=='poisson' else 'sin(pi*x)')
        self.fields['boundary_formula'].setText('x+2*y')
        self.fields['coefficient'].setText('0.2' if equation=='heat' else '1')
        self.fields['dt'].setText('0.0005' if equation=='heat' else '0.005')

    def request(self):
        fields=self.fields
        equation=self.equation.currentData()
        options={'nodes':integer_field(fields['nodes'])}
        if equation in ('heat','wave'):
            expressions=(fields['initial'].text(),)
            if equation=='wave':
                expressions+=(fields['velocity'].text(),)
            boundary=self.boundary.currentData()
            options.update(length=real_field(fields['width']),dt=real_field(fields['dt']),
                           coefficient=real_field(fields['coefficient']),steps=integer_field(fields['steps']),
                           boundary=boundary,record_every=integer_field(fields['record_every']))
            if boundary=='dirichlet':
                options['boundary_values']=(real_field(fields['left']),real_field(fields['right']))
        else:
            expressions=(fields['boundary_formula'].text(),)
            if equation=='poisson':
                expressions=(fields['initial'].text(),)+expressions
            options.update(width=real_field(fields['width']), height=real_field(fields['height']),
                           nodes_y=integer_field(fields['nodes_y']))
        return NumericalRequest('field',equation,expressions,tuple(options.items()))

    def calculate(self):
        try:
            request=self.request()
            draft=self.state.snapshot()

            def accept(execution,key):
                self.formula_key = key
                self.formula_diagnostic = execution.document['report']
                self.draw(execution.result)
                self.prepare_formula(execution.result)
                self.state.accept(draft)
                self.workspace.show_results()

            run_numerical_tool(self.window,request,'Resolviendo el campo…',accept,with_key=True)
        except Exception as error:
            show_input_error(self,'Revisá la malla y sus condiciones',error)

    def prepare_formula(self,field):
        evolving = isinstance(field,FieldEvolution)
        self.formula_horizontal,self.formula_vertical = (field.space,field.time) if evolving else (field.x,field.y)
        self.formula_variable = 't' if evolving else 'y'
        if len(self.formula_vertical)<2 or len(self.formula_horizontal)<2:
            self.cell_form.hide()
            self.report.setPlainText(self.formula_diagnostic)
            return
        for selector,axis in ((self.cell_column,self.formula_horizontal),(self.cell_row,self.formula_vertical)):
            selector.blockSignals(True)
            selector.setRange(1,len(axis)-1)
            selector.setValue(max(1,len(axis)//2))
            selector.blockSignals(False)
        self.cell_form.show()
        self.show_formula()

    def show_formula(self,*_):
        if not hasattr(self,'formula_variable'):
            return
        from .sampled_formulas import bilinear_cell
        from .result_summary import Formula,Section,Summary
        self.formula_source = bilinear_cell(
            self.formula_horizontal,self.formula_vertical,self.field.values,
            column=self.cell_column.value()-1,row=self.cell_row.value()-1,variable=self.formula_variable)
        text = f'u(x,{self.formula_variable}) = '+self.formula_source
        self.report.set_readable(Summary('Campo calculado',[
            Section('Fórmula en la celda elegida',formulas=[Formula(text,text,numeric=True)],
                    paragraphs=['Se interpola entre los cuatro nodos de la celda. Elegí otra celda para ver su expresión.']),
            Section('Diagnóstico',paragraphs=self.formula_diagnostic.split('\n\n'))]))

    def send_formula(self):
        from .cas_transfer import send_to_cas
        send_to_cas(self.window,self.formula_key,value={'result':{
            'result':self.formula_source,'output_variable':'mixed','evaluated':True,'display_numeric':True,
            'calculation_status':'approximate','scope':'Interpolación bilineal en la celda indicada.'}},
            label='Campo calculado · celda seleccionada')

    def draw(self,field):
        self.field=field
        evolve=isinstance(field,FieldEvolution)
        self.tabs.setTabVisible(self.profile_tab,evolve)
        self.tabs.setTabVisible(self.map_tab,True)
        self.map.figure.clear()
        axis=self.map.figure.add_subplot(111)
        x,y=(field.space,field.time) if evolve else (field.x,field.y)
        cols=np.linspace(0,len(x)-1,min(600,len(x)),dtype=int)
        rows=np.linspace(0,len(y)-1,min(600,len(y)),dtype=int)
        colors=axis.pcolormesh(x[cols],y[rows],field.values[np.ix_(rows,cols)],shading='auto',
                              vmin=float(np.min(field.values)),vmax=float(np.max(field.values)))
        colors._signallab_cell_centers=(x[cols],y[rows])
        self.map.figure.colorbar(colors,ax=axis,label='u')
        axis.set(xlabel='x (m)',ylabel='t (s)' if evolve else 'y (m)',xlim=(x[0],x[-1]),ylim=(y[0],y[-1]))
        if len(cols)!=len(x) or len(rows)!=len(y):
            axis.set_title('Vista reducida · malla completa en Resultados')
        self.map.draw_idle()
        if evolve:
            self.frame.blockSignals(True)
            self.frame.setRange(0,len(field.time)-1)
            self.frame.setValue(len(field.time)-1)
            self.frame.blockSignals(False)
            self.draw_profile()

    def draw_profile(self,*_):
        frame=self.frame.value()
        field=self.field
        self.frame_time.setText('t = '+number(field.time[frame])+' s')
        self.profile.figure.clear()
        axis=self.profile.figure.add_subplot(111)
        plot_samples(axis,field.space,field.values[frame])
        axis.set(xlabel='x (m)',ylabel='u(x,t)')
        axis.grid(alpha=.2)
        self.profile.draw_idle()
