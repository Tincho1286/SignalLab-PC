from .validation import show_input_error
from .pole_zero_marks import draw_root_markers
from .numeric_input import real_field,integer_field
from .signal_plot import plot_samples
from .report_view import ReportView,report_panel
from .matrix_editor import MatrixEditor
from .tool_guide import ToolGuide
"""Herramientas MIMO conectadas al proyecto y a las transferencias existentes."""
import json
from pathlib import Path
import numpy as np
from PySide6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QFormLayout,QLineEdit,QComboBox,QPushButton,QLabel,QPlainTextEdit,QScrollArea,QMessageBox,QToolButton,QTabWidget,QFileDialog,QCheckBox
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from .state_space import StateModel
from .model import Signal
from .state_simulation_inputs import StateInputSources
from .result_state import ResultState
from .result_summary import Summary,Section,Formula,number,transfer_summary
from .state_result_actions import StateModelResultActions,install_model_import
from .state_application import StateRequest,run_state,store_state
from .resources import ensure_working_set


def matrix(text):
    text=text.strip()
    if not text:return np.empty((0,0),complex)
    from .systems_panel import parse_list
    rows=[parse_list(row.strip()) for row in text.split(';')]
    if not rows or any(len(row)!=len(rows[0]) for row in rows):raise ValueError('Todas las filas de una matriz deben tener igual cantidad de columnas.')
    ensure_working_set(len(rows)*len(rows[0]),live_arrays=4)
    return np.asarray(rows,dtype=complex)


def matrix_text(value):
    def cell(value):
        z=complex(value)
        return repr(z.real) if not z.imag else str(z).strip('()').replace('j','i')
    return '; '.join(', '.join(cell(z) for z in row) for row in value)

