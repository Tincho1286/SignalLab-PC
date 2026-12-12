"""Configure a discrete cascade without duplicating the realization editor."""

import math
from fractions import Fraction
import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Signal as QtSignal,QSize
from PySide6.QtWidgets import QComboBox,QDialog,QDialogButtonBox,QFormLayout,QHBoxLayout,QLabel,QLineEdit,QMenu,QPushButton,QScrollArea,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .multirate_simulation import MAX_CHANNELS,MAX_STAGES,MAX_STATES,MAX_COUNT,MAX_CLOCK_RATIO,CascadeRequest,ClockBridge,StageContract,run_cascade,store_cascade
from .numeric_input import integer_field,real_field,list_field
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .result_summary import number
from .result_toolbar import ResultActionBar
from .signal_plot import plot_samples
from .tool_workspace import ToolWorkspace
from .validation import clear_field,invalid,show_input_error


class StageModelDialog(QDialog):
    """Local model draft, using the same matrices and parser as state analysis."""
    def __init__(self,parent,model=None):
        super().__init__(parent);self.setWindowTitle('Definir modelo de la etapa');self.result_model=None
        from .matrix_editor import MatrixEditor
        from .state_space_panel import matrix_text
        from .window_fit import fit_window
        root=QVBoxLayout(self);body=QWidget();form=QFormLayout(body)
        self.name=QLineEdit(model.name if model is not None else 'Modelo discreto')
        self.period=QLineEdit(repr(model.dt) if model is not None else '1')
        form.addRow('Nombre',self.name);form.addRow('Período T (s)',self.period)
        note=QLabel('x[n+1] = A·x[n] + B·u[n]\ny[n] = C·x[n] + D·u[n]');note.setWordWrap(True);form.addRow(note)
        tabs=ActiveTabs();self.matrices={}
        for key,label,shape,default in (('A','Estado A',(MAX_STATES,MAX_STATES),'0'),('B','Entrada B',(MAX_STATES,MAX_CHANNELS),'1'),
                                        ('C','Salida C',(MAX_CHANNELS,MAX_STATES),'1'),('D','Paso directo D',(MAX_CHANNELS,MAX_CHANNELS),'0')):
            editor=MatrixEditor(default,maximum_rows=shape[0]);editor.columns.setMaximum(shape[1]);editor.setAccessibleName(label)
            if model is not None:
                values=getattr(model,key)
                if values.size:editor.setText(matrix_text(values))
                else:editor.replace_cells(*values.shape,{})
            self.matrices[key]=editor;tabs.addTab(editor,label)
        from .operation_guides import operation_guides
        guide, = operation_guides()['multirate_cascade', 0]
        guide.describe_controls({'model_name': self.name, 'model_period': self.period,
                                 **{'model_'+key: editor for key, editor in self.matrices.items()}})
        form.addRow(tabs);scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(body);root.addWidget(scroll,1)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Usar modelo');buttons.accepted.connect(self.confirm);buttons.rejected.connect(self.reject);root.addWidget(buttons)
        self.resize(640,520);fit_window(self,QSize(380,300))

    def confirm(self):
        try:
            from .state_space import StateModel
            from .state_space_panel import matrix
            values=[]
            for editor in self.matrices.values():
                try:values.append(matrix(editor.text()) if editor.model.rows and editor.model.columns else np.empty((editor.model.rows,editor.model.columns),complex))
                except ValueError as error:invalid(editor,str(error),'Revisá los coeficientes de la matriz.')
            period=real_field(self.period,minimum=0,strict=True)
            if not math.isfinite(1/period):invalid(self.period,'la frecuencia 1/T no es representable.',value=self.period.text())
            self.result_model=StateModel(*values,period,self.name.text().strip() or 'Modelo discreto')
            self.accept()
        except Exception as error:show_input_error(self,'Revisá el modelo de la etapa',error)


