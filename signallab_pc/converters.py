"""ADC transition models and DAC reconstruction with explicit physical units."""

from dataclasses import dataclass
import math

import numpy as np

from .execution import ExecutionContext
from .model import Signal
from .resources import ResourceLimitError
from .sampling import positive_finite, reconstruct
from .signal_semantics import require_temporal
from .system_clock import CLOCK_MAPPING, validate_clock_resolution, require_uniform_grid


MAX_BITS = 16
MAX_SAMPLES = 131072
MAX_ANALOG_POINTS = 262144


@dataclass(frozen=True, slots=True)
class ConverterScale:
    bits: int
    low: float
    high: float
    gain: float = 1.0
    offset: float = 0.0

    def __post_init__(self):
        if type(self.bits) is not int or not 1<=self.bits<=MAX_BITS:
            raise ValueError(f'El convertidor admite de 1 a {MAX_BITS} bits.')
        if (not all(math.isfinite(value) for value in (self.low,self.high,self.gain,self.offset,self.high-self.low))
                or not self.low<self.high or self.gain<=0):
            raise ValueError('Ingresá un rango creciente, una ganancia positiva y un offset finito.')
        if self.lsb<=0 or self.low+self.lsb==self.low or self.high-self.lsb==self.high:
            raise ValueError('El rango no permite distinguir niveles consecutivos en doble precisión.')

    @property
    def levels(self):
        return 2**self.bits

    @property
    def lsb(self):
        return (self.high-self.low)/self.levels

    def document(self):
        return {'bits':self.bits,'low':self.low,'high':self.high,'gain':self.gain,'offset':self.offset}


def _offsets(values,count):
    if not isinstance(values,tuple) or len(values) not in (0,count):
        raise ValueError(f'Ingresá {count} desvíos en LSB o dejá la lista vacía.')
    if not all(math.isfinite(value) and abs(value)<=1e6 for value in values):
        raise ValueError('Los desvíos en LSB deben ser reales y finitos.')


@dataclass(frozen=True, slots=True)
class ADCModel:
    scale: ConverterScale
    transition_errors: tuple[float,...] = ()
    noise_rms: float = 0.0
    jitter_rms_s: float = 0.0
    aperture_s: float = 0.0
    seed: int = 0

    def __post_init__(self):
        _offsets(self.transition_errors,self.scale.levels-1)
        if not all(math.isfinite(value) and value>=0 for value in (self.noise_rms,self.jitter_rms_s,self.aperture_s)):
            raise ValueError('Ruido RMS, jitter RMS y apertura deben ser finitos y no negativos.')
        if type(self.seed) is not int or not 0<=self.seed<2**64:
            raise ValueError('La semilla debe ser un entero sin signo de 64 bits.')

    def document(self):
        return {'scale':self.scale.document(),'transition_errors':list(self.transition_errors),
                'noise_rms':self.noise_rms,'jitter_rms_s':self.jitter_rms_s,'aperture_s':self.aperture_s,'seed':self.seed}


@dataclass(frozen=True, slots=True)
class DACModel:
    scale: ConverterScale
    level_errors: tuple[float,...] = ()

    def __post_init__(self):
        _offsets(self.level_errors,self.scale.levels)

    def document(self):
        return {'scale':self.scale.document(),'level_errors':list(self.level_errors)}


def adc_characteristic(model):
    scale=model.scale
    ideal=np.linspace(scale.low,scale.high,scale.levels+1)
    with np.errstate(over='ignore',invalid='ignore'):
        transitions=scale.offset+scale.gain*ideal
        if model.transition_errors:
            transitions[1:-1]+=scale.lsb*np.asarray(model.transition_errors)
        widths=np.diff(transitions)
    if (not np.isfinite(transitions).all() or not np.isfinite(widths).all() or np.any(widths<0) or not widths.any()
            or not model.transition_errors and np.any(widths==0)):
        raise ValueError('Las transiciones ADC deben ser finitas y ordenadas. Se permiten anchos nulos para códigos faltantes.')
    effective=(transitions[-1]-transitions[0])/scale.levels
    if effective<=0 or not math.isfinite(effective):
        raise ValueError('El rango de las transiciones no admite una LSB efectiva finita.')
    endpoint_fit=np.linspace(transitions[0],transitions[-1],scale.levels+1)
    return {'transitions':transitions,'nominal_lsb':scale.lsb,'endpoint_lsb':float(effective),
            'dnl_endpoint_lsb':widths/effective-1,'inl_endpoint_lsb':(transitions-endpoint_fit)/effective,
            'missing_codes':np.flatnonzero(widths==0)}


