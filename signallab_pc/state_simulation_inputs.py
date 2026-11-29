"""Qt input widgets for independently sourced state-space channels."""

from PySide6.QtCore import Signal as QtSignal
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QComboBox,QStackedWidget

from .resources import ensure_working_set
from .state_grid import SimulationInputs, prepare_inputs


class StateInputSources(QWidget):
    """One visible channel at a time; drafts survive channel/domain changes."""
    textChanged=QtSignal()
    def __init__(self,window):
        super().__init__();self.owner=window;self.kind='continuous';self.count=0;self.banks={'continuous':{},'discrete':{}}
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.channel=QComboBox();self.channel.setAccessibleName('Canal de entrada del modelo');layout.addWidget(self.channel)
        self.stack=QStackedWidget();layout.addWidget(self.stack)
        self.note=QLabel();self.note.setWordWrap(True);layout.addWidget(self.note)
        self.channel.currentIndexChanged.connect(self.show_channel)
    def configure(self,count,discrete):
        kind='discrete' if discrete else 'continuous'
        if self.kind==kind and self.count==count:return
        ensure_working_set(max(1,count),bytes_per_sample=128,live_arrays=8)
        selected=self.channel.currentIndex();self.kind=kind;self.count=count
        self.channel.blockSignals(True);self.channel.clear()
        for index in range(count):self.channel.addItem('Entrada u'+str(index+1),index)
        self.channel.setCurrentIndex(min(max(0,selected),count-1));self.channel.blockSignals(False)
        self.channel.setVisible(count>1)
        self.note.setText('Cada canal admite fórmula, muestras, archivo o un resultado. Todos deben usar el mismo intervalo y cantidad de muestras. En discreto, n es entero; T fija el reloj físico.' if count else 'Completá B y D para definir las entradas del modelo.')
        self.stack.setVisible(count>0);self.show_channel();self.textChanged.emit()
    def field(self,index,*,kind=None):
        kind = self.kind if kind is None else kind
        bank=self.banks[kind]
        if index not in bank:
            from .toolbox import LocalInput
            field=LocalInput('Entrada u'+str(index+1)+('[n]' if kind=='discrete' else '(t)'),kind);field.bind_project(self.owner)
            field.expression.setText('1');field.count.setText('501');field.step.setText('0.01');field.layout().setContentsMargins(0,4,0,0)
            if index and 0 in bank:
                for name in ('origin','count','step'):getattr(field,name).setText(getattr(bank[0],name).text())
            for item in (field.mode,field.expression,field.samples,field.origin,field.count,field.step):
                signal=item.currentIndexChanged if item is field.mode else item.textChanged
                signal.connect(lambda *_:self.textChanged.emit())
            field.sourceChanged.connect(self.textChanged.emit);bank[index]=field;self.stack.addWidget(field)
        return bank[index]
    def show_channel(self,*_):
        index=self.channel.currentIndex()
        if index>=0:self.stack.setCurrentWidget(self.field(index))
    def read(self):
        return [self.field(index).read() for index in range(self.count)]
    def reference_ids(self):
        return [self.field(index).reference_id for index in range(self.count)]
    def text(self):
        bank=self.banks[self.kind]
        rows=[(index,field.mode.currentIndex(),field.expression.text(),field.samples.text(),field.origin.text(),field.count.text(),field.step.text(),getattr(field,'source_revision',0)) for index,field in bank.items() if index<self.count]
        return repr((self.kind,self.count,sorted(rows)))
