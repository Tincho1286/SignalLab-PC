"""Desktop entry point for the shared rational-transform application."""

from copy import deepcopy

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QCheckBox,QComboBox,QFormLayout,QLineEdit,QMenu,QPushButton,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .filters import Transfer,validate_roc
from .jobs import checkpoint
from .numeric_input import integer_field,real_field
from .operation_guides import bind_operation_help
from .rational_input import formula_system
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .result_toolbar import ResultActionBar
from .signal_plot import plot_samples
from .system_import import install_system_import
from .tool_workspace import ToolWorkspace
from .transform_numeric import MAX_LAPLACE_TIMES,MAX_Z_INDICES
from .transform_numeric_application import TransformNumericRequest,run_transform_numeric,store_transform_numeric
from .validation import show_input_error


class TransformNumericPanel(QWidget):
    def __init__(self,window,task=None):
        super().__init__()
        self.window=window
        self.loaded=None
        inputs,outputs=QWidget(),QWidget()
        self.form=QFormLayout(inputs)
        importer=QPushButton()
        fixed_domain={'laplace':'analog','z':'digital'}.get(task)
        install_system_import(importer,window,self.load_system,None,domains=[fixed_domain] if fixed_domain else None)
        self.form.addRow(importer)
        self.domain=QComboBox()
        self.domain.addItem('Continua · s','analog')
        self.domain.addItem('Discreta · z','digital')
        self.form.addRow('Variable',self.domain)
        self.operation=QComboBox()
        self.operation.addItem('Evaluación en el plano complejo','evaluate')
        self.operation.addItem('Inversa numérica','inverse')
        self.form.addRow('Operación',self.operation)
        if task is not None:self.form.setRowVisible(self.operation,False)
        if fixed_domain is not None:
            self.domain.setCurrentIndex(self.domain.findData(fixed_domain))
            self.operation.setCurrentIndex(self.operation.findData('inverse'))
            self.form.setRowVisible(self.domain,False)
        self.formula=QLineEdit()
        self.form.addRow('Fórmula racional',self.formula)
        self.region=QComboBox()
        self.region.addItems(['Sin declarar','','',''])
        self.form.addRow('Región de convergencia (ROC)',self.region)
        self.region_coordinate=QLineEdit()
        self.form.addRow('Coordenada interior',self.region_coordinate)
        self.formal=QCheckBox('Evaluar fuera de la ROC')
        self.formal.setToolTip('Incluye el valor algebraico fuera de la región de convergencia cuando existe.')
        self.form.addRow(self.formal)
        self.real,self.imag=QLineEdit('1'),QLineEdit('0')
        self.form.addRow('Parte real de cada punto',self.real)
        self.form.addRow('Parte imaginaria de cada punto',self.imag)
        self.real.setToolTip('Ingresá una constante o una lista separada por comas. Se combina con la parte imaginaria por posición.')
        self.imag.setToolTip('Usá un solo valor para todos los puntos o una lista del mismo tamaño que la parte real.')
        interval=('0','15') if fixed_domain=='digital' else ('0.1','2')
        self.start,self.stop,self.count,self.radius=(QLineEdit(value) for value in (*interval,'16','1'))
        self.form.addRow('Primero',self.start)
        self.form.addRow('Último',self.stop)
        self.form.addRow('Cantidad de tiempos',self.count)
        self.form.addRow('Radio del contorno en z',self.radius)
        self.calculate_button=QPushButton('Calcular')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)
        self.state=ResultState([self.domain,self.operation,self.formula,self.region,self.region_coordinate,self.formal,
                                self.real,self.imag,self.start,self.stop,self.count,self.radius],self.calculate_button)
        self.form.addRow(self.state)
        self.report=ReportView()
        self.report.setPlainText({
            'laplace':'Cargá una X(s) racional causal y elegí los tiempos de evaluación, en segundos.',
            'z':'Cargá X(z), elegí su región de convergencia y un radio dentro de ella, e indicá los índices que querés calcular.',
        }.get(task,'Cargá una fórmula racional y las coordenadas de los puntos donde querés evaluarla.'))
        self.tabs=ActiveTabs()
        self.tabs.addTab(report_panel(self.report),'Informe')
        page=QWidget()
        chart=QVBoxLayout(page)
        self.canvas=FigureCanvasQTAgg(Figure(layout='constrained'))
        chart.addWidget(NavigationToolbar2QT(self.canvas,self))
        chart.addWidget(self.canvas)
        self.tabs.addTab(page,'Valores calculados')
        self.tabs.setTabVisible(1,False)
        output_layout=QVBoxLayout(outputs)
        self.workspace=ToolWorkspace(inputs,outputs,self,titles=('Transformada y dominio','Valores y convergencia'))
        self.reuse=QPushButton('Usar señal en…')
        self.reuse_menu=QMenu(self.reuse)
        self.reuse.setMenu(self.reuse_menu)
        self.reuse.hide()
        actions=ResultActionBar()
        actions.add_action(self.reuse,'reuse')
        output_layout.addWidget(actions)
        output_layout.addWidget(self.tabs)
        QVBoxLayout(self).addWidget(self.workspace)
        for selector in (self.operation,self.domain,self.region):
            selector.currentIndexChanged.connect(self.update_fields)
        self.update_fields()
        bind_operation_help(('transform_numeric',task or 0),self)

    def update_fields(self,*_):
        digital=self.domain.currentData()=='digital'
        inverse=self.operation.currentData()=='inverse'
        regions=(('Exterior a los polos','Interior a los polos','Contiene un círculo') if digital
                 else ('A la derecha de los polos','A la izquierda de los polos','Contiene una línea vertical'))
        for index,label in enumerate(regions,1):self.region.setItemText(index,label)
        self.form.labelForField(self.region_coordinate).setText('Radio interior' if digital else 'Parte real interior σ')
        self.form.labelForField(self.formula).setText('X(z)' if digital else 'X(s)')
        self.form.labelForField(self.start).setText('Primer índice' if digital else 'Primer tiempo (s)')
        self.form.labelForField(self.stop).setText('Último índice' if digital else 'Último tiempo (s)')
        self.start.setToolTip('Índice entero inicial.' if digital else 'Primer tiempo estrictamente positivo en segundos.')
        self.stop.setToolTip('Índice entero final incluido.' if digital else 'Último tiempo en segundos.')
        for field,visible in ((self.region_coordinate,self.region.currentIndex()==3),(self.formal,not inverse),
                              (self.real,not inverse),(self.imag,not inverse),(self.start,inverse),(self.stop,inverse),
                              (self.count,inverse and not digital),(self.radius,inverse and digital)):
            field.setProperty('calculationInput',visible)
            self.form.setRowVisible(field,visible)
        self.state.refresh()

    def load_system(self,system,key):
        from .phase_summary import transfer_formula

        self.domain.setCurrentIndex(0 if system.domain=='analog' else 1)
        expression=transfer_formula(system,digits=17)[0].text.split(' = ',1)[1]
        self.formula.setText(expression)
        region=system.roc or {}
        mode=region.get('mode')
        self.region.setCurrentIndex({None:0,'right':1,'left':2,'radius':3,'line':3}[mode])
        coordinate=region.get('radius',region.get('sigma'))
        self.region_coordinate.setText('' if coordinate is None else str(coordinate))
        self.loaded=(expression,system.domain,Transfer.from_document(system.to_document()),key)

    def request(self,digital):
        from .numeric_input import real_list

        if self.operation.currentData()=='evaluate':
            real,imag=real_list(self.real.text()),real_list(self.imag.text())
            if len(real)!=len(imag) and min(len(real),len(imag))!=1:
                raise ValueError('Las dos listas deben tener el mismo largo o una de ellas debe ser escalar.')
            points=np.asarray(real)+1j*np.asarray(imag)
            return TransformNumericRequest('evaluate',tuple(points),formal=self.formal.isChecked())
        if digital:
            start,stop=integer_field(self.start),integer_field(self.stop)
            if not 1<=stop-start+1<=MAX_Z_INDICES:
                raise ValueError('Indicá un intervalo creciente con hasta 4.096 índices enteros.')
            return TransformNumericRequest('inverse',tuple(range(start,stop+1)),radius=real_field(self.radius,minimum=0,strict=True))
        start,stop=real_field(self.start,minimum=0,strict=True),real_field(self.stop,minimum=0,strict=True)
        count=integer_field(self.count,minimum=1,maximum=MAX_LAPLACE_TIMES)
        if count>1 and stop<=start:
            raise ValueError('El último tiempo debe ser mayor que el primero.')
        return TransformNumericRequest('inverse',tuple(np.linspace(start,stop,count).tolist()))

    def calculate(self):
        try:
            domain=self.domain.currentData()
            digital=domain=='digital'
            source=self.formula.text().strip()
            if not source:raise ValueError('Ingresá o importá la fórmula racional.')
            request=self.request(digital)
            mode=(None,'right','left','radius' if digital else 'line')[self.region.currentIndex()]
            roc={'mode':mode} if mode else None
            if mode in ('line','radius'):
                roc['radius' if digital else 'sigma']=real_field(self.region_coordinate)
            roc=validate_roc(roc,domain)
            project=self.window.project
            draft=self.state.snapshot()
            route=getattr(self.window,'current_operation',None)
            tool={'title':route[0],'route':list(route)} if route else None
            loaded=self.loaded[2:] if self.loaded and self.loaded[:2]==(source,domain) else (None,None)

            def work():
                imported,key=loaded
                system=deepcopy(imported) if imported is not None else formula_system(source,domain,allow_advance=True)
                if imported is None or roc is None or any(imported.roc is None or imported.roc.get(k)!=v for k,v in roc.items()):
                    system.roc=roc
                return run_transform_numeric(system,request),key

            def accept(result):
                if self.window.project is not project:return
                execution,key=result
                receipt=store_transform_numeric(project,execution,source_id=key,tool=tool)
                journal=getattr(self.window,'_result_journal',None)
                if journal is not None:journal.reported(result,outputs_registered=True)
                self.state.accept(draft)
                self.report.setPlainText(execution.document['report'])
                if len(execution.result.values)<=32:
                    values=np.column_stack((execution.result.coordinates,execution.result.values))
                    if np.isfinite(values).all():
                        self.report.set_matrices(execution.document['report'],{'Primera columna: punto · segunda columna: valor':values})
                self.draw(execution)
                self.set_reuse(project,receipt['signal_id'],digital)
                self.workspace.show_results()

            self.window._run_operation('Calculando la transformada racional…',work,accept)
        except Exception as error:show_input_error(self,'Revisá la transformada y su dominio',error)

    def set_reuse(self,project,key,digital):
        from .workspaces import ROUTES

        self.reuse_menu.clear()
        self.reuse.setVisible(key is not None)
        if key is None:return
        for route in (ROUTES['basic','generate'],ROUTES['basic','dft'] if digital else ROUTES['fourier',1]):
            self.reuse_menu.addAction(route[0],lambda _=False,destination=route:
                                     self.window.send_signal(project.get(key),key,destination))

    def draw(self,execution):
        self.tabs.setTabVisible(1,True)
        result=execution.result
        inverse=execution.request.operation=='inverse'
        discrete=inverse and execution.system.domain=='digital'
        coordinates=result.coordinates if inverse else np.arange(1,len(result.values)+1)
        self.canvas.figure.clear()
        axes=self.canvas.figure.subplots(2,1,sharex=True)
        for axis,values,label in zip(axes,(result.values.real,result.values.imag),('Parte real','Parte imaginaria')):
            reliable=np.where(result.converged,values,np.nan) if inverse else values
            if inverse:
                plot_samples(axis,coordinates,reliable,discrete=discrete)
            else:
                axis.plot(coordinates,reliable,linestyle='none',marker='o',markersize=4)
            if inverse and not result.converged.all():
                bad=~result.converged
                axis.scatter(coordinates[bad],values[bad],marker='x',label='Fuera de tolerancia')
                axis.legend()
            axis.set_ylabel(label)
            axis.grid(alpha=.2)
        axes[-1].set_xlabel('Índice n' if discrete else 'Tiempo (s)' if inverse else 'Punto de la lista')
        self.canvas.draw_idle()
