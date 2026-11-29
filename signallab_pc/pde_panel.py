"""Regular-grid field studies in the numerical methods workspace."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QComboBox,QFormLayout,QLabel,QLineEdit,QPushButton,QSpinBox,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .jobs import checkpoint
from .numeric_input import integer_field,real_field
from .numerical_application import NumericalRequest,run_numerical,store_numerical
from .numerical_pde import FieldEvolution
from .operation_guides import bind_operation_help
from .project import Project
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
        self.tabs.addTab(report_panel(self.report),'Informe')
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
        canvas=FigureCanvasQTAgg(Figure(figsize=(7,4)))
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
                self.report.setPlainText(execution.document['report'])
                self.draw(execution.result)
                self.state.accept(draft)
                self.workspace.show_results()

            self.window._run_operation('Resolviendo el campo…',work,accept)
        except Exception as error:
            show_input_error(self,'Revisá la malla y sus condiciones',error)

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
        self.map.figure.colorbar(colors,ax=axis,label='u')
        axis.set(xlabel='x (m)',ylabel='t (s)' if evolve else 'y (m)',xlim=(x[0],x[-1]),ylim=(y[0],y[-1]))
        if len(cols)!=len(x) or len(rows)!=len(y):
            axis.set_title('Vista reducida · malla completa en Resultados')
        self.map.figure.tight_layout()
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
        self.profile.figure.tight_layout()
        self.profile.draw_idle()
