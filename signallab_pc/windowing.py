"""Pointwise products and windowing of an arbitrary finite impulse response."""
from dataclasses import dataclass
import math
import numpy as np
from scipy.signal import get_window
from .model import Signal
from .filters import Transfer
from .resources import ensure_working_set
from .operations import _finite_output,shift

from .system_clock import combined_clock, reindex_clock
from .system_clock import validate_discrete_clocks as validate_discrete_clocks

def windowed_values(values, first, weights, origin, repeat=False):
    """Multiply on the absolute sample grid, with an optional periodic window."""
    if repeat:
        phase = (int(first)-int(origin)) % len(weights)
        factors = weights[(phase+np.arange(len(values))) % len(weights)]
        with np.errstate(over='ignore', invalid='ignore'):
            return values*factors
    start = max(first, origin)
    stop = min(first+len(values), origin+len(weights))
    output = np.zeros(len(values), dtype=np.result_type(values, weights))
    if stop > start:
        with np.errstate(over='ignore', invalid='ignore'):
            output[start-first:stop-first] = values[start-first:stop-first]*weights[start-origin:stop-origin]
    return output


def multiply_signals(x,w,*,repeat_window=False):
    if x.domain!=w.domain or x.domain not in ('discrete','continuous'):raise ValueError('Las dos entradas deben ser discretas o las dos continuas.')
    from .signal_semantics import require_temporal
    require_temporal(x);require_temporal(w)
    if x.units!=w.units:raise ValueError('Las entradas deben compartir el mismo tipo de eje, por ejemplo dos señales en n o dos registros en segundos.')
    ensure_working_set(len(x.values)+len(w.values),live_arrays=8)
    if x.domain=='discrete':
        metadata = combined_clock(x, w, x.origin, len(x.values), mode="product")
        values = windowed_values(x.values, int(x.origin), w.values, int(w.origin), repeat_window)
        scope = ('La ventana se repite cada L muestras sobre los índices de la primera secuencia.'
                 if repeat_window else
                 'Producto punto a punto, alineado por n. Se conserva el intervalo de la primera señal; la segunda vale cero fuera de su registro. No se conjugan valores ni se realiza convolución.')
    else:
        if repeat_window:
            raise ValueError('La ventana repetida requiere un registro discreto.')
        metadata = {key: x.metadata[key] for key in ('sample_rate_hz','time_start_s') if key in x.metadata}
        from .distributions import regular_only
        regular_only(x,'El producto de muestras');regular_only(w,'El producto de muestras')
        if x.step<=0 or w.step<=0:raise ValueError('Los registros continuos deben tener un paso positivo.')
        from .continuous import interpolate_record
        values=x.values*interpolate_record(w,x.axis)
        scope='Producto evaluado en los instantes de la primera señal. La segunda se interpola linealmente y vale cero fuera de su intervalo. El registro resultante aproxima el producto continuo entre sus muestras.'
    metadata.update(operation='signal_product',input_names=[x.name,w.name],input_x_expression=x.expression,input_w_expression=w.expression,scope=scope,second_origin=w.origin,second_step=w.step)
    return Signal(_finite_output(values,'El producto'),x.origin,x.step,x.units,'Producto punto a punto',x.domain,'',metadata)

@dataclass
class WindowedFir:
    original:Signal
    window:Signal
    windowed:Signal
    impulse:Signal
    system:Transfer
    delay:int
    window_name:str


def window_frequency_response(response, window='hamming', beta=8.6, retard=True, custom=None, *, length, start):
    """Approximate one period of a digital H by the selected finite impulse window."""
    from .frequency_filter import analyze

    if response.domain != 'frequency' or response.units != 'rad/muestra':
        raise ValueError('Para diseñar el FIR, cargá una H(ω) discreta en rad/muestra.')
    if custom is not None:
        # Use the same interval for inversion and multiplication, even when
        # a Python caller supplied the defaults for a standard window.
        length, start = len(custom.values), custom.origin
    closed = math.isclose((response.values.size-1)*response.step, math.tau, rel_tol=1e-12)
    independent = response.values.size-int(closed)
    if length > independent:
        raise ValueError(f'La ventana pide {length} coeficientes y H(ω) tiene {independent} frecuencias independientes. Refiná la rejilla de H(ω).')
    entries, _ = analyze(response, 'discrete', start, max(2,length), 1.)
    impulse = entries[1]
    if length == 1:
        impulse = impulse.copy_with(values=impulse.values[:1])
    return window_impulse(impulse, window, beta, retard, custom, length=length, start=start)