class StateSpacePanel(QWidget):
    def __init__(self,window,action):
        super().__init__();self.window=window;self.action=action;self.model_parent=None;self.last_simulation=None
        root=QHBoxLayout(self);controls=QWidget();form=QFormLayout(controls);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        purpose={'analysis':'Ingresá las matrices A, B, C y D de un sistema. Este análisis indica si sus estados se pueden controlar desde las entradas, observar desde las salidas y si el sistema es estable.','simulation':'Ingresá un modelo A, B, C, D y la entrada aplicada para obtener sus estados y salidas en el tiempo.','frequency':'Ingresá un modelo A, B, C, D para ver cómo responde cada salida a cada entrada según la frecuencia.','discretize':'Convertí un modelo continuo A, B, C, D a un modelo discreto usando un periodo de muestreo.','transfer':'Obtené la función de transferencia entre una entrada y una salida del modelo A, B, C, D.'}
        form.addRow(ToolGuide(purpose[action],('Entradas u','A, B, C, D','Salidas y')))
        labels={'analysis':'Analizar modelo','simulation':'Simular sistema','frequency':'Calcular respuesta','discretize':'Discretizar modelo','transfer':'Obtener transferencia'}
        self.calculate_button=QPushButton(labels[action]);self.calculate_button.setObjectName('primary');self.calculate_button.clicked.connect(self.calculate);form.addRow(self.calculate_button)
        reuse=QToolButton();reuse.setText('Cargar modelo o sistema…');reuse.setCheckable(True);form.addRow(reuse)
        reusable=QWidget();reuse_layout=QVBoxLayout(reusable);reuse_layout.setContentsMargins(0,0,0,0)
        for title,callback in [('Copiar matrices de un modelo…',self.choose_model),('Obtener matrices desde una transferencia…',self.choose_transfer)]:
            button=QPushButton(title);button.clicked.connect(callback);reuse_layout.addWidget(button)
            if callback==self.choose_model:self.model_import=install_model_import(button,window,self.receive_model,self.choose_model,continuous_only=action=='discretize')
            if callback==self.choose_transfer:
                from .system_import import install_system_import
                self.transfer_import=install_system_import(button,window,self.receive_transfer,self.choose_transfer,domains=['analog'] if action=='discretize' else None,allow_advance=False)
        form.addRow(reusable);reusable.hide();reuse.toggled.connect(reusable.setVisible)
        self.domain=QComboBox();self.domain.addItems(['Continuo: dx/dt = Ax + Bu','Discreto: x[n+1] = Ax[n] + Bu[n]']);form.addRow('Dominio',self.domain)
        if action=='discretize':self.domain.setEnabled(False)
        self.step=QLineEdit('0.01');form.addRow('Periodo T (s)',self.step);self.form=form
        note=QLabel('Editá cada matriz en su tabla. A: estados × estados; B: estados × entradas; C: salidas × estados; D: salidas × entradas. Salida: y = Cx + Du.');note.setWordWrap(True);form.addRow(note)
        self.fields={}
        matrices=QTabWidget()
        for label,value in [('A','-1, 0; 0, -2'),('B','1; 1'),('C','1, 0; 0, 1'),('D','0; 0')]:
            self.fields[label]=MatrixEditor(value);matrices.addTab(self.fields[label],label+' · '+{'A':'Estados','B':'Entradas','C':'Salidas','D':'Paso directo'}[label])
        if action!='transfer':form.addRow(matrices)
        self.count=QLineEdit('501');self.initial=QLineEdit('0, 0');self.inputs=None
        if action=='simulation':
            self.inputs=StateInputSources(window);form.addRow(self.inputs)
            form.addRow('Estado inicial en el primer instante / índice',self.initial)
            self.input_hold=QComboBox()
            self.input_hold.addItem('Constante entre muestras (ZOH)','hold')
            self.input_hold.addItem('Lineal entre muestras (FOH)','linear')
            form.addRow('Entre muestras',self.input_hold)
            self.decompose=QCheckBox('Separar estado cero y entrada cero');form.addRow(self.decompose)
            self.initial.setToolTip('Un valor por estado, separado por coma; vacío usa ceros. Se admiten pi, 10^(-3), fracciones y complejos. Es el estado al inicio del registro, no necesariamente en cero.')
            self.simulation_note=QLabel('');self.simulation_note.setWordWrap(True);form.addRow(self.simulation_note)
        self.w0=QLineEdit('0');self.w1=QLineEdit('10');self._frequency_domain=None;self._frequency_ranges={False:('0','10'),True:('0','pi')}
        if action=='frequency':
            form.addRow('Ω inicial (rad/s)',self.w0);form.addRow('Ω final (rad/s)',self.w1);form.addRow('Puntos',self.count)
            self.frequency_note=QLabel();self.frequency_note.setWordWrap(True);form.addRow(self.frequency_note)
        from .state_space import DISCRETIZATION_METHODS
        self.method=QComboBox()
        for method, label in DISCRETIZATION_METHODS.items():self.method.addItem(label,method)
        if action=='discretize':form.addRow('Método',self.method)
        self.input_channel=QLineEdit('1');self.output_channel=QLineEdit('1')
        if action=='transfer':
            form.addRow('Canal de entrada (desde 1)',self.input_channel);form.addRow('Canal de salida (desde 1)',self.output_channel);form.addRow(matrices)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);scroll.setMinimumWidth(330);root.addWidget(scroll,1)
        right=QWidget();layout=QVBoxLayout(right);root.addWidget(right,2)
        from .active_stack import ActiveTabs
        self.result_tabs=ActiveTabs();self.result_tabs.setUsesScrollButtons(True);layout.addWidget(self.result_tabs)
        self.report=ReportView();self.report.setReadOnly(True);self.result_tabs.addTab(report_panel(self.report),'Informe')
        plot=QWidget();plot_layout=QVBoxLayout(plot);self.result_tabs.addTab(plot,'Gráfico');self.result_tabs.setTabVisible(1,action not in ('discretize','transfer'))
        self.plot_data=None
        self.plot_mode=QComboBox();self.plot_mode.addItems(['Módulo y fase','Parte real e imaginaria'])
        self.plot_channel=QComboBox();self.plot_channel.setProperty('sessionTransient',True);self.plot_channel.setAccessibleName('Canal que se muestra')
        self.export_plot=QPushButton('Exportar todos los canales CSV…');self.export_plot.setEnabled(False);self.export_plot.clicked.connect(self.export_channels)
        self.export_plot.setProperty('resultExport',True)
        from .figure_controls import WrappedControls
        plot_controls=QWidget();plot_bar=WrappedControls(plot_controls);policy=plot_controls.sizePolicy();policy.setHeightForWidth(True);plot_controls.setSizePolicy(policy)
        if action in ('simulation','frequency'):
            for widget in (self.plot_mode,self.plot_channel,self.export_plot):plot_bar.addWidget(widget)
            plot_layout.addWidget(plot_controls)
        self.plot_mode.currentIndexChanged.connect(self.redraw_channels);self.plot_channel.currentIndexChanged.connect(self.redraw_channels)
        if self.action=='simulation':self.plot_channel.currentIndexChanged.connect(self.show_simulation_formula)
        self.figure=Figure(figsize=(7,4));self.canvas=FigureCanvasQTAgg(self.figure);self.canvas.setMinimumHeight(260);plot_layout.addWidget(NavigationToolbar2QT(self.canvas,self));plot_layout.addWidget(self.canvas,1)
        if action in ('simulation','frequency'):self.canvas._signallab_plot_controls=plot_controls
        if action=='frequency':
            singular=QWidget();singular_layout=QVBoxLayout(singular)
            self.singular_canvas=FigureCanvasQTAgg(Figure(figsize=(7,4)))
            singular_layout.addWidget(NavigationToolbar2QT(self.singular_canvas,self))
            singular_layout.addWidget(self.singular_canvas,1)
            self.singular_index=self.result_tabs.addTab(singular,'Valores singulares')
            self.result_tabs.setTabVisible(self.singular_index,False)
        self.model_actions=None;self.system_actions=None
        if action=='transfer':
            from .system_result_actions import SystemResultActions
            self.system_actions=SystemResultActions(window);layout.addWidget(self.system_actions)
        else:
            self.model_actions=StateModelResultActions(window,action);layout.insertWidget(0,self.model_actions)
        if action=='simulation':
            from PySide6.QtWidgets import QMenu
            from .result_toolbar import ResultActionBar
            self.signal_actions=ResultActionBar();self.signal_actions.setProperty('resultCaption','Salida simulada');layout.insertWidget(1,self.signal_actions);bar=self.signal_actions.layout()
            self.reuse_signal=QPushButton('Usar señal en…');self.reuse_signal.setProperty('actionRole','reuse')
            self.signal_menu=QMenu(self.reuse_signal);self.reuse_signal.setMenu(self.signal_menu)
            self.signal_menu.aboutToShow.connect(self.prepare_signal_reuse);bar.addWidget(self.reuse_signal)
            self.cas_signal=QPushButton('Enviar salida a CAS');self.cas_signal.setProperty('actionRole','cas')
            self.cas_signal.clicked.connect(self.send_signal_to_cas);bar.addWidget(self.cas_signal);bar.addStretch()
            self.reuse_signal.setEnabled(False);self.cas_signal.setEnabled(False)
            from .state_simulation_results import StateSimulationResults
            self.simulation_results=StateSimulationResults(self,plot_bar)
        if action=='analysis':
            from .state_control_panel import StateControlPanel
            from .state_studies_panel import StateDiagnostics,StateStudy
            self.diagnostics=StateDiagnostics();self.result_tabs.addTab(self.diagnostics,'Controlabilidad / observabilidad')
            self.coordinate_study=StateStudy(window,'coordinates');self.result_tabs.addTab(self.coordinate_study,'Coordenadas')
            self.equilibrium_study=StateStudy(window,'equilibrium');self.result_tabs.addTab(self.equilibrium_study,'Equilibrio')
            self.control_design=StateControlPanel(window);self.result_tabs.addTab(self.control_design,'Control y observación')
        self.report.setPlainText('Completá el modelo y presioná '+labels[action]+'. Los resultados se guardan en la biblioteca.')
        empty=self.figure.add_subplot(111);empty.set_axis_off();empty.text(.5,.5,'El resultado aparecerá aquí',ha='center',va='center',color='#91a0b5',transform=empty.transAxes)
        tracked=[self.domain,self.step,*self.fields.values()]
        if action=='simulation':tracked.extend([self.inputs,self.initial,self.input_hold,self.decompose])
        elif action=='frequency':tracked.extend([self.w0,self.w1,self.count])
        elif action=='discretize':tracked.append(self.method)
        elif action=='transfer':tracked.extend([self.input_channel,self.output_channel])
        self.result_state=ResultState(tracked,self.calculate_button);form.insertRow(1,self.result_state)
        self.domain.currentIndexChanged.connect(self.configure_domain)
        if self.inputs is not None:
            for field in self.fields.values():field.model.modelReset.connect(self.configure_inputs)
            self.input_hold.currentIndexChanged.connect(self.configure_simulation_hold)
        self.configure_domain()
    def configure_inputs(self,*_):
        if self.inputs is not None:
            count=(self.fields['B'] if self.fields['A'].rows.value() else self.fields['D']).columns.value()
            self.inputs.configure(count,self.domain.currentIndex()==1)
    def configure_domain(self,*_):
        discrete=self.domain.currentIndex()==1
        self.form.setRowVisible(self.step,discrete or self.action=='discretize')
        if self.inputs is not None:
            self.configure_inputs()
            self.configure_simulation_hold()
        if self.action=='frequency':
            if self._frequency_domain is not None:self._frequency_ranges[self._frequency_domain]=(self.w0.text(),self.w1.text())
            self._frequency_domain=discrete;start,stop=self._frequency_ranges[discrete];self.w0.setText(start);self.w1.setText(stop)
            for title,field in [('inicial',self.w0),('final',self.w1)]:self.form.labelForField(field).setText(('ω' if discrete else 'Ω')+' '+title+(' (rad/muestra)' if discrete else ' (rad/s)'))
            self.frequency_note.setText('Se evalúa z=exp(iω), con ω en rad/muestra. El período T corresponde al modelo; no cambia el significado del eje.' if discrete else 'Se evalúa s=iΩ, con Ω en rad/s.')
    def configure_simulation_hold(self,*_):
        discrete=self.domain.currentIndex()==1
        self.form.setRowVisible(self.input_hold,not discrete)
        self.input_hold.setProperty('calculationInput',not discrete)
        if discrete:
            text='La entrada se evalúa en índices enteros n. El período T fija el reloj físico.'
        elif self.input_hold.currentData()=='linear':
            text='FOH interpola linealmente la entrada entre sus muestras. El estado calculado conserva las coordenadas del modelo continuo.'
        else:
            text='ZOH mantiene constante la entrada entre muestras. El estado se propaga con la exponencial matricial.'
        self.simulation_note.setText(text+' El estado inicial corresponde al principio del registro.')
    def run(self,label,job,accept):
        snapshot=self.result_state.snapshot()
        def accepted(value):
            accept(value);self.result_state.accept(snapshot)
        self.window._run_operation(label,job,accepted)
    def set_model(self,model,key=None):
        for name,field in self.fields.items():field.setText(matrix_text(getattr(model,name)))
        self.domain.setCurrentIndex(0 if model.dt is None else 1)
        if model.dt is not None:self.step.setText(str(model.dt))
        self.initial.setText(', '.join('0' for _ in range(model.states)));self.model_parent=key;self._model_name=model.name
    def read_model(self):
        data={name:matrix(field.text()) for name,field in self.fields.items()}
        if data['A'].size==0:
            if data['D'].size==0:raise ValueError('Un modelo estático necesita la matriz D.')
            if data['B'].size or data['C'].size:raise ValueError('Sin estados, B y C deben quedar vacías.')
            data['B']=np.empty((0,data['D'].shape[1]));data['C']=np.empty((data['D'].shape[0],0))
        return StateModel(**data,dt=None if self.domain.currentIndex()==0 else real_field(self.step),name=getattr(self,'_model_name','Sistema de estados'))
    def receive_model(self,model,key=None):
        if self.action=='discretize' and model.dt is not None:raise ValueError('Discretizar requiere un modelo continuo. El modelo de archivo es discreto.')
        if key is None:key=self.window.publish(model,operation='Modelo de estados cargado desde archivo')
        self.set_model(model,key)
    def choose_model(self):
        key=self.window.choose_record('state_space',domains=['continuous'] if self.action=='discretize' else None)
        if key:self.set_model(self.window.project.get(key),key)
    def choose_transfer(self):
        key=self.window.choose_record('system',domains=['analog'] if self.action=='discretize' else None)
        if not key:return
        self.receive_transfer(self.window.project.get(key),key)
    def receive_transfer(self,system,key=None):
        try:
            dt=(system.sample_period_s if system.sample_period_s is not None else real_field(self.step)) if system.domain=='digital' else None
            def accept(model):
                model_id=self.window.publish(model,operation='Transferencia a espacio de estados',parents=[key] if key else []);self.set_model(model,model_id)
            self.window._run_operation('Convirtiendo transferencia…',lambda:StateModel.from_transfer(system,dt),accept)
        except Exception as exc:QMessageBox.warning(self,'No se pudo convertir',str(exc))
    def calculate(self):
        try:
            model=self.read_model();step=real_field(self.step) if self.action=='discretize' else model.dt
            if self.action=='discretize' and (not np.isfinite(step) or step<=0):raise ValueError('El periodo debe ser positivo y finito.')
            source_parent=self.model_parent
            if self.action not in ('analysis','discretize','simulation'):
                model_id=self.window.publish(model,operation='Modelo de entrada: '+self.action,parents=[source_parent] if source_parent else [])
            def publish_execution(execution):
                journal=getattr(self.window,'_result_journal',None)
                receipt=store_state(self.window.project,execution,source_parent=source_parent,
                                    tool=journal.origin if journal is not None else None)
                register=getattr(self.window,'register_publication',None)
                if register is not None:
                    register(receipt['model_id'],execution.model)
                    if self.action=='discretize':register(receipt['result_id'],execution.result)
                if journal is not None:journal.reported(execution,outputs_registered=True)
                return receipt
            if self.action=='analysis':
                def accept(execution):
                    receipt=publish_execution(execution);model_id=receipt['model_id'];data_id=receipt['result_id']
                    data=execution.result
                    self.diagnostics.set_result(data['diagnostics']);self.coordinate_study.set_model(model,model_id);self.equilibrium_study.set_model(model,model_id)
                    self.control_design.set_model(model,model_id)
                    explanation=(['El modelo no tiene estados dinámicos.'] if model.states==0 else [
                        'El modelo es controlable.' if data['controllability_rank']==model.states else 'Hay estados que no se pueden alcanzar mediante las entradas.',
                        'El modelo es observable.' if data['observability_rank']==model.states else 'Hay estados que no se pueden distinguir mediante las salidas.'])
                    status={True:'Sí',False:'No',None:'Indeterminado con esta precisión'}
                    modal=[('Estabilizable',status[data['stabilizable']]),('Detectable',status[data['detectable']])]
                    explanation.append('La estabilizabilidad y la detectabilidad consideran los modos que no decaen. Se usa el criterio PBH con una tolerancia de rango numérica.')
                    if data.get('modal_notice'):explanation.append(data['modal_notice'])
                    self.report.set_readable(Summary('Estructura y estabilidad del modelo',[
                        Section('Modelo',rows=[('Nombre',model.name),('Dominio','Continuo' if model.dt is None else 'Discreto · T='+number(model.dt)+' s'),('Estados / entradas / salidas',f'{model.states} / {model.inputs} / {model.outputs}')]),
                        Section('Resultados',rows=[('Controlabilidad (rango / estados)',str(data['controllability_rank'])+' / '+str(model.states)),('Observabilidad (rango / estados)',str(data['observability_rank'])+' / '+str(model.states)),('Estabilidad interna',data['stability']),*modal],paragraphs=explanation)]))
                    self.model_actions.set_result(model,model_id)
                    self.window.publish({'report':self.report.toPlainText(),'calculated_data':{'result_id':data_id}},title='Estructura y estabilidad del modelo',operation='Informe de estados',parents=[model_id,data_id])
                    self.figure.clear();axis=self.figure.add_subplot(111);poles=[complex(*v) for v in data['poles']];draw_root_markers(axis,poles=poles);axis.legend() if poles else None
                    if model.states and not poles:axis.text(.5,.5,'Autovalores no disponibles con esta precisión',ha='center',transform=axis.transAxes)
                    if model.dt is not None:
                        angle=np.linspace(0,2*np.pi,361);axis.plot(np.cos(angle),np.sin(angle),':',alpha=.5)
                    axis.axvline(0,color='#667b97');axis.axhline(0,color='#667b97');axis.set_aspect('equal',adjustable='datalim');axis.set_xlabel('Real');axis.set_ylabel('Imaginaria');axis.grid(alpha=.2);self.figure.tight_layout();self.canvas.draw_idle()
                self.run('Analizando estados…',lambda:run_state(model,StateRequest('analysis')),accept)
            elif self.action=='simulation':self.simulate(model,source_parent)
            elif self.action=='frequency':self.frequency(model,model_id)
            elif self.action=='discretize':
                method=self.method.currentData()
                method_title=self.method.currentText()
                request=StateRequest('discretize',step,method)
                def accept(execution):
                    receipt=publish_execution(execution);discrete=execution.result
                    self.model_actions.set_result(discrete,receipt['result_id'])
                    coordinates=('\n\nFOH supone que u varía linealmente entre muestras. El estado discreto incorpora el aporte de la entrada del extremo siguiente. Consultá la ayuda antes de comparar estados iniciales.' if method=='foh' and model.states else '')
                    self.report.set_matrices(f'Modelo discreto {discrete.name}\n\nPeríodo T: {discrete.dt} s\nMétodo: {method_title}\n\nx[n+1] = A x[n] + B u[n]\ny[n] = C x[n] + D u[n]'+coordinates,{name:getattr(discrete,name) for name in ('A','B','C','D')});self.result_tabs.setCurrentIndex(0)
                self.run('Discretizando modelo…',lambda:run_state(model,request),accept)
            else:
                input_index=integer_field(self.input_channel)-1;output_index=integer_field(self.output_channel)-1
                def accept(system):
                    key=self.window.publish(system,operation='Canal de estados a transferencia',parents=[model_id]);self.system_actions.set_result(system,key)
                    summary=transfer_summary(system);rows=[('Canal',f'u{input_index+1} → y{output_index+1}'),('Estados del modelo',str(model.states))]
                    if model.dt is not None:rows.append(('Periodo T del modelo (s)',number(model.dt)))
                    summary.sections.insert(0,summary.sections.pop(1))
                    summary.sections.insert(1,Section('Canal calculado',rows=[*rows,('Estado inicial','Nulo')]))
                    self.report.set_readable(summary);self.result_tabs.setCurrentIndex(0)
                self.run('Obteniendo transferencia…',lambda:model.to_transfer(input_index,output_index),accept)
        except Exception as exc:show_input_error(self,'Revisá el modelo',exc)
    def simulate(self,model,model_parent):
        from .state_simulation import SimulationRequest,run_state_simulation,store_state_simulation
        self.inputs.configure(model.inputs,model.dt is not None)
        fields=[self.inputs.field(index) for index in range(model.inputs)]
        sources=[field.read(register=False) for field in fields]
        registrations=[field.input_registration(source) for field,source in zip(fields,sources,strict=True)]
        versions=[(field.entry_modes.view,getattr(field,'source_revision',0)) for field in fields]
        from .systems_panel import parse_list
        initial=() if not self.initial.text().strip() else tuple(parse_list(self.initial.text()))
        interpolation='hold' if model.dt is not None else self.input_hold.currentData()
        request=SimulationRequest(initial,interpolation,self.decompose.isChecked())
        project=self.window.project
        def accept(execution):
            journal=getattr(self.window,'_result_journal',None)
            if journal is not None:journal.reported(execution,outputs_registered=True)
            if self.window.project is not project:return
            receipt=store_state_simulation(project,execution,model_parent=model_parent,
                                           source_ids=[row[0] for row in registrations],
                                           source_parents=[row[2] for row in registrations],
                                           tool=journal.origin if journal is not None else None)
            for field,version,registration,key in zip(fields,versions,registrations,receipt['input_ids'],strict=True):
                if (field.entry_modes.view,getattr(field,'source_revision',0)) == version:
                    field.remember_registration(key,registration[1])
            self.simulation_results.accept(execution,receipt)
        self.run('Simulando sistema y componentes…',lambda:run_state_simulation(model,sources,request),accept)

    def simulation_channel_id(self):
        saved=getattr(self,'_simulation_formula_report',None)
        if saved is None:return None
        _,keys=saved
        if not keys:return None
        selected=self.plot_channel.currentData()
        return keys[selected if selected is not None and 0<=selected<len(keys) else 0]

    def prepare_signal_reuse(self):
        from .toolbox import populate_signal_menu
        self.signal_menu.clear();key=self.simulation_channel_id()
        if key:populate_signal_menu(self.signal_menu,self.window,self.window.project.get(key),key)

    def send_signal_to_cas(self):
        from .cas_transfer import send_to_cas
        key=self.simulation_channel_id()
        if key:send_to_cas(self.window,key)

    def show_simulation_formula(self,*_):
        saved=getattr(self,'_simulation_formula_report',None)
        if saved is None:return
        from .temporal_formula import sections as temporal_sections
        summary,_=saved
        key=self.simulation_channel_id()
        if key is None:
            self.report.set_readable(Summary(summary.title,[Section('Sin variables en esta vista',paragraphs=['Este modelo no tiene estados dinámicos. Las entradas y salidas siguen disponibles en el selector de la figura.']),*summary.sections]));return
        channel=self.window.project.get(key)
        self.cas_signal.setText('Enviar '+channel.name+' a CAS')
        self.reuse_signal.setToolTip('Reutilizar '+channel.name+' en otra herramienta.')
        formulas=temporal_sections(channel)
        note=Section('Canal de la fórmula',rows=[('Canal',channel.name)])
        self.report.set_readable(Summary(summary.title,[note,*formulas,*summary.sections]))

    def frequency(self,model,model_id):
        start,stop,count=real_field(self.w0),real_field(self.w1),integer_field(self.count)
        if not np.isfinite([start,stop]).all() or stop<=start or count<2:raise ValueError('Indicá un intervalo creciente y al menos dos puntos.')
        ensure_working_set(count*model.inputs*model.outputs,live_arrays=12);omega=np.linspace(start,stop,count);digital=model.dt is not None;units='rad/muestra' if digital else 'rad/s'
        def accept(study):
            response,singular=study
            channels=[];names=[];missing=0
            for out in range(model.outputs):
                for inp in range(model.inputs):
                    values=response[:,out,inp];finite=np.isfinite(values);missing+=int(np.count_nonzero(~finite))
                    if finite.all():
                        signal=Signal(values,start,(stop-start)/(count-1),units,f'H{out+1},{inp+1}','frequency','',{'operation':'state_space_frequency','system_domain':model.domain,'dt':model.dt,'convention':'C*(zI-A)^-1*B+D; z=exp(i*w)' if digital else 'C*(sI-A)^-1*B+D; s=i*Omega'})
                        self.window.publish(signal,operation='Respuesta de canal MIMO',parents=[model_id])
                    else:
                        self.window.publish({'omega':omega.tolist(),'units':units,'response':[[float(v.real),float(v.imag)] if good else None for v,good in zip(values,finite)],'output':out+1,'input':inp+1,'scope':'null = singular o no representable'},title=f'H{out+1},{inp+1} con puntos no finitos',operation='Respuesta MIMO con singularidades',parents=[model_id])
                    channels.append(values);names.append(f'y{out+1}/u{inp+1}')
            self.result_tabs.setCurrentIndex(1)
            self.model_actions.set_result(model,model_id)
            self.set_channels(omega,channels,names,'ω (rad/muestra)' if digital else 'Ω (rad/s)',False)
            self.draw_singular_values(omega,singular,units)
            from .result_journal import snapshot
            report=f'{model.outputs} × {model.inputs} canales · {count} frecuencias\nPuntos de canal no finitos: {missing}\n\nLa vista conjunta muestra hasta 16 canales. El selector permite ver cualquiera de ellos; el CSV incluye todos. Los puntos singulares se conservan como no disponibles. σ₁ es la máxima ganancia de la matriz para entradas de norma unitaria.'
            self.report.setPlainText(report)
            self.window.publish({'report':report,'calculated_data':{'omega':snapshot(omega,None),'units':units,
                                                                   'singular_values':snapshot(singular,None)}},
                                title='Ganancias por valores singulares',operation='Respuesta MIMO',parents=[model_id])
            journal=getattr(self.window,'_result_journal',None)
            if journal is not None:journal.reported(study,outputs_registered=True)
        self.run('Calculando matriz de respuesta…',lambda:model.frequency_study(omega,normalized=digital),accept)

    def draw_singular_values(self,omega,values,units):
        canvas=self.singular_canvas
        canvas.figure.clear()
        self.result_tabs.setTabVisible(self.singular_index,bool(np.isfinite(values).any()))
        axis=canvas.figure.add_subplot(111)
        from .ui import SignalLabWindow
        for index,column in enumerate(values.T[:16],1):
            chosen=SignalLabWindow._plot_indices(column,budget=6000)
            plot_samples(axis,omega[chosen],column[chosen],label=f'σ{index}')
        axis.set(xlabel=f'Frecuencia ({units})',ylabel='Ganancia singular')
        axis.legend()
        axis.grid(alpha=.2)
        canvas.figure.tight_layout()
        canvas.draw_idle()

    def set_channels(self,coordinates,channels,names,xlabel,discrete):
        if getattr(self,'_plot_axis_kind',None)!=xlabel:
            self.plot_mode.blockSignals(True);self.plot_mode.setCurrentIndex(1 if discrete or xlabel=='t (s)' else 0);self.plot_mode.blockSignals(False)
        self._plot_axis_kind=xlabel
        self.plot_data=(coordinates,channels,names,xlabel,discrete)
        self.plot_channel.blockSignals(True);self.plot_channel.clear()
        self.plot_channel.addItem('Vista conjunta (primeros 16 canales)' if len(names)>16 else 'Todos los canales',-1)
        for index,name in enumerate(names):self.plot_channel.addItem(name,index)
        self.plot_channel.blockSignals(False);self.export_plot.setEnabled(True);self.redraw_channels()

    def redraw_channels(self,*_):
        if self.plot_data is None:return
        coordinates,channels,names,xlabel,discrete=self.plot_data
        selected=self.plot_channel.currentData();selected=-1 if selected is None else selected
        indices=range(min(16,len(channels))) if selected<0 else [selected]
        polar=self.plot_mode.currentIndex()==0
        self.figure.clear();axes=self.figure.subplots(2,1,sharex=True);has_phase=False
        from .ui import SignalLabWindow
        for index in indices:
            values=channels[index];shown=SignalLabWindow._plot_indices(values)
            values=values[shown];x=coordinates[shown];finite=np.isfinite(values)
            if polar:
                first=np.where(finite,np.abs(values),np.nan);second=np.full(values.size,np.nan)
                valid=finite & (np.abs(values)>0);second[valid]=np.angle(values[valid]);has_phase=has_phase or bool(valid.any())
            else:first=np.where(finite,values.real,np.nan);second=np.where(finite,values.imag,np.nan)
            source=getattr(self,'_plot_signals',None);source=source[index] if source else None
            plot_samples(axes[0],x,first,discrete=discrete,label=names[index],source=source,component='magnitude' if polar else 'real')
            plot_samples(axes[1],x,second,discrete=discrete,label=names[index],phase=polar,source=source,component='phase' if polar else 'imag')
        axes[0].set_ylabel('Módulo' if polar else 'Parte real')
        axes[1].set_ylabel('Fase principal (rad)' if polar else 'Parte imaginaria');axes[1].set_xlabel(xlabel)
        from .signal_plot import configure_axis
        configure_axis(axes[1],discrete_index=discrete,units='rad/muestra' if 'rad/muestra' in xlabel else '')
        if polar and not has_phase:axes[1].text(.5,.5,'Fase no definida: módulo nulo o valor no finito',ha='center',transform=axes[1].transAxes)
        for axis in axes:
            axis.grid(alpha=.2)
            if channels:axis.legend(fontsize=8)
        self.figure.tight_layout();self.canvas.draw_idle()

    def export_channels(self):
        if self.plot_data is None:return
        path,_=QFileDialog.getSaveFileName(self,'Exportar todos los canales','canales.csv','Tabla CSV (*.csv)')
        if not path:return
        if not path.lower().endswith('.csv') and not Path(path).suffix:path+='.csv'
        try:
            import csv
            coordinates,channels,names,xlabel,_=self.plot_data
            # Exportar fila por fila evita duplicar todos los canales en memoria.
            with open(path,'w',newline='',encoding='utf-8-sig') as output:
                writer=csv.writer(output)
                writer.writerow([xlabel]+[name+' '+part for name in names for part in ('real','imag')])
                for row,x in enumerate(coordinates):
                    cells=[x]
                    for channel in channels:
                        value=channel[row];cells.extend((value.real,value.imag) if np.isfinite(value) else ('',''))
                    writer.writerow(cells)
            self.window.statusBar().showMessage('Canales exportados. Las celdas vacías indican valores no finitos: '+path)
        except Exception as exc:QMessageBox.warning(self,'No se pudo exportar',str(exc))