def dac_characteristic(model):
    scale=model.scale
    ideal=scale.low+(np.arange(scale.levels)+.5)*scale.lsb
    with np.errstate(over='ignore',invalid='ignore'):
        levels=scale.offset+scale.gain*ideal
        if model.level_errors:levels+=scale.lsb*np.asarray(model.level_errors)
        increments=np.diff(levels)
        effective=(levels[-1]-levels[0])/(scale.levels-1)
    if (not np.isfinite(levels).all() or not np.isfinite(increments).all() or effective<=0 or not math.isfinite(effective)
            or not model.level_errors and np.any(increments==0)):
        raise ValueError('La salida DAC debe tener niveles finitos y un intervalo creciente entre extremos.')
    straight=np.linspace(levels[0],levels[-1],scale.levels)
    return {'levels':levels,'nominal_lsb':scale.lsb,'endpoint_lsb':float(effective),
            'dnl_endpoint_lsb':increments/effective-1,'inl_endpoint_lsb':(levels-straight)/effective,
            'non_monotonic_steps':np.flatnonzero(increments<0)}


@dataclass(frozen=True, slots=True)
class ADCRequest:
    model: ADCModel
    rate_hz: float | None = None
    start_s: float | None = None
    count: int | None = None
    times_s: tuple[float,...] = ()

    def __post_init__(self):
        if not isinstance(self.model,ADCModel):
            raise ValueError('Indicá un modelo ADC.')
        if self.rate_hz is not None:
            positive_finite(self.rate_hz,'Fs ADC')
        if self.start_s is not None and not math.isfinite(self.start_s):
            raise ValueError('El instante inicial del ADC debe ser finito.')
        if self.count is not None and (type(self.count) is not int or not 1<=self.count<=MAX_SAMPLES):
            raise ValueError(f'El ADC admite de 1 a {MAX_SAMPLES} muestras.')
        if (not isinstance(self.times_s,tuple) or len(self.times_s)>MAX_SAMPLES
                or any(not math.isfinite(value) for value in self.times_s)
                or any(a>=b for a,b in zip(self.times_s,self.times_s[1:]))):
            raise ValueError('Los instantes de muestreo deben ser finitos y estrictamente crecientes.')
        if self.times_s and any(value is not None for value in (self.rate_hz,self.start_s,self.count)):
            raise ValueError('Elegí un reloj uniforme o una lista de instantes explícitos.')

    def document(self):
        return {'model':self.model.document(),'rate_hz':self.rate_hz,'start_s':self.start_s,
                'count':self.count,'times_s':list(self.times_s)}


@dataclass(frozen=True, slots=True)
class DACRequest:
    model: DACModel
    rate_hz: float | None = None
    start_s: float | None = None
    factor: int = 8
    method: str = 'zoh'

    def __post_init__(self):
        if not isinstance(self.model,DACModel) or self.method not in ('zoh','linear','sinc'):
            raise ValueError('Elegí un modelo DAC y un método de reconstrucción.')
        if self.rate_hz is not None:positive_finite(self.rate_hz,'Fs DAC')
        if self.start_s is not None and not math.isfinite(self.start_s):
            raise ValueError('El instante inicial del DAC debe ser finito.')
        if type(self.factor) is not int or not 1<=self.factor<=256:
            raise ValueError('Indicá de 1 a 256 subdivisiones por muestra.')

    def document(self):
        return {'model':self.model.document(),'rate_hz':self.rate_hz,'start_s':self.start_s,
                'factor':self.factor,'method':self.method}


def _times(source,request,rng):
    model=request.model
    if source.domain=='discrete':
        if request.rate_hz is not None or request.start_s is not None:
            require_uniform_grid(source.metadata)
        if request.times_s or request.count is not None or model.jitter_rms_s or model.aperture_s:
            raise ValueError('Jitter, apertura y grilla de muestreo requieren un registro continuo de entrada.')
        rate,start=_clock(source,request.rate_hz,request.start_s)
        return rate,start,None,None
    if source.domain!='continuous' or source.units!='s':
        raise ValueError('Usá una secuencia real o una forma de onda continua con eje en segundos.')
    if request.times_s:
        nominal=np.asarray(request.times_s,dtype=float)
        rate,start=None,None
    else:
        if request.rate_hz is None or request.count is None:
            raise ValueError('Para muestrear el registro indicá Fs y la cantidad de muestras.')
        rate=request.rate_hz
        start=float(source.origin if request.start_s is None else request.start_s)
        validate_clock_resolution(start,rate,request.count)
        nominal=start+np.arange(request.count)/rate
    actual=nominal+rng.normal(0,model.jitter_rms_s,len(nominal)) if model.jitter_rms_s else nominal
    if not np.isfinite(actual).all() or np.any(np.diff(actual)<=0):
        raise ValueError('El jitter produce instantes fuera de orden o no finitos. Reducí su amplitud.')
    return rate,start,nominal,actual


