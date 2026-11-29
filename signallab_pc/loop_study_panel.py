"""Control studies on the most recently analyzed rational transfer function."""

from copy import deepcopy

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QComboBox,QFormLayout,QLineEdit,QPushButton,QVBoxLayout,QWidget

from .active_stack import ActiveTabs
from .loop_sensitivity import analyze_loop
from .jobs import checkpoint
from .numeric_input import integer_field,real_field
from .plot_view import enlarge_plot,hide_plot
from .report_view import ReportView,report_panel
from .result_journal import snapshot
from .result_state import ResultState
from .result_summary import number
from .root_locus import study
from .system_result_actions import SystemResultActions
from .validation import show_input_error


def locus_report(result):
    values=[f'Realimentación negativa · D + K·N = 0 · {len(result.gains)} valores de K',
            f'Intervalos con enlace indeterminado · {np.count_nonzero(result.uncertain_links)}',
            'El trazado usa la derivada de cada polo respecto de K. Cuando no se acredita un enlace entre dos ganancias, la figura conserva ambos conjuntos de polos y corta las líneas.']
    values.extend(f'Posible raíz múltiple · K = {number(gain)} · polo {number(pole)}' for gain,pole in result.multiple_roots)
    values.extend(f'Pérdida de grado · K = {number(gain)} · al menos una rama pasa por infinito' for gain in result.singular_gains)
    if result.asymptote_center is not None:
        values.append('Centro de asíntotas · '+number(result.asymptote_center)+'\nÁngulos (rad) · '+', '.join(map(number,result.asymptote_angles)))
    return '\n\n'.join(values)


def draw_locus(axis,result):
    cuts=np.flatnonzero(result.uncertain_links)+1
    for index,branch in enumerate(result.poles.T):
        separated=np.insert(branch,cuts,complex(np.nan,np.nan))
        line,=axis.plot(separated.real,separated.imag,linewidth=1,label='Ramas' if index==0 else None)
        endpoints=np.unique(np.r_[cuts-1,cuts]);isolated=branch[endpoints]
        axis.plot(isolated.real,isolated.imag,linestyle='none',marker='.',markersize=3,color=line.get_color())
    for values,marker,label in ((result.poles[0],'x','K inicial'),(result.poles[-1],'o','K final')):
        axis.plot(values.real,values.imag,marker=marker,linestyle='none',markerfacecolor='none',label=label)
    if result.multiple_roots:
        multiple=np.array([pole for _,pole in result.multiple_roots])
        axis.plot(multiple.real,multiple.imag,marker='D',linestyle='none',markerfacecolor='none',label='Raíz múltiple estimada')
    if result.domain=='digital':
        theta=np.linspace(0,2*np.pi,361)
        axis.plot(np.cos(theta),np.sin(theta),linestyle='--',color='#738097',linewidth=.8)._signallab_reference=True
    axis.axvline(0,linewidth=.7,color='#738097')._signallab_reference=True
    axis.axhline(0,linewidth=.7,color='#738097')._signallab_reference=True
    axis.set(xlabel='Parte real',ylabel='Parte imaginaria')
    axis.set_aspect('equal',adjustable='datalim')
    axis.legend()
    axis.grid(alpha=.2)


def sensitivity_report(result):
    lines=['Sensibilidad del lazo nominal con realimentación negativa',result.stability,
           'S mide la transmisión de perturbaciones sumadas a la salida. T mide el seguimiento de la referencia e indica el módulo de la transmisión del ruido de medición. P·S corresponde a perturbaciones a la entrada de la planta.',
           'Las curvas evalúan las expresiones racionales sobre la frontera de Fourier. En un canal causal inestable son valores algebraicos. Los máximos corresponden a la malla evaluada.']
    for key,(frequency,peak) in result.peaks.items():
        lines.append(f'Máximo observado de |{key}| · {number(peak)} en {number(frequency)} {result.units}')
    if result.separation is not None:
        lines.append('Menor distancia observada de K·P al punto −1 · '+number(result.separation))
    if result.margin is not None:
        lines.append('Distancia firmada de los polos de los canales hasta la frontera · '+number(result.margin))
    return '\n\n'.join(lines)