class CascadeSourceDialog(QDialog):
    """Create a local input with the explicitly displayed first-stage clock."""
    def __init__(self,parent,channel,period,unit):
        super().__init__(parent);self.setWindowTitle(f'Definir entrada u{channel+1}');self.result_signal=None;self.period=period;self.unit=unit
        from .toolbox import LocalInput
        from .window_fit import fit_window
        root=QVBoxLayout(self);label=QLabel(f'Fs = {number(1/period)} Hz · T = {number(period)} s · unidad: {unit}. El reloj se toma de la primera etapa.');label.setWordWrap(True);root.addWidget(label)
        self.source=LocalInput(f'Entrada u{channel+1}[n]','discrete')
        for button in self.source.entry_modes.buttons[2:]:button.hide()
        self.source.samples.setMaxLength(MAX_COUNT*96)
        self.source.entry_modes.select(1)
        self.source.samples.setText('1, 0, 0, 0')
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(self.source);root.addWidget(scroll,1)
        from .operation_guides import operation_guides
        guide, = operation_guides()['multirate_cascade', 0]
        guide.describe_controls({'source_'+name: field for name, field in self.source.guide_controls().items()
                                 if 'source_'+name in guide.fields})
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Usar entrada');buttons.accepted.connect(self.confirm);buttons.rejected.connect(self.reject);root.addWidget(buttons)
        self.resize(590,490);fit_window(self,QSize(360,290))

    def confirm(self):
        try:
            from .system_clock import CLOCK_MAPPING,validate_time_step
            if self.source.mode.currentIndex()==0:integer_field(self.source.count,minimum=1,maximum=MAX_COUNT)
            signal=self.source.read(register=False)
            if len(signal.values)>MAX_COUNT:invalid(self.source.count if self.source.mode.currentIndex()==0 else self.source.samples,f'la cascada admite hasta {MAX_COUNT} muestras por etapa.')
            start=signal.origin*self.period;validate_time_step(start,self.period,len(signal.values))
            self.result_signal=signal.copy_with(metadata={**signal.metadata,'sample_rate_hz':1/self.period,'time_start_s':start,'time_mapping':CLOCK_MAPPING,'amplitude_units':self.unit})
            self.accept()
        except Exception as error:show_input_error(self,'Revisá la entrada de la cascada',error)


