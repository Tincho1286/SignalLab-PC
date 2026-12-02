"""Control studies on the most recently analyzed rational transfer function."""

from copy import deepcopy

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QComboBox,QFormLayout,QFrame,QLineEdit,QPushButton,QScrollArea,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .loop_application import LoopRequest,run_loop,store_loop
from .numeric_input import integer_field,real_field
from .operation_guides import bind_operation_help
from .phase_summary import transfer_formula
from .plot_view import hide_plot
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .result_summary import Formula,Section,Summary,number
from .system_result_actions import SystemResultActions
from .validation import show_input_error


def draw_locus(axis,result):
    axis._signallab_plane=True
    axis._signallab_locus=result
    cuts=np.flatnonzero(result.uncertain_links)+1
    for index,branch in enumerate(result.poles.T):
        separated=np.insert(branch,cuts,complex(np.nan,np.nan))
        line,=axis.plot(separated.real,separated.imag,linewidth=1,label='Ramas' if index==0 else None)
        endpoints=np.unique(np.r_[cuts-1,cuts]);isolated=branch[endpoints]
        axis.plot(isolated.real,isolated.imag,linestyle='none',marker='.',markersize=3,color=line.get_color())
    for values,marker,label,color,size in ((result.poles[0],'x','K inicial','#8ab6df',6),
                                           (result.poles[-1],'o','K final','#dfb374',10)):
        axis.plot(values.real,values.imag,marker=marker,linestyle='none',markerfacecolor='none',
                  markeredgewidth=1.6,markersize=size,color=color,label=label,zorder=5)
    if result.multiple_roots:
        multiple=np.array([pole for _,pole in result.multiple_roots])
        axis.plot(multiple.real,multiple.imag,marker='D',linestyle='none',markerfacecolor='none',label='Raíz múltiple estimada')
    if result.domain=='digital':
        theta=np.linspace(0,2*np.pi,361)
        circle,=axis.plot(np.cos(theta),np.sin(theta),linestyle='--',color='#738097',linewidth=.8)
        circle._signallab_reference=True
    axis.axvline(0,linewidth=.7,color='#738097')._signallab_reference=True
    axis.axhline(0,linewidth=.7,color='#738097')._signallab_reference=True
    axis.set(xlabel='Parte real',ylabel='Parte imaginaria')
    axis.set_aspect('equal',adjustable='datalim')
    axis.legend()
    axis.grid(alpha=.2)