def _clock(source, rate, start):
    fixed=source.metadata.get('sample_rate_hz')
    if fixed is not None:
        known=positive_finite(fixed,'Fs registrada')
        if rate is not None and not math.isclose(rate,known,rel_tol=1e-12,abs_tol=0):
            raise ValueError('Fs difiere del reloj de la señal de entrada.')
        rate=known
    first=source.metadata.get('time_start_s')
    if first is not None:
        if start is not None and start!=first:
            raise ValueError('El instante inicial difiere del reloj de la señal de entrada.')
        start=float(first)
    return rate,start


def _sample_waveform(source,actual,aperture,check):
    values=source.values.real
    axis=source.axis
    if source.step<0:
        axis,values=axis[::-1],values[::-1]
    left,right=actual-aperture/2,actual+aperture/2
    if np.any(left<axis[0]) or np.any(right>axis[-1]):
        raise ValueError('La apertura o el jitter salen del intervalo disponible. Ajustá el instante, la longitud o el soporte.')
    if not aperture:
        from .interpolation_kernels import linear_record
        return linear_record(axis,values,actual,check)
    if np.any(right<=left):
        raise ValueError('La apertura es demasiado pequeña frente a la resolución del reloj.')
    maximum=max(1.,float(np.max(abs(values),initial=0)))
    values=values/maximum
    local=axis-axis[0]
    prefix=np.r_[0,np.cumsum(np.diff(local)*(values[1:]+values[:-1])/2)]

    def segment(times):
        x=times-axis[0]
        index=np.clip(np.searchsorted(local,x,side='right')-1,0,len(local)-2)
        dx=x-local[index]
        endpoint=values[index]+(values[index+1]-values[index])*(dx/(local[index+1]-local[index]))
        return index,dx,endpoint

    first,left_dx,left_value=segment(left)
    last,right_dx,right_value=segment(right)
    span=right-left
    averages=(left_value+right_value)/2
    crosses=first!=last
    # Integrate partial boundary segments separately to avoid losing the
    # contribution of a short aperture as a difference of large primitives.
    if crosses.any():
        lo,hi=first[crosses],last[crosses]
        full=prefix[hi]-prefix[lo+1]
        first_width=local[lo+1]-local[lo]-left_dx[crosses]
        first_area=first_width*(left_value[crosses]+values[lo+1])/2
        last_area=right_dx[crosses]*(values[hi]+right_value[crosses])/2
        averages[crosses]=(first_area+full+last_area)/span[crosses]
    return averages*maximum


@dataclass(frozen=True, slots=True)
class ADCResult:
    signal: Signal
    codes: Signal
    observed: np.ndarray
    error: np.ndarray
    report: dict