class StageEditor(QWidget):
    changed=QtSignal()

    def __init__(self,window,index):
        super().__init__()
        self.window,self.model,self.key=window,None,None
        self.form=QFormLayout(self)
        self.model_button=QPushButton('Cargar modelo de Resultados…');self.model_button.clicked.connect(self.choose);self.model_button.setProperty('calculationInput',True)
        self.model_button.setAccessibleName('Modelo de etapa '+str(index+1))
        self.form.addRow(self.model_button)
        self.define_button=QPushButton('Definir o editar modelo aquí…');self.define_button.clicked.connect(self.define);self.form.addRow(self.define_button)
        self.info=QLabel('Definí A, B, C, D y T aquí, o reutilizá un modelo discreto guardado.')
        self.info.setWordWrap(True)
        self.form.addRow(self.info)
        self.input_units,self.output_units,self.initial=QLineEdit('1'),QLineEdit('1'),QLineEdit()
        for label,field in (('Unidades de las entradas',self.input_units),('Unidades de las salidas',self.output_units),('Estado inicial',self.initial)):
            self.form.addRow(label,field)
            field.textChanged.connect(lambda *_:self.changed.emit())
        self.input_units.setToolTip('Lista separada por comas, una unidad por canal. Usá 1 para canales adimensionales.')
        self.output_units.setToolTip('Debe coincidir con la entrada de la etapa siguiente. El puente conserva las unidades.')
        self.initial.setPlaceholderText('Vacío significa reposo')
        self.up,self.down=QLineEdit(),QLineEdit()
        for field in (self.up,self.down):field.setPlaceholderText('Automático');field.setToolTip('Dejá L y M vacíos para deducir su relación de los períodos de las etapas. Si escribís uno, completá ambos.')
        self.method=QComboBox()
        for label,key in (('Retención de la última muestra','hold'),('Interpolación lineal (offline)','linear'),('FIR polifásico antialias (offline)','polyphase')):
            self.method.addItem(label,key)
        if index:
            self.clock_hint=QLabel('Tasa nueva / tasa anterior = L/M.');self.clock_hint.setWordWrap(True);self.form.addRow(self.clock_hint)
            for label,field in (('Tasa respecto de la etapa anterior · L',self.up),('Tasa respecto de la etapa anterior · M',self.down),('Puente de reloj',self.method)):
                self.form.addRow(label,field)
            self.up.textChanged.connect(lambda *_:self.changed.emit())
            self.down.textChanged.connect(lambda *_:self.changed.emit())
            self.method.currentIndexChanged.connect(lambda *_:self.changed.emit())
        from .operation_guides import operation_guides
        guide, = operation_guides()['multirate_cascade', 0]
        for name, field in self.guide_controls().items():
            field.setToolTip(guide.fields[name])

    def guide_controls(self):
        return {'stage_'+name: getattr(self, name) for name in ('model_button','define_button','input_units',
                                                                'output_units','initial','up','down','method')}

    def choose(self):
        key=self.window.choose_record('state_space',domains=['discrete'])
        if key:self.set_model(self.window.project.get(key),key)

    def define(self):
        dialog=None
        try:
            dialog=StageModelDialog(self,self.model)
            if dialog.exec():
                old=self.model;model=dialog.result_model
                saved=(self.input_units.text(),self.output_units.text(),self.initial.text())
                self.set_model(model,None)
                if old is not None:
                    for field,value,size,prior in zip((self.input_units,self.output_units,self.initial),saved,(model.inputs,model.outputs,model.states),(old.inputs,old.outputs,old.states),strict=True):
                        if size==prior:field.setText(value)
        except Exception as error:show_input_error(self,'Revisá el modelo de la etapa',error)
        finally:
            if dialog is not None:dialog.deleteLater()

    def set_model(self,model,key):
        self.model,self.key=model,key
        clear_field(self.model_button)
        self.info.setText(f'{model.name} · T = {number(model.dt)} s · {model.inputs} entradas y {model.outputs} salidas.')
        self.input_units.setText(', '.join(['1']*min(model.inputs,MAX_CHANNELS)))
        self.output_units.setText(', '.join(['1']*min(model.outputs,MAX_CHANNELS)))
        self.initial.clear()
        self.changed.emit()

    def contract(self):
        initial=list_field(self.initial,allow_empty=True)
        for field,expected in ((self.input_units,self.model.inputs),(self.output_units,self.model.outputs)):
            units=[part.strip() for part in field.text().split(',')]
            if len(units)!=expected or not all(units):invalid(field,f'Ingresá {expected} unidad(es), una por canal. Usá 1 para un canal adimensional.',value=field.text())
        if initial and len(initial)!=self.model.states:invalid(self.initial,f'Ingresá {self.model.states} valores iniciales o dejá vacío para reposo.',value=self.initial.text())
        return StageContract(tuple(self.input_units.text().split(',')),tuple(self.output_units.text().split(',')),initial)

    def clock_ratio(self,previous):
        ratio=previous.dt/self.model.dt
        if not math.isfinite(ratio) or ratio<=0:raise ValueError('La razón de relojes excede el rango numérico.')
        fraction=Fraction(ratio).limit_denominator(MAX_CLOCK_RATIO)
        if not 1<=fraction.numerator<=MAX_CLOCK_RATIO or not math.isclose(float(fraction),ratio,rel_tol=1e-12):
            raise ValueError(f'La relación de relojes no se representa con L y M de hasta {MAX_CLOCK_RATIO}.')
        return fraction

    def describe_clock(self,previous):
        if not hasattr(self,'clock_hint'):return
        if previous is None or self.model is None:self.clock_hint.setText('Definí los dos períodos para deducir L/M.');return
        try:
            ratio=self.clock_ratio(previous)
            self.clock_hint.setText(f'Fs anterior = {number(1/previous.dt)} Hz · Fs nueva = {number(1/self.model.dt)} Hz. Relación L/M = {ratio.numerator}/{ratio.denominator}.')
        except ValueError as error:self.clock_hint.setText(str(error))

    def bridge(self,previous):
        if bool(self.up.text().strip())!=bool(self.down.text().strip()):invalid(self.down if self.up.text().strip() else self.up,'completá ambos factores, o dejá ambos vacíos para calcularlos automáticamente.')
        if self.up.text().strip():up,down=integer_field(self.up,minimum=1),integer_field(self.down,minimum=1)
        else:
            try:ratio=self.clock_ratio(previous)
            except ValueError as error:invalid(self.up,str(error),'Revisá los períodos de las dos etapas.')
            up,down=ratio.numerator,ratio.denominator
        if not math.isclose(up/down,previous.dt/self.model.dt,rel_tol=1e-12):
            invalid(self.up,'L/M no conecta los períodos físicos de las etapas.',f'Se requiere Fs nueva/Fs anterior = {number(previous.dt/self.model.dt)}. Corregí L/M o vaciá ambos campos.')
        return ClockBridge(up,down,self.method.currentData())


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
        self.source_picker.setAccessibleName('Señal de entrada')
        self.source_picker.setProperty('calculationInput',True)
        self.source_picker.clicked.connect(self.choose_source)
        self.define_source_button=QPushButton('Definir entrada aquí…');self.define_source_button.clicked.connect(self.define_source)
        self.source_info=QLabel()
        self.source_info.setWordWrap(True)
        controls.addWidget(self.channel)
        controls.addWidget(self.source_picker)
        controls.addWidget(self.define_source_button)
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
        self.reuse=QPushButton('Usar señal en…')
        self.reuse_menu=QMenu(self.reuse)
        self.reuse.setMenu(self.reuse_menu)
        self.reuse.hide()
        actions.add_action(self.reuse,'reuse')
        self.cas=QPushButton('Enviar a CAS');self.cas.hide();self.cas.clicked.connect(self.send_to_cas);actions.add_action(self.cas,'cas')
        layout.addWidget(actions)
        layout.addWidget(self.plot_choices)
        self.tabs=ActiveTabs()
        layout.addWidget(self.tabs,1)
        self.tabs.addTab(report_panel(self.report),'Informe')
        page=QWidget(outputs);chart=QVBoxLayout(page)
        self.canvas=FigureCanvasQTAgg(Figure(layout='constrained'))
        self.canvas._signallab_explicit_plot=True
        self.canvas._signallab_plot_label='Trayectoria'
        from .figure_representation import register_choices
        register_choices(self.canvas, ('Trayectoria', self.plot_choices))
        chart.addWidget(NavigationToolbar2QT(self.canvas,self))
        chart.addWidget(self.canvas)
        page.hide()
        self.workspace=ToolWorkspace(inputs,outputs,self,titles=('Etapas y relojes','Trayectorias'))
        QVBoxLayout(self).addWidget(self.workspace)
        self.editors.currentChanged.connect(self.refresh_stage_help)
        self.refresh_stage_help()

    def refresh_stage_help(self, *_):
        index = self.editors.currentIndex()
        self.help_fields = self.rows[index].guide_controls() if 0 <= index < len(self.rows) else {}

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
        self.define_source_button.setEnabled(count>0)
        for previous,row in zip(self.rows,self.rows[1:]):row.describe_clock(previous.model)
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

    def define_source(self):
        dialog=None
        try:
            channel=self.channel.currentData();row=self.rows[0]
            if channel is None or row.model is None:raise ValueError('Definí primero el modelo de la primera etapa.')
            contract=row.contract()
            dialog=CascadeSourceDialog(self,channel,row.model.dt,contract.input_units[channel])
            if dialog.exec():self.set_source(channel,dialog.result_signal,None)
        except Exception as error:show_input_error(self,'Revisá la entrada de la cascada',error)
        finally:
            if dialog is not None:dialog.deleteLater()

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
        self.restore_draft(models,sources,plan,*selection)

    def restore_draft(self,models,sources,plan,model_ids,source_ids):
        while len(self.rows)<len(models):self.append_stage()
        while len(self.rows)>len(models):self.pop_stage()
        self.sources.clear()
        for index,(row,model,contract,identifier) in enumerate(zip(self.rows,models,plan.stages,model_ids,strict=True)):
            row.set_model(model,identifier)
            row.input_units.setText(', '.join(contract.input_units));row.output_units.setText(', '.join(contract.output_units))
            row.initial.setText(', '.join(str(value).strip('()').replace('j','i') for value in contract.initial))
            if index:
                bridge=plan.bridges[index-1]
                row.up.setText(str(bridge.up));row.down.setText(str(bridge.down));row.method.setCurrentIndex(row.method.findData(bridge.method))
        for index,(value,identifier) in enumerate(zip(sources,source_ids,strict=True)):self.set_source(index,value,identifier)
        self.editors.setCurrentIndex(0)
        self.workspace.show_inputs()

    def load_example_form(self,form):
        from .state_space import StateModel
        from .model import Signal
        if set(form)!={'models','sources','plan'}:raise ValueError('La cascada de ejemplo requiere modelos, señales y plan.')
        plan=CascadeRequest.from_document(form['plan'])
        models=tuple(StateModel(**value) for value in form['models'])
        sources=tuple(Signal(**value) for value in form['sources'])
        if len(models)!=len(plan.stages) or not models or len(sources)!=models[0].inputs or any(model.dt is None for model in models):raise ValueError('El ejemplo no contiene modelos discretos y entradas compatibles.')
        self.restore_draft(models,sources,plan,[None]*len(models),[None]*len(sources))

    def set_source(self,channel,signal,key=None):
        self.sources[channel]=(signal,key)
        clear_field(self.source_picker)
        self.describe_source()
        self.textChanged.emit()

    def text(self):
        rows=[(id(row.model),row.key,row.input_units.text(),row.output_units.text(),row.initial.text(),row.up.text(),row.down.text(),row.method.currentData())
              for row in self.rows]
        return repr((rows,[(index,id(signal),key) for index,(signal,key) in self.sources.items()]))

    def calculate(self):
        if getattr(self.window,'_workers',()):return
        try:
            for index,row in enumerate(self.rows,1):
                if row.model is None:invalid(row.model_button,f'falta el modelo de la etapa {index}.','Definilo aquí o cargalo desde Resultados.')
            models=tuple(row.model for row in self.rows)
            if models[0].inputs>MAX_CHANNELS:raise ValueError('La primera etapa admite hasta ocho entradas.')
            for index in range(models[0].inputs):
                if index not in self.sources:
                    self.channel.setCurrentIndex(index);invalid(self.source_picker,f'falta la señal u{index+1}.','Definí una entrada por canal o cargala desde Resultados.')
            sources,source_keys=zip(*(self.sources[index] for index in range(models[0].inputs)))
            model_keys=tuple(row.key for row in self.rows)
            request=CascadeRequest(tuple(row.contract() for row in self.rows),tuple(row.bridge(previous.model) for previous,row in zip(self.rows,self.rows[1:])))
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
        self.reuse.show()
        self.cas.show()
        self.draw()

    def draw(self,*_):
        choice=self.plot_choices.currentData()
        if choice is None:return
        from .ui import SignalLabWindow
        signal,key=choice
        self.reuse_menu.clear()
        from .toolbox import populate_signal_menu
        self.reuse_menu_refs=populate_signal_menu(self.reuse_menu,self.window,signal,key)
        self.canvas.figure.clear()
        axes=self.canvas.figure.subplots(2 if np.any(signal.values.imag) else 1,squeeze=False)[:,0]
        for index,axis in enumerate(axes):
            values=signal.values.real if index==0 else signal.values.imag
            chosen=SignalLabWindow._plot_indices(values,budget=3000)
            plot_samples(axis,signal.axis[chosen],values[chosen],discrete=True,source=signal,component='real' if index==0 else 'imag',label=signal.name)
            axis.set_ylabel('Parte real' if index==0 else 'Parte imaginaria')
        axes[-1].set_xlabel('Índice n de la etapa')
        self.canvas.draw_idle()

    def send_to_cas(self):
        choice=self.plot_choices.currentData()
        if choice is not None:
            from .cas_transfer import send_to_cas
            send_to_cas(self.window,choice[1],value=choice[0])
