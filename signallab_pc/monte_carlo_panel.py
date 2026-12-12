"""Monte Carlo and bootstrap workflows for the Workbench."""

from pathlib import Path
import secrets

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget)

from .form_options import AdvancedOptions
from .input_files import read_json
from .monte_carlo import (CampaignSpec, Scenario, campaign_spec, campaign_trajectory, export_campaign_csv,
                         load_campaign, run_campaign, store_campaign)
from .monte_carlo_bootstrap import bootstrap_record
from .numeric_input import integer_field, real_field, list_field
from .probability import Distribution, FAMILIES
from .random_panel import _PARAMETERS
from .report_view import ReportView, report_panel
from .result_state import ResultState
from .result_summary import bootstrap_summary, campaign_summary, number
from .scalar_expression import integer_value, real_value
from .statistics_results import store_statistics
from .validation import invalid, show_input_error


_METRICS = {'mean':'Media','variance':'Varianza','probability':'Frecuencia del evento'}
class MonteCarloPanel(QWidget):
    def __init__(self,window,task):
        super().__init__()
        self.window, self.task = window, task
        self.campaign = None
        root = QHBoxLayout(self)
        controls = QWidget()
        self.form = QFormLayout(controls)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.fields = []
        self.statistic = QComboBox()
        self.statistic.setProperty('sessionFieldName', 'metric')
        for key,label in _METRICS.items():
            self.statistic.addItem(label,key)
        self.form.addRow('Qué querés estimar',self.statistic)
        self.fields.append(self.statistic)
        self.help_fields = {'metric': self.statistic}
        self.low = self._line('Extremo inferior del evento')
        self.high = self._line('Extremo superior del evento')
        self.replicas = self._line('Réplicas', '128' if task=='campaign' else '1000')
        self.seed = self._line('Semilla', placeholder='Automática')
        self.confidence = self._line('Confianza (%)','95')
        sources = []
        if task=='campaign':
            self._campaign_controls()
        else:
            from .toolbox import LocalInput
            self.source = LocalInput('Registro observado','discrete')
            self.source.bind_project(window)
            self.form.addRow(self.source)
            self.help_fields.update(self.source.guide_controls())
            self.block = self._line('Longitud del bloque de remuestreo','1')
            self.block.setToolTip('1 remuestrea observaciones individuales. Un bloque mayor conserva dependencia dentro de cada tramo.')
            sources.append(self.source)
            self.advanced_options = AdvancedOptions(self.form, (self.seed,))
        self.button = QPushButton('Simular' if task=='campaign' else 'Estimar incertidumbre')
        self.button.setObjectName('primary')
        self.button.clicked.connect(self.calculate)
        self.form.addRow(self.button)
        self.state = ResultState(self.fields,self.button,sources)
        self.form.insertRow(0,self.state)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(controls)
        root.addWidget(scroll,1)

        right = QWidget()
        layout = QVBoxLayout(right)
        root.addWidget(right,2)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs,1)
        self.report = ReportView()
        self.tabs.addTab(report_panel(self.report),'Informe')
        graph = QWidget()
        chart = QVBoxLayout(graph)
        self.figure = Figure(layout='constrained')
        self.canvas = FigureCanvasQTAgg(self.figure)
        chart.addWidget(NavigationToolbar2QT(self.canvas,graph))
        chart.addWidget(self.canvas,1)
        self.tabs.addTab(graph,'Convergencia' if task=='campaign' else 'Réplicas')
        self.tabs.setTabVisible(1,False)
        if task=='campaign':
            buttons = QHBoxLayout()
            for label, action in (('Reabrir campaña…',self.reopen),('Continuar',self.resume),('Guardar CSV…',self.export)):
                button = QPushButton(label)
                button.clicked.connect(action)
                buttons.addWidget(button)
                if action==self.export:
                    self.export_button=button
                    button.setProperty('resultExport',True)
                    button.setEnabled(False)
                if action==self.resume:
                    self.resume_button=button
                    button.setEnabled(False)
            layout.addLayout(buttons)
            self.family.currentIndexChanged.connect(self.configure_family)
            self.configure_family()
        self.statistic.currentIndexChanged.connect(self.configure_metric)
        self.configure_metric()
        from .operation_guides import bind_operation_help
        bind_operation_help(('statistical_experiment', task), self)

    def _line(self,title,text='',*,placeholder='', form=None):
        field = QLineEdit(text)
        field.setPlaceholderText(placeholder)
        (self.form if form is None else form).addRow(title,field)
        self.fields.append(field)
        return field

    def _campaign_controls(self):
        self.family = QComboBox()
        for key,family in FAMILIES.items():
            self.family.addItem(family.label,key)
        self.family.setCurrentIndex(self.family.findData('normal'))
        self.form.addRow('Distribución',self.family)
        self.fields.append(self.family)
        self.parameters = {name:self._line(label,default) for name,(label,default) in _PARAMETERS.items()}
        self.example_fields={f'distribution_{name}':field for name,field in self.parameters.items()}
        self.samples = self._line('Muestras por réplica','128')
        self.directory = self._line('Carpeta de la campaña',placeholder='Elegí una carpeta para simular')
        folder_button = QPushButton('Elegir carpeta…')
        folder_button.clicked.connect(self.choose_directory)
        self.form.addRow(folder_button)
        self.axis = QComboBox()
        self.form.addRow('Comparar escenarios',self.axis)
        self.fields.append(self.axis)
        self.axis_values = self._line('Valores del barrido',placeholder='Separados por comas')
        self.advanced_options = AdvancedOptions(self.form, (self.seed,))
        self.advanced = self.advanced_options.form
        self.width = self._line('Semiancho objetivo',placeholder='Opcional',form=self.advanced)
        self.minimum_replicas = self._line('Réplicas mínimas','2',form=self.advanced)
        self.batch = self._line('Réplicas por bloque','16',form=self.advanced)
        self.common = QCheckBox('Usar números aleatorios comunes')
        self.fields.append(self.common)
        self.advanced.addRow(self.common)
        definition = QPushButton('Ejecutar definición JSON…')
        definition.clicked.connect(self.calculate_file)
        self.advanced.addRow(definition)
        self.axis.currentIndexChanged.connect(self.configure_axis)
        self.width.textChanged.connect(self.configure_target)

    def configure_family(self):
        definitions = {key:rule for key,_,rule in FAMILIES[self.family.currentData()].parameters}
        previous=self.axis.currentData();self.axis.blockSignals(True)
        self.axis.clear()
        self.axis.addItem('Sin barrido',None)
        for key in self.parameters:
            if key in definitions and definitions[key]!='vector':
                self.axis.addItem(_PARAMETERS[key][0],key)
        self.axis.setCurrentIndex(max(0,self.axis.findData(previous)));self.axis.blockSignals(False)
        self.configure_axis();self.configure_target()

    def configure_axis(self,*_):
        definitions={key:rule for key,_,rule in FAMILIES[self.family.currentData()].parameters}
        axis=self.axis.currentData()
        for key,field in self.parameters.items():
            shown=key in definitions and key!=axis
            self.form.setRowVisible(field,shown);field.setProperty('calculationInput',shown)
        self.form.setRowVisible(self.axis_values,axis is not None);self.axis_values.setProperty('calculationInput',axis is not None)
        self.advanced.setRowVisible(self.common,axis is not None);self.common.setProperty('calculationInput',axis is not None)
        self.form.labelForField(self.axis_values).setText('Valores · '+_PARAMETERS[axis][0] if axis is not None else 'Valores del barrido')
        self.axis_values.setToolTip('Ingresá un valor del parámetro por escenario, separados por coma. El barrido reemplaza el valor individual.')
        self.state.refresh()

    def configure_target(self,*_):
        active=bool(self.width.text().strip())
        self.advanced.setRowVisible(self.minimum_replicas,active)
        self.minimum_replicas.setProperty('calculationInput',active)
        if hasattr(self,'state'):self.state.refresh()

    def configure_metric(self):
        event = self.statistic.currentData()=='probability'
        for field in (self.low,self.high):
            self.form.setRowVisible(field,event)
            field.setProperty('calculationInput',event)
        self.state.refresh()

    def choose_directory(self):
        selected = QFileDialog.getExistingDirectory(self,'Carpeta de la campaña',self.directory.text())
        if selected:
            self.directory.setText(selected)
        return bool(selected)

    def _output_directory(self):
        if not self.directory.text().strip():
            invalid(self.directory,'elegí dónde guardar las réplicas para poder continuar la campaña.')
        return Path(self.directory.text().strip()).expanduser()

    def _recipe(self):
        family = self.family.currentData()
        rules = dict((key,rule) for key,_,rule in FAMILIES[family].parameters)
        axis=self.axis.currentData()
        parameters = {}
        for key,rule in rules.items():
            if key==axis:continue
            field = self.parameters[key]
            if rule=='vector':
                parameters[key] = list(list_field(field,real_value))
            elif rule in ('integer','count','positive_count'):
                parameters[key] = integer_field(field)
            else:
                parameters[key] = real_field(field)
        if axis is None:
            return (Scenario(FAMILIES[family].label,Distribution(family,parameters)),)
        parser = integer_value if rules[axis] in ('integer','count','positive_count') else real_value
        values = list_field(self.axis_values,parser)
        return tuple(Scenario(f'{_PARAMETERS[axis][0]} = {number(value)}',
                              Distribution(family,parameters|{axis:value})) for value in values)

    def _metrics(self):
        metric = self.statistic.currentData()
        if not self.seed.text().strip():
            self.seed.setText(str(secrets.randbits(128)))
        confidence=real_field(self.confidence,minimum=0,strict=True)
        if confidence>=100:invalid(self.confidence,'la confianza debe ser inferior a 100 %.','Ingresá un porcentaje mayor que 0 y menor que 100.',value=self.confidence.text())
        low=real_field(self.low) if metric=='probability' else None
        high=real_field(self.high) if metric=='probability' else None
        if low is not None and high<low:invalid(self.high,'el extremo superior debe ser mayor o igual al inferior.',f'El extremo inferior actual es {number(low)}.',value=self.high.text())
        return {'metric':metric,'seed':integer_field(self.seed,minimum=0),
                'replicas':integer_field(self.replicas,minimum=2),
                'confidence':confidence/100,'low':low,'high':high}

    def calculate(self):
        try:
            directory = self._output_directory() if self.task=='campaign' else None
            metrics = self._metrics()
            if self.task=='campaign':
                target=real_field(self.width,minimum=0,strict=True) if self.width.text().strip() else None
                spec = CampaignSpec(self._recipe(),**metrics,samples=integer_field(self.samples,minimum=2 if metrics['metric']=='variance' else 1),
                                    common_random_numbers=self.axis.currentData() is not None and self.common.isChecked(),batch=integer_field(self.batch,minimum=1),
                                    minimum_replicas=integer_field(self.minimum_replicas,minimum=2,maximum=metrics['replicas']) if target is not None else 2,
                                    target_half_width=target)
                snapshot = self.state.snapshot()
                self.window._run_operation('Simulando réplicas…',lambda:run_campaign(spec,directory),
                                           lambda result:self.accept_campaign(result,snapshot))
            else:
                source = self.source.read(register=False)
                key,_,parents = self.source.input_registration(source)
                block = integer_field(self.block,minimum=1)
                snapshot = self.state.snapshot()
                self.window._run_operation('Remuestreando el registro…',lambda:bootstrap_record(source,block_length=block,**metrics),
                                           lambda result:self.accept_bootstrap(result,(source,key,parents),snapshot))
        except Exception as error:
            show_input_error(self,'Revisá la configuración estadística',error)

    def calculate_file(self):
        path,_ = QFileDialog.getOpenFileName(self,'Cargar definición de Monte Carlo','','Configuración JSON (*.json)')
        if not path:
            return
        try:
            directory = self._output_directory()
            self.window._run_operation('Simulando desde la definición…',
                                       lambda:run_campaign(campaign_spec(read_json(path)),directory),self.accept_campaign)
        except Exception as error:
            show_input_error(self,'Revisá la carpeta de la campaña',error)

    def reopen(self):
        if not self.choose_directory():
            return
        directory = self._output_directory()
        self.window._run_view_operation('Verificando réplicas guardadas…',lambda:load_campaign(directory),self.show_campaign)

    def resume(self):
        current = self.campaign
        if current is not None:
            self.window._run_operation('Continuando la campaña…',lambda:run_campaign(current.spec,current.folder),
                                       self.accept_campaign)

    def export(self):
        current = self.campaign
        if current is None:
            return
        path,_ = QFileDialog.getSaveFileName(self,'Guardar réplicas CSV','replicas.csv','Datos CSV (*.csv)')
        if path:
            if not path.lower().endswith('.csv'):
                path += '.csv'
            self.window._run_view_operation('Guardando réplicas…',lambda:export_campaign_csv(current,path),
                                            lambda _:self.window.statusBar().showMessage('Réplicas exportadas.'))

    def _journal(self,payload):
        journal = getattr(self.window,'_result_journal',None)
        if journal is not None:
            journal.reported(payload,outputs_registered=True)
        return journal.origin if journal else None

    def accept_campaign(self,result,snapshot=None):
        project = self.window.project
        key = store_campaign(project,result,tool=self._journal(result.report))
        self.window.register_publication(key,project.get(key))
        self.show_campaign(result)
        if snapshot is not None:
            self.state.accept(snapshot)

    def show_campaign(self,result):
        self.campaign = result
        report = result.report
        self.resume_button.setEnabled(report['status']=='incomplete')
        self.export_button.setEnabled(bool(result.replicas))
        self.report.set_readable(campaign_summary(report,directory=result.folder))
        self.figure.clear()
        if result.replicas:
            axes = self.figure.add_subplot()
            counts, values = campaign_trajectory(result)
            for index,scenario in enumerate(result.spec.scenarios):
                axes.plot(counts,values[:,index],label=scenario.name)
            axes.set_xlabel('Réplicas acumuladas')
            axes.set_ylabel(_METRICS[result.spec.metric])
            axes.xaxis.set_major_locator(MaxNLocator(integer=True))
            self.figure.legend(loc='outside upper center',ncols=min(3,len(result.spec.scenarios)))
            axes.grid(alpha=.2)
        self.canvas.draw_idle()
        self.tabs.setTabVisible(1,bool(result.replicas))

    def accept_bootstrap(self,result,source,snapshot):
        project = self.window.project
        keys,record = store_statistics(project,result,[source],'Incertidumbre por bootstrap',tool=self._journal(result))
        self.window.register_publication(keys[0],source[0])
        self.window.register_publication(record,result)
        self.report.set_readable(bootstrap_summary(result))
        self.figure.clear()
        axes = self.figure.add_subplot()
        axes.hist(np.asarray(result['replicate_estimates']),bins='auto')
        axes.set_xlabel(_METRICS[result['metric']])
        axes.set_ylabel('Réplicas')
        self.canvas.draw_idle()
        self.tabs.setTabVisible(1,True)
        self.state.accept(snapshot)
