"""Correlación y convolución de expresiones, con informe y gráfico."""
from PySide6.QtWidgets import QWidget,QHBoxLayout,QFormLayout,QLineEdit,QComboBox,QPushButton,QLabel,QScrollArea
from .expression_editor import ExpressionEditor
from .symbolic_process import run_request
from .calculation_mode import CalculationMode, resolve
from .calculation_mode_input import method_selector, selected_method

class ConvolutionAlgebraPanel(QWidget):
    def __init__(self,window,correlation=False):
        super().__init__();self.window=window;self.correlation=correlation;root=QHBoxLayout(self)
        controls=QWidget();form=QFormLayout(controls);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.left=ExpressionEditor('exp(-t^2)' if correlation else 'exp(-t)*Step(t)',symbolic=True);self.right=ExpressionEditor('exp(-t^2)' if correlation else 'exp(-2*t)*Step(t)',symbolic=True)
        self.help_fields = {prefix+name: control
                            for prefix, editor in (('first_', self.left), ('second_', self.right))
                            for name, control in editor.guide_controls().items()}
        from .expression_import import install_expression_import
        for editor in (self.left,self.right):
            editor.setProperty('variableHint','t')
            install_expression_import(editor,window,['t'])
        form.addRow('Primera señal x(t)',self.left);form.addRow('Segunda señal y(t)' if correlation else 'Respuesta h(t)',self.right)
        self.left.setToolTip('Ingresá una expresión en t, en segundos. Ejemplo: exp(-t)*Step(t).')
        self.right.setToolTip('Ingresá una expresión en t, en segundos. Ejemplo: exp(-2*t)*Step(t).')
        self.support=QComboBox();self.support.addItems(['Entradas causales: cero para t < 0','Bilateral: soporte incluido en las expresiones']);self.support.setCurrentIndex(1);form.addRow('Soporte',self.support)
        if correlation:form.setRowVisible(self.support,False)
        self.period=QLineEdit()
        self.method=method_selector()
        form.insertRow(0,'Método de cálculo',self.method)
        inputs=[self.left,self.right,self.support,self.period,self.method]
        if correlation:
            from .period_input import PeriodInput
            from .signal_period import formula_period

            self.model=QComboBox()
            self.model.addItems(['Automática','Periódica','Bilateral'])
            form.addRow('Correlación',self.model)
            form.addRow('Período común T (s)',self.period)
            form.labelForField(self.period).setBuddy(self.period)
            self.period_input=PeriodInput(self.period,lambda:formula_period(self.left.text(),'continuous',self.right.text()),
                                          self.left.textChanged,self.right.textChanged,active=False)
            def show_period(index):
                self.period_input.set_active(index!=2)
                form.setRowVisible(self.period,index!=2)
                self.period.setProperty('calculationInput',index!=2)
            self.model.currentIndexChanged.connect(show_period)
            self.model.setCurrentIndex(2)
            inputs.append(self.model)
        note=QLabel('Bilateral integra sobre todo el eje temporal. Elegí Periódica para integrar un ciclo común, o Automática para detectarlo.' if correlation else 'Bilateral integra sobre todo el eje: incluí el soporte en las fórmulas con escalones o tramos. Causal supone cero antes de t=0.');note.setWordWrap(True);form.addRow(note)
        axis = 'Retardo' if correlation else 'Tiempo'
        self.plot_start = QLineEdit()
        self.plot_stop = QLineEdit()
        for field, edge in ((self.plot_start, 'inicial'), (self.plot_stop, 'final')):
            field.setPlaceholderText('Automático')
            field.setToolTip('Para elegir el intervalo, completá ambos extremos. Estos límites solo afectan el gráfico.')
            form.addRow(f'{axis} {edge} del gráfico (s)', field)
            inputs.append(field)
        from .form_options import AdvancedOptions
        self.plot_options = AdvancedOptions(form, (self.plot_start, self.plot_stop))
        self.calculate_button=QPushButton('Calcular correlación' if correlation else 'Calcular convolución');self.calculate_button.setObjectName('primary');self.calculate_button.clicked.connect(self.calculate);form.addRow(self.calculate_button)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);root.addWidget(scroll,1)
        from .toolbox import ResultView
        self.result = ResultView()
        root.addWidget(self.result, 2)
        from .result_state import ResultState
        self.result_state=ResultState(inputs,self.calculate_button);form.insertRow(0,self.result_state)

    def calculate(self):
        request=dict(operation='continuous_correlation' if self.correlation else 'continuous_convolution',left=self.left.text(),right=self.right.text(),causal=self.support.currentIndex()==0)
        from .expression_import import expression_context
        from .numeric_input import real_field
        from .validation import FieldError, invalid, show_input_error

        parents,conditions=expression_context(self.left,self.right);request['input_conditions']=conditions
        try:
            for editor in (self.left,self.right):
                if not editor.text().strip():
                    invalid(editor, 'falta la fórmula de esta señal.', 'Ingresá una función en t o cargá una expresión desde Resultados.')
            if self.correlation and self.model.currentIndex()!=2:
                request['period']=self.period_input.text(required=self.model.currentIndex()==1)
            request['plot_window'] = []
            if self.plot_start.text().strip() or self.plot_stop.text().strip():
                for field in (self.plot_start, self.plot_stop):
                    if not field.text().strip():
                        invalid(field, 'falta este extremo del intervalo.',
                                'Completá ambos límites o dejalos vacíos para usar el intervalo automático.')
                start, stop = real_field(self.plot_start), real_field(self.plot_stop)
                if stop <= start:
                    invalid(self.plot_stop, f'{self.plot_stop.text()} debe ser mayor que {self.plot_start.text()}.')
                request['plot_window'] = [start, stop]
        except FieldError as exc:
            show_input_error(self, 'Revisá los datos', exc)
            return
        calculated_inputs=self.result_state.snapshot()

        method=selected_method(self.method)

        def numeric():
            return run_request({**request,'operation':'convolution_numerical','integral':request['operation']})

        def accept(outcome):
            if outcome.method is CalculationMode.NUMERIC:
                self.show_numeric_result(request,outcome,parents)
            else:
                self.show_result(request,outcome.value,parents)
            self.result_state.accept(calculated_inputs)

        self.window._run_operation('Calculando la integral…',
            lambda:resolve(method,lambda check:run_request(request,check=check),numeric),accept)

    def show_numeric_result(self, request, outcome, parents):
        from .model import Signal
        from .result_summary import Section, Summary, number

        title='Correlación numérica' if self.correlation else 'Convolución numérica'
        label='R(τ)' if self.correlation else 'y(t)'
        data=outcome.value
        signal=Signal([complex(*value) for value in data['samples']],data['origin'],data['step'],
            's',label,'continuous',metadata={'operation':request['operation']+'_numeric',
            'calculation_status':'approximate','automatic_fallback':outcome.fallback,'scope':data['scope']})
        key=self.window.publish(signal,title=title,operation=title,parents=parents)
        self.result.expression_key=None
        self.result.show_result(signal,summary=Summary(title,[
            Section('Método de cálculo',paragraphs=[outcome.notice,data['scope']]),
            Section('Resultado',rows=[('Intervalo (s)',f'[{number(signal.axis[0])}, {number(signal.axis[-1])}]'),
                                     ('Puntos',str(len(signal.values)))]),
        ]))
        self.result.result_ids=[key]
        if journal:=getattr(self.window,'_result_journal',None):
            journal.reported(data,outputs_registered=True)

    def show_result(self, request, response, parents):
        from .model import Signal
        from .result_summary import Formula, Section, Summary, number

        title = 'Correlación algebraica' if self.correlation else 'Convolución algebraica'
        label = 'R(τ)' if self.correlation else 'y(t)'
        grid = response.get('plot')
        value = {key: item for key, item in response.items() if key != 'plot'}
        payload = {'request': request, 'result': value}
        key = self.window.publish(payload, title=title, operation=request['operation'], parents=parents)
        left = 'R(tau)' if self.correlation else 'y(t)'
        expression = value.get('display_result', value['result'])
        formula = Formula(left + ' = ' + expression, label + ' = ' + expression)
        sections = [Section('Expresión obtenida', formulas=[formula]),
                    Section('Condiciones', paragraphs=[value['scope']])]
        output = payload
        if grid is not None:
            metadata = {field: grid[field] for field in ('dirac_terms', 'dirac_at_zero') if field in grid}
            metadata['operation'] = request['operation']
            output = Signal([complex(*pair) for pair in grid['samples']], grid['origin'], grid['step'],
                            's', label, 'continuous', grid['expression'], metadata)
            self.window.publish(output, title=title + ' · gráfico', operation=request['operation'], parents=[key])
            sections.append(Section('Gráfico', rows=[('Intervalo (s)', f'[{number(output.axis[0])}, {number(output.axis[-1])}]')],
                                    paragraphs=['Los puntos se evalúan sobre la fórmula obtenida. El intervalo solo limita la vista.']))
        elif not value['evaluated']:
            note = ('El gráfico requiere una respuesta finita. Revisá si las señales tienen soporte o decaimiento suficientes.' if value.get('divergent') else
                    'La integral quedó pendiente de evaluación. Para aproximarla a partir de muestras, usá la variante numérica.')
            sections.append(Section('Gráfico', paragraphs=[note]))
        elif notice := value.get('plot_notice'):
            sections.append(Section('Gráfico', paragraphs=[notice]))
        if self.correlation:
            lower, upper = ('0', value['period']) if value.get('period') else ('-oo', 'oo')
            integrand = 'x(v)*conjugate(y(v-tau))'
        else:
            lower, upper = '-oo', 'oo'
            integrand = 'x(v)*h(t-v)'
        definition = f'{left} = Integral({integrand},(v,{lower},{upper}))'
        self.result.show_result(output, summary=Summary(title, sections))
        self.result.set_development(Summary('Definición integral', [
            Section('', formulas=[Formula(definition, definition)], paragraphs=[value['scope']]),
        ]))
        if value['evaluated']:
            self.result.expression_key = key
            self.result.send.setText('Usar resultado en…' if grid is not None else 'Usar expresión en…')
            for button in (self.result.send, self.result.cas_button):
                button.setEnabled(True)
                button.show()
        if journal := getattr(self.window, '_result_journal', None):
            journal.reported(response, outputs_registered=True)
