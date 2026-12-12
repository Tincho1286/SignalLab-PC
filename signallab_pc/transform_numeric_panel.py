"""Desktop entry point for the shared rational-transform application."""

from copy import deepcopy

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QCheckBox,QComboBox,QFormLayout,QLineEdit,QMenu,QPushButton,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .filters import Transfer,validate_roc
from .jobs import checkpoint
from .numeric_input import integer_field,list_field,real_field
from .operation_guides import update_field_help
from .rational_input import formula_system
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .result_toolbar import ResultActionBar
from .signal_plot import plot_samples
from .system_import import install_system_import
from .tool_workspace import ToolWorkspace
from .scalar_expression import real_value
from .transform_numeric import MAX_LAPLACE_TIMES,MAX_Z_INDICES,MAX_Z_INDEX_MAGNITUDE
from .transform_numeric_application import MAX_PLANE_COORDINATES,TransformNumericRequest,run_transform_numeric,store_transform_numeric
from .validation import invalid,show_input_error


class TransformNumericPanel(QWidget):
    def __init__(self,window,task=None):
        super().__init__()
        self.window=window
        self.guide_route = ('transform_numeric', task or 0)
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
        self.formula.setPlaceholderText('Escribí o importá una fórmula racional')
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
        from .result_table import ResultTable
        self.values=ResultTable()
        self.values_tab=self.tabs.addTab(self.values,'Registro numérico')
        self.tabs.setTabVisible(self.values_tab,False)
        output_layout=QVBoxLayout(outputs)
        self.workspace=ToolWorkspace(inputs,outputs,self,titles=('Transformada y dominio','Valores y convergencia'))
        self.reuse=QPushButton('Usar señal en…')
        self.reuse_menu=QMenu(self.reuse)
        self.reuse.setMenu(self.reuse_menu)
        self.reuse.hide()
        self.cas=QPushButton('Enviar a CAS')
        self.cas.hide()
        self._result_key=None
        self.cas.clicked.connect(self.send_to_cas)
        actions=ResultActionBar()
        actions.add_action(self.reuse,'reuse')
        actions.add_action(self.cas,'cas')
        output_layout.addWidget(actions)
        output_layout.addWidget(self.tabs)
        QVBoxLayout(self).addWidget(self.workspace)
        for selector in (self.operation,self.domain,self.region):
            selector.currentIndexChanged.connect(self.update_fields)
        self.count.textChanged.connect(self.update_fields)
        self.update_fields()

    def update_fields(self,*_):
        digital=self.domain.currentData()=='digital'
        inverse=self.operation.currentData()=='inverse'
        regions=(('Exterior a los polos','Interior a los polos','Contiene un círculo') if digital
                 else ('A la derecha de los polos','A la izquierda de los polos','Contiene una línea vertical'))
        self.region.setItemText(0,'Suponer inversa causal' if inverse and not digital else 'Sin declarar')
        for index,label in enumerate(regions,1):self.region.setItemText(index,label)
        self.form.labelForField(self.region_coordinate).setText('Radio interior' if digital else 'Parte real interior σ')
        self.form.labelForField(self.formula).setText('X(z)' if digital else 'X(s)')
        self.formula.setToolTip('Usá una fracción de polinomios en '+('z. Se admiten potencias negativas de z.' if digital else 's, con coeficientes constantes.'))
        self.form.labelForField(self.start).setText('Primer índice' if digital else 'Primer tiempo (s)')
        self.form.labelForField(self.stop).setText('Último índice' if digital else 'Último tiempo (s)')
        self.start.setToolTip('Índice entero inicial.' if digital else 'Primer tiempo estrictamente positivo en segundos.')
        self.stop.setToolTip('Índice entero final incluido.' if digital else 'Último tiempo en segundos.')
        single_time=inverse and not digital and self.count.text().strip()=='1'
        for field,visible in ((self.region_coordinate,self.region.currentIndex()==3),(self.formal,not inverse),
                              (self.real,not inverse),(self.imag,not inverse),(self.start,inverse),(self.stop,inverse and not single_time),
                              (self.count,inverse and not digital),(self.radius,inverse and digital)):
            field.setProperty('calculationInput',visible)
            self.form.setRowVisible(field,visible)
        self.state.refresh()
        update_field_help(self.guide_route, self)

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
        if self.operation.currentData()=='evaluate':
            real=list_field(self.real,real_value,maximum=MAX_PLANE_COORDINATES)
            imag=list_field(self.imag,real_value,maximum=MAX_PLANE_COORDINATES)
            if len(real)!=len(imag) and min(len(real),len(imag))!=1:
                invalid(self.imag,f'contiene {len(imag)} valores para {len(real)} partes reales.',
                        f'Ingresá un valor común o {len(real)} valores, uno por punto.',value=self.imag.text())
            points=np.asarray(real)+1j*np.asarray(imag)
            return TransformNumericRequest('evaluate',tuple(points),formal=self.formal.isChecked())
        if digital:
            limits={'minimum':-MAX_Z_INDEX_MAGNITUDE,'maximum':MAX_Z_INDEX_MAGNITUDE}
            start,stop=integer_field(self.start,**limits),integer_field(self.stop,**limits)
            if not 1<=stop-start+1<=MAX_Z_INDICES:
                invalid(self.stop,'la secuencia de índices es decreciente o demasiado larga.',
                        f'Ingresá hasta {MAX_Z_INDICES} índices consecutivos desde {start}.',value=self.stop.text())
            return TransformNumericRequest('inverse',tuple(range(start,stop+1)),radius=real_field(self.radius,minimum=0,strict=True))
        start=real_field(self.start,minimum=0,strict=True)
        count=integer_field(self.count,minimum=1,maximum=MAX_LAPLACE_TIMES)
        if count==1:
            return TransformNumericRequest('inverse',(start,))
        stop=real_field(self.stop,minimum=start,strict=True)
        return TransformNumericRequest('inverse',tuple(np.linspace(start,stop,count).tolist()))

    def calculate(self):
        try:
            domain=self.domain.currentData()
            digital=domain=='digital'
            source=self.formula.text().strip()
            if not source:
                invalid(self.formula,'falta la fórmula racional.',f'Escribí X({"z" if digital else "s"}) o importá una función de transferencia.',value=source)
            request=self.request(digital)
            mode=(None,'right','left','radius' if digital else 'line')[self.region.currentIndex()]
            if request.operation=='inverse' and digital and mode is None:
                invalid(self.region,'falta elegir la región de convergencia.',
                        'Elegí exterior, interior o un anillo que contenga un círculo de radio indicado.')
            if request.operation=='inverse' and not digital and mode=='left':
                invalid(self.region,'la inversa numérica de Laplace admite una región causal.',
                        'Elegí Inversa algebraica si necesitás una región a la izquierda de los polos.')
            roc={'mode':mode} if mode else None
            if mode in ('line','radius'):
                roc['radius' if digital else 'sigma']=real_field(self.region_coordinate,minimum=0 if digital else None,strict=digital)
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
                self.values.set_signals((execution.signal,) if execution.signal is not None else ())
                self.tabs.setTabVisible(self.values_tab,execution.signal is not None)
                self.set_reuse(project,receipt['signal_id'])
                self.workspace.show_results()

            self.window._run_operation('Calculando la transformada racional…',work,accept)
        except Exception as error:show_input_error(self,'Revisá la transformada y su dominio',error)

    def set_reuse(self,project,key):
        self.reuse_menu.clear()
        self._result_key=key
        self.reuse.setVisible(key is not None)
        self.cas.setVisible(key is not None)
        if key is None:return
        from .toolbox import populate_signal_menu
        self._reuse_refs=populate_signal_menu(self.reuse_menu,self.window,project.get(key),key)

    def send_to_cas(self):
        if self._result_key is not None:
            from .cas_transfer import send_to_cas
            send_to_cas(self.window,self._result_key)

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
