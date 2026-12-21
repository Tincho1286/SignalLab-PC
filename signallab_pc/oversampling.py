"""Seeded dither and a first-order reference sigma-delta modulator."""

from dataclasses import dataclass
from fractions import Fraction
import math

import numpy as np

from .dsp_application import PSDRequest, ResampleRequest, estimate_psd, resample
from .execution import ExecutionContext
from .fixed_application import format_document, read_format
from .fixed_point import cast
from .model import Signal
from .precision import Encoding
from .resources import ResourceLimitError
from .sampling import converter_quantity, positive_finite
from .signal_semantics import require_temporal
from .system_clock import reindex_clock


MAX_SAMPLES=131072


@dataclass(frozen=True, slots=True)
class OversamplingRequest:
    mode: str = 'dither'
    osr: int = 1
    encoding: Encoding = Encoding('fixed',2,10,'nearest_even')
    distribution: str = 'none'
    subtractive: bool = False
    seed: int = 0
    full_scale: float = 1.0
    decimate: bool = False
    sample_rate_hz: float | None = None

    def __post_init__(self):
        if self.mode not in ('dither','sigma_delta') or self.distribution not in ('none','uniform','triangular'):
            raise ValueError('Elegí cuantización con dither o sigma-delta de primer orden.')
        if type(self.osr) is not int or not 1<=self.osr<=128:
            raise ValueError('La relación de sobremuestreo admite enteros de 1 a 128.')
        if (not isinstance(self.encoding,Encoding) or self.encoding.kind!='fixed'
                or self.encoding.width>64 or self.encoding.fractional_bits>52):
            raise ValueError('El cuantizador de este estudio admite hasta 64 bits y 52 fraccionarios.')
        if type(self.seed) is not int or not 0<=self.seed<2**64:
            raise ValueError('La semilla debe ser un entero sin signo de 64 bits.')
        for key,label in (('full_scale','Nivel del modulador'),('sample_rate_hz','Fs del registro')):
            value=getattr(self,key)
            if key=='sample_rate_hz' and value is None:continue
            object.__setattr__(self,key,converter_quantity(value,label))
        if type(self.subtractive) is not bool or type(self.decimate) is not bool:
            raise ValueError('Indicá las opciones de sustracción y decimación.')
        if self.mode=='sigma_delta' and (self.distribution!='none' or self.subtractive):
            raise ValueError('El modelo sigma-delta de referencia usa el cuantizador bipolar sin dither.')

    def document(self):
        return {'mode':self.mode,'osr':self.osr,'encoding':format_document(self.encoding),
                'distribution':self.distribution,'subtractive':self.subtractive,'seed':self.seed,
                'full_scale':self.full_scale,'decimate':self.decimate,'sample_rate_hz':self.sample_rate_hz}

    @classmethod
    def from_document(cls,document):
        if not isinstance(document,dict) or 'encoding' not in document:
            raise ValueError('El modelo de sobremuestreo requiere la configuración del cuantizador.')
        return cls(**{**document,'encoding':read_format(document['encoding'])})


def _dither(values,request,ctx):
    rng=np.random.default_rng(request.seed)
    count=len(values)
    lsb=2.**(-request.encoding.fractional_bits)
    if request.distribution=='uniform':
        noise=rng.uniform(-lsb/2,lsb/2,count)
    elif request.distribution=='triangular':
        noise=rng.uniform(-lsb/2,lsb/2,count)+rng.uniform(-lsb/2,lsb/2,count)
    else:
        noise=np.zeros(count)
    output=np.empty(count)
    codes=[]
    overflows=0
    for index,(original,added) in enumerate(zip(values,noise,strict=True)):
        if index%256==0:ctx.checkpoint()
        disturbance=Fraction.from_float(float(added))
        result=cast(Fraction.from_float(float(original))+disturbance,request.encoding)
        codes.append(result.word.code)
        overflows+=result.overflow
        output[index]=float(result.word.value-disturbance if request.subtractive else result.word.value)
    return output,{'codes':codes,'overloads':overflows,'lsb':lsb,'output_before_subtraction':request.subtractive,
                   'dither_rms_measured':float(np.sqrt(np.mean(noise**2)))}


