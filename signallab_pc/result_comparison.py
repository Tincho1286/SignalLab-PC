"""Desktop controls for the shared scientific comparison."""
import numpy as np
from .model import Signal
from .filters import Transfer
from .comparison_core import compare, compatible, compatible_descriptions, errors, physical_axis, summary
from .experimental_comparison import ExperimentAlignment, compatible_records
from .form_options import AdvancedOptions
from .phase_display import display_phase
from .theme_tokens import COLORS

def open_comparison(window, selected=None):
    dialog=getattr(window,'_result_comparison',None)
    if dialog is None:dialog=ComparisonDialog(window);window._result_comparison=dialog
    dialog.refresh()
    if selected:
        first, second = selected
        index = dialog.a.findData(first)
        if index < 0 or dialog.a.findData(second) < 0:
            window.statusBar().showMessage('Elegí dos señales o dos sistemas para comparar.')
            return
        dialog.a.setCurrentIndex(index)
        match = dialog.b.findData(second)
        dialog.b.setCurrentIndex(match)
        if match < 0:
            dialog.state.setText('La pareja seleccionada no es compatible. Revisá el dominio, las unidades y la alineación.')
            dialog.calculate_button.setEnabled(False)
        else:
            dialog.calculate_button.setEnabled(True)
    dialog.show();dialog.raise_();dialog.activateWindow()


from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QComboBox,QPushButton,QFormLayout,QLineEdit,QTabWidget,QWidget,QLabel,QMessageBox,QFileDialog
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from .report_view import ReportView,report_panel


