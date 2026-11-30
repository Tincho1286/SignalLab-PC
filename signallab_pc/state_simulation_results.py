"""Present and reuse the complete trajectories of one saved state simulation."""
import numpy as np
from PySide6.QtWidgets import QComboBox
from .result_summary import Summary,Section,Formula,number


class StateSimulationResults:
    def __init__(self,panel,controls):
        self.panel=panel;self.run=None;self.signals={};self.ids={};self.summary=None
        self.family=QComboBox();self.family.addItem('Salidas y','outputs');self.family.addItem('Estados x','states');self.family.addItem('Entradas u','inputs');self.family.setAccessibleName('Variables de la simulación')
        self.component=QComboBox();self.component.setAccessibleName('Componente de respuesta');self.component.addItem('Total');controls.addWidget(self.family);controls.addWidget(self.component)
        self.family.currentIndexChanged.connect(self.show);self.component.currentIndexChanged.connect(self.show)
        from .state_steps_panel import StateStepsPanel
        self.steps=StateStepsPanel(panel.window);self.steps_index=panel.result_tabs.addTab(self.steps,'Paso a paso');panel.result_tabs.setTabVisible(self.steps_index,False);panel.result_tabs.currentChanged.connect(self.open_tab)
        self.steps.component.currentIndexChanged.connect(self.component.setCurrentIndex)
    def open_tab(self,index):
        if index==self.steps_index and self.steps.trace is None and self.run is not None:self.steps.build()
    def accept(self,execution,receipt):
        run=execution.run
        panel=self.panel;window=panel.window;grid=run['grid'];model=run['model']
        self.run=run;self.signals=execution.signals;self.ids=receipt['outputs']
        model_id=receipt['model_id']
        panel.last_simulation=(grid,run['components'][0]['output'],run['components'][0]['states'])
        register=getattr(window,'register_publication',None)
        if register is not None:
            register(model_id,model)
            for group,signals in self.signals.items():
                for key,signal in zip(self.ids[group],signals,strict=True):
                    register(key,signal)
        hold=run['input_hold']
        self.component.blockSignals(True);self.component.clear();self.component.addItems([c['name'] for c in run['components']]);self.component.blockSignals(False);self.component.setVisible(len(run['components'])>1)
        equation='x[n+1] = A*x[n]+B*u[n]' if grid.discrete else 'dx/dt = A*x(t)+B*u(t)';output='y[n] = C*x[n]+D*u[n]' if grid.discrete else 'y(t) = C*x(t)+D*u(t)'
        input_note=([] if grid.discrete else ['Se usó una entrada lineal entre muestras (FOH). Las trayectorias contienen el estado físico x. La realización discreta guardada usa el estado desplazado q = x − Γ₁u.'] if hold=='FOH'
                    else ['Se usó una entrada constante entre muestras (ZOH).'])
        sections=[Section('Registro calculado',rows=[('Puntos',str(len(grid.axis))),('Entradas / salidas / estados',f'{model.inputs} / {model.outputs} / {model.states}'),('Primera coordenada',str(grid.origin)),('Última coordenada',str(grid.axis[-1])),('Período / paso (s)',number(grid.step))]),Section('Modelo y estado inicial',formulas=[Formula(equation,equation),Formula(output,output)],rows=[('Estado en la primera coordenada','['+', '.join(number(v) for v in run['initial'])+']')],paragraphs=input_note)]
        if len(run['components'])>1:
            differences=[]
            for name,key in [('salidas','output'),('estados','states')]:
                a,b,c=[part[key] for part in run['components']]
                with np.errstate(all='ignore'):error=np.max(abs(a-b-c)) if a.size else 0.
                differences.append(('Mayor diferencia en '+name,number(error)))
            sections.append(Section('Total = estado cero + entrada cero',rows=differences,paragraphs=['La diferencia compara el total calculado con la suma de las dos trayectorias.']))
        self.summary=Summary('Simulación en espacio de estados',sections)
        self.steps.set_run(run);panel.result_tabs.setTabVisible(self.steps_index,True);panel.model_actions.set_result(model,model_id)
        self.family.model().item(1).setEnabled(model.states>0)
        if not model.states and self.family.currentIndex()==1:self.family.setCurrentIndex(0)
        self.show();panel.result_tabs.setCurrentIndex(1)
    def show(self,*_):
        if self.run is None:return
        panel=self.panel;grid=self.run['grid'];index=max(0,self.component.currentIndex());family=self.family.currentData();signals=self.signals[index,family];ids=self.ids[index,family]
        self.steps.component.setCurrentIndex(index)
        panel._simulation_formula_report=(self.summary,ids);panel._plot_signals=signals
        panel.set_channels(grid.axis,[v.values for v in signals],[v.name for v in signals],'Índice n' if grid.discrete else 't (s)',grid.discrete);panel.reuse_signal.setEnabled(bool(ids));panel.cas_signal.setEnabled(bool(ids));panel.show_simulation_formula()
