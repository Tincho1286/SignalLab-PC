"""One-sided FFT measurements of converter noise and distortion."""

from dataclasses import dataclass
from fractions import Fraction
import math

import numpy as np
from scipy.signal import get_window

from .execution import ExecutionContext
from .model import Signal
from .resources import ResourceLimitError
from .sampling import converter_quantity, positive_finite
from .signal_semantics import require_temporal


WINDOW_RADIUS={'boxcar':0,'hann':1,'hamming':1,'blackman':2,'flattop':4}
MAX_SAMPLES=262144


@dataclass(frozen=True, slots=True)
class ConverterSpectrumRequest:
    fundamental_hz: float
    sample_rate_hz: float | None = None
    window: str = 'hann'
    harmonic_order: int = 5
    noise_low_hz: float = 0.0
    noise_high_hz: float | None = None
    tone_radius: int | None = None
    full_scale_peak: float | None = None

    def __post_init__(self):
        for key,label in (('fundamental_hz','Frecuencia fundamental'),('sample_rate_hz','Fs'),
                          ('noise_low_hz','Borde de ruido inferior'),('noise_high_hz','Borde de ruido superior'),
                          ('full_scale_peak','Pico de escala completa')):
            value=getattr(self,key)
            if value is None and key not in ('fundamental_hz','noise_low_hz'):continue
            object.__setattr__(self,key,converter_quantity(value,label,allow_zero=key=='noise_low_hz'))
        if self.window not in WINDOW_RADIUS:
            raise ValueError('Elegí una ventana admitida para las mediciones.')
        if type(self.harmonic_order) is not int or not 2<=self.harmonic_order<=64:
            raise ValueError('Medí hasta el armónico 2 a 64.')
        if self.tone_radius is not None and (type(self.tone_radius) is not int or not WINDOW_RADIUS[self.window]<=self.tone_radius<=32):
            raise ValueError('La cantidad de bins a cada lado debe cubrir el lóbulo de la ventana y no exceder 32.')

    def document(self):
        return {'fundamental_hz':self.fundamental_hz,'sample_rate_hz':self.sample_rate_hz,'window':self.window,
                'harmonic_order':self.harmonic_order,'noise_low_hz':self.noise_low_hz,'noise_high_hz':self.noise_high_hz,
                'tone_radius':self.tone_radius,'full_scale_peak':self.full_scale_peak}


def _ratio(numerator,denominator):
    if not numerator and not denominator:return {'db':None,'status':'undefined'}
    if not numerator:return {'db':None,'status':'minus_infinity'}
    if not denominator:return {'db':None,'status':'plus_infinity'}
    return {'db':10*(math.log10(numerator)-math.log10(denominator)),'status':'finite'}


def _bins(position,radius,limit):
    # For odd N the last positive bin is half a bin below Nyquist.
    index=min(limit-1,math.floor(position+Fraction(1,2)))
    return np.arange(max(0,index-radius),min(limit,index+radius+1))


def _clock(source,requested):
    known=source.metadata.get('sample_rate_hz')
    if known is not None:
        known=positive_finite(known,'Fs registrada')
        if requested is not None and not math.isclose(requested,known,rel_tol=1e-12,abs_tol=0):
            raise ValueError('La tasa para la FFT difiere de la registrada en la señal.')
        return known
    if requested is None:
        raise ValueError('Indicá una frecuencia de muestreo para la FFT.')
    return requested


@dataclass(frozen=True, slots=True)
class ConverterSpectrum:
    frequency_hz: np.ndarray
    scaled_bin_power: np.ndarray
    data: dict