class LoopStudyPanel(QWidget):
    def __init__(self,window):
        super().__init__()
        self.setProperty('keepLocalAction',True)
        self.window=window
        self.system,self.key,self.grid=None,None,None
        layout=QVBoxLayout(self)
        self.form=QFormLayout()
        layout.addLayout(self.form)
        self.mode=QComboBox()
        self.mode.addItem('Lugar de raíces','locus')
        self.mode.addItem('Sensibilidad del lazo','sensitivity')
        self.form.addRow('Estudio',self.mode)
        self.gain,self.low,self.high,self.count=(QLineEdit(value) for value in ('1','0','10','401'))
        for label,field in (('Ganancia K',self.gain),('K inicial',self.low),('K final',self.high),('Puntos de ganancia',self.count)):
            self.form.addRow(label,field)
        self.calculate_button=QPushButton('Calcular estudio')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        layout.addWidget(self.calculate_button)
        self.state=ResultState([self.mode,self.gain,self.low,self.high,self.count],self.calculate_button)
        layout.addWidget(self.state)
        self.plot_button=QPushButton('Abrir gráfico')
        self.plot_button.setProperty('resultExport',True)
        self.plot_button.clicked.connect(lambda:enlarge_plot(self.canvas,self))
        layout.addWidget(self.plot_button)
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
        page=QWidget()
        view=QVBoxLayout(page)
        self.canvas=FigureCanvasQTAgg(Figure(layout='constrained'))
        self.canvas._signallab_explicit_plot=True
        view.addWidget(NavigationToolbar2QT(self.canvas,self))
        view.addWidget(self.canvas)
        self.tabs.addTab(page,'Gráfico')
        self.mode.currentIndexChanged.connect(self.update_fields)
        self.set_source(None)

    def set_source(self,system,key=None,frequency=None):
        self.system,self.key=system,key
        self.grid=None if frequency is None else (frequency.omega.copy(),frequency.logarithmic)
        hide_plot(self.canvas)
        self.tabs.setTabVisible(1,False)
        self.plot_button.setEnabled(False)
        self.set_transfers({}, {})
        self.report.setPlainText('El lugar de raíces usa la última función racional analizada. Para sensibilidad se usa también el intervalo de frecuencia de ese análisis.')
        self.state.completed=None
        self.update_fields()

    def update_fields(self,*_):
        locus=self.mode.currentData()=='locus'
        for field,active in ((self.gain,not locus),(self.low,locus),(self.high,locus),(self.count,locus)):
            self.form.setRowVisible(field,active)
            field.setProperty('calculationInput',active)
        enabled=self.system is not None and (locus or self.grid is not None)
        self.calculate_button.setEnabled(enabled)
        self.state.refresh()

    def calculate(self):
        if not self.calculate_button.isEnabled() or getattr(self.window,'_workers',()):return
        try:
            source,key,grid,project=self.system,self.key,self.grid,self.window.project
            system=deepcopy(source)
            locus=self.mode.currentData()=='locus'
            draft=self.state.snapshot()
            options=({'start':real_field(self.low,minimum=0),'stop':real_field(self.high,minimum=0),
                      'count':integer_field(self.count,minimum=2,maximum=2048)} if locus else {'gain':real_field(self.gain,minimum=0)})

            def work():
                result=study(system,**options) if locus else analyze_loop(system,options['gain'],grid[0])
                report=locus_report(result) if locus else sensitivity_report(result)
                payload=result if locus else {name:getattr(result,name) for name in ('omega','tracks','peaks','stability','margin','separation','units')}
                return result,report,snapshot(payload,None)

            def accept(output):
                if self.window.project is not project or self.system is not source:return
                result,report,data=output
                title='Lugar de raíces' if locus else 'Sensibilidad del lazo'
                document={'schema':1,'request':options,'report':report,'result':data}
                systems={} if locus else result.transfers
                journal=getattr(self.window,'_result_journal',None)
                origin=journal.origin if journal is not None else None
                parents=(key,) if key else ()
                with project.stage_records(before_commit=checkpoint) as staged:
                    identifiers={name:staged.add(transfer,operation=title,parents=parents,tool=origin) for name,transfer in systems.items()}
                    if identifiers:
                        document['calculated_data']={name:{'result_id':value} for name,value in identifiers.items()}
                    staged.add(document,title=title,operation=title,parents=(*parents,*identifiers.values()),tool=origin)
                register=getattr(self.window,'register_publication',None)
                if register is not None:
                    for name,transfer in systems.items():register(identifiers[name],transfer)
                if journal is not None:journal.reported(output,outputs_registered=True)
                self.report.setPlainText(report)
                self.set_transfers(systems,identifiers)
                self.plot(result,locus,None if locus else grid[1])
                self.plot_button.setEnabled(True)
                self.tabs.setCurrentIndex(0)
                self.state.accept(draft)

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

    def plot(self,result,locus,logarithmic):
        self.canvas.figure.clear()
        axis=self.canvas.figure.add_subplot(111)
        if locus:
            draw_locus(axis,result)
        else:
            labels={'S':'Sensibilidad |S|','T':'Complementaria |T|','PS':'Perturbación de entrada |P·S|',
                    'dT_dK':'Sensibilidad paramétrica |∂T/∂K|'}
            for key,values in result.tracks.items():
                magnitude=abs(values)
                axis.plot(result.omega,np.where(np.isfinite(magnitude),magnitude,np.nan),label=labels[key])
            if logarithmic:axis.set_xscale('log')
            axis.set(xlabel='Frecuencia ('+result.units+')',ylabel='Módulo')
            axis.grid(alpha=.2)
            axis.legend()
        self.tabs.setTabVisible(1,True)
        self.canvas.draw_idle()
