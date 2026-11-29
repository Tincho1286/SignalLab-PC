"""Configure a discrete cascade without duplicating the realization editor."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Signal as QtSignal
from PySide6.QtWidgets import QComboBox,QFormLayout,QHBoxLayout,QLabel,QLineEdit,QMenu,QPushButton,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .multirate_simulation import MAX_CHANNELS,MAX_STAGES,CascadeRequest,ClockBridge,StageContract,run_cascade,store_cascade
from .numeric_input import integer_field
from .plot_view import enlarge_plot
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .result_summary import number
from .result_toolbar import ResultActionBar
from .signal_plot import plot_samples
from .tool_workspace import ToolWorkspace
from .validation import show_input_error


class StageEditor(QWidget):
    changed=QtSignal()

    def __init__(self,window,index):
        super().__init__()
        self.window,self.model,self.key=window,None,None
        self.form=QFormLayout(self)
        load=QPushButton('Cargar modelo discreto…')
        load.clicked.connect(self.choose)
        self.form.addRow(load)
        self.info=QLabel('Elegí un modelo guardado en Resultados.')
        self.info.setWordWrap(True)
        self.form.addRow(self.info)
        self.input_units,self.output_units,self.initial=QLineEdit('1'),QLineEdit('1'),QLineEdit()
        for label,field in (('Unidades de las entradas',self.input_units),('Unidades de las salidas',self.output_units),('Estado inicial',self.initial)):
            self.form.addRow(label,field)
            field.textChanged.connect(lambda *_:self.changed.emit())
        self.input_units.setToolTip('Lista separada por comas, una unidad por canal. Usá 1 para canales adimensionales.')
        self.output_units.setToolTip('Debe coincidir con la entrada de la etapa siguiente. El puente conserva las unidades.')
        self.initial.setPlaceholderText('Vacío significa reposo')
        self.up,self.down=QLineEdit('1'),QLineEdit('1')
        self.method=QComboBox()
        for label,key in (('Retención de la última muestra','hold'),('Interpolación lineal (offline)','linear'),('FIR polifásico antialias (offline)','polyphase')):
            self.method.addItem(label,key)
        if index:
            for label,field in (('Tasa respecto de la etapa anterior · L',self.up),('Tasa respecto de la etapa anterior · M',self.down),('Puente de reloj',self.method)):
                self.form.addRow(label,field)
            self.up.textChanged.connect(lambda *_:self.changed.emit())
            self.down.textChanged.connect(lambda *_:self.changed.emit())
            self.method.currentIndexChanged.connect(lambda *_:self.changed.emit())

    def choose(self):
        key=self.window.choose_record('state_space',domains=['discrete'])
        if key:self.set_model(self.window.project.get(key),key)

    def set_model(self,model,key):
        self.model,self.key=model,key
        self.info.setText(f'{model.name} · T = {number(model.dt)} s · {model.inputs} entradas y {model.outputs} salidas.')
        self.input_units.setText(', '.join(['1']*min(model.inputs,MAX_CHANNELS)))
        self.output_units.setText(', '.join(['1']*min(model.outputs,MAX_CHANNELS)))
        self.initial.clear()
        self.changed.emit()

    def contract(self):
        from .systems_panel import parse_list

        initial=tuple(parse_list(self.initial.text(),allow_empty=True))
        return StageContract(tuple(self.input_units.text().split(',')),tuple(self.output_units.text().split(',')),initial)

    def bridge(self):
        return ClockBridge(integer_field(self.up,minimum=1),integer_field(self.down,minimum=1),self.method.currentData())


class CascadePanel(QWidget):
    textChanged=QtSignal()

    def __init__(self,window):
        super().__init__()
        self.window=window
        self.sources={}
        self.rows=[]
        inputs,outputs=QWidget(),QWidget()
        controls=QVBoxLayout(inputs)
        resume=QPushButton('Cargar una simulación de Resultados…')
        resume.clicked.connect(self.choose_run)
        controls.addWidget(resume)
        self.editors=ActiveTabs()
        controls.addWidget(self.editors)
        stage_actions=QHBoxLayout()
        self.add_stage=QPushButton('Agregar etapa')
        self.remove_stage=QPushButton('Quitar última')
        self.add_stage.clicked.connect(self.append_stage)
        self.remove_stage.clicked.connect(self.pop_stage)
        stage_actions.addWidget(self.add_stage)
        stage_actions.addWidget(self.remove_stage)
        controls.addLayout(stage_actions)
        self.channel=QComboBox()
        self.channel.setAccessibleName('Canal de entrada de la primera etapa')
        self.channel.currentIndexChanged.connect(self.describe_source)
        self.source_picker=QPushButton('Cargar señal de entrada…')
        self.source_picker.clicked.connect(self.choose_source)
        self.source_info=QLabel()
        self.source_info.setWordWrap(True)
        controls.addWidget(self.channel)
        controls.addWidget(self.source_picker)
        controls.addWidget(self.source_info)
        self.calculate_button=QPushButton('Simular cascada')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        controls.addWidget(self.calculate_button)
        self.state=ResultState([self],self.calculate_button)
        controls.addWidget(self.state)
        self.append_stage();self.append_stage()
        self.plot_choices=QComboBox()
        self.plot_choices.setAccessibleName('Trayectoria por etapa y canal')
        self.plot_choices.currentIndexChanged.connect(self.draw)
        self.plot_choices.hide()
        self.report=ReportView()
        self.report.setPlainText('Cargá los modelos discretos y las señales de entrada. L/M indica Fs nueva dividida por Fs anterior.')
        layout=QVBoxLayout(outputs)
        actions=ResultActionBar()
        self.plot_button=QPushButton('Abrir gráfico')
        self.plot_button.clicked.connect(lambda:enlarge_plot(self.canvas,self))
        self.plot_button.setEnabled(False)
        actions.add_action(self.plot_button,'graph')
        self.reuse=QPushButton('Usar señal en…')
        self.reuse_menu=QMenu(self.reuse)
        self.reuse.setMenu(self.reuse_menu)
        self.reuse.hide()
        actions.add_action(self.reuse,'reuse')
        layout.addWidget(actions)
        layout.addWidget(self.plot_choices)
        self.tabs=ActiveTabs()
        layout.addWidget(self.tabs,1)
        self.tabs.addTab(report_panel(self.report),'Informe')
        page=QWidget();chart=QVBoxLayout(page)
        self.canvas=FigureCanvasQTAgg(Figure(layout='constrained'))
        self.canvas._signallab_explicit_plot=True
        chart.addWidget(NavigationToolbar2QT(self.canvas,self))
        chart.addWidget(self.canvas)
        self.tabs.addTab(page,'Trayectoria')
        self.tabs.setTabVisible(1,False)
        self.workspace=ToolWorkspace(inputs,outputs,self,titles=('Etapas y relojes','Trayectorias'))
        QVBoxLayout(self).addWidget(self.workspace)

    def append_stage(self,*_):
        if len(self.rows)>=MAX_STAGES:return
        row=StageEditor(self.window,len(self.rows))
        self.rows.append(row)
        self.editors.addTab(row,f'Etapa {len(self.rows)}')
        row.changed.connect(self.changed)
        self.changed()

    def pop_stage(self,*_):
        if len(self.rows)<=2:return
        row=self.rows.pop()
        self.editors.removeTab(len(self.rows))
        row.deleteLater()
        self.changed()

    def set_model(self,model,key=None):
        if model.dt is None:raise ValueError('Cargá un modelo de estados discreto.')
        row=next((i for i,row in enumerate(self.rows) if row.model is None),self.editors.currentIndex())
        self.rows[row].set_model(model,key)
        self.editors.setCurrentIndex(row)

    def changed(self):
        self.add_stage.setEnabled(len(self.rows)<MAX_STAGES)
        self.remove_stage.setEnabled(len(self.rows)>2)
        first=self.rows[0].model
        count=min(MAX_CHANNELS,first.inputs) if first is not None else 0
        if count!=self.channel.count():
            self.channel.clear()
            for i in range(count):self.channel.addItem(f'Entrada u{i+1}',i)
        self.channel.setVisible(count>1)
        self.source_picker.setEnabled(count>0)
        self.describe_source()
        self.textChanged.emit()

    def describe_source(self,*_):
        source=self.sources.get(self.channel.currentData())
        self.source_info.setText(f'{source[0].name} · {len(source[0].values)} muestras · {source[0].metadata.get("sample_rate_hz","sin Fs")} Hz'
                                 if source else 'Cargá una secuencia con frecuencia de muestreo registrada por canal.')

    def choose_source(self):
        channel=self.channel.currentData()
        key=self.window.choose_record('signal',domains=['discrete'],data_kinds=('temporal',))
        if key:self.set_source(channel,self.window.project.get(key),key)

    def choose_run(self):
        key=self.window.choose_record('calculation')
        if not key:return
        try:self.load_run(key)
        except (TypeError,ValueError,KeyError) as error:show_input_error(self,'No se pudo cargar la cascada',error)

    def load_run(self,key):
        from .model import Signal
        from .state_space import StateModel

        project=self.window.project
        report=project.get(key)
        if not isinstance(report,dict) or report.get('kind')!='multirate-cascade':
            raise ValueError('Elegí un informe guardado por Simular cascada multitasa.')
        plan=CascadeRequest.from_document(report['request'])
        product=report['calculated_data']
        selection=[[row['result_id'] for row in product[family]] for family in ('models','sources')]
        models,sources=(tuple(project.get(identifier) for identifier in group) for group in selection)
        if (len(models)!=len(plan.stages) or len(sources)!=len(plan.stages[0].input_units)
                or not all(isinstance(model,StateModel) and model.dt is not None for model in models)
                or not all(isinstance(signal,Signal) and signal.domain=='discrete' for signal in sources)):
            raise ValueError('Los modelos o las señales guardadas no coinciden con el plan.')
        while len(self.rows)<len(models):self.append_stage()
        while len(self.rows)>len(models):self.pop_stage()
        self.sources.clear()
        for index,(row,model,contract,identifier) in enumerate(zip(self.rows,models,plan.stages,selection[0],strict=True)):
            row.set_model(model,identifier)
            row.input_units.setText(', '.join(contract.input_units));row.output_units.setText(', '.join(contract.output_units))
            row.initial.setText(', '.join(str(value).strip('()').replace('j','i') for value in contract.initial))
            if index:
                bridge=plan.bridges[index-1]
                row.up.setText(str(bridge.up));row.down.setText(str(bridge.down));row.method.setCurrentIndex(row.method.findData(bridge.method))
        for index,(value,identifier) in enumerate(zip(sources,selection[1],strict=True)):self.set_source(index,value,identifier)
        self.editors.setCurrentIndex(0)
        self.workspace.show_inputs()

    def set_source(self,channel,signal,key=None):
        self.sources[channel]=(signal,key)
        self.describe_source()
        self.textChanged.emit()

    def text(self):
        rows=[(id(row.model),row.key,row.input_units.text(),row.output_units.text(),row.initial.text(),row.up.text(),row.down.text(),row.method.currentData())
              for row in self.rows]
        return repr((rows,[(index,id(signal),key) for index,(signal,key) in self.sources.items()]))

    def calculate(self):
        if getattr(self.window,'_workers',()):return
        try:
            if any(row.model is None for row in self.rows):raise ValueError('Cargá un modelo discreto para cada etapa.')
            models=tuple(row.model for row in self.rows)
            if models[0].inputs>MAX_CHANNELS:raise ValueError('La primera etapa admite hasta ocho entradas.')
            if any(index not in self.sources for index in range(models[0].inputs)):
                raise ValueError('Cargá una señal por canal del primer modelo.')
            sources,source_keys=zip(*(self.sources[index] for index in range(models[0].inputs)))
            model_keys=tuple(row.key for row in self.rows)
            request=CascadeRequest(tuple(row.contract() for row in self.rows),tuple(row.bridge() for row in self.rows[1:]))
            draft=self.state.snapshot()
            project=self.window.project

            def accept(execution):
                if self.window.project is not project:return
                journal=getattr(self.window,'_result_journal',None)
                receipt=store_cascade(project,execution,model_ids=model_keys,source_ids=source_keys,tool=journal.origin if journal is not None else None)
                if journal is not None:journal.reported(execution,outputs_registered=True)
                self.present(execution,receipt)
                self.state.accept(draft)
                self.workspace.show_results()

            self.window._run_operation('Simulando etapas con sus relojes…',lambda:run_cascade(models,sources,request),accept)
        except Exception as error:show_input_error(self,'Revisá los modelos y sus relojes',error)

    def present(self,execution,receipt):
        self.plot_choices.blockSignals(True)
        self.plot_choices.clear()
        for stage,records in zip(execution.stages,receipt['stages'],strict=True):
            for family in ('outputs','states','inputs'):
                for signal,record in zip(getattr(stage,family),records[family],strict=True):
                    self.plot_choices.addItem(signal.name,(signal,record['result_id']))
        self.report.setPlainText(execution.diagnostic())
        self.plot_choices.blockSignals(False)
        self.plot_choices.show()
        self.tabs.setTabVisible(1,True)
        self.plot_button.setEnabled(True)
        self.reuse.show()
        self.draw()

    def draw(self,*_):
        choice=self.plot_choices.currentData()
        if choice is None:return
        from .ui import SignalLabWindow
        from .workspaces import ROUTES

        signal,key=choice
        self.reuse_menu.clear()
        for route in (ROUTES['signal_editor',0],ROUTES['basic','dft']):
            self.reuse_menu.addAction(route[0],lambda _=False,destination=route:self.window.send_signal(signal,key,destination))
        self.canvas.figure.clear()
        axes=self.canvas.figure.subplots(2 if np.any(signal.values.imag) else 1,squeeze=False)[:,0]
        for index,axis in enumerate(axes):
            values=signal.values.real if index==0 else signal.values.imag
            chosen=SignalLabWindow._plot_indices(values,budget=3000)
            plot_samples(axis,signal.axis[chosen],values[chosen],discrete=True)
            axis.set_ylabel('Parte real' if index==0 else 'Parte imaginaria')
        axes[-1].set_xlabel('Índice n de la etapa')
        self.canvas.draw_idle()
