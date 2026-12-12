"""Densidad de energía desde una señal local o un espectro definido aquí."""
import numpy as np
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QComboBox,QLineEdit,QPushButton,QLabel,QScrollArea,QSplitter
from PySide6.QtCore import Qt
from .validation import show_input_error
from .form_options import AdvancedOptions, automatic_entry
from .numeric_input import real_field,integer_field
from . import fourier
from .result_state import ResultState

class EnergyDensityPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.results=[]
        from .toolbox import LocalInput,ResultView
        root=QHBoxLayout(self);root.setContentsMargins(0,0,0,0);split=QSplitter(Qt.Orientation.Horizontal);split.setChildrenCollapsible(False);root.addWidget(split)
        controls=QWidget();form=QFormLayout(controls);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.input_kind=QComboBox();self.input_kind.addItems(['Señal discreta x[n]','Señal continua x(t)','Espectro X(ω) definido por mí']);form.addRow('Partir de',self.input_kind)
        self.inputs=[LocalInput('Señal discreta','discrete'),LocalInput('Señal continua','continuous'),LocalInput('Espectro complejo','frequency')]
        self.inputs[2].accepted_kinds={'spectrum','frequency_values'}
        self.inputs[2].accepted_units={'rad/s','rad/muestra'}
        for source in self.inputs:source.bind_project(window);form.addRow(source)
        self.example_fields=dict(zip(('discrete_input','continuous_input','spectrum_input'),self.inputs,strict=True))
        self.help_fields={f'{prefix}_{name}': control
                          for prefix,source in zip(('discrete','continuous','spectrum'),self.inputs,strict=True)
                          for name,control in source.guide_controls().items()}
        self.help_fields['spectrum_frequency_units']=self.inputs[2].frequency_units
        self.w0=automatic_entry('el espectro empieza en −π.');self.w1=automatic_entry('el espectro termina en π.')
        self.points=automatic_entry('se evalúa el espectro en 1025 frecuencias.')
        form.addRow('Frecuencia inicial',self.w0);form.addRow('Frecuencia final',self.w1);form.addRow('Puntos del espectro',self.points)
        self.grid_options=AdvancedOptions(form,(self.w0,self.w1,self.points))
        self.note=QLabel();self.note.setWordWrap(True);form.addRow(self.note)
        button=QPushButton('Calcular densidad de energía');button.setObjectName('primary');button.clicked.connect(self.calculate)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);scroll.setMinimumWidth(300);left=QWidget();left_box=QVBoxLayout(left);left_box.setContentsMargins(0,0,0,0);left_box.addWidget(scroll,1);left_box.addWidget(button);split.addWidget(left)
        right=QWidget();out=QVBoxLayout(right);self.state=ResultState([self.input_kind,self.w0,self.w1,self.points],button,self.inputs);out.addWidget(self.state)
        self.selector=QComboBox();self.selector.addItems(['Densidad de energía |X|²','Espectro complejo X']);self.selector.currentIndexChanged.connect(self.display);out.addWidget(self.selector)
        self.view=ResultView();out.addWidget(self.view,1);split.addWidget(right);split.setSizes([370,850]);split.setStretchFactor(1,1)
        from .figure_representation import register_choices
        register_choices(self.view.canvas, ('Resultado', self.selector))
        self.form=form;self.input_kind.currentIndexChanged.connect(self.update_inputs);self.update_inputs()
    def update_inputs(self,*_):
        index=self.input_kind.currentIndex()
        for i,source in enumerate(self.inputs):self.form.setRowVisible(source,i==index)
        for field in (self.w0,self.w1,self.points):self.grid_options.set_relevant(field,index!=2)
        unit='rad/muestra' if index==0 else 'rad/s'
        self.grid_options.form.labelForField(self.w0).setText('Frecuencia inicial ('+unit+')')
        self.grid_options.form.labelForField(self.w1).setText('Frecuencia final ('+unit+')')
        self.note.setText('Ingresá la señal temporal para calcular X y su densidad |X|².' if index!=2 else 'Ingresá X con su eje de frecuencia. La herramienta calcula |X|².')
    def receive(self,value,key=None):
        index={'discrete':0,'continuous':1,'frequency':2}[value.domain];self.input_kind.setCurrentIndex(index);self.inputs[index].set_source(value,key)
        return self.inputs[index]
    def calculate(self):
        try:
            index=self.input_kind.currentIndex();source=self.inputs[index].read();parents=[self.inputs[index].reference_id] if self.inputs[index].reference_id else []
            args=(real_field(self.w0,default=-np.pi),real_field(self.w1,default=np.pi),integer_field(self.points,minimum=2,default=1025)) if index!=2 else None
            snapshot=self.state.snapshot()
            def compute():
                spectrum=fourier.dtft(source,*args) if index==0 else fourier.ctft(source,*args) if index==1 else source
                density=fourier.energy_density(spectrum)
                report=fourier.energy_report(spectrum,source if index!=2 else None,density)
                return density,spectrum,report
            def accept(result):
                density,spectrum,self.energy_report=result
                spectrum_id=self.window.publish(spectrum,operation='Espectro para densidad de energía',parents=parents)
                self.window.publish(density,operation='Densidad de energía',parents=[spectrum_id]);self.window.publish({'report':self.energy_report},operation='Informe de energía y Parseval',parents=[spectrum_id]);self.results=[density,spectrum];self.display();self.state.accept(snapshot)
            self.window._run_operation('Calculando espectro y densidad de energía…',compute,accept)
        except Exception as exc:show_input_error(self,'Revisá la entrada',exc)
    def display(self,*_):
        if self.results:
            from .result_summary import Section,signal_summary

            value=self.results[self.selector.currentIndex()]
            summary=signal_summary(value)
            summary.sections.insert(0,Section('Energía y Parseval',paragraphs=self.energy_report.splitlines()[1:]))
            self.view.show_result(value,summary=summary)
