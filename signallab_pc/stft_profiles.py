"""Finite STFT planning shared by desktop and CLI. No transforms or sample generation."""
from dataclasses import dataclass
import math

import numpy as np
from scipy.signal import get_window

from .experimental_time_frequency import STFT_WINDOWS, stft_frame_count
from .resources import ResourceLimitError, available_physical_memory, ensure_working_set


PROFILES = {
    'auto': 'Automático', 'audio': 'Audio', 'voice': 'Voz', 'dtmf': 'DTMF',
    'communications': 'Comunicaciones digitales', 'low': 'Señales de baja frecuencia',
    'iq': 'SDR e I/Q', 'time': 'Alta resolución temporal',
    'frequency': 'Alta resolución frecuencial', 'custom': 'Personalizado',
}


@dataclass(frozen=True)
class StftPlan:
    profile: str
    length: int
    overlap: int
    nfft: int
    frames: int
    channels: int
    rate: float | None
    estimated_bytes: int
    bin_spacing: float
    noise_bandwidth: float
    nola: bool
    cola: bool
    warnings: tuple[str, ...]

    @property
    def hop(self):
        return self.length-self.overlap

    def describe(self):
        overlap = 100*self.overlap/self.length
        duration = f'{self.length} muestras'
        step = f'{self.hop} muestras'
        units = 'rad/muestra'
        if self.rate is not None:
            duration += f' ({self.length/self.rate:.5g} s)'
            step += f' ({self.hop/self.rate:.5g} s)'
            units = 'Hz'
        return '\n'.join((
            f'Fs = {self.rate:.10g} Hz · ejes en segundos y Hz' if self.rate is not None else
            'Sin Fs · ejes en índices y rad/muestra. Para ver Hz, importá el tiempo o la frecuencia de muestreo.',
            f'{self.frames} ventanas · matriz bilateral {self.nfft} × {self.frames} por canal',
            f'Ventana de {duration} · salto de {step} · solape {overlap:.4g} %',
            f'Separación entre bins {self.bin_spacing:.5g} {units}',
            f'Ancho de ruido equivalente {self.noise_bandwidth:.5g} {units}',
            f'Memoria estimada para {self.channels} {"canal" if self.channels==1 else "canales"} ≈ {self.estimated_bytes/2**20:.3g} MiB',
            f'NOLA {"sí" if self.nola else "no"} · COLA {"sí" if self.cola else "no"}',
            *self.warnings))


def sample_rate(source):
    from .system_clock import common_rate
    return 1/source.step if source.domain == 'continuous' else common_rate(source)


def _recommended(profile, count, rate, channels):
    # Target support in seconds at a known clock. With no clock use sample counts.
    if profile in ('auto','custom'):
        target = math.sqrt(count)*2 if rate is None else min(rate*.032, count/4)
        target = min(8192,max(32,target))
    elif profile == 'frequency':
        target = min(65536,max(32,count/4))
    else:
        seconds, fallback = {
            'audio': (.046,2048), 'voice': (.025,1024), 'dtmf': (4096/48000,2048),
            'communications': (.002,512), 'low': (2.,4096), 'iq': (.0005,2048),
            'time': (.004,128),
        }[profile]
        target = fallback if rate is None else min(65536,max(8,rate*seconds))
    length = min(count,2**round(math.log2(target)))
    # Limit work per refresh on large records while retaining at least 50% overlap.
    cost = count*channels*math.log2(length)
    dense = profile in ('time','voice','audio') and cost < 16_000_000
    return length, dense


def plan_stft(count, *, rate=None, channels=1, profile='auto', length=None, overlap=None,
              nfft=None, window='hann', beta=5., boundary='centered', available_bytes=None):
    if type(count) is not int or count<2 or type(channels) is not int or channels<1:
        raise ValueError('Se necesitan al menos dos muestras por canal y un canal.')
    if profile not in PROFILES or window not in STFT_WINDOWS:
        raise ValueError('Perfil o ventana de STFT desconocidos.')
    if rate is not None and (not math.isfinite(rate) or rate<=0):
        raise ValueError('La frecuencia de muestreo debe ser positiva y finita.')
    if window=='kaiser' and (not math.isfinite(beta) or beta<0):
        raise ValueError('β debe ser finito y no negativo.')
    recommended,dense=_recommended(profile,count,rate,channels)
    if length is None:
        length=recommended
        if type(overlap) is int:
            length=max(length,overlap+1)
        if type(nfft) is int:
            length=min(length,nfft)
    if type(length) is not int or not 2<=length<=count:
        raise ValueError('La ventana debe tener entre 2 muestras y la longitud del registro.')
    nfft=max(length,128) if nfft is None and count<=32 and profile in ('auto','custom') else (
        length if nfft is None else nfft)
    free=available_physical_memory() if available_bytes is None else available_bytes
    notes=[]
    options=[overlap] if overlap is not None else ([3*length//4,length//2] if dense else [length//2])
    if profile=='dtmf' and rate is not None and rate>3266 and overlap is None:
        hop=max(1,min(length//2,round(rate*.010)))
        options=list(dict.fromkeys([length-hop,length//2]))
    if profile=='auto' and overlap is None and length>=8:
        options.append(length//4)
    for shared in options:
        try:
            frames=stft_frame_count(count,length,shared,nfft,boundary=boundary)
            estimate=ensure_working_set(channels*(frames*nfft+count+nfft),live_arrays=9,available_bytes=free)
            break
        except ResourceLimitError:
            if shared==options[-1]:
                raise
            notes.append('Se redujo el solape automático para respetar el presupuesto de memoria.')
    weights=get_window(('kaiser',beta) if window=='kaiser' else window,length)
    gain=weights.sum()
    if not math.isfinite(gain) or gain<=0:
        raise ValueError('La ventana debe tener ganancia finita y positiva.')
    hop=length-shared
    # Fold by hop in linear time even for nearly total overlap.
    phases=np.arange(length)%hop
    summed=np.bincount(phases,weights)
    coverage=np.bincount(phases,weights*weights)
    nola=bool(coverage.min()>1e-10)
    cola=bool(np.max(abs(summed-np.median(summed)))<1e-10)
    if not nola:
        notes.append('NOLA falla. Puede faltar información al reconstruir. Aumentá el solape.')
    if boundary=='tail' and weights[0]**2<=np.finfo(float).eps*32*coverage.max():
        notes.append('La primera muestra pierde cobertura. Activá completar ambos extremos.')
    if nfft>length:
        notes.append('Los ceros afinan la grilla de frecuencia. La ventana sigue limitando la separación de tonos.')
    if profile=='dtmf' and rate is None:
        notes.append('Sin Fs no se pueden identificar los tonos DTMF en Hz.')
    if profile=='dtmf' and rate is not None and rate<=3266:
        notes.append('La frecuencia de Nyquist no supera el tono DTMF de 1633 Hz.')
    unit=math.tau if rate is None else rate
    bandwidth=unit*float(weights@weights/gain**2)
    if not 0<bandwidth<math.inf or not 0<unit/nfft<math.inf:
        raise ValueError('La escala espectral está fuera del rango numérico.')
    if profile=='dtmf' and rate is not None and bandwidth>=73:
        notes.append('El ancho de ruido alcanza la separación de 73 Hz entre 697 y 770 Hz. Probá una ventana más larga.')
    return StftPlan(profile,length,shared,nfft,frames,channels,rate,estimate,unit/nfft,bandwidth,
                    nola,cola,tuple(notes))