class LoopStudyPanel(QWidget):
    def __init__(self,window):
        super().__init__()
        self.setProperty('keepLocalAction',True)
        self.window=window
        self.system,self.key,self.grid=None,None,None
        self.studies={}
        layout=QVBoxLayout(self)
        self.inputs=QScrollArea()
        self.inputs.setWidgetResizable(True)
        self.inputs.setFrameShape(QFrame.Shape.NoFrame)
        self.inputs.setMinimumHeight(105)
        layout.addWidget(self.inputs)
        fields=QWidget()
        self.inputs.setWidget(fields)
        self.form=QFormLayout(fields)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.mode=QComboBox()
        self.mode.addItem('Lugar de raíces','locus')
        self.mode.addItem('Sensibilidad del lazo','sensitivity')
        self.mode.addItem('Variar un parámetro','parameter')
        self.form.addRow('Estudio',self.mode)
        self.gain,self.low,self.high,self.count=(QLineEdit(value) for value in ('1','0','10','401'))
        for label,field in (('Ganancia K',self.gain),('K inicial',self.low),('K final',self.high),('Puntos de ganancia',self.count)):
            self.form.addRow(label,field)
        self.parameter=QComboBox()
        self.parameter.addItem('Ganancia de la realimentación K','gain')
        self.parameter.addItem('Coeficiente real del denominador','denominator')
        self.coefficient,self.parameter_low,self.parameter_high,self.scenarios,self.seed=(QLineEdit(value) for value in ('1','0','2','41',''))
        for label,field in (('Parámetro que se modifica',self.parameter),('Índice k del coeficiente a[k]',self.coefficient),
                            ('Parámetro mínimo',self.parameter_low),('Parámetro máximo',self.parameter_high),
                            ('Escenarios',self.scenarios),('Semilla de muestreo uniforme',self.seed)):
            self.form.addRow(label,field)
        self.seed.setPlaceholderText('Vacío usa un barrido regular')
        self.calculate_button=QPushButton('Calcular estudio')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        layout.addWidget(self.calculate_button)
        self.state=ResultState([self.mode,self.gain,self.low,self.high,self.count,self.parameter,self.coefficient,
                                self.parameter_low,self.parameter_high,self.scenarios,self.seed],self.calculate_button)
        self.state.setProperty('inlineResultState',True)
        layout.addWidget(self.state)
        self.tabs=ActiveTabs()
        layout.addWidget(self.tabs,1)
        self.report=ReportView()
        self.tabs.addTab(report_panel(self.report),'Informe')
        self.result_system=QComboBox()
        self.result_system.setAccessibleName('Transferencia de lazo')
        self.result_system.currentIndexChanged.connect(self.select_system)
        layout.addWidget(self.result_system)
        self.actions=SystemResultActions(window)
        layout.addWidget(self.actions)
        page=QWidget(self)
        view=QVBoxLayout(page)
        self.canvas=FigureCanvasQTAgg(Figure(layout='constrained'))
        self.canvas._signallab_explicit_plot=True
        view.addWidget(NavigationToolbar2QT(self.canvas,self))
        view.addWidget(self.canvas)
        page.hide()
        self.mode.currentIndexChanged.connect(self.update_fields)
        self.mode.currentIndexChanged.connect(self.show_study)
        self.parameter.currentIndexChanged.connect(self.update_fields)
        self.set_source(None)
        bind_operation_help(('system_analysis',0),self)

    def set_source(self,system,key=None,frequency=None):
        self.system,self.key=system,key
        self.grid=None if frequency is None else (frequency.omega.copy(),frequency.logarithmic)
        self.studies.clear()
        self.update_fields()
        self.show_study()

    def update_fields(self,*_):
        mode=self.mode.currentData()
        locus=mode=='locus';parameter=mode=='parameter';coefficient=parameter and self.parameter.currentData()=='denominator'
        for field,active in ((self.gain,mode=='sensitivity' or coefficient),(self.low,locus),(self.high,locus),(self.count,locus),
                             (self.parameter,parameter),(self.coefficient,coefficient),(self.parameter_low,parameter),
                             (self.parameter_high,parameter),(self.scenarios,parameter),(self.seed,parameter)):
            self.form.setRowVisible(field,active)
            field.setProperty('calculationInput',active)
        enabled=self.system is not None and (locus or self.grid is not None)
        self.calculate_button.setEnabled(enabled)
        height=self.form.minimumSize().height()+8
        self.inputs.setMaximumHeight(height)
        self.inputs.setMinimumHeight(min(height,200))
        self.state.refresh()

    def show_study(self,*_):
        mode=self.mode.currentData()
        study=self.studies.get(mode)
        if study is None:
            hide_plot(self.canvas)
            self.canvas.figure.clear()
            self.canvas.draw_idle()
            self.set_transfers({}, {})
            self.report.setPlainText('Primero analizá una transferencia racional. Después elegí el estudio y completá sus campos. La sensibilidad y los barridos usan el intervalo de frecuencia del análisis.')
            self.state.accept(None)
            return
        output,identifiers,draft=study
        if mode=='sensitivity':
            sections=[]
            for name,transfer in output.transfers.items():
                formula,compact=transfer_formula(transfer,name,digits=17)
                coefficients=[('b[k]',', '.join(map(number,transfer.b))),
                              ('a[k]',', '.join(map(number,transfer.a)))] if compact else []
                sections.append(Section(transfer.name,rows=coefficients,
                                        formulas=[Formula(formula.expression,formula.text,numeric=True)]))
            variable='s' if self.system.domain=='analog' else 'z'
            expression=f'PS({variable})*S({variable})'
            sections.append(Section('Variación con respecto a K',
                ['La cuarta curva grafica el módulo de ∂T/∂K. PS designa el canal P·S.'],
                formulas=[Formula(expression,'∂T/∂K = '+expression)]))
            title,*diagnostic=output.report.split('\n\n')
            sections.append(Section('Diagnóstico',diagnostic))
            self.report.set_readable(Summary(title,sections))
        else:
            self.report.setPlainText(output.report)
        self.set_transfers(output.transfers,identifiers)
        self.plot(output.result,mode,mode=='sensitivity' and self.grid[1])
        self.state.accept(draft)

    def calculate(self):
        if not self.calculate_button.isEnabled() or getattr(self.window,'_workers',()):return
        try:
            source,key,grid,project=self.system,self.key,self.grid,self.window.project
            system=deepcopy(source)
            mode=self.mode.currentData()
            draft=self.state.snapshot()
            if mode=='locus':
                options={'start':real_field(self.low,minimum=0),'stop':real_field(self.high,minimum=0),
                         'count':integer_field(self.count,minimum=2,maximum=2048)}
            elif mode=='parameter':
                coefficient=integer_field(self.coefficient,minimum=1) if self.parameter.currentData()=='denominator' else None
                options={'gain':real_field(self.gain,minimum=0) if coefficient is not None else 0.,
                         'lower':real_field(self.parameter_low),'upper':real_field(self.parameter_high),
                         'count':integer_field(self.scenarios,minimum=2,maximum=256),'coefficient':coefficient,
                         'seed':integer_field(self.seed,minimum=0) if self.seed.text().strip() else None}
            else:options={'gain':real_field(self.gain,minimum=0)}

            omega=grid[0] if mode!='locus' else None
            if mode=='parameter' and len(omega)>2048:
                omega=omega[np.linspace(0,len(omega)-1,2048,dtype=int)]
            request=LoopRequest(mode,options,omega)

            def work():
                return run_loop(system,request)

            def accept(output):
                if self.window.project is not project or self.system is not source:return
                journal=getattr(self.window,'_result_journal',None)
                origin=journal.origin if journal is not None else None
                receipt=store_loop(project,output,source_id=key,tool=origin)
                systems,identifiers=output.transfers,receipt['systems']
                register=getattr(self.window,'register_publication',None)
                if register is not None:
                    for name,transfer in systems.items():register(identifiers[name],transfer)
                if journal is not None:journal.reported(output,outputs_registered=True)
                self.studies[mode]=output,identifiers,draft
                if self.mode.currentData()==mode:self.show_study()

            self.window._run_operation('Calculando el estudio de lazo…',work,accept)
        except Exception as error:show_input_error(self,'Revisá la ganancia y el intervalo del estudio',error)

    def set_transfers(self,systems,identifiers):
        self.result_system.blockSignals(True)
        self.result_system.clear()
        for name,system in systems.items():self.result_system.addItem(system.name,(system,identifiers[name]))
        self.result_system.blockSignals(False)
        self.result_system.setVisible(bool(systems))
        self.actions.setVisible(bool(systems))
        self.select_system()

    def select_system(self,*_):
        self.actions.set_result(*(self.result_system.currentData() or (None,None)))

    def plot(self,result,mode,logarithmic):
        self.canvas.figure.clear()
        if mode=='parameter':
            axes=self.canvas.figure.subplots(2,1,sharex=True)
            axes[0].plot(result.values,result.peak_s,'o',markersize=3,label='Máximo |S|')
            axes[0].plot(result.values,result.peak_t,'o',markersize=3,label='Máximo |T|')
            axes[0].legend()
            axes[1].plot(result.values,result.pole_margin,'o',markersize=3)
            axes[1].axhline(0,linewidth=.7,color='#738097')._signallab_reference=True
            axes[1].set(xlabel=result.parameter,ylabel='Distancia de polos')
            for axis in axes:axis.grid(alpha=.2)
        elif mode=='locus':
            axis=self.canvas.figure.add_subplot(111)
            draw_locus(axis,result)
        else:
            axis=self.canvas.figure.add_subplot(111)
            labels={'S':'Sensibilidad |S|','T':'Complementaria |T|','PS':'Perturbación de entrada |P·S|',
                    'dT_dK':'Sensibilidad paramétrica |∂T/∂K|'}
            for key,values in result.tracks.items():
                magnitude=abs(values)
                axis.plot(result.omega,np.where(np.isfinite(magnitude),magnitude,np.nan),label=labels[key])
            if logarithmic:axis.set_xscale('log')
            axis.set(xlabel='Frecuencia ('+result.units+')',ylabel='Módulo')
            axis.grid(alpha=.2)
            axis.legend()
        self.canvas.draw_idle()