def _sigma_delta(values,request,ctx):
    level=request.full_scale
    if float(np.max(abs(values),initial=0))/level>16:
        raise ValueError('La entrada excede 16 veces el nivel bipolar. Ajustá el rango del modulador.')
    output=np.empty(len(values))
    state=last=0.0
    peak=0.0
    for index,value in enumerate(values/level):
        if index%256==0:ctx.checkpoint()
        state+=value-last
        last=1. if state>=0 else -1.
        peak=max(peak,abs(state))
        output[index]=last*level
    return output,{'overloads':int(np.count_nonzero(abs(values)>level)),
                   'peak_state_in_levels':peak,'initial_state_in_levels':0.,'final_state_in_levels':state,
                   'linearized_stf':'1','linearized_ntf':'1 - z^(-1)'}


@dataclass(frozen=True, slots=True)
class OversamplingResult:
    output: Signal
    error: Signal
    density: Signal
    decimated: Signal | None
    data: dict


def _integrated_power(values,step):
    # Scale both factors separately. Summing the raw density may overflow
    # before multiplication by df, and tiny per-bin products may vanish.
    peak=float(values.max(initial=0))
    if not peak:return 0.
    mantissa,exponent=math.frexp(peak)
    spacing,shift=math.frexp(step)
    with np.errstate(under='ignore'):
        scaled=float(np.sum(values/peak))
    try:
        result=math.ldexp(scaled*mantissa*spacing,exponent+shift)
    except OverflowError as exc:
        raise FloatingPointError('La potencia integrada del error excede el rango numérico.') from exc
    if result==0:
        raise FloatingPointError('La potencia integrada del error es demasiado pequeña para representarla.')
    return result


def study_oversampling(source,request: OversamplingRequest,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    if not isinstance(source,Signal) or source.domain!='discrete':
        raise ValueError('El estudio requiere un registro de muestras real y sobreamuestreado.')
    require_temporal(source)
    count=len(source.values)
    if count>MAX_SAMPLES:
        raise ResourceLimitError(f'El estudio admite hasta {MAX_SAMPLES} muestras.')
    if count<16 or np.any(source.values.imag) or source.metadata.get('irregular_time_grid'):
        raise ValueError('Ingresá al menos 16 muestras reales con reloj uniforme.')
    recorded=source.metadata.get('sample_rate_hz')
    if recorded is not None and request.sample_rate_hz is not None and not math.isclose(recorded,request.sample_rate_hz,rel_tol=1e-12,abs_tol=0):
        raise ValueError('La tasa del estudio difiere de la registrada.')
    rate=positive_finite(recorded if recorded is not None else request.sample_rate_hz or 0,'Fs del registro')
    with ctx.reserve(512*count):
        values=source.values.real
        mode=_dither if request.mode=='dither' else _sigma_delta
        output,details=mode(values,request,ctx)
        clock=reindex_clock({**source.metadata,'sample_rate_hz':rate},0,count)
        metadata={**clock,'amplitude_units':source.metadata.get('amplitude_units','')}
        sampled=source.copy_with(values=output,name='Salida de sobremuestreo',expression='',
                                 metadata={**metadata,'operation':'oversampling_output'})
        with np.errstate(over='ignore',invalid='ignore'):
            errors=output-values
        error=source.copy_with(values=errors,name='Error de sobremuestreo',expression='',
                               metadata={**metadata,'operation':'oversampling_error'})
        density=estimate_psd(PSDRequest(error,rate,method='periodogram',window='hann',remove_mean=False),ctx)
        power=density.values.real
        half=rate/(2*request.osr)
        # The shifted periodogram has k=0 at N//2. Compare 2*OSR*|k| <= N
        # exactly, counting the unique Nyquist sample only once for OSR=1.
        center=count//2
        radius=count//(2*request.osr)
        band=power[center-radius:center+radius+1]
        total=_integrated_power(power,density.step)
        inband=total if band.size==count else min(total,_integrated_power(band,density.step))
        decimated=None
        if request.decimate:
            decimated=resample(ResampleRequest(sampled,1,request.osr),ctx).signal
        improvement=10*(math.log10(total)-math.log10(inband)) if total and inband else None
        details.update(schema=1,kind='oversampling',request=request.document(),noise_band_hz=[-half,half],
                       inband_error_power=inband,total_error_power=total,inband_bins=int(band.size),
                       total_to_baseband_ratio_db=improvement,
                       effective_bit_difference=improvement/6.02 if improvement is not None else None,
                       dc_included=True)
        if request.mode=='sigma_delta':
            details['linearized_ntf_samples']=[abs(2*math.sin(w/2)) for w in np.linspace(0,np.pi,129)]
        ctx.checkpoint()
    return OversamplingResult(sampled,error,density,decimated,details)
