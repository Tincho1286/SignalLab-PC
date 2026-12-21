"""Windowed frequency-domain multiplication for finite and live workflows."""
from dataclasses import dataclass
import math

import numpy as np
from scipy.fft import fft, ifft

from .execution import ExecutionContext
from .jobs import checkpoint
from .resources import ensure_working_set
from .signal_semantics import require_frequency_response, require_temporal
from .system_clock import validate_period, input_period_metadata


def response_grid(count,step):
    if step<=0 or count<2:
        raise ValueError('Conectá una respuesta H digital con frecuencias crecientes en rad/muestra.')
    closed=math.isclose((count-1)*step,math.tau,rel_tol=1e-12)
    if not closed and not math.isclose(count*step,math.tau,rel_tol=1e-12):
        raise ValueError('H debe cubrir un ciclo de 2π, con o sin el extremo repetido.')
    return closed


def mask(response, length):
    require_frequency_response(response)
    if response.units!='rad/muestra':
        raise ValueError('H debe usar rad/muestra.')
    count=len(response.values);closed=response_grid(count,response.step)
    ensure_working_set(count+length,live_arrays=8)
    bins=math.tau*np.fft.fftfreq(length)
    if response.expression and response.metadata.get('operation')=='frequency_filter':
        from .engine import evaluate_expression
        coordinates=bins.copy()
        outside=(coordinates<response.origin)|(coordinates>=response.origin+math.tau)
        coordinates[outside]=response.origin+np.mod(coordinates[outside]-response.origin,math.tau)
        weights=evaluate_expression(response.expression,coordinates)
    else:
        axis=response.axis
        values=response.values
        if closed:
            values=values[:-1].copy();values[0]=response.values[0]/2+response.values[-1]/2
            axis=axis[:-1]
        # Interpolation forms differences internally; a pair of finite values
        # with opposite signs can otherwise produce an infinite difference.
        scale=max(1.,float(np.max(np.abs(values.real))),float(np.max(np.abs(values.imag))))
        weights=np.interp(bins,axis,values/scale,period=math.tau)*scale
    if not np.isfinite(weights).all():
        raise ValueError('La respuesta espectral contiene valores no finitos.')
    weights.setflags(write=False)
    return weights


def _filter(values,weights):
    """FFT bins are native order, with no loss of complex phase."""
    n=len(weights)
    return ifft(fft(values.reshape(-1,n),axis=1)*weights,axis=1).reshape(-1)


def finite(source,response,length):
    require_temporal(source)
    if source.domain!='discrete':
        raise ValueError('El filtro espectral requiere una secuencia discreta.')
    clock=input_period_metadata(validate_period(response.metadata.get('period_s')),source)
    weights=mask(response,length)
    output=np.empty_like(source.values)
    stride=max(length,(65536//length)*length)
    for offset in range(0,len(output),stride):
        checkpoint()
        values=source.values[offset:offset+stride]
        tail=(-len(values))%length
        padded=np.pad(values,(0,tail)) if tail else values
        output[offset:offset+len(values)]=_filter(padded,weights)[:len(values)]
    metadata={key:clock[key] for key in ('sample_rate_hz','time_start_s','time_mapping','amplitude_units',
                                        'irregular_time_grid','observation_times_s','clock_is_nominal') if key in clock}
    metadata.update(operation='spectral_filter',fft_length=length,filter_model='frequency_response',
                    convention='Multiplicación espectral circular por ventanas independientes; última ventana rellenada con ceros.')
    return source.copy_with(values=output,name='Salida del filtro espectral',expression='',metadata=metadata)


@dataclass(frozen=True,slots=True)
class StreamingSpectralFilter:
    weights:np.ndarray
    period:float|None

    @classmethod
    def prepare(cls,response,length):
        return cls(mask(response,length),validate_period(response.metadata.get('period_s')))

    def process(self,block,state=None,*,execution=None):
        from .live_processors import frame_input,frame_state
        from .experimental_signal import MAX_BLOCK_SAMPLES,SampleBlock
        from .experimental_dsp import _processed_context
        ctx=execution or ExecutionContext()
        if self.period is not None and not math.isclose(1/block.context.clock.sample_rate_hz,self.period,rel_tol=1e-12):
            raise ValueError('El reloj de H no coincide con Fs de la señal SDR.')
        values,first,mark,loss=frame_input(block,state)
        n=len(self.weights);count=len(values)//n*n
        if count>MAX_BLOCK_SAMPLES:
            raise ValueError('La ventana espectral supera el límite del bloque en vivo.')
        pending=frame_state(block,values,count,mark,loss)
        if not count:return None,pending
        with ctx.reserve(96*len(values)):
            ctx.checkpoint()
            output=_filter(values[:count],self.weights)
            target=_processed_context(block.context,'spectral_filter')
            ctx.checkpoint()
            return SampleBlock(output,first,target,mark,loss),pending