def analyze_converter(source: Signal,request: ConverterSpectrumRequest,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    if not isinstance(source,Signal) or source.domain!='discrete':
        raise ValueError('Las medidas FFT de convertidores requieren una señal discreta real.')
    require_temporal(source)
    if source.metadata.get('irregular_time_grid'):
        raise ValueError('La FFT requiere un reloj uniforme. Usá el análisis irregular para observaciones con tiempos explícitos.')
    count=len(source.values)
    if count>MAX_SAMPLES:
        raise ResourceLimitError(f'El análisis admite hasta {MAX_SAMPLES} muestras.')
    if count<8 or np.any(source.values.imag):
        raise ValueError('Ingresá por lo menos ocho muestras reales.')
    rate=_clock(source,request.sample_rate_hz)
    half=rate/2
    fundamental=request.fundamental_hz
    upper=half if request.noise_high_hz is None else request.noise_high_hz
    if not 0<=request.noise_low_hz<fundamental<upper<=half:
        raise ValueError('La banda de medida debe incluir el tono fundamental y quedar dentro de Nyquist.')
    radius=WINDOW_RADIUS[request.window] if request.tone_radius is None else request.tone_radius
    step=positive_finite(rate/count,'Resolución de la FFT')
    with ctx.reserve(208*count):
        samples=source.values.real
        scale=float(np.max(abs(samples),initial=0))
        normalized=samples/scale if scale else samples
        window=get_window(request.window,count,fftbins=True)
        window_sum=float(window.sum())
        window_square=float(np.dot(window,window))
        centered=normalized-float(np.dot(window,normalized))/window_sum
        fft=np.fft.rfft(centered*window)
        power=abs(fft)**2/(count*window_square)
        power[1:-1 if count%2==0 else None]*=2
        frequencies=np.arange(len(power))*step
        # Round the physical frequency once at each decision boundary.
        # Multiplying a rounded df by k can lose an inclusive band edge.
        spacing=Fraction(rate)/count
        for edge in (request.noise_low_hz,upper,half):
            nearest=min(len(power)-1,round(Fraction(edge)/spacing))
            frequencies[nearest]=float(nearest*spacing)
        ctx.checkpoint()
        eligible=(frequencies>=request.noise_low_hz)&(frequencies<=upper)
        eligible[0]=False
        position=Fraction(fundamental)/spacing
        fundamental_bins=_bins(position,radius,len(power))
        if not len(fundamental_bins) or not eligible[fundamental_bins].all():
            raise ValueError('La banda debe incluir el lóbulo completo del tono fundamental.')
        mask_fundamental=np.zeros(len(power),dtype=bool)
        mask_fundamental[fundamental_bins]=True
        occupied=np.zeros(len(power),dtype=bool)
        details=[]
        ambiguous=False
        for harmonic in range(2,request.harmonic_order+1):
            ctx.checkpoint()
            folded=(harmonic*position)%count
            folded=min(folded,count-folded)
            freq=float(folded*spacing)
            bins=_bins(folded,radius,len(power))
            if folded<.5:
                status='folded_to_dc'
                ambiguous=True
            elif np.any(mask_fundamental[bins]):
                status='overlaps_fundamental'
                ambiguous=True
            elif not np.any(eligible[bins]):
                status='outside_measurement_band'
            elif not eligible[bins].all():
                status='straddles_measurement_band'
                ambiguous=True
            else:
                status='combined_harmonics' if np.any(occupied[bins]) else 'measured'
                occupied[bins]=True
            details.append({'order':harmonic,'folded_hz':freq,'status':status,'bins':bins.tolist()})
        noise=eligible&~mask_fundamental&~occupied
        if not noise.any():
            raise ValueError('La banda no deja bins de ruido. Usá más muestras o menos armónicos.')
        ps=float(power[mask_fundamental].sum())
        pn=float(power[noise].sum())
        ph=float(power[occupied].sum())
        all_undesired=eligible&~mask_fundamental
        residual=float(power[all_undesired].sum())
        spurs=np.flatnonzero(all_undesired)
        spur=spurs[int(np.argmax(power[spurs]))]
        dc_status={'db':None,'status':'unresolved_harmonics'}
        sinad=_ratio(ps,residual)
        coherence=abs(position-round(position))<=1e-8
        relative_peak=(math.sqrt(2*ps)*(scale/request.full_scale_peak)
                       if request.full_scale_peak is not None else None)
        enob=(sinad['db']-1.76)/6.02 if (coherence and relative_peak is not None and .9<=relative_peak<=1.02
                    and sinad['status']=='finite' and not ambiguous and request.noise_low_hz==0 and upper==half) else None
        data={
            'schema':1,'kind':'converter-spectrum','request':request.document(),'sample_rate_hz':rate,
            'count':count,'frequency_spacing_hz':step,'window_coherent_gain':window_sum/count,
            'enbw_bins':count*window_square/(window_sum**2),'enbw_hz':rate*(window_square/(window_sum**2)),
            'power_reference_scale':scale,'signal_power_scaled':ps,'noise_power_scaled':pn,'harmonic_power_scaled':ph,
            'residual_power_scaled':residual,'noise_band_hz':[request.noise_low_hz,upper],
            'fundamental_bins':fundamental_bins.tolist(),'harmonics':details,'noise_bins':int(noise.sum()),
            'spur_frequency_hz':float(frequencies[spur]),'snr':dc_status if ambiguous else _ratio(ps,pn),
            'sinad':sinad,'thd':dc_status if ambiguous else _ratio(ph,ps),'thd_plus_noise':_ratio(residual,ps),
            'sfdr':_ratio(float(max(power[fundamental_bins])),float(power[spur])),
            'enob_bits':enob,'coherent_tone':coherence,
            'relative_peak':relative_peak if relative_peak is None or math.isfinite(relative_peak) else None,
        }
        ctx.checkpoint()
    frequencies.setflags(write=False)
    power.setflags(write=False)
    return ConverterSpectrum(frequencies,power,data)