class ComparisonDialog(QDialog):
    def __init__(self,window):
        super().__init__(window);self.owner=window;self.data=None;self.setWindowTitle('Comparar resultados · SignalLab');self.resize(850,660)
        root=QVBoxLayout(self);form=QFormLayout();root.addLayout(form);self.a=QComboBox();self.b=QComboBox();form.addRow('Resultado A',self.a);form.addRow('Resultado B',self.b)
        self.alignment=QComboBox()
        for label, mode in (('Índices n','index'),('Tiempo físico (s)','physical'),('Modelo–experimento','experimental')):
            self.alignment.addItem(label,mode)
        self.alignment_label=QLabel('Alineación de muestras');form.addRow(self.alignment_label,self.alignment)
        self.alignment.hide();self.alignment_label.hide()
        self.experimental=QWidget()
        settings=QFormLayout(self.experimental);settings.setContentsMargins(0,0,0,0)
        self.frequency_reference=QComboBox()
        self.frequency_reference.addItem('Banda base de cada registro','baseband')
        self.frequency_reference.addItem('Trasladar B al centro de A','center')
        settings.addRow('Referencia de frecuencia',self.frequency_reference)
        self.amplitude_reference=QComboBox()
        self.amplitude_reference.addItem('Unidades de amplitud registradas','native')
        self.amplitude_reference.addItem('Potencia calibrada (W)','calibrated')
        settings.addRow('Referencia de amplitud',self.amplitude_reference)
        numeric = (
            ('time_shift_s','Sumar al tiempo de B (s)','0'), ('clock_ppm','Corregir Fs de B (ppm)','0'),
            ('frequency_shift_hz','Traslado adicional de B (Hz)','0'), ('phase_rad','Fase inicial de B (rad)','0'),
            ('gain','Ganancia lineal de B','1'),
        )
        self.corrections={}
        for key,label,default in numeric:
            field=QLineEdit();field.setAccessibleName(label);field.setPlaceholderText(default)
            settings.addRow(label,field);self.corrections[key]=field
        self.experimental_options=AdvancedOptions(settings, self.corrections.values())
        self.experimental_options.button.setText('Correcciones de B')
        form.addRow(self.experimental);self.experimental.hide()
        self.frequency_box=QWidget();row=QHBoxLayout(self.frequency_box);row.setContentsMargins(0,0,0,0);self.start=QLineEdit('0');self.stop=QLineEdit('pi');self.count=QLineEdit('2001');self.unit=QLabel()
        for name,field in [('Desde',self.start),('Hasta',self.stop),('Puntos',self.count)]:field.setAccessibleName(name);row.addWidget(QLabel(name));row.addWidget(field)
        row.addWidget(self.unit);form.addRow('Frecuencias comunes',self.frequency_box);self.frequency_label=form.labelForField(self.frequency_box)
        row=QHBoxLayout();self.mode=QComboBox();self.mode.addItems(['Parte real e imaginaria','Módulo y fase']);self.calculate_button=QPushButton('Comparar');self.calculate_button.setObjectName('primary');row.addStretch();row.addWidget(self.calculate_button);root.addLayout(row)
        from .result_state import ResultState
        self.state=ResultState([self.a,self.b,self.start,self.stop,self.count,self.alignment,self.frequency_reference,
                                self.amplitude_reference,*self.corrections.values()],self.calculate_button);root.addWidget(self.state)
        bar=QHBoxLayout();bar.addStretch();self.export_button=QPushButton('Exportar comparación CSV…');self.export_button.setEnabled(False);self.export_button.clicked.connect(self.export_comparison);bar.addWidget(self.export_button);root.addLayout(bar)
        self.tabs=QTabWidget();root.addWidget(self.tabs,1);self.report=ReportView();self.tabs.addTab(report_panel(self.report),'Informe');plot=QWidget();layout=QVBoxLayout(plot);self.figure=Figure();self.canvas=FigureCanvasQTAgg(self.figure);self.toolbar=NavigationToolbar2QT(self.canvas,plot);layout.addWidget(self.toolbar);layout.addWidget(self.canvas,1);self.tabs.addTab(plot,'Gráfico')
        self.trace_mode = QComboBox()
        self.trace_mode.addItems(['Superponer A y B', 'Diferencia B−A', 'Lado a lado · eje común'])
        self.trace_mode.currentIndexChanged.connect(self.draw)
        self.part=QComboBox();self.part.addItems(['Parte ordinaria','Pesos de Dirac']);self.part.setEnabled(False);self.part.currentIndexChanged.connect(self.draw)
        from .figure_representation import register_choices
        register_choices(self.canvas, ('Trazas',self.trace_mode), ('Componentes',self.mode),
                         ('Parte',self.part), menu_only=True)
        from .plot_view import install_enlarge
        install_enlarge(self.toolbar)
        self.a.currentIndexChanged.connect(self.choose_b);self.mode.currentIndexChanged.connect(self.draw);self.calculate_button.clicked.connect(self.calculate)
        self.b.currentIndexChanged.connect(lambda index: self.calculate_button.setEnabled(index >= 0))
        self.alignment.currentIndexChanged.connect(self.choose_b)
        self.amplitude_reference.currentIndexChanged.connect(self.choose_b)
        self.report.setPlainText('Elegí dos resultados compatibles. Las señales conservan sus índices y los sistemas usan las mismas frecuencias.')

    def refresh(self):
        selected=self.a.currentData();self.descriptions={};self.titles={};self.a.blockSignals(True);self.a.clear()
        for record in self.owner.project.headers(include_archived=False):
            if record['kind'] not in ('signal','system'):continue
            self.descriptions[record['id']]=self.owner.project.describe(record['id']);self.titles[record['id']]=record['title'];self.a.addItem(record['title'],record['id'])
        index=self.a.findData(selected);self.a.setCurrentIndex(index if index>=0 else 0);self.a.blockSignals(False);self.choose_b()

    def choose_b(self,*_):
        selected=self.b.currentData();self.b.clear();key=self.a.currentData();a=self.descriptions.get(key,{})
        discrete=a.get('domain')=='discrete'
        clock=a.get('physical_clock') or {}
        eligible=a.get('data_kind')=='temporal' and {'sample_rate_hz','time_start_s'}<=clock.keys()
        self.alignment.model().item(2).setEnabled(eligible)
        if not eligible and self.alignment.currentData()=='experimental':
            from PySide6.QtCore import QSignalBlocker
            with QSignalBlocker(self.alignment):
                self.alignment.setCurrentIndex(0)
        experimental=discrete and self.alignment.currentData()=='experimental'
        self.experimental.setVisible(experimental)
        self.experimental.setProperty('calculationInput',experimental)
        for candidate,b in self.descriptions.items():
            if candidate==key or not a:
                continue
            accepted=(compatible_records(a,b,amplitude_reference=self.amplitude_reference.currentData())
                      if experimental else compatible_descriptions(a,b))
            if accepted:
                self.b.addItem(self.titles[candidate],candidate)
        index=self.b.findData(selected)
        if index>=0:self.b.setCurrentIndex(index)
        self.alignment.setVisible(discrete);self.alignment_label.setVisible(discrete)
        self.alignment.setProperty('calculationInput',discrete)
        systems=a.get('kind')=='system';self.frequency_box.setVisible(systems);self.frequency_label.setVisible(systems);self.calculate_button.setEnabled(self.b.count()>0)
        for field in (self.start,self.stop,self.count):field.setProperty('calculationInput',systems)
        if systems:
            digital=a['domain']=='digital';self.unit.setText('rad/muestra' if digital else 'rad/s')
            if getattr(self,'_digital',None)!=digital:self.stop.setText('pi' if digital else '10');self._digital=digital
        if not self.b.count():
            if experimental:
                needed = ('calibración registrada en ambos' if self.amplitude_reference.currentData()=='calibrated'
                          else 'las mismas unidades de amplitud')
                self.state.setText(f'Elegí dos registros con reloj físico, representación compatible y {needed}.')
            else:
                self.state.setText('Guardá dos resultados con dominio, unidades y convenciones compatibles.')

    def adjustment(self):
        from .numeric_input import real_field

        numbers={key:real_field(field,default=1. if key=='gain' else 0.) for key,field in self.corrections.items()}
        return ExperimentAlignment(**numbers,frequency_reference=self.frequency_reference.currentData(),
                                   amplitude_reference=self.amplitude_reference.currentData())

    def calculate(self):
        try:
            from .comparison_application import ComparisonRequest, run_comparison, store_comparison
            from .numeric_input import real_field,integer_field
            project=self.owner.project
            ka,kb=self.a.currentData(),self.b.currentData()
            source=project.describe(ka)
            if source['kind']=='system':
                start,stop,count=real_field(self.start),real_field(self.stop),integer_field(self.count,minimum=2)
                from .validation import ordered_interval
                ordered_interval(self.start,self.stop,start,stop)
                request=ComparisonRequest(ka,kb,start=start,stop=stop,count=count)
            else:
                alignment=self.alignment.currentData() if source['domain']=='discrete' else 'index'
                request=ComparisonRequest(ka,kb,alignment=alignment,experiment=self.adjustment() if alignment=='experimental' else None)
            snapshot=self.state.snapshot()
            def accept(execution):
                journal=getattr(self.owner,'_result_journal',None)
                if journal is not None:journal.reported(execution,outputs_registered=True)
                if self.owner.project is not project:return
                key=store_comparison(project,execution,tool=journal.origin if journal is not None else None)
                register=getattr(self.owner,'register_publication',None)
                if register is not None:register(key,execution.document)
                data=execution.data
                self.data=data;self.export_button.setEnabled(bool(len(data['trace']['coordinates'])) or bool(data.get('impulse_trace') is not None and len(data['impulse_trace']['coordinates'])));self.report.set_readable(summary(data));self.state.accept(snapshot)
                has_impulses=data.get('impulse_trace') is not None;self.part.setEnabled(has_impulses)
                if not has_impulses:self.part.setCurrentIndex(0)
                self.draw()
                self.tabs.setCurrentIndex(0)
            self.owner._run_operation('Comparando resultados…',lambda:run_comparison(project,request),accept)
        except (ValueError,KeyError) as exc:QMessageBox.warning(self,'Revisá la comparación',str(exc))

    def export_comparison(self):
        if self.data is None:return
        path,_=QFileDialog.getSaveFileName(self,'Exportar puntos comunes y diferencia','comparacion.csv','CSV (*.csv)')
        if not path:return
        try:
            from .comparison_trace import export_csv
            export_csv(path,self.data['trace'],self.data.get('impulse_trace'))
        except (OSError,ValueError) as exc:QMessageBox.warning(self,'No se pudo exportar',str(exc))

    def draw(self,*_):
        if self.data is None:return
        from .signal_plot import plot_samples,configure_signal_axis,configure_axis,is_discrete_plot
        from .ui import SignalLabWindow
        self.figure.clear()
        polar = self.mode.currentIndex() == 1
        separate = self.trace_mode.currentIndex() == 2
        columns = self.figure.subplots(2, 2 if separate else 1, sharex=True, squeeze=False).T
        axes = columns[0]
        # The comparison service has already validated the domains and units.
        # Only the explicitly selected side-by-side view links both columns.
        panels = columns if separate else (axes, axes)
        colors = (COLORS['blue'], COLORS['amber'])
        impulse_view=self.part.currentIndex()==1 and self.data.get('impulse_trace') is not None
        if impulse_view:
            trace=self.data['impulse_trace'];coordinates=trace['coordinates']
            curves=[('B−A',trace['error'])] if self.trace_mode.currentIndex()==1 else [('A',trace['a']),('B',trace['b'])]
            for panel, color, (name, values) in zip(panels, colors, curves):
                for axis,curve in zip(panel,(abs(values),np.where(abs(values)>0,np.angle(values),np.nan)) if polar else (values.real,values.imag)):
                    plot_samples(axis,coordinates,curve,discrete=True,label=name+' · peso',color=color,
                                 phase=polar and axis is panel[1])
                    configure_axis(axis,units=trace['units'],label=trace['label'])
            axes[0].set_title('Pesos de Dirac · no son alturas de muestras',fontsize=9)
        elif self.trace_mode.currentIndex()==1 or 'experimental_basis' in self.data:
            trace=self.data['trace'];coordinates=trace['coordinates']
            difference=self.trace_mode.currentIndex()==1
            curves=[('B−A',trace['error'])] if difference else [('A',trace['a']),('B alineada',trace['b'])]
            for panel, color, (label, values) in zip(panels, colors, curves):
                for axis,curve in zip(panel,(abs(values),np.where(abs(values)>0,np.angle(values),np.nan)) if polar else (values.real,values.imag)):
                    plot_samples(axis,coordinates,curve,discrete=trace['discrete'],label=label,color=color,
                                 phase=polar and axis is panel[1])
            for axis in self.figure.axes:
                configure_axis(axis,discrete_index=trace['index'],units=trace['units'],label=trace['label'],index_symbol='k' if trace['units'] in ('k','bin k') else 'n')
            if not len(coordinates):axes[0].text(.5,.5,'Sin coordenadas almacenadas comunes',ha='center',transform=axes[0].transAxes)
            elif difference and trace['overflow_count']:axes[0].set_title('Sólo diferencias finitas · consultá el informe para los puntos omitidos',fontsize=9)
        elif 'signals' in self.data:
            physical=self.data.get('alignment')=='physical'
            for panel, letter, color, source in zip(panels, ('A','B'), colors, self.data['signals']):
                ids=SignalLabWindow._plot_indices(source.values);v=source.values[ids];phase=display_phase(source,v) if polar else None
                for axis,values,component in zip(panel,(abs(v),phase) if polar else (v.real,v.imag),('magnitude','phase') if polar else ('real','imag')):
                    coordinates=physical_axis(source) if physical else source.axis
                    plot_samples(axis,coordinates[ids],values,discrete=is_discrete_plot(source),label=letter+' · '+source.name,
                                 color=color,phase=component=='phase',source=None if physical else source,component=component)
            for panel in columns:
                if physical:configure_axis(panel[-1],units='s',label='Tiempo físico (s)')
                else:configure_signal_axis(panel[-1],self.data['signals'][0])
        else:
            for panel, letter, color, values, system in zip(panels, ('A','B'), colors, self.data['responses'], self.data['systems']):
                phase=np.where(np.isfinite(values)&(abs(values)>0),np.angle(values),np.nan)
                for axis,curve in zip(panel,(abs(values),phase) if polar else (values.real,values.imag)):
                    plot_samples(axis,self.data['omega'],curve,label=letter+' · '+system.name,color=color,
                                 phase=polar and axis is panel[1])
            for panel in columns:
                configure_axis(panel[-1],units=self.data['units'],label='Frecuencia angular ('+self.data['units']+')')
        if self.data.get('impulse_trace') is not None and not impulse_view:
            axes[0].set_title('Parte ordinaria · elegí Pesos de Dirac para consultar los impulsos',fontsize=9)
        labels=(('Módulo del peso','Ángulo del peso (rad)') if polar else ('Peso real','Peso imaginario')) if impulse_view else ('Módulo','Fase (rad)') if polar else ('Parte real','Parte imaginaria')
        if basis:=self.data.get('experimental_basis'):
            units=basis['amplitude_units']
            labels=(f'{labels[0]} ({units})',labels[1] if polar else f'{labels[1]} ({units})')
        if separate:
            for panel, letter in zip(columns, ('A', 'B')):
                panel[0].set_title(letter, loc='left', fontsize=10, fontweight='bold', color=COLORS['text'])
        for panel in columns:
            for axis, label in zip(panel, labels):
                axis.set_ylabel(label)
                axis.grid(alpha=.25)
                axis.legend()
        from .vertical_ranges import restore_ranges
        restore_ranges(self.figure)
        self.canvas.draw_idle()
