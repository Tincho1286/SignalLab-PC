"""Consistent independent inputs for continuous and discrete transformations."""
from PySide6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QFormLayout,QLineEdit,QLabel,QPushButton,QScrollArea,QTabWidget
from .validation import invalid,passive_fields,show_input_error
from .numeric_input import complex_field,real_field,integer_field
from .result_state import ResultState
from .result_summary import signal_summary,Section,Formula,number
from .signal_transformations import transform_definition,transform_signal

TITLES={'shift':'Desplazar señal','reverse':'Invertir señal','scale':'Ajustar amplitud','parity':'Obtener partes par e impar','affine':'Transformación afín'}

class SignalTransformPanel(QWidget):
    def __init__(self,window,domain,operation):
        super().__init__();self.window=window;self.domain_name=domain;self.operation=operation;self.result=None;self.input_result=None;self.input_key=None;self._original_shown=None
        from .toolbox import LocalInput,ResultView
        root=QHBoxLayout(self);root.setContentsMargins(6,6,6,6);controls=QWidget();layout=QVBoxLayout(controls);layout.setContentsMargins(4,4,4,4)
        self.source=LocalInput('Señal x[n]' if domain=='discrete' else 'Señal x(t)',domain);self.source.bind_project(window);layout.addWidget(self.source)
        self.help_fields = self.source.guide_controls()
        form=QFormLayout();form.setProperty('stackFields',True);layout.addLayout(form);self.amplitude=QLineEdit('1');self.scale=QLineEdit('1');self.delay=QLineEdit('0');fields=[]
        self.offset=QLineEdit('0')
        if operation in ('scale','affine'):
            form.addRow('Factor de amplitud A',self.amplitude)
            form.addRow('Desplazamiento vertical B',self.offset)
            fields.extend((self.amplitude,self.offset))
        if operation=='affine':form.addRow('Escala temporal a',self.scale);fields.append(self.scale)
        if operation in ('shift','affine'):form.addRow('Desplazamiento m (muestras enteras)' if domain=='discrete' else 'Desplazamiento t₀ (s)',self.delay);fields.append(self.delay)
        self.explanation=QLabel();self.explanation.setWordWrap(True);layout.addWidget(self.explanation)
        if operation=='shift':self.delay.textChanged.connect(self.explain)
        self.explain()
        self.calculate_button=QPushButton(TITLES[operation]);self.calculate_button.setObjectName('primary');self.calculate_button.clicked.connect(self.calculate);layout.addWidget(self.calculate_button)
        self.result_state=ResultState(fields,self.calculate_button,[self.source]);layout.insertWidget(0,self.result_state)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);root.addWidget(scroll,1)
        self.tabs=QTabWidget();self.output=ResultView();self.original=ResultView();self.tabs.addTab(self.output,'Partes par e impar' if operation=='parity' else 'Señal transformada');self.tabs.addTab(self.original,'Señal original');root.addWidget(self.tabs,2)
        self.tabs.currentChanged.connect(self.show_original)
    def parameters(self):
        amplitude=complex_field(self.amplitude) if self.operation in ('scale','affine') else 1
        offset=complex_field(self.offset) if self.operation in ('scale','affine') else 0
        scale=real_field(self.scale) if self.operation=='affine' else 1
        if scale==0:invalid(self.scale,'La escala temporal a debe ser distinta de cero.','a = 0 requiere conocer x(0) y definir otra ventana de salida.',value=self.scale.text())
        delay=(integer_field(self.delay) if self.domain_name=='discrete' else real_field(self.delay)) if self.operation in ('shift','affine') else 0
        return amplitude,scale,delay,offset
    @passive_fields()
    def explain(self,*_):
        try:
            if self.operation=='shift':
                delay=integer_field(self.delay) if self.domain_name=='discrete' else real_field(self.delay)
                unit='muestras' if self.domain_name=='discrete' else 's'
                text='Sin desplazamiento.' if delay==0 else 'Desplaza '+number(abs(delay))+' '+unit+' hacia la '+('derecha.' if delay>0 else 'izquierda.')
            elif self.operation=='reverse':text='Refleja el registro alrededor de '+('n=0.' if self.domain_name=='discrete' else 't=0.')+' Los valores conservan su amplitud.'
            elif self.operation=='scale':text='Multiplica los valores por A y suma B. Para desplazar sin escalar, dejá A = 1.'
            elif self.operation=='parity':text='x = x_par + x_impar. La reflexión usa la fórmula completa si existe. Un registro de muestras se extiende con ceros.'
            else:text='y(t) = A·x(a·(t−t₀)) + B. El factor a cambia el eje temporal y B desplaza la señal en amplitud.'
            self.explanation.setText(text)
        except (ValueError,MemoryError,TimeoutError):self.explanation.setText('Completá el desplazamiento para conocer su dirección.')
    def show_original(self,*_):
        if self.tabs.currentIndex()==1 and self.input_result is not None and self._original_shown is not self.input_result:
            self.original.show_result(self.input_result);self.original.result_ids=[self.input_key];self._original_shown=self.input_result
    def calculate(self):
        try:
            amplitude,scale,delay,offset=self.parameters()
            source,register_source=self.source.capture_input()
            snapshot=self.result_state.snapshot();operation=self.operation;discrete=self.domain_name=='discrete';explanation=self.explanation.text()
            def accept(result):
                parent=register_source()
                self.result=result;self.input_result=source;self.input_key=parent;self._original_shown=None
                values=result if isinstance(result,tuple) else (result,)
                keys=[self.window.publish(value,operation=TITLES[operation],parents=[parent] if parent else []) for value in values]
                if operation=='parity':relations=['x_e[n] = (x[n]+x[-n])/2','x_o[n] = (x[n]-x[-n])/2'] if discrete else ['x_e(t) = (x(t)+x(-t))/2','x_o(t) = (x(t)-x(-t))/2']
                elif operation=='shift':relations=['y[n] = x[n-('+str(delay)+')]'] if discrete else ['y(t) = x(t-('+str(delay)+'))']
                elif operation=='reverse':relations=['y[n] = x[-n]'] if discrete else ['y(t) = x(-t)']
                elif operation=='scale':relations=['y[n] = ('+number(amplitude)+')*x[n]'] if discrete else ['y(t) = ('+number(amplitude)+')*x(t)']
                else:relations=['y(t) = ('+number(amplitude)+')*x(('+number(scale)+')*(t-('+number(delay)+')))']
                if offset:relations[0]+=' + ('+number(offset)+')'
                summary=signal_summary(result,TITLES[operation]);summary.sections.insert(-1,Section('Transformación aplicada',formulas=[Formula(value,value) for value in relations]))
                scope=values[0].metadata.get('scope','La secuencia vale cero fuera del intervalo de salida.')
                if discrete and not values[0].full_definition and offset:
                    scope='El desplazamiento vertical B se aplica dentro de los índices del registro; la extensión fuera del resultado es cero.'
                summary.sections.append(Section('Interpretación',paragraphs=[explanation,scope]))
                self.output.show_result(result,summary=summary);self.output.result_ids=keys
                from .result_expressions import publish_signal_definition
                from .finite_formula import publish
                formula_keys=[]
                for index,(value,key) in enumerate(zip(values,keys,strict=True)):
                    label=('Fórmula de la parte par','Fórmula de la parte impar')[index] if operation=='parity' else 'Fórmula del resultado'
                    formula=publish_signal_definition(self.window,value,operation=TITLES[operation],parents=[key],title=label) if value.full_definition else publish(self.window,value,parent=key,operation=TITLES[operation])
                    if formula is not None:formula_keys.append((label,formula))
                self.output.formula_keys=formula_keys
                self.tabs.setCurrentIndex(0);self.result_state.accept(snapshot)
            parameters=dict(amplitude=amplitude,time_scale=scale,delay=delay,offset=offset)
            fields={}
            if operation in ('scale','affine'):fields.update(amplitude=self.amplitude.text(),offset=self.offset.text())
            if operation in ('shift','affine'):fields['delay']=self.delay.text()
            if operation=='affine':fields['time_scale']=self.scale.text()
            def calculate():
                result=transform_signal(source,operation,**parameters)
                return transform_definition(source,result,operation,parameter_sources=fields,**parameters)
            self.window._run_operation('Transformando señal…',calculate,accept)
        except Exception as exc:show_input_error(self,'Revisá la transformación',exc)
