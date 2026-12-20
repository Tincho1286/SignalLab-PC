"""ADC, DAC, FFT measurements and oversampling in one Sampling tool."""

import math

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from .converter_application import run_converter, store_converter
from .converter_spectrum import ConverterSpectrumRequest
from .converters import ADCModel, ADCRequest, ConverterScale, DACModel, DACRequest, MAX_BITS, MAX_SAMPLES
from .field_section import FieldSection
from .numeric_input import integer_field, list_field, real_field
from .oversampling import OversamplingRequest
from .precision import Encoding
from .result_state import ResultState
from .result_summary import Section, Summary, number
from .validation import invalid, show_input_error


_OUTPUT_TITLES={
    'analog_samples':'Muestras cuantizadas','codes':'Códigos ADC','error':'Error',
    'waveform':'Reconstrucción','levels':'Niveles DAC','spectrum':'Potencia por bin',
    'oversampled':'Flujo sobremuestreado','density':'PSD del error','decimated':'Salida decimada',
}


class ConverterPanel(QWidget):
    def __init__(self,window):
        super().__init__()
        from .toolbox import LocalInput,ResultView

        self.window=window
        self.fields={}
        root=QHBoxLayout(self)
        controls=QWidget()
        form=QFormLayout(controls)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setProperty('stackFields',True)
        self.mode=self._select(form,'mode','Operación',(('ADC','adc'),('DAC','dac'),
            ('Medir SNR y distorsión','metrics'),('Dither y sigma-delta','oversampling')))
        self.adc_source=self._select(form,'adc_source','Entrada del ADC',(('Forma de onda continua','continuous'),('Muestras de un registro','discrete')))
        self.continuous_source=LocalInput('Forma de onda de entrada','continuous')
        self.discrete_source=LocalInput('Registro de entrada','discrete')
        self.dac_source=LocalInput('Códigos digitales de entrada','discrete')
        self.dac_source.samples.setText('0, 1, 1, 0')
        self.dac_source.samples.setAccessibleName('Códigos digitales de entrada')
        self.dac_source.samples.setToolTip('Ingresá códigos enteros sin signo. Para B bits, el rango es de 0 a 2^B−1.')
        self.dac_source.expression.setText('Mod(n, 2)')
        self.dac_source.entry_modes.select(1)
        for source in (self.continuous_source,self.discrete_source,self.dac_source):
            source.bind_project(window)
            form.addRow(source)
        self.time_grid=self._select(form,'time_grid','Tiempos de muestreo',(('Reloj uniforme','uniform'),('Instantes explícitos','explicit')))
        self._field(form,'rate','Frecuencia de muestreo (Hz)','1024')
        self._field(form,'start','Primera muestra (s)','')
        self._field(form,'count','Cantidad de muestras','128')
        self._field(form,'times','Instantes en segundos separados por coma','')
        self._field(form,'bits','Resolución (bits)','8')
        self._field(form,'low','Extremo inferior (V)','-1')
        self._field(form,'high','Extremo superior (V)','1')
        self.reconstruction=self._select(form,'reconstruction','Reconstrucción DAC',(('Retención ZOH','zoh'),('Lineal','linear'),('Sinc','sinc')))
        self._field(form,'factor','Puntos por intervalo DAC','8')
        self._field(form,'fundamental','Frecuencia del tono (Hz)','73')
        self.window_fft=self._select(form,'window_fft','Ventana FFT',(('Hann','hann'),('Rectangular','boxcar'),('Blackman','blackman'),
            ('Hamming','hamming'),('Flat top','flattop')))
        self._field(form,'harmonics','Medir hasta el armónico','5')
        self.oversampling=self._select(form,'oversampling','Modelo',(('Cuantizador con dither','dither'),('Sigma-delta de primer orden','sigma_delta')))
        self._field(form,'osr','Relación de sobremuestreo','8')
        self.distribution=self._select(form,'distribution','Dither',(('Triangular','triangular'),('Uniforme','uniform'),('Sin dither','none')))
        self._field(form,'sigma_level','Nivel bipolar de salida','1')
        self._check(form,'subtractive','Restar el mismo dither de la salida')
        self._check(form,'decimate','Filtrar y decimar a Fs / OSR')
        self.advanced=FieldSection('Calibración y ruido')
        self.advanced.toggle.setToolTip('Ajustá errores del conversor, ruido y parámetros de las mediciones espectrales.')
        advanced=self.advanced.form
        self._field(advanced,'gain','Ganancia','1')
        self._field(advanced,'offset','Offset (V)','0')
        self._field(advanced,'deviations','Desvíos en LSB separados por coma','')
        self._field(advanced,'noise','Ruido RMS (V)','0')
        self._field(advanced,'jitter','Jitter RMS (s)','0')
        self._field(advanced,'aperture','Apertura (s)','0')
        self._field(advanced,'seed','Semilla de ruido','0')
        self._field(advanced,'noise_from','Inicio de banda para medir (Hz)','0')
        self._field(advanced,'noise_to','Fin de banda para medir (Hz)','')
        self._field(advanced,'radius','Bins a cada lado del tono','')
        self._field(advanced,'full_scale','Pico de escala completa para ENOB','')
        self._field(advanced,'fraction','Bits fraccionarios del cuantizador','10')
        form.addRow(self.advanced)
        self.form=form
        self.calculate_button=QPushButton('Calcular')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        form.insertRow(0,self.calculate_button)
        self.state=ResultState(list(self.fields.values()),self.calculate_button,[self.continuous_source,self.discrete_source,self.dac_source])
        form.insertRow(1,self.state)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(controls)
        root.addWidget(scroll,1)

        results=QWidget()
        right=QVBoxLayout(results)
        self._output=QComboBox()
        self._output.setAccessibleName('Resultado mostrado')
        right.addWidget(self._output)
        self._output.hide()
        self._output.currentIndexChanged.connect(self._show_output)
        self.view=ResultView()
        from .figure_representation import register_choices
        register_choices(self.view.canvas, ('Salida del convertidor', self._output))
        right.addWidget(self.view,1)
        plot=QWidget()
        layout=QVBoxLayout(plot)
        self._figure=Figure(figsize=(7,5))
        self._canvas=FigureCanvasQTAgg(self._figure)
        layout.addWidget(NavigationToolbar2QT(self._canvas,plot))
        layout.addWidget(self._canvas,1)
        self._plot_index=self.view.views.addTab(plot,'Curva y linealidad')
        self.view.views.setTabVisible(self._plot_index,False)
        root.addWidget(results,2)
        for widget in (self.mode,self.adc_source,self.time_grid,self.oversampling):
            widget.currentIndexChanged.connect(self._update)
        self.help_fields = {
            prefix+'_'+key: control
            for prefix, source in (('continuous', self.continuous_source), ('discrete', self.discrete_source),
                                   ('dac', self.dac_source))
            for key, control in source.guide_controls().items()
        }
        from .operation_guides import bind_operation_help
        bind_operation_help(('converter',0),self)
        self._update()

    def _field(self,form,key,label,value):
        field=QLineEdit(value)
        field.setAccessibleName(label)
        form.addRow(label,field)
        self.fields[key]=field
        return field

    def _select(self,form,key,label,choices):
        selector=QComboBox()
        for name,value in choices:selector.addItem(name,value)
        form.addRow(label,selector)
        self.fields[key]=selector
        return selector

    def _check(self,form,key,label):
        field=QCheckBox(label)
        form.addRow(field)
        self.fields[key]=field

    def _update(self,*_):
        mode=self.mode.currentData()
        continuous=mode=='adc' and self.adc_source.currentData()=='continuous'
        explicit=continuous and self.time_grid.currentData()=='explicit'
        dither=mode=='oversampling' and self.oversampling.currentData()=='dither'
        relevant={
            'adc_source':mode=='adc','time_grid':continuous,'rate':not explicit,
            'start':mode=='dac' or continuous and not explicit,'count':continuous and not explicit,'times':explicit,
            'bits':mode in ('adc','dac'),'low':mode in ('adc','dac'),'high':mode in ('adc','dac'),
            'reconstruction':mode=='dac','factor':mode=='dac','fundamental':mode=='metrics','window_fft':mode=='metrics',
            'harmonics':mode=='metrics','oversampling':mode=='oversampling','osr':mode=='oversampling',
            'distribution':dither,'sigma_level':mode=='oversampling' and not dither,'subtractive':dither,
            'decimate':mode=='oversampling',
        }
        for key,visible in relevant.items():
            control=self.fields[key]
            self.form.setRowVisible(control,visible)
            control.setProperty('calculationInput',visible)
        for source,visible in ((self.continuous_source,continuous),(self.discrete_source,not continuous and mode!='dac'),
                               (self.dac_source,mode=='dac')):
            self.form.setRowVisible(source,visible)
            source.setProperty('calculationInput',visible)
        self.fields['start'].setPlaceholderText('Automático · reloj o n₀/Fs' if mode=='dac' else 'Automático')
        self.fields['start'].setToolTip('Si queda vacío, toma el tiempo de la entrada o calcula n₀/Fs.' if mode=='dac' else 'Instante de la primera muestra, en segundos.')
        for key,visible in (
            ('gain',mode in ('adc','dac')),('offset',mode in ('adc','dac')),('deviations',mode in ('adc','dac')),
            ('noise',mode=='adc'),('jitter',continuous),('aperture',continuous),('seed',mode=='adc' or dither),
            ('noise_from',mode=='metrics'),('noise_to',mode=='metrics'),('radius',mode=='metrics'),
            ('full_scale',mode=='metrics'),('fraction',dither),
        ):
            self.advanced.form.setRowVisible(self.fields[key],visible)
            self.fields[key].setProperty('calculationInput',visible)
        self.fields['deviations'].setToolTip('Para ADC, ingresá un valor por transición interior. Para DAC, uno por nivel.')
        self.state.refresh()

    def receive_signal(self,value,key):
        if value.domain=='continuous':
            self.mode.setCurrentIndex(self.mode.findData('adc'))
            self.adc_source.setCurrentIndex(0)
            target=self.continuous_source
        else:
            if self.mode.currentData()=='adc':
                self.adc_source.setCurrentIndex(1)
                if value.metadata.get('adc_bits') is not None:
                    self.mode.setCurrentIndex(self.mode.findData('dac'))
            dac=self.mode.currentData()=='dac'
            if dac and value.metadata.get('adc_bits') is not None:
                self.fields['bits'].setText(str(value.metadata['adc_bits']))
            target=self.dac_source if dac else self.discrete_source
        target.set_source(value,key)
        return target

    def _number(self,key,*,optional=False):
        field=self.fields[key]
        if optional and not field.text().strip():return None
        return real_field(field)

    def _integer(self,key,*,optional=False):
        field=self.fields[key]
        if optional and not field.text().strip():return None
        return integer_field(field)

    def _numbers(self,key):
        from .scalar_expression import real_value
        return list_field(self.fields[key],real_value,allow_empty=True,maximum=MAX_SAMPLES)

    def _request(self,source,continuous):
        mode=self.mode.currentData()
        explicit=continuous and self.time_grid.currentData()=='explicit'
        recorded_rate=source.metadata.get('sample_rate_hz')
        rate_field=self.fields['rate']
        needs_rate=not explicit and (continuous or recorded_rate is None)
        rate=real_field(rate_field,minimum=0,strict=True) if needs_rate and (continuous or mode!='adc' or rate_field.text().strip()) else None
        if mode in ('adc','dac'):
            bits=integer_field(self.fields['bits'],minimum=1,maximum=MAX_BITS)
            low,high=self._number('low'),self._number('high')
            if high<=low:
                invalid(self.fields['high'],'debe ser mayor que el extremo inferior.',f'El extremo inferior es {number(low)} V.',value=self.fields['high'].text())
            scale=ConverterScale(bits,low,high,real_field(self.fields['gain'],minimum=0,strict=True),self._number('offset'))
            deviations=self._numbers('deviations')
            start=self._number('start',optional=True) if mode=='dac' or continuous and not explicit else None
            if mode=='dac':
                if start is None and source.metadata.get('time_start_s') is None:
                    start=source.origin/(recorded_rate if recorded_rate is not None else rate)
                return DACRequest(DACModel(scale,deviations),rate,start,self._integer('factor'),self.reconstruction.currentData())
            model=ADCModel(scale,deviations,self._number('noise'),self._number('jitter') if continuous else 0.,
                           self._number('aperture') if continuous else 0.,self._integer('seed'))
            if explicit:
                times=self._numbers('times')
                if not times:invalid(self.fields['times'],'ingresá los instantes de muestreo.')
                return ADCRequest(model,times_s=times)
            return ADCRequest(model,rate,start if continuous else None,self._integer('count') if continuous else None)
        if mode=='metrics':
            return ConverterSpectrumRequest(self._number('fundamental'),rate,self.window_fft.currentData(),self._integer('harmonics'),
                self._number('noise_from'),self._number('noise_to',optional=True),self._integer('radius',optional=True),
                self._number('full_scale',optional=True))
        oversampling=self.oversampling.currentData()
        fields=self.fields
        sigma=oversampling=='sigma_delta'
        return OversamplingRequest(oversampling,self._integer('osr'),
            Encoding('fixed',2,10 if sigma else self._integer('fraction'),'nearest_even'),
            'none' if sigma else self.distribution.currentData(),
            False if sigma else fields['subtractive'].isChecked(),0 if sigma else self._integer('seed'),
            self._number('sigma_level') if sigma else 1.,fields['decimate'].isChecked(),rate)

    def calculate(self):
        try:
            mode=self.mode.currentData()
            continuous=mode=='adc' and self.adc_source.currentData()=='continuous'
            widget=self.continuous_source if continuous else self.dac_source if mode=='dac' else self.discrete_source
            source=widget.read(register=False)
            request=self._request(source,continuous)
            key,signature,parents=widget.input_registration(source)
            revision=widget.source_revision
            snapshot=self.state.snapshot()
            project=self.window.project
            route=getattr(self.window,'current_operation',None)
            tool={'title':route[0],'route':list(route)} if route else None

            def accept(result):
                if project is not self.window.project:return
                self._ids=store_converter(project,source,result,source_id=key,source_parents=parents,tool=tool)
                if widget.source_revision==revision and self.state.snapshot()==snapshot:
                    widget.remember_registration(self._ids['source_id'],signature)
                self._result=result
                self._report=result.report
                self.window.refresh_project()
                self._output.blockSignals(True)
                self._output.clear()
                self._output.addItems([_OUTPUT_TITLES[name] for name in result.names])
                self._output.blockSignals(False)
                self._output.setVisible(len(result.names)>1)
                self._show_output(0)
                self._plot_characteristic()
                self.view.views.setCurrentIndex(1)
                self.state.accept(snapshot)

            self.window._run_operation('Calculando convertidor…',lambda:run_converter(source,request),accept)
        except Exception as exc:
            show_input_error(self,'Revisá la señal y los parámetros',exc)

    def _show_output(self,index):
        if index<0 or not hasattr(self,'_result'):return
        signal=self._result.outputs[index]
        name=self._result.names[index]
        self.view.show_result(signal)
        self.view.bind_action_result(signal,[self._ids['outputs'][name]])
        self.view.text.set_readable(converter_summary(self._report))

    def _plot_characteristic(self):
        from .signal_plot import plot_samples
        from .theme_tokens import COLORS

        report=self._report
        mode=report['kind']
        diagnostic=mode in ('adc','dac') or 'linearized_ntf_samples' in report
        self.view.views.setTabVisible(self._plot_index,diagnostic)
        self._canvas._signallab_has_plot_result=diagnostic
        if diagnostic:
            self._figure.clear()
            if mode in ('adc','dac'):
                axes=self._figure.subplots(3,1)
                if mode=='adc':
                    edges=np.asarray(report['transitions'])
                    axes[0].stairs(np.arange(len(edges)-1),edges)
                    axes[0].set(xlabel='Entrada (V)',ylabel='Código ADC')
                else:
                    axes[0].plot(report['levels'])
                    axes[0].set(xlabel='Código DAC',ylabel='Nivel (V)')
                for axis,key,label in zip(axes[1:],('dnl_endpoint_lsb','inl_endpoint_lsb'),('DNL','INL'),strict=True):
                    values=report[key]
                    stride=max(1,math.ceil(len(values)/4096))
                    indices=np.arange(0,len(values),stride)
                    plot_samples(axis,indices,np.asarray(values)[indices],discrete=True,color=COLORS['blue'])
                    axis.set(xlabel='Código o transición',ylabel=label+' (LSB)')
            else:
                axis=self._figure.subplots()
                data=report['linearized_ntf_samples']
                axis.plot(np.linspace(0,np.pi,len(data)),data,color=COLORS['blue'])
                axis.set(xlabel='ω (rad/muestra)',ylabel='|NTF|',title='Modelo linealizado de sigma-delta')
            self._figure.set_layout_engine('constrained')
            self._canvas.draw_idle()
        refresh=getattr(self._canvas,'_signallab_plot_action_refresh',None)
        if refresh:refresh()