def window_impulse(h,window='hamming',beta=8.6,retard=True,custom=None,*,length=None,start=None):
    if h.domain!='discrete':raise ValueError('La respuesta h[n] debe ser una secuencia discreta.')
    from .signal_semantics import require_temporal
    require_temporal(h)
    if custom is not None and custom.domain!='discrete':raise ValueError('La ventana propia debe ser una secuencia discreta.')
    if custom is not None:require_temporal(custom)
    size=len(custom.values) if custom is not None else len(h.values) if length is None else length
    origin=custom.origin if custom is not None else h.origin if start is None else start
    if int(size)!=size or size<1:raise ValueError('La longitud L de la ventana debe ser un entero positivo.')
    if int(origin)!=origin:raise ValueError('El primer índice de la ventana debe ser entero.')
    size=int(size);origin=int(origin);ensure_working_set(size,live_arrays=10)
    clock = reindex_clock(h.metadata, origin-h.origin, size)
    if custom is None:
        if window not in ('boxcar','hann','hamming','blackman','kaiser','bartlett'):raise ValueError('Elegí una ventana disponible.')
        beta=float(beta)
        if window=='kaiser' and (not math.isfinite(beta) or beta<0):raise ValueError('β de Kaiser debe ser finito y no negativo.')
        from .window_signals import generate_window
        values=generate_window(window,size,origin,beta).values
        window_name=window+(' (β='+str(beta)+')' if window=='kaiser' else '')
        metadata={'operation':'fir_window','window':window,'symmetric':True,'length':size,'start':origin,'scope':'Ventana simétrica de longitud L elegida independientemente del registro de h[n].'}
        if window=='kaiser':metadata['beta']=beta
        metadata.update(clock)
        taper=Signal(values,origin,1,h.units,'Ventana '+window_name,'discrete','',metadata)
    else:taper=custom;window_name='propia: '+custom.name
    raw=multiply_signals(taper,h).copy_with(name='h[n] enventanada')
    if 'sample_rate_hz' not in raw.metadata or (
        'sample_rate_hz' in clock and 'time_start_s' not in raw.metadata
    ):
        raw.metadata.update(clock)
    raw.metadata.update(input_names=[h.name,taper.name],input_x_expression=h.expression,input_w_expression=taper.expression,window_start=origin,window_length=size)
    delay=max(0,-int(raw.origin)) if retard else 0
    impulse=shift(raw,delay) if delay else raw
    if delay:impulse.name='h[n] del FIR causal'
    impulse.metadata.update(operation='windowed_impulse',window=window_name,added_delay=delay,original_origin=int(h.origin),window_start=origin,window_length=size,scope='h_w[n]=h[n]·w[n] sobre el intervalo de la ventana elegida. Fuera del registro de h se usa cero. El retardo agregado es '+str(delay)+' muestras; no se normaliza automáticamente la ganancia.')
    if custom is None and window=='kaiser':impulse.metadata['window_beta']=beta
    origin=int(impulse.origin)
    if origin>0:
        ensure_working_set(origin+size,live_arrays=5);b=np.pad(impulse.values,(origin,0));advance=0
    else:b=impulse.values;advance=-origin
    rate=impulse.metadata.get('sample_rate_hz');period=1/float(rate) if rate is not None else None
    system=Transfer(b,[1],'digital','FIR desde h[n] · '+window_name,advance=advance,sample_period_s=period)
    return WindowedFir(h,taper,raw,impulse,system,delay,window_name)
