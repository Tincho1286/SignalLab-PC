from .validation import show_input_error
from .numeric_input import real_field,integer_field
from .signal_plot import plot_samples
from .signal_plot import configure_signal_axis, is_discrete_plot
from .report_view import ReportView
from .expression_editor import ExpressionEditor
"""Panel de Fourier numérica; conserva unidades y convenciones del registro."""
import json
import math
import numpy as np
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QFormLayout, QScrollArea,
    QPlainTextEdit, QLineEdit, QComboBox, QCheckBox, QPushButton, QLabel,
    QMessageBox, QFileDialog)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure

from . import fourier
from .design import install_tasks
from .engine import evaluate_expression
from .model import Signal
from .operations import _discrete
from .storage import save_csv, save_json
from .calculation_mode import CalculationMode, resolve
from .calculation_mode_input import method_selector, selected_method


class FourierPanel(QWidget):
    def __init__(self, owner):
        super().__init__(); self.owner = owner; self.result = None
        host=getattr(owner,'window',None)
        self._project_host=host if hasattr(host,'project') else None
        root = QHBoxLayout(self)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        controls = QWidget(); form = QFormLayout(controls); scroll.setWidget(controls); root.addWidget(scroll, 1)
        right = QWidget(); layout = QVBoxLayout(right); root.addWidget(right, 2)
        self.comparison=None;self.spectral_interval=None;self.cross_report=None;self.psd_reference=None;self.plot_mode=QComboBox();self.plot_mode.addItems(['Módulo y fase','Parte real e imaginaria','Análisis ampliado: dB y retardo']);self.plot_mode.currentIndexChanged.connect(self.draw_result);layout.addWidget(self.plot_mode)
        self.figure = Figure(figsize=(8, 6)); self.canvas = FigureCanvasQTAgg(self.figure)
        from .figure_representation import register_choices
        register_choices(self.canvas, ('Componentes', self.plot_mode))
        empty = self.figure.add_subplot(111); empty.set_axis_off()
        empty.text(0.5, 0.5, 'El espectro de tu señal aparecerá aquí', ha="center", va="center", color="#8194ae", transform=empty.transAxes)
        layout.addWidget(NavigationToolbar2QT(self.canvas, self)); layout.addWidget(self.canvas, 3)
        self.report = ReportView(); self.report.setReadOnly(True); layout.addWidget(self.report, 1)
        self.report.setPlainText("La DTFT usa los índices globales de la señal. CTFT e inversa son cuadraturas de ventanas finitas. Las series continuas usan centros de celda en un periodo. PSD es bilateral y conserva la media salvo selección explícita.")
        self._section(form, "Rejilla de frecuencia")
        self.w0 = self._field(form, "ω inicial", str(-math.pi))
        self.w1 = self._field(form, "ω final", str(math.pi))
        self.nw = self._field(form, "Puntos de frecuencia", "1025")
        self._button(form, "DTFT del registro discreto (rad/muestra)", self.dtft)
        self._button(form, "Superponer DFT y DTFT", self.compare)
        self._button(form, "CTFT del registro temporal (rad/s)", self.ctft)
        self._button(form, "Densidad de energía del último espectro", self.energy_density)
        self._section(form, "Expresión y rejilla temporal")
        self.expression = ExpressionEditor("cos(2*pi*t)"); form.addRow("x(t)", self.expression)
        from .expression_import import install_expression_import
        install_expression_import(self.expression,owner.window if hasattr(owner,'window') and not callable(owner.window) else owner,['t'])
        self.t0 = self._field(form, "t inicial (s)", "0")
        self.t1 = self._field(form, "t final (s)", "1")
        self.nt = self._field(form, "Puntos / celdas temporales", "1024")
        self._button(form, "Crear registro temporal para CTFT", self.temporal)
        self._button(form, "Inversa del espectro continuo cargado", self.inverse)
        self._section(form, "Series de Fourier")
        self.series_method=method_selector()
        form.addRow('Cálculo de coeficientes',self.series_method)
        self.period = self._field(form, "Período continuo T (s)", "")
        self.synthesis_period = self._field(form, "Período de los coeficientes T (s)", "")
        from .period_input import PeriodInput
        self.series_period = PeriodInput.for_formula(self.period, self.expression.text, lambda: 'continuous',
                                                     self.expression.textChanged,series=True)
        coefficient_source = getattr(owner,'source',None)
        changes = (coefficient_source.sourceChanged,coefficient_source.mode.currentIndexChanged) if coefficient_source else ()
        self.coefficient_period = PeriodInput(self.synthesis_period, self._recorded_series_period, *changes,
                                              source='Período registrado en los coeficientes.')
        self.harmonics = self._field(form, "Armónicos a cada lado (K)", "10")
        self._button(form, "Serie continua de la expresión", self.continuous_series)
        self._button(form, "Reconstruir serie continua cargada", self.continuous_synthesis)
        self._button(form, "Serie discreta: registro = un periodo", self.discrete_series)
        self._button(form, "Reconstruir serie discreta cargada", self.discrete_synthesis)
        self._section(form, "PSD / periodograma")
        self.rate = self._field(form, "Fs para señales sin reloj (Hz)", "100")
        self.estimator = QComboBox()
        for label,key in [('Welch calibrado','welch'),('Un segmento calibrado','periodogram'),
                          ('Periodograma sin calibración','legacy'),('Bartlett · bloques disjuntos','bartlett')]:
            self.estimator.addItem(label,key)
        if self._project_host is not None and getattr(owner,'source',None) is not None:
            self.estimator.addItem('Espectro cruzado y coherencia','cross')
        for label,key in [('Blackman–Tukey','blackman_tukey'),('Multitaper DPSS','multitaper'),
                          ('PSD autorregresiva','ar'),('Lomb–Scargle irregular','lomb')]:
            self.estimator.addItem(label,key)
        form.addRow("Estimador", self.estimator)
        from .toolbox import LocalInput
        self.second_spectrum = LocalInput('Segundo registro y[n]','discrete')
        if self._project_host is not None:
            self.second_spectrum.bind_project(self._project_host)
        form.addRow(self.second_spectrum)
        self.segment = self._field(form, "Muestras por segmento", "")
        self.segment.setPlaceholderText('Automático · hasta 256 muestras')
        self.overlap = self._field(form, "Solape de Welch", "")
        self.overlap.setPlaceholderText('Automático · mitad del segmento')
        self.window = QComboBox(); self.window.addItems(["Rectangular", "Hann", "Hamming", "Blackman", "Kaiser"])
        form.addRow("Ventana simétrica", self.window)
        self.beta = self._field(form, "Beta Kaiser", "5")
        self.demean = QCheckBox("Restar media de cada segmento"); form.addRow(self.demean)
        self.confidence = QComboBox()
        for label,key in [('Sin intervalo',None),('Ruido blanco gaussiano real','real_gaussian_white'),
                          ('Ruido blanco gaussiano complejo propio','proper_complex_gaussian_white')]:
            self.confidence.addItem(label,key)
        self.confidence.setToolTip('Intervalos por bin para ruido blanco gaussiano de media cero y bloques rectangulares disjuntos.')
        form.addRow('Modelo para intervalo de PSD',self.confidence)
        self.confidence_level = self._field(form,'Cobertura (0 a 1)','0.95')
        self.fft_bins=self._field(form,'Bins de la PSD','')
        self.lag_maximum=self._field(form,'Retardo máximo de la covarianza','')
        self.bandwidth=self._field(form,'Producto tiempo-ancho de banda NW','')
        self.tapers=self._field(form,'Cantidad de ventanas DPSS','')
        self.ar_order=self._field(form,'Orden AR','')
        for field in (self.fft_bins,self.lag_maximum,self.bandwidth,self.tapers,self.ar_order):
            field.setPlaceholderText('Automático')
        self.observation_times=self._field(form,'Un tiempo en segundos por muestra','')
        self.observation_times.setPlaceholderText('Usar tiempos del registro')
        self.minimum_hz=self._field(form,'Frecuencia mínima (Hz)','0.1')
        self.maximum_hz=self._field(form,'Frecuencia máxima (Hz)','10')
        self.frequency_points=self._field(form,'Puntos de frecuencia','1025')
        self.compare_welch=QCheckBox('Comparar con Welch en el mismo eje');form.addRow(self.compare_welch)
        def spectral_controls(*_):
            method=self.estimator.currentData()
            advanced=method in ('blackman_tukey','multitaper','ar')
            irregular=method=='lomb'
            nominal=method in ('welch','periodogram','legacy','cross')
            confidence=method in ('welch','periodogram','bartlett')
            rows=[(self.rate,not irregular),(self.second_spectrum,method=='cross'),
                  (self.segment,method in ('welch','bartlett','cross')),(self.overlap,method in ('welch','cross')),
                  (self.window,nominal),(self.beta,nominal and self.window.currentIndex()==4),
                  (self.demean,method not in ('ar','lomb')),(self.confidence,confidence),
                  (self.confidence_level,confidence and self.confidence.currentData() is not None),
                  (self.fft_bins,advanced),(self.lag_maximum,method=='blackman_tukey'),
                  (self.bandwidth,method=='multitaper'),(self.tapers,method=='multitaper'),
                  (self.ar_order,method=='ar'),(self.compare_welch,advanced)]
            rows.extend((field,irregular) for field in (self.observation_times,self.minimum_hz,self.maximum_hz,self.frequency_points))
            for field,visible in rows:
                active=visible and not self.estimator.isHidden()
                form.setRowVisible(field,active)
                field.setProperty('calculationInput',active)
        self.estimator.currentIndexChanged.connect(spectral_controls)
        self.window.currentIndexChanged.connect(spectral_controls)
        self.confidence.currentIndexChanged.connect(spectral_controls)
        spectral_controls()
        self._button(form, "Calcular densidad espectral", self.psd)
        self._section(form, "Resultado del panel")
        self._button(form, "Usar resultado en tabla / otras operaciones", self.use_result)
        self._button(form, "Exportar resultado CSV…", lambda: self.export(False))
        self._button(form, "Guardar resultado JSON…", lambda: self.export(True))
        self.task_selector=install_tasks(form,[
            ("DTFT y DFT", "Mostrá la DTFT como curva y superponé las muestras de la DFT en el mismo intervalo.",
             [self.w0,self.w1,self.nw],["DTFT del registro discreto (rad/muestra)","Superponer DFT y DTFT"]),
            ("Fourier continua · directa", "Transformá el registro temporal de entrada dentro de una ventana de frecuencia.",
             [self.w0,self.w1,self.nw],["CTFT del registro temporal (rad/s)"]),
            ("Crear registro temporal", "Prepará una expresión y una ventana para la transformada continua.",
             [self.expression,self.t0,self.t1,self.nt],["Crear registro temporal para CTFT"]),
            ("Fourier continua · inversa", "Reconstruí en tiempo a partir del espectro continuo activo.",
             [self.t0,self.t1,self.nt],["Inversa del espectro continuo cargado"]),
            ("Serie continua", "Calculá coeficientes de una expresión periódica o sintetizá los coeficientes activos.",
             [self.expression,self.t0,self.t1,self.nt,self.period,self.synthesis_period,self.harmonics,self.series_method],["Serie continua de la expresión","Reconstruir serie continua cargada"]),
            ("Serie discreta", "Interpretá el registro de entrada como un periodo de la secuencia.",
             [self.series_method],["Serie discreta: registro = un periodo","Reconstruir serie discreta cargada"]),
            ("Densidad de energía", "Obtené |X|² del último espectro calculado en este panel.",
             [],["Densidad de energía del último espectro"]),
            ("PSD y Welch", "Elegí un estimador de potencia, su ventana y la frecuencia de muestreo.",
             [self.rate,self.estimator,self.second_spectrum,self.segment,self.overlap,self.window,self.beta,self.demean,self.confidence,self.confidence_level,
              self.fft_bins,self.lag_maximum,self.bandwidth,self.tapers,self.ar_order,self.compare_welch,self.observation_times,
              self.minimum_hz,self.maximum_hz,self.frequency_points],["Calcular densidad espectral"]),
            ("Usar o guardar resultado", "Enviá el resultado a la tabla, reutilizalo o exportalo.",
             [],["Usar resultado en tabla / otras operaciones","Exportar resultado CSV…","Guardar resultado JSON…"]),
        ])
        self.task_selector.currentIndexChanged.connect(spectral_controls)
        spectral_controls()


    @staticmethod
    def _field(form, label, value):
        result = QLineEdit(value); form.addRow(label, result); return result

    @staticmethod
    def _section(form, title): form.addRow(QLabel(f"<h3>{title}</h3>"))

    def _button(self, form, title, callback):
        button = QPushButton(title)
        def invoke():
            try: callback()
            except Exception as exc: show_input_error(self, "Operación no aplicada", exc)
        button.clicked.connect(invoke); form.addRow(button)

    def _source(self):
        read = getattr(self.owner,'capture_signal',None)
        value, register = read() if read else (self.owner.signal,None)
        if value is None: raise ValueError("Creá o importá una señal primero.")
        return value,register

    def _frequency_args(self): return real_field(self.w0), real_field(self.w1), integer_field(self.nw)
    def _time_args(self): return real_field(self.t0), real_field(self.t1), integer_field(self.nt)
    def _job(self, calculation, register=None, *, title="Calculando Fourier…", accept=None):
        options = {'register_source':register} if register is not None else {}
        self.owner._run_operation(title,calculation,accept or self._accept,**options)

    def dtft(self):
        source,register = self._source()
        args = source, *self._frequency_args()
        self._job(lambda: fourier.dtft(*args),register)

    def ctft(self):
        source,register = self._source()
        args = source, *self._frequency_args()
        self._job(lambda: fourier.ctft(*args),register)

    def inverse(self):
        source,register = self._source()
        args = source, *self._time_args()
        self._job(lambda: fourier.ictft(*args),register)

    def temporal(self):
        expression = self.expression.text(); start, stop, count = self._time_args()
        def calculate():
            times = fourier.grid(start, stop, count+1)[:-1]
            from .continuous_expression import sample_continuous
            result=sample_continuous(expression,start,(stop-start)/count,count)
            result.metadata.update(operation='time_record',convention='Ordinary samples on the stored interval; ideal impulses by position and area')
            return result
        self._job(calculate)

    def continuous_series(self):
        from .expression_import import expression_context
        from .scalar_expression import real_value
        from .symbolic_process import run_request

        method=selected_method(self.series_method)
        period=self.series_period.text()
        start=real_field(self.t0,default=0)
        harmonics=integer_field(self.harmonics,minimum=0)
        expression=self.expression.text()
        parents,conditions=expression_context(self.expression)
        register=(lambda:parents[0]) if parents else None
        request=dict(operation='fourier_series',expression=expression,
                     start=self.t0.text().strip() or '0',period=period,
                     harmonics=str(harmonics),input_conditions=conditions)
        if parents and self._project_host is not None:
            record=self._project_host.project.get(parents[0])
            answer=record.get('cas_answer',{}) if isinstance(record,dict) else {}
            if answer.get('domain_condition'):
                request['input_domain']=answer['domain_condition']
        cells=integer_field(self.nt,minimum=1) if method is CalculationMode.NUMERIC else None

        def numerical():
            if request.get('input_domain') or conditions:
                raise ValueError('La aproximación por celdas requiere una definición numérica completa del período, con sus condiciones en los tramos.')
            if cells is not None:
                return fourier.continuous_series(expression,start,real_value(period),cells,harmonics)
            data=run_request({**request,'operation':'continuous_series_numerical'})
            return Signal([complex(*value) for value in data['samples']],-harmonics,1,'k',
                          'Coeficientes_FS','discrete',expression,{
                'operation':'continuous_fourier_series','period_s':real_value(period),'period_start_s':start,
                'harmonics_each_side':harmonics,'input_dirac_terms':data['impulses'],
                'numerical_method':'Cuadratura adaptativa',
                'convention':'c[k]=(1/T) integral x(t) exp(-j*k*w0*t) dt; impulsos en [t0,t0+T).',
            })

        def accept(outcome):
            if outcome.method is CalculationMode.NUMERIC:
                self._accept_numeric_series(outcome)
            else:
                self._accept_algebraic_series(request,outcome.value,start)

        self._job(lambda:resolve(method,lambda check:run_request(request,check=check),numerical),
                  register,title='Calculando serie continua…',accept=accept)

    def _accept_numeric_series(self,outcome):
        from .result_summary import Section,signal_summary

        signal=outcome.value
        signal.metadata.update(calculation_status='approximate', automatic_fallback=outcome.fallback)
        summary=signal_summary(signal)
        summary.title=('Serie continua de Fourier' if signal.metadata['operation']=='continuous_fourier_series'
                       else 'Serie discreta de Fourier')
        method=signal.metadata.get('numerical_method',
            'Cuadratura de punto medio' if 'cells' in signal.metadata else 'FFT de un período')
        summary.sections.insert(0,Section('Aproximación numérica',[outcome.notice],rows=[('Método',method)]))
        if 'cells' in signal.metadata:
            summary.sections[0].rows.append(('Celdas del período',str(signal.metadata['cells'])))
        summary.sections[0].paragraphs.append('Todos los coeficientes están en Registro numérico.')
        self._accept(signal,summary=summary)
        self.owner.output.formula_keys=[]

    def _accept_algebraic_series(self,request,result,start):
        from .result_summary import Formula,Section,Summary
        coefficient='c[k] = '+result['coefficient']
        synthesis='x(t) = '+result['result']
        sections=[Section('Coeficientes armónicos',formulas=[Formula(coefficient,coefficient)]),
                  Section('Reconstrucción con los armónicos elegidos',formulas=[Formula(synthesis,synthesis)]),
                  Section('Período y fase',[result['scope']],
                          rows=[('Período T',result['period_exact']+' s'),('Inicio del período',result['period_start']+' s'),
                                ('Armónicos por lado',result['harmonics'])])]
        summary=Summary('Serie continua de Fourier',sections)
        numeric=result['numeric_coefficients']
        if numeric is None:
            message=('Para graficar, el período y los coeficientes deben poder evaluarse en doble precisión.' if result['evaluated']
                     else 'Quedan integrales pendientes. Podés cambiar a Numérico para calcular los armónicos en un registro de celdas.')
            sections.append(Section('Gráfico de coeficientes',[message]))
            self.result=None;self.owner.result=None;self.comparison=None
            self.spectral_interval=None;self.cross_report=None;self.psd_reference=None
            self.figure.clear()
            from .plot_view import hide_plot
            hide_plot(self.canvas)
            self.canvas.draw_idle()
        else:
            values=np.array([complex(*pair) for pair in numeric])
            sections[0].paragraphs.append('Todos los coeficientes están en Registro numérico.')
            signal=Signal(values,-result['harmonics'],1,'k','Coeficientes_FS','discrete',request['expression'],
                          dict(operation='continuous_fourier_series',period_s=result['numeric_period'],period_exact=result['period_exact'],
                               period_start_s=start,harmonics_each_side=result['harmonics'],convention=result['scope']))
            self._accept(signal,summary=summary)
        if host:=self._project_host:
            parents=self.owner.output.result_ids[:1] if numeric is not None else self.owner.parents
            publication={key:value for key,value in result.items() if key not in ('numeric_coefficients','numeric_period')}
            key=host.publish({'request':request,'result':publication},title='Serie continua · expresión',
                             operation='Serie continua algebraica',parents=parents)
            harmonic_key=None
            if result['evaluated']:
                harmonic=dict(result=result['coefficient'],cas_encoded=result['coefficient_encoded'],
                              output_variable='k',evaluated=True,period_exact=result['period_exact'],
                              scope='Coeficientes evaluados en un período de '+result['period_exact']+' s. k es un entero.')
                if result.get('cas_domain_condition'):
                    harmonic['cas_domain_condition']=result['cas_domain_condition']
                harmonic_key=host.publish({'request':request,'result':harmonic},title='Serie continua · coeficientes c[k]',
                                           operation='Serie continua algebraica',parents=[key])
            if numeric is None:
                self.owner.output.bind_action_result(publication,[key],exportable=False)
            self.owner.output.formula_keys=[('Reconstrucción algebraica',key),('Coeficientes c[k]',harmonic_key)] if harmonic_key else []
            journal=getattr(host,'_result_journal',None)
            if journal is not None:
                journal.reported(result,outputs_registered=True)
        if numeric is None:
            self.report.set_readable(summary)

    def _recorded_series_period(self):
        source = getattr(self.owner,'source',None)
        if source is not None and source.mode.currentIndex()==2 and source.loaded is not None:
            return source.loaded.metadata.get('period_s')
        return None

    def continuous_synthesis(self):
        source,register=self._source()
        fourier.check_series_kind(source,'continuous')
        recorded = source.metadata.get('period_s')
        entered = self.coefficient_period.text(required=False)
        if entered or recorded is None:
            self.coefficient_period.text()
            period=real_field(self.synthesis_period,minimum=0,strict=True)
        else:
            period=recorded
        source=source.copy_with(metadata={**source.metadata,'operation':'continuous_fourier_series','period_s':period})
        args=source,real_field(self.t0,default=0),real_field(self.t1),integer_field(self.nt)
        self._job(lambda: fourier.synthesize_continuous(*args),register)

    def discrete_series(self):
        method=selected_method(self.series_method)
        if method is CalculationMode.NUMERIC:
            source,register=self._source()
            self._job(lambda:resolve(method,None,lambda:fourier.discrete_series(source)),
                      register,accept=self._accept_numeric_series)
            return
        entry=self.owner.source
        numeric_notice=None
        try:source,register=self._source()
        except ValueError as error:
            # An algebraically valid sequence may not have numerical values
            # yet (for example A*cos(pi*n/2)). Its coefficient is still useful.
            if entry.mode.currentIndex()!=0:raise
            definition=entry.expression.text()
            if not definition.strip():raise
            period=entry.series_length.text();start=integer_field(entry.origin,default=0)
            if hasattr(entry,'repeat_period') and entry.repeat_period.isChecked() and entry.repeat_length.suggestion is None:
                definition=f'Repeat(({definition}), n, ({entry.repeat_length.text()}), ({entry.period_origin.text()}))'
            request=dict(operation='discrete_fourier_series',start=str(start),period=period,expression=definition)
            source=register=None;numeric_notice=str(error)
        else:
            request=dict(operation='discrete_fourier_series',start=str(source.origin),period=str(len(source.values)))
            definition=source.full_definition or (source.expression if entry.mode.currentIndex()==0 else '')
        if definition:
            request['expression']=definition
        elif entry.mode.currentIndex()==1:
            from .engine import sequence_parts
            request['samples']=sequence_parts(entry.samples.text())
        else:
            request['samples']=[f'({value.real!r})+i*({value.imag!r})' for value in map(complex,source.values)]
        from .symbolic_process import run_request
        def numerical():
            if source is None:
                raise ValueError(numeric_notice)
            return fourier.discrete_series(source)

        def calculate():
            outcome=resolve(method,lambda check:run_request(request,check=check),numerical)
            if outcome.method is CalculationMode.ALGEBRAIC:
                from .calculation_mode import Resolution
                signal=numerical() if source is not None else None
                return Resolution((outcome.value,signal),outcome.method)
            return outcome

        def accept(outcome):
            from .result_summary import Formula,Section,Summary
            if outcome.method is CalculationMode.NUMERIC:
                self._accept_numeric_series(outcome)
                return
            result,signal=outcome.value
            expression='a[k] = '+result['result']
            summary=Summary('Serie discreta de Fourier',[Section('Coeficientes algebraicos',formulas=[Formula(expression,expression)]),
                Section('Período y fase',[result['scope']],rows=[('Período N',result['period_exact']),('Inicio del período',result['period_start'])])])
            if signal is not None:
                summary.sections[0].paragraphs.append('Todos los coeficientes están en Registro numérico.')
                self._accept(signal,summary=summary)
            else:
                self.result=None;self.owner.result=None;self.comparison=None
                self.spectral_interval=None;self.cross_report=None;self.psd_reference=None
                self.figure.clear()
                from .plot_view import hide_plot
                hide_plot(self.canvas);self.canvas.draw_idle()
                summary.sections.append(Section('Gráfico de coeficientes',['Asigná los parámetros para evaluar los coeficientes numéricamente.',numeric_notice]))
                self.report.set_readable(summary)
            if host:=self._project_host:
                key=host.publish({'request':request,'result':result},title='Serie discreta · coeficientes a[k]',
                                 operation='Serie discreta algebraica',parents=self.owner.output.result_ids[:1] if signal is not None else self.owner.parents)
                if signal is None:self.owner.output.bind_action_result(result,[key],exportable=False)
                self.owner.output.formula_keys=[('Coeficientes a[k]',key)]
        self._job(calculate,register,title='Calculando coeficientes algebraicos…',accept=accept)

    def discrete_synthesis(self):
        source,register=self._source()
        fourier.check_series_kind(source,'discrete')
        if source.metadata.get('operation')!='discrete_fourier_series':
            if source.origin!=0:raise ValueError('Para síntesis discreta manual, ingresá c[0]…c[N−1] con inicio 0.')
            source=source.copy_with(metadata={**source.metadata,'operation':'discrete_fourier_series','period_samples':len(source.values),'input_origin':0})
        self._job(lambda: fourier.synthesize_discrete(source),register)

    def energy_density(self):
        source,register = self._source()
        self._job(lambda: fourier.energy_density(source),register)

    def psd(self):
        from .dsp_application import PSDRequest, estimate_psd
        method=self.estimator.currentData()
        if method=='cross':
            self._cross_psd()
            return
        if method=='lomb':
            self._lomb_psd()
            return
        source,register = self._source()
        rate=source.metadata.get('sample_rate_hz')
        if rate is None:rate=real_field(self.rate)
        if method in ('blackman_tukey','multitaper','ar'):
            self._advanced_psd(source,register,rate,method)
            return
        window=["boxcar", "hann", "hamming", "blackman", "kaiser"][self.window.currentIndex()]
        kwargs=dict(method=method,window=window,beta=real_field(self.beta) if window=='kaiser' and method!='bartlett' else 0.,
                    remove_mean=self.demean.isChecked())
        if method in ('welch','bartlett'):
            from .validation import invalid
            count = source.values.size
            segment = integer_field(self.segment, minimum=1) if self.segment.text().strip() else min(256, count)
            if segment > count:
                invalid(self.segment, f'el segmento debe tener como máximo {count} muestras.')
            overlap = (integer_field(self.overlap, minimum=0) if self.overlap.text().strip() else segment // 2) if method=='welch' else 0
            if overlap >= segment:
                invalid(self.overlap, f'el solape debe ser menor que {segment}.')
            kwargs.update(segment=segment, overlap=overlap)
        request = PSDRequest(source, rate, **kwargs)
        model = self.confidence.currentData() if method!='legacy' else None
        if model is None:
            self._job(lambda: estimate_psd(request),register)
            return
        coverage = real_field(self.confidence_level,minimum=0,maximum=1)
        from .auxiliary import optional
        from .statistical_spectra import white_noise_confidence
        from .statistics_results import store_statistics
        def calculate():
            result = estimate_psd(request)
            interval,notice = optional('Intervalos de PSD',lambda:white_noise_confidence(result,model=model,coverage=coverage))
            return result,interval,notice
        def accept(data):
            result,interval,notice = data
            self._accept(result)
            window=self._project_host
            journal=getattr(window,'_result_journal',None)
            if journal is not None:journal.reported(data,outputs_registered=True)
            if interval is not None:
                if window is not None:
                    parent=window.published_signal_id(result)
                    _,key=store_statistics(window.project,interval,((result,parent,()),),'Intervalos de densidad',
                                           tool=journal.origin if journal else None)
                    window.register_publication(key,interval)
                self.spectral_interval=interval
                self.report.appendPlainText(f"\nCobertura marginal: {100*coverage:g} %. {interval['scope']}")
                self.draw_result()
            elif notice:
                self.report.appendPlainText('\n'+notice)
        self._job(calculate,register,accept=accept)

    def _advanced_psd(self,source,register,rate,method):
        from .auxiliary import optional
        from .dsp_application import PSDRequest, estimate_psd
        parameters={}
        selected={'blackman_tukey':('maximum_lag',self.lag_maximum),'multitaper':('tapers',self.tapers),'ar':('ar_order',self.ar_order)}
        for key,field in [('nfft',self.fft_bins),selected[method]]:
            if field.text().strip():
                parameters[key]=integer_field(field,minimum=0 if key in ('maximum_lag','ar_order') else 1)
        if method=='multitaper' and self.bandwidth.text().strip():
            parameters['time_bandwidth']=real_field(self.bandwidth)
        compare=self.compare_welch.isChecked()
        center=self.demean.isChecked() or method=='ar'

        def calculate():
            result=estimate_psd(PSDRequest(source,rate,method=method,remove_mean=center,**parameters))
            if not compare:
                return result,None,None
            length=min(256,len(source.values))
            spectrum,notice=optional('Referencia Welch',lambda:estimate_psd(PSDRequest(
                source,rate,segment=length,overlap=length//2,window='hann' if length>2 else 'boxcar',remove_mean=center)))
            return result,spectrum,notice

        def accept(data):
            result,reference,notice=data
            self._accept(result)
            if reference is not None:
                self.psd_reference=reference
                if self._project_host is not None:
                    from .dsp_application import store_signal
                    window=self._project_host
                    key=store_signal(window.project,reference,parents=self.owner.parents)
                    window.register_publication(key,reference)
                    journal=getattr(window,'_result_journal',None)
                    if journal is not None:journal.reported(data,outputs_registered=True)
                self.report.appendPlainText(f'\nTrazo discontinuo: Welch de referencia · Δf = {reference.step:.6g} Hz.')
                self.draw_result()
            elif notice:
                self.report.appendPlainText('\n'+notice)

        self._job(calculate,register,accept=accept)

    def _lomb_psd(self):
        from .statistical_spectra import lomb_periodogram
        from .systems_panel import parse_list
        source,register=self._source()
        times=None
        if text:=self.observation_times.text().strip():
            parsed=parse_list(text)
            if np.any(parsed.imag):
                raise ValueError('Ingresá un tiempo real por observación.')
            times=parsed.real
        low,high=real_field(self.minimum_hz),real_field(self.maximum_hz)
        points=integer_field(self.frequency_points,minimum=2)
        self._job(lambda:lomb_periodogram(source,times,low=low,high=high,points=points),register,
                  title='Calculando Lomb–Scargle…')

    def _cross_psd(self):
        from .statistical_spectra import cross_spectra,store_cross_spectra
        fields=(self.owner.source,self.second_spectrum)
        values=tuple(field.read(register=False) for field in fields)
        registrations=tuple(field.input_registration(value) for field,value in zip(fields,values,strict=True))
        revisions=tuple((field.entry_modes.view,getattr(field,'source_revision',0)) for field in fields)
        records=tuple((value,key,parents) for value,(key,_,parents) in zip(values,registrations,strict=True))
        rate=None if any(value.metadata.get('sample_rate_hz') is not None for value in values) else real_field(self.rate)
        count=min(value.origin+len(value.values) for value in values)-max(value.origin for value in values)
        segment=integer_field(self.segment,minimum=1) if self.segment.text().strip() else min(256,max(1,count//2))
        overlap=integer_field(self.overlap,minimum=0) if self.overlap.text().strip() else segment//2
        window=['boxcar','hann','hamming','blackman','kaiser'][self.window.currentIndex()]
        beta=real_field(self.beta) if window=='kaiser' else 0.
        center=self.demean.isChecked()

        def accept(result):
            host=self._project_host
            journal=getattr(host,'_result_journal',None)
            if journal is not None:journal.reported(result,outputs_registered=True)
            receipt=store_cross_spectra(host.project,result,records,tool=journal.origin if journal else None)
            for field,value,key,(_,signature,_),(view,revision) in zip(fields,values,receipt['source_ids'],registrations,revisions,strict=True):
                host.register_publication(key,value)
                if field.entry_modes.view==view and getattr(field,'source_revision',0)==revision:
                    field.remember_registration(key,signature)
            report=result.coherence
            host.register_publication(receipt['report_id'],report)
            for label,key in receipt['spectrum_ids'].items():
                host.register_publication(key,getattr(result,label))
            self.comparison=None;self.spectral_interval=None;self.psd_reference=None;self.cross_report=report
            primary=next(iter(receipt['spectrum_ids']),None)
            self.result=getattr(result,primary) if primary is not None else None
            if self.result is not None:
                self.owner.saved.append(self.result);self.owner.result=self.result
                self.owner.output.bind_action_result(self.result,[receipt['spectrum_ids'][primary]])
            else:
                self.owner.result=None
                self.owner.output.bind_action_result(report,[receipt['report_id']],exportable=False)
            text=(f"{report['segments_used']} bloques · {report['segment']} muestras por bloque\n"
                  f"Intervalo común: {report['common_origin']} a {report['common_last_index']}\n"
                  'Convención del espectro cruzado: X por el conjugado de Y.\n\n'+report['scope'])
            if report['unrepresentable_outputs']:
                text+='\nFuera de rango numérico: '+', '.join(report['unrepresentable_outputs'])
            self.report.setPlainText(text)
            self.draw_result()

        self._job(lambda:cross_spectra(*values,rate=rate,segment=segment,overlap=overlap,window=window,beta=beta,
                                      remove_mean=center),title='Calculando espectro cruzado…',accept=accept)

    def compare(self):
        source,register=self._source()
        args=source,*self._frequency_args()
        def accept(pair):
            spectrum,samples=pair;self._accept(spectrum,comparison=samples)
        self._job(lambda:fourier.dtft_with_dft(*args),register,title='Superponiendo DFT y DTFT…',accept=accept)

    def _accept(self, result, *, comparison=None, summary=None):
        self.result = result; self.comparison=comparison;self.spectral_interval=None;self.cross_report=None;self.psd_reference=None;self.owner._remember_signal(result)
        if summary is not None:
            self.report.set_readable(summary)
            self.draw_result()
            return
        from .finite_formula import stored
        if stored(result):
            from .result_summary import Section,signal_summary
            summary=signal_summary(result)
            if comparison is not None:
                summary.title='DTFT y DFT superpuestas'
                summary.sections.append(Section('Comparación',[
                    'La curva es la DTFT del intervalo elegido. Los tallos muestran los bins de la misma señal en rad/muestra. Las posiciones se repiten cada 2π. La fase y el retardo del análisis ampliado corresponden a la DTFT.',
                ]))
            self.report.set_readable(summary)
            self.draw_result()
            return
        metadata=dict(result.metadata)
        if times:=metadata.pop('timestamps_s',None):
            metadata.update(observaciones=len(times),tiempo_inicial_s=times[0],tiempo_final_s=times[-1])
        self.report.setPlainText(f"{result.name}\n{result.values.size} puntos · eje {result.units}\n\n" + json.dumps(metadata, ensure_ascii=False, indent=2))
        self.draw_result()

    def draw_result(self,*_):
        result=self.result
        if self.cross_report is not None or result is not None:
            periodogram=result is not None and result.data_kind=='irregular_periodogram'
            self.plot_mode.setVisible(result is not None and not periodogram)
            expanded=self.cross_report is None and not periodogram
            item=self.plot_mode.model().item(2)
            if item.isEnabled()!=expanded:item.setEnabled(expanded)
            if self.cross_report is not None and self.plot_mode.currentIndex()==2:
                from PySide6.QtCore import QSignalBlocker
                with QSignalBlocker(self.plot_mode):self.plot_mode.setCurrentIndex(0)
        if self.cross_report is not None:
            self._draw_cross();return
        if result is None:return
        self.figure.clear()
        if result.data_kind=='irregular_periodogram':
            axis=self.figure.add_subplot(111)
            index=self.owner._plot_indices(result.values)
            axis.plot(result.axis[index],result.values.real[index]);axis.set_ylim(-.025,1.025)
            axis.set_xlabel('Frecuencia (Hz)');axis.set_ylabel('Fracción de varianza explicada');axis.grid(alpha=.2)
            self.canvas.draw_idle();return
        if self.plot_mode.currentIndex()!=2:
            axes=self.figure.subplots(2,1,sharex=True);index=self.owner._plot_indices(result.values)
            coordinates=result.axis[index];values=result.values[index]
            discrete=is_discrete_plot(result)
            power=result.metadata.get('operation') in {'spectral_density','energy_density'}
            polar=self.plot_mode.currentIndex()==0
            if not polar:first,second=values.real,values.imag;labels=('Parte real','Parte imaginaria')
            elif power:
                first=values.real;second=np.full(values.size,np.nan);valid=first>0;second[valid]=10*np.log10(first[valid]);labels=('Densidad','Densidad (dB)')
            else:
                first=np.abs(values);second=np.full(values.size,np.nan);valid=first>0;second[valid]=np.angle(values[valid]);labels=('Módulo','Fase principal (rad)')
            for axis,data,label in zip(axes,(first,second),labels):
                component='real' if label in ('Parte real','Densidad') else 'imag' if label=='Parte imaginaria' else 'density_db' if power else 'magnitude' if label=='Módulo' else 'phase'
                plot_samples(axis,coordinates,data,discrete=discrete,label=result.name,phase=polar and not power and label.startswith('Fase'),source=result,component=component);axis.set_ylabel(label);axis.grid(alpha=.2)
                if power and axis is axes[0]:
                    self._draw_spectral_interval(axis,coordinates,index)
                    self._draw_psd_reference(axis)
                elif power and polar:
                    self._draw_spectral_interval(axis,coordinates,index,decibels=True)
                    self._draw_psd_reference(axis,decibels=True)
            if self.comparison is not None:
                bins=self.comparison[1]
                parts=(np.abs(bins),np.angle(bins)) if polar else (bins.real,bins.imag)
                if polar:parts[1][parts[0]==0]=np.nan
                self.draw_dft_bins(result, zip(axes, parts))
                axes[0].set_title('DTFT y bins DFT · fase según los índices n', fontsize=9)
            configure_signal_axis(axes[1],result)
            if polar:axes[1].set_title('Ceros: dB = −∞, no trazado' if power else 'Fase no definida donde el módulo es cero',fontsize=9)
            if not getattr(self.canvas,'_signallab_layout',False):self.figure.tight_layout()
            self.canvas.draw_idle();return
        axes = self.figure.subplots(2, 2, sharex=True)
        index = self.owner._plot_indices(result.values)
        coordinate = result.origin+result.step*index
        discrete = is_discrete_plot(result)
        magnitude = abs(result.values)
        is_power = result.metadata.get("operation") in {"spectral_density", "energy_density"}
        from .vertical_ranges import Ordinate
        quantity, factor = ('densidad', 10) if is_power else ('magnitude', 20)
        axes[0, 0]._signallab_ordinate = Ordinate(quantity, factor=factor)
        axes[0, 1]._signallab_ordinate = Ordinate(quantity, db=True, factor=factor)
        plot_samples(axes[0, 0],coordinate, (result.values.real if is_power else magnitude)[index], label=result.name,discrete=discrete,source=result,component='real' if is_power else 'magnitude')
        axes[0, 0].set_title("Densidad" if is_power else "Magnitud")
        db = np.full(magnitude.shape, np.nan)
        valid = magnitude > 0
        db[valid] = (10 if is_power else 20)*np.log10(magnitude[valid])
        from .plot_inspection import stored_curve
        artists=plot_samples(axes[0, 1],coordinate, db[index],discrete=discrete,label=result.name);stored_curve(artists,result.axis,db,result,'density_db' if is_power else 'magnitude_db');axes[0, 1].set_title("dB; cero → −∞ (no trazado)")
        if not is_power:
            phase = np.full(magnitude.shape, np.nan)
            delay = np.full(magnitude.shape, np.nan)
            # Desenrollar cada tramo sin cruzar ceros; fase y retardo no definidos allí.
            edges = np.diff(np.r_[False, valid, False].astype(int))
            for left, right in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
                phase[left:right] = np.unwrap(np.angle(result.values[left:right]))
                if right-left >= 2 and result.units in {"rad/muestra", "rad/s"}:
                    delay[left:right] = -np.gradient(phase[left:right], result.step)
            artists=plot_samples(axes[1, 0],coordinate, phase[index],discrete=discrete);stored_curve(artists,result.axis,phase,result,'phase_unwrapped');axes[1, 0].set_title("Fase desenrollada (rad)")
            artists=plot_samples(axes[1, 1],coordinate, delay[index],discrete=discrete);stored_curve(artists,result.axis,delay,result,'delay_numeric');axes[1, 1].set_title("Retardo de grupo (muestras)" if result.units=="rad/muestra" else "Retardo de grupo (s)" if result.units=="rad/s" else "Retardo no definido para este eje")
        else:
            plot_samples(axes[1, 0],coordinate, result.values.real[index],discrete=discrete,source=result,component='real');axes[1, 0].set_title("Vista lineal")
            axes[1, 1].axis("off")
            self._draw_spectral_interval(axes[0,0],coordinate,index)
            self._draw_spectral_interval(axes[0,1],coordinate,index,decibels=True)
            self._draw_psd_reference(axes[0,0])
            self._draw_psd_reference(axes[0,1],decibels=True)
        if self.comparison is not None:
            magnitude_dft=np.abs(self.comparison[1]);db_dft=np.full(magnitude_dft.shape,np.nan)
            valid_dft=magnitude_dft>0;db_dft[valid_dft]=20*np.log10(magnitude_dft[valid_dft])
            self.draw_dft_bins(result, ((axes[0,0],magnitude_dft),(axes[0,1],db_dft)))
        for axis in axes.flat: configure_signal_axis(axis,result); axis.grid(alpha=.2)
        if not getattr(self.canvas,'_signallab_layout',False):self.figure.tight_layout()
        self.canvas.draw_idle()

    def _draw_cross(self):
        self.figure.clear()
        report=self.cross_report
        result=self.result
        count=3 if result is not None else 1
        axes=self.figure.subplots(count,1,sharex=True,squeeze=False)[:,0]
        if result is not None:
            index=self.owner._plot_indices(result.values)
            values=result.values[index]
            polar=self.plot_mode.currentIndex()!=1
            if polar:
                parts=(abs(values),np.where(values!=0,np.angle(values),np.nan))
                labels=('Módulo','Fase (rad)')
            else:
                parts,labels=(values.real,values.imag),('Parte real','Parte imaginaria')
            for axis,part,label in zip(axes[:2],parts,labels,strict=True):
                axis.plot(result.axis[index],part)
                axis.set_ylabel(label)
            axes[0].set_title(result.name)
        axis=axes[-1]
        if report['values'] is not None and any(value is not None for value in report['values']):
            x=report['start_hz']+report['step_hz']*np.arange(report['segment'])
            y=np.asarray(report['values'],dtype=float)
            index=self.owner._plot_indices(y)
            axis.plot(x[index],y[index]);axis.set_ylim(-.025,1.025)
        else:
            axis.text(.5,.5,'Coherencia no disponible. Consultá el informe.',ha='center',transform=axis.transAxes)
        axis.set_ylabel('Coherencia');axis.set_xlabel('Frecuencia (Hz)')
        for item in axes:item.grid(alpha=.2)
        if not getattr(self.canvas,'_signallab_layout',False):self.figure.tight_layout()
        self.canvas.draw_idle()

    def _draw_spectral_interval(self,axis,coordinates,index,*,decibels=False):
        if self.spectral_interval is None:
            return
        rows=self.spectral_interval['bounds']
        bounds=np.asarray([(rows[i]['lower'],rows[i]['upper']) if rows[i] else (np.nan,np.nan) for i in index])
        if decibels:
            with np.errstate(divide='ignore',invalid='ignore'):
                bounds=10*np.log10(np.where(bounds>0,bounds,np.nan))
        axis.fill_between(coordinates,bounds[:,0],bounds[:,1],alpha=.19,color='#6fa8dc')

    def _draw_psd_reference(self,axis,*,decibels=False):
        reference=self.psd_reference
        if reference is None:
            return
        index=self.owner._plot_indices(reference.values)
        values=reference.values.real[index]
        if decibels:
            with np.errstate(divide='ignore',invalid='ignore'):
                values=10*np.log10(np.where(values>0,values,np.nan))
        axis.plot(reference.axis[index],values,linestyle='--',label='Referencia Welch')

    def draw_dft_bins(self, result, panels):
        from .plot_inspection import stored_curve
        frequencies, bins = self.comparison
        selected = self.owner._plot_indices(bins) if bins.size else np.array([], dtype=int)
        bounds = result.metadata.get('frequency_bounds', (result.origin, result.axis[-1]))
        for axis, values in panels:
            if selected.size:
                stems = plot_samples(axis, frequencies[selected], values[selected], discrete=True, label='DFT', color='#efb56c')
                stored_curve(stems, frequencies, values, None, None)
            axis.legend()
            axis.set_xlim(*bounds)

    def use_result(self):
        if self.result is None: raise ValueError("Primero calculá un resultado.")
        self.owner._set_signal(self.result)

    def export(self, as_json):
        if self.result is None: raise ValueError("Primero calculá un resultado.")
        ext = "json" if as_json else "csv"
        path, _ = QFileDialog.getSaveFileName(self, "Guardar resultado Fourier", f"fourier.{ext}", f"{ext.upper()} (*.{ext})")
        if path: (save_json if as_json else save_csv)(self.result, path)