def converter_summary(data):
    kind=data['kind']
    if kind in ('adc','dac'):
        rows=[('LSB nominal',number(data['nominal_lsb'])+' V'),('LSB entre extremos',number(data['endpoint_lsb'])+' V'),
              ('Máxima |DNL|',number(max(map(abs,data['dnl_endpoint_lsb'])))+' LSB'),
              ('Máxima |INL|',number(max(map(abs,data['inl_endpoint_lsb'])))+' LSB')]
        if kind=='adc':
            rows.extend([('Códigos faltantes',len(data['missing_codes'])),('Recortes por debajo',data['clipping_low']),
                         ('Recortes por arriba',data['clipping_high'])])
        else:
            rows.append(('Pasos descendentes',len(data['non_monotonic_steps'])))
        return Summary('Modelo '+kind.upper(),[Section('Resultados',rows=rows)])
    if kind=='converter-spectrum':
        def db(metric):
            return number(metric['db'])+' dB' if metric['db'] is not None else {
                'plus_infinity':'+∞','minus_infinity':'−∞','unresolved_harmonics':'Armónicos superpuestos'}.get(metric['status'],'Indefinido')
        rows=[(label,db(data[key])) for label,key in [('SNR','snr'),('SINAD','sinad'),('THD','thd'),('THD+N','thd_plus_noise'),('SFDR','sfdr')]]
        rows.extend([('ENOB',number(data['enob_bits'])+' bits' if data['enob_bits'] is not None else 'Requiere tono coherente cercano a escala completa'),
                     ('Ancho equivalente de ruido',number(data['enbw_hz'])+' Hz'),
                     ('Frecuencia del mayor espurio',number(data['spur_frequency_hz'])+' Hz')])
        return Summary('Medidas de convertidores',[Section('Resultados',rows=rows,
                       paragraphs=['Se integra la potencia de los bins dentro de la banda seleccionada. La DC se excluye.'])])
    rows=[('Potencia de error en banda',number(data['inband_error_power'])),('Potencia total de error',number(data['total_error_power'])),
          ('Sobrecargas',data['overloads']),('Relación de sobremuestreo',data['request']['osr'])]
    if data['effective_bit_difference'] is not None:
        rows.append(('Diferencia equivalente por ruido en banda',number(data['effective_bit_difference'])+' bits'))
    return Summary('Sobremuestreo y ruido',[Section('Resultados sobre el registro',rows=rows)])