def sample_adc(source: Signal,request: ADCRequest,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    if not isinstance(source,Signal) or source.domain not in ('continuous','discrete'):
        raise ValueError('El ADC requiere una señal temporal.')
    require_temporal(source)
    if len(source.values)>MAX_ANALOG_POINTS or source.domain=='discrete' and len(source.values)>MAX_SAMPLES:
        raise ResourceLimitError('El registro supera el presupuesto del convertidor.')
    model=request.model
    reserve=192*(len(source.values)+(request.count or len(request.times_s) or len(source.values))+model.scale.levels)
    with ctx.reserve(reserve):
        if np.any(source.values.imag):
            raise ValueError('El ADC requiere una entrada real.')
        rng=np.random.default_rng(model.seed)
        rate,start,nominal,actual=_times(source,request,rng)
        ctx.checkpoint()
        observed=source.values.real.copy() if actual is None else _sample_waveform(source,actual,model.aperture_s,ctx.checkpoint)
        if model.noise_rms:
            with np.errstate(over='ignore',invalid='ignore'):
                observed+=rng.normal(0,model.noise_rms,len(observed))
        if not np.isfinite(observed).all():
            raise FloatingPointError('El muestreo o el ruido excedieron el rango numérico.')
        data=adc_characteristic(model)
        transitions=data['transitions']
        codes=np.searchsorted(transitions[1:-1],observed,side='right')
        below,above=observed<transitions[0],observed>=transitions[-1]
        available=np.flatnonzero(np.diff(transitions)>0)
        codes[below],codes[above]=available[0],available[-1]
        levels=model.scale.low+(codes+.5)*model.scale.lsb
        anchor=source.origin if source.domain=='discrete' else 0
        metadata={'operation':'converter_adc','amplitude_units':source.metadata.get('amplitude_units','V')}
        if rate is not None:metadata['sample_rate_hz']=rate
        if start is not None:
            if rate is not None:validate_clock_resolution(start,rate,len(codes))
            metadata.update(time_start_s=start,time_mapping=CLOCK_MAPPING)
        if request.times_s or source.metadata.get('irregular_time_grid'):metadata['irregular_time_grid']=True
        elif model.jitter_rms_s or source.metadata.get('clock_is_nominal'):metadata['clock_is_nominal']=True
        if actual is not None and (request.times_s or model.jitter_rms_s):
            metadata['observation_times_s']=actual.tolist()
        elif source.domain=='discrete' and 'observation_times_s' in source.metadata:
            from .system_clock import observation_times
            metadata['observation_times_s']=observation_times(source.metadata['observation_times_s'],len(codes)).tolist()
        quantized=Signal(levels,anchor,name='Salida cuantizada del ADC',metadata=metadata)
        code_signal=Signal(codes,anchor,name='Códigos del ADC',metadata={**metadata,'amplitude_units':'código','adc_bits':model.scale.bits})
        if 'observation_times_s' in metadata:
            code_signal.metadata['observation_times_s']=metadata['observation_times_s'].copy()
        with np.errstate(over='ignore'):
            error=levels-observed
        report={'kind':'adc','request':request.document(),'source_domain':source.domain,'quantized_samples':len(levels),
                'clipping_low':int(np.count_nonzero(below)),'clipping_high':int(np.count_nonzero(above)),
                'nominal_times_s':nominal.tolist() if nominal is not None else None,
                'actual_times_s':actual.tolist() if actual is not None else metadata.get('observation_times_s',[]).copy() or None,
                **{key:value.tolist() if isinstance(value,np.ndarray) else value for key,value in data.items()}}
        ctx.checkpoint()
    observed.setflags(write=False)
    error.setflags(write=False)
    return ADCResult(quantized,code_signal,observed,error,report)


@dataclass(frozen=True, slots=True)
class DACResult:
    levels: Signal
    waveform: Signal
    report: dict


def hold_dac(source: Signal,request: DACRequest,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    if not isinstance(source,Signal) or source.domain!='discrete':
        raise ValueError('El DAC requiere un registro de códigos discretos.')
    require_temporal(source)
    if source.metadata.get('irregular_time_grid'):
        raise ValueError('La reconstrucción DAC requiere un reloj uniforme.')
    count=len(source.values)
    dense=(count-1)*request.factor+1
    if count>MAX_SAMPLES or dense>MAX_ANALOG_POINTS or request.method=='sinc' and count*dense>16_777_216:
        raise ResourceLimitError('El registro o la reconstrucción DAC superan el presupuesto por operación.')
    with ctx.reserve(128*(dense+request.model.scale.levels)):
        values=source.values.real
        limit=request.model.scale.levels-1
        invalid_codes=(source.values.imag!=0)|(values!=np.trunc(values))|(values<0)|(values>limit)|~np.isfinite(values)
        if invalid_codes.any():
            from .result_summary import number
            position=int(np.argmax(invalid_codes))
            code=number(source.values[position])
            raise ValueError(f'Código DAC {position+1} con valor «{code}». Ingresá un entero entre 0 y {limit} para {request.model.scale.bits} bits.')
        rate,start=_clock(source,request.rate_hz,request.start_s)
        if rate is None or start is None:
            raise ValueError('Indicá la tasa y el instante de la primera muestra del DAC.')
        data=dac_characteristic(request.model)
        levels=source.copy_with(values=data['levels'][values.astype(np.intp)],name='Niveles del DAC',expression='',
                                metadata={'operation':'converter_dac','sample_rate_hz':rate,'time_start_s':start,
                                          'time_mapping':CLOCK_MAPPING,'amplitude_units':'V'})
        waveform=reconstruct(levels,rate,start,request.factor,request.method)
        waveform.name='Salida reconstruida del DAC'
        waveform.metadata.update(amplitude_units='V',dac_reconstruction=request.method)
        report={'kind':'dac','request':request.document(),
                **{key:value.tolist() if isinstance(value,np.ndarray) else value for key,value in data.items()}}
        ctx.checkpoint()
    return DACResult(levels,waveform,report)
