"""Sampling, reconstruction and conversion with explicit finite-record conventions."""
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
import math
from numbers import Real

import numpy as np
from scipy.signal import fftconvolve

from .engine import evaluate_expression
from .model import Signal
from .operations import _discrete, _finite_output
from .resources import ensure_working_set
from .jobs import checkpoint
from .system_clock import require_uniform_grid


def positive_integer(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
        raise ValueError(f"{label} debe ser un entero positivo.")
    return int(value)


def positive_finite(value, label):
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{label} debe ser real, finito y positivo.")
    return value


def converter_quantity(value,label,*,allow_zero=False):
    """Normalize physical quantities before computation and JSON export."""
    if isinstance(value,bool) or not isinstance(value,(Real,Decimal)):
        raise ValueError(f'{label} debe ser un número real.')
    try:
        number=float(value)
    except OverflowError as exc:
        raise ValueError(f'{label} excede el rango numérico.') from exc
    if allow_zero and value==0:return 0.
    return positive_finite(number,label)


def sample_expression(expression, start, rate, count, name="x[n]"):
    from .continuous_expression import has_dirac
    if has_dirac(expression):raise ValueError('Una Dirac ideal tiene peso, no un valor puntual finito. Para muestrear, definí un pulso de duración finita o una señal ordinaria; impulse(n) se usa directamente como secuencia discreta.')
    rate = positive_finite(rate, "Fs")
    count = positive_integer(count, "N")
    start = float(start)
    if not math.isfinite(start):
        raise ValueError("El tiempo inicial debe ser finito.")
    ensure_working_set(count, live_arrays=8)
    time = start + np.arange(count, dtype=float) / rate
    if not np.all(np.isfinite(time)) or (count > 1 and np.any(np.diff(time) <= 0)):
        raise ValueError("La rejilla temporal no se distingue con precisión float64; ajustá t0, Fs o N.")
    return Signal(evaluate_expression(expression, time), 0, 1, "n", name, "discrete", expression,
                  {"operation": "sampling", "sample_rate_hz": rate, "time_start_s": start,
                   "time_mapping": "t = time_start_s + (n-origin)/sample_rate_hz"})


def alias_frequency(frequency, rate):
    """Representante firmado en [-Fs/2,Fs/2); no prueba banda limitada."""
    rate = positive_finite(rate, "Fs")
    frequency = float(frequency)
    if not math.isfinite(frequency):
        raise ValueError("La frecuencia debe ser finita.")
    remainder = math.remainder(frequency, rate)
    alias = -rate / 2 if remainder == rate / 2 else remainder
    return {"frequency_hz": frequency, "sample_rate_hz": rate,
            "nyquist_hz": rate / 2, "signed_alias_hz": alias,
            "real_sinusoid_alias_hz": abs(alias),
            "strict_nyquist": abs(frequency) < rate / 2,
            "at_nyquist": abs(frequency) == rate / 2}


def alias_angular_frequency(omega, rate):
    """Signed angular representative; Fs stays a sample rate in samples/s."""
    rate=positive_finite(rate,'Fs');omega=float(omega)
    if not math.isfinite(omega):raise ValueError('La frecuencia angular debe ser finita.')
    nyquist=math.pi*rate;period=2*nyquist
    if not math.isfinite(period) or not period:raise ValueError('La frecuencia angular de muestreo no es representable.')
    remainder=math.remainder(omega,period);alias=-nyquist if remainder==nyquist else remainder
    return dict(frequency_rad_s=omega,sample_rate_hz=rate,nyquist_rad_s=nyquist,signed_alias_rad_s=alias,real_sinusoid_alias_rad_s=abs(alias),digital_alias_rad_sample=alias/rate,
        frequency_hz=omega/(2*math.pi),signed_alias_hz=alias/(2*math.pi),nyquist_hz=rate/2,real_sinusoid_alias_hz=abs(alias)/(2*math.pi),strict_nyquist=abs(omega)<nyquist,at_nyquist=abs(omega)==nyquist,alias_at_nyquist=abs(alias)==nyquist)


def _filter_real_components(values, count, apply_filter):
    """Apply a real kernel without mixing noise or scale between I and Q."""
    result = np.zeros(count, dtype=complex)
    for source, target in ((values.real, result.real), (values.imag, result.imag)):
        checkpoint()
        peak = float(np.max(np.abs(source)))
        if not peak:
            continue
        _, exponent = math.frexp(peak)
        # Leave range for the DSP intermediates. The smallest required shift
        # retains more small input values than normalizing all the way to one.
        shift = exponent - min(450, max(-450, exponent))
        if not shift:
            target[:] = apply_filter(source)
            continue
        with np.errstate(over='ignore', under='ignore'):
            scaled = np.ldexp(source, -shift)
            if np.any(np.ldexp(scaled, shift) != source):
                raise FloatingPointError(
                    'La amplitud dentro de una componente supera el rango de trabajo '
                    'del filtro. El cambio de escala perdería muestras.')
        filtered = apply_filter(scaled)
        with np.errstate(over='ignore', under='ignore'):
            target[:] = np.ldexp(filtered, shift)
    checkpoint()
    return result


def resample(x, factor, method, phase=0):
    """fase local al registro, salida de interpolación (N-1)L+1.

    Diezmado reindexa desde cero; conserva el tiempo de la primera muestra
    cuando existe Fs. No aplica filtro antialias de manera implícita.
    """
    _discrete(x)
    require_uniform_grid(x.metadata)
    factor = positive_integer(factor, "Factor")
    from .system_clock import reindex_clock
    metadata = dict(operation="resample", method=method, factor=factor,
                    input_origin=int(x.origin), input_length=int(x.values.size))
    if method == "decimate":
        if isinstance(phase, bool) or not isinstance(phase, (int, np.integer)) or not 0 <= phase < factor:
            raise ValueError("La fase debe ser un entero de 0 a M-1.")
        if phase >= x.values.size:
            raise ValueError("La fase deja el registro sin muestras.")
        count = (x.values.size - 1 - phase) // factor + 1
        ensure_working_set(count, live_arrays=4)
        values = x.values[phase::factor]
        origin = 0
        metadata.update(phase=int(phase), antialias_filter=False,
                        index_mapping="input n = input_origin + phase + factor * output n")
        metadata.update(reindex_clock(x.metadata, int(phase), count, stride=factor))
    else:
        if method not in {"expand", "linear", "zoh", "sinc"}:
            raise ValueError("Método de remuestreo desconocido.")
        count = (x.values.size - 1) * factor + 1
        ensure_working_set(count, live_arrays={"sinc": 30, "linear": 14}.get(method, 8))
        clock = reindex_clock(x.metadata, 0, x.values.size)
        if 'sample_rate_hz' in clock:
            clock['sample_rate_hz'] *= factor
        metadata.update(reindex_clock(clock, 0, count))
        origin = int(x.origin) * factor
        limit = np.iinfo(np.int64)
        if origin < limit.min or origin + count - 1 > limit.max:
            raise ValueError("El eje de salida excede los índices enteros de 64 bits.")
        if method in {"expand", "sinc"}:
            values = np.zeros(count, dtype=complex)
            values[::factor] = x.values
            if method == "sinc" and count > 1 and factor > 1:
                radius = count - 1
                lag = np.arange(-radius, radius + 1, dtype=np.int64)
                kernel = np.sinc(lag / factor)
                kernel[(lag % factor == 0) & (lag != 0)] = 0

                def interpolate(component):
                    return fftconvolve(component, kernel, mode="full")[radius:radius + count]

                values = _filter_real_components(values, count, interpolate)
                values[::factor] = x.values
        elif method == "zoh":
            values = x.values[np.arange(count, dtype=np.int64) // factor]
        else:
            from .interpolation_kernels import linear_grid
            values = linear_grid(x.values, factor)
        metadata["support"] = "Finite input, zero outside; output ends at last original sample"
    from .procedure import step,views
    formulas={'decimate':'y[m] = x[n0+phase+M*m]','expand':'y[L*k] = x[n0+k]; y[L*k+r] = 0, r != 0','linear':'y[L*k+r] = (1-r/L)*x[n0+k] + (r/L)*x[n0+k+1]',
              'zoh':'y[L*k+r] = x[n0+k]','sinc':'y[m] = Sum(x[n0+k]*sinc(m/L-k),(k,0,N-1))'}
    interpretation='Se reindexa desde cero y se conserva el primer instante seleccionado. No se aplica filtrado antialias.' if method=='decimate' else 'Se conserva el origen multiplicado por L y se termina en la última muestra original.'
    if method=='sinc':interpretation+=' Se usan todas las muestras, con extensión nula; la convolución se evalúa por FFT y los nudos originales se restauran exactamente.'
    factor_symbol='M' if method=='decimate' else 'L'
    records=[step('Cambio de tasa registrado',{'decimate':'Selección de una de cada M muestras','expand':'Inserción de ceros','linear':'Interpolación lineal','zoh':'Retención de orden cero','sinc':'Interpolación SINC del registro finito'}[method],after=formulas[method],conditions=f'{factor_symbol} = {factor}; N = {len(x.values)}; n0 = {x.origin}'+(f'; phase = {phase}' if method=='decimate' else ''),interpretation=interpretation,source='sampling.resample')]
    metadata.update(procedure=records,derivation=views(records),derivation_operation='resample')
    return Signal(_finite_output(values, "El remuestreo"), origin, 1, x.units,
                  f"{x.name}_{method}", "discrete", "", metadata)


def reconstruct(x, rate, start, factor, method, *, override_clock=False):
    """Reconstrucción sobre el intervalo almacenado, con L subdivisiones/Ts."""
    _discrete(x)
    require_uniform_grid(x.metadata)
    if not override_clock:
        recorded_rate=x.metadata.get('sample_rate_hz');recorded_start=x.metadata.get('time_start_s')
        if recorded_rate is not None:
            known=positive_finite(recorded_rate,'Fs registrada')
            if rate is not None and not math.isclose(float(rate),known,rel_tol=1e-12,abs_tol=0):
                raise ValueError('Fs difiere del reloj registrado. Activá la reinterpretación explícita del reloj para usar otra tasa.')
            rate=known
        if recorded_start is not None:
            known=float(recorded_start)
            if start is not None and float(start)!=known:
                raise ValueError('El primer instante difiere del reloj registrado. Activá la reinterpretación explícita para usar otro.')
            start=known
    rate = positive_finite(rate, "Fs")
    factor = positive_integer(factor, "Subdivisiones")
    if start is None:raise ValueError('Indicá el tiempo de la primera muestra.')
    start = float(start)
    if not math.isfinite(start):
        raise ValueError("t0 debe ser finito.")
    if method not in {"zoh", "linear", "sinc"}:
        raise ValueError("Elegí ZOH, lineal o SINC.")
    from copy import copy
    # Interpolation is local to the record. Its physical axis is set below.
    local=copy(x)
    local.origin=0
    local.metadata={}
    interpolated = resample(local, factor, method)
    step = 1 / rate / factor
    from .system_clock import validate_time_step
    validate_time_step(start,step,interpolated.values.size)
    from .procedure import step as record_step,views
    records=[*interpolated.metadata['procedure'],record_step('Asignar el eje temporal','Conversión de índices a segundos',after='t[j] = t0 + j/(L*Fs)',conditions='t0 = '+str(start)+' s; Fs = '+str(rate)+' muestras/s; L = '+str(factor),interpretation='Se muestra desde la primera hasta la última muestra almacenada. Una interpolación finita no demuestra que la señal original sea de banda limitada.',source='sampling.reconstruct')]
    return Signal(interpolated.values, start, step, "s", f"{x.name}_{method}(t)", "continuous", "",
                  {"operation": "reconstruction", "method": method, "source_rate_hz": rate,
                   "source_time_start_s":start,"clock_override":bool(override_clock),
                   "model": {'sinc':'SINC de todas las muestras con extensión nula; sin ventana ni renormalización','linear':'Interpolación lineal entre muestras consecutivas','zoh':'Retención de orden cero entre muestras'}[method],
                   "display_window": "first through last stored sample; infinite SINC tails omitted" if method=='sinc' else 'first through last stored sample',
                   'procedure':records,'derivation':views(records),'derivation_operation':'reconstruction'})


@dataclass
class QuantizationResult:
    signal: Signal
    error: Signal
    step: float
    levels: int
    effective_min: float
    effective_max: float
    clipped_samples: int
    snr_db: float | None
    selected_samples: int


def _log_energy(values):
    scale = float(np.max(np.abs(values), initial=0))
    if scale == 0:
        return -math.inf
    return 2*math.log10(scale) + math.log10(float(np.sum((values/scale)**2)))


def quantize(x, bits, low, high, method="round", align_zero=False, first=0, last=None):
    bits = positive_integer(bits, "Bits")
    # La salida usa float64: más de 52 bits no distingue todos los códigos.
    if bits > 52:
        raise ValueError("La cuantización numérica admite hasta 52 bits por precisión float64.")
    if np.any(x.values.imag != 0):
        raise ValueError("La cuantización requiere muestras reales.")
    low, high = float(low), float(high)
    if not math.isfinite(low) or not math.isfinite(high) or high <= low:
        raise ValueError("El rango debe tener extremos finitos y máximo mayor que mínimo.")
    if method not in {"round", "floor"}:
        raise ValueError("Elegí redondeo o nivel inferior.")
    if align_zero and not low <= 0 <= high:
        raise ValueError("Alinear cero requiere que el rango incluya cero.")
    last = x.values.size-1 if last is None else last
    if any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) for v in (first, last)) or not 0 <= first <= last < x.values.size:
        raise ValueError("El intervalo SNR debe contener filas válidas, con ambos extremos incluidos.")
    levels = 1 << bits
    span=high-low
    wide=not math.isfinite(span)
    step=high/(levels-1)-low/(levels-1) if wide else span/(levels-1)
    if not math.isfinite(step) or step <= 0:
        raise ValueError("El paso de cuantización queda fuera del rango numérico.")
    kzero = min(levels-1, max(0, math.floor(-low/step + .5))) if align_zero else 0
    if align_zero:
        low, high = -kzero*step, (levels-1-kzero)*step
    if low+step == low or high-step == high:
        raise ValueError("Los niveles no se distinguen en float64 con ese rango y cantidad de bits.")
    ensure_working_set(int(x.values.size), live_arrays=18 if method == 'round' else 14)
    original = x.values.real
    clipped = np.clip(original, low, high)
    if align_zero:
        codes=clipped/step+kzero
    elif wide:
        scale=max(-low,high)
        codes=(clipped/scale-low/scale)/(step/scale)
    else:
        codes=(clipped-low)/step
    codes = np.clip(np.floor(codes), 0, levels-1)
    def code_values(code):
        if align_zero:values=(code-kzero)*step
        elif wide:
            fraction=code/(levels-1);values=(1-fraction)*low+fraction*high
        else:values=low+code*step
        return np.where(code==0,low,np.where(code==levels-1,high,values))
    # Repair the lower bracket on the represented levels before choosing a rule.
    codes = np.where(code_values(codes)>clipped, np.maximum(0,codes-1), codes)
    upper = np.minimum(levels-1, codes+1)
    codes = np.where(code_values(upper)<=clipped, upper, codes)
    if method == 'round':
        upper = np.minimum(levels-1, codes+1)
        lower_value, upper_value = code_values(codes), code_values(upper)
        with np.errstate(over='ignore'):
            twice_sample = 2*clipped
            level_sum = lower_value+upper_value
        overflow = ~np.isfinite(level_sum)
        if np.any(overflow):
            # Both same-sign terms can be halved exactly if their sum overflowed.
            lower_value[overflow] *= .5
            upper_value[overflow] *= .5
            level_sum[overflow] = lower_value[overflow]+upper_value[overflow]
            twice_sample[overflow] = clipped[overflow]
        choose_upper = twice_sample > level_sum
        ambiguous = twice_sample == level_sum
        if np.any(ambiguous):
            a, b, total = lower_value[ambiguous], upper_value[ambiguous], level_sum[ambiguous]
            # FastTwoSum recovers the tail of the rounded sum at a decision boundary.
            a_is_larger = abs(a) >= abs(b)
            large, small = np.where(a_is_larger,a,b), np.where(a_is_larger,b,a)
            tail = small-(total-large)
            choose_upper[ambiguous] = tail <= 0
        codes = np.where(choose_upper, upper, codes)
    values=code_values(codes)
    error = _finite_output(values-original, "El error de cuantización")
    # Las energías se comparan en escala logarítmica para evitar desbordamientos.
    signal_energy = _log_energy(original[first:last+1])
    error_energy = _log_energy(error.real[first:last+1])
    snr = None if signal_energy == error_energy == -math.inf else 10*(signal_energy-error_energy)
    axis_metadata = {key:x.metadata[key] for key in ('sample_rate_hz','time_start_s','time_mapping','amplitude_units')
                     if key in x.metadata}
    metadata = {**axis_metadata, "operation": "quantization", "bits": bits, "step": step,
                "method": method, "zero_aligned": bool(align_zero), "effective_range": [low, high],
                "snr_rows_inclusive": [int(first), int(last)],
                "snr_db": snr if snr is None or math.isfinite(snr) else str(snr),
                "convention": "Endpoints; floor is lower level, not truncation toward zero"}
    result = Signal(values, x.origin, x.step, x.units, f"{x.name}_q", x.domain, "", metadata)
    residual = Signal(error, x.origin, x.step, x.units, f"error_{x.name}", x.domain, "",
                      {**axis_metadata, "operation": "quantization_error", "convention": "xq-x"})
    return QuantizationResult(result, residual, step, levels, low, high,
                              int(np.count_nonzero(original != clipped)), snr, int(last-first+1))


def fixed_point(value, integer_bits, fractional_bits, method="round"):
    """Representación IQ exacta en complemento a dos."""
    from .precision import fixed_format_name
    integer_bits = positive_integer(integer_bits, "Bits enteros (incluyen signo)")
    if isinstance(fractional_bits, bool) or not isinstance(fractional_bits, int) or fractional_bits < 0:
        raise ValueError("Los bits fraccionarios deben ser un entero no negativo.")
    if method not in {"round", "truncate"}:
        raise ValueError("Método de punto fijo desconocido.")
    width = integer_bits+fractional_bits
    ensure_working_set(width, bytes_per_sample=1, live_arrays=32)
    decimal = Decimal(str(value))
    if not decimal.is_finite():
        raise ValueError("El valor debe ser real y finito.")
    source = Fraction(decimal)
    scale = 1 << fractional_bits
    low_code, high_code = -(1 << (width-1)), (1 << (width-1))-1
    scaled = source*scale
    clipped = min(Fraction(high_code), max(Fraction(low_code), scaled))
    absolute = abs(clipped)
    code = absolute.numerator // absolute.denominator
    if method == "round" and 2*(absolute.numerator % absolute.denominator) >= absolute.denominator:
        code += 1
    if clipped < 0:
        code = -code
    represented = Fraction(code, scale)
    return {"format": fixed_format_name(integer_bits,fractional_bits), "input": str(source),
            "represented_exact": str(represented), "signed_code": str(code),
            "binary_twos_complement": format(code % (1 << width), f"0{width}b"),
            "lsb_exact": str(Fraction(1, scale)), "minimum_exact": str(Fraction(low_code, scale)),
            "maximum_exact": str(Fraction(high_code, scale)), "total_error_exact": str(source-represented),
            "saturation_error_exact": str(source-clipped/scale),
            "conversion_error_exact": str(clipped/scale-represented), "rounding": method}

def resampling_fir(taps, factor, beta):
    """Unit-DC Kaiser low-pass shared by centered and causal conversion."""
    from scipy.signal import firwin

    cutoff = 1 / factor
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        coefficients = firwin(taps, cutoff, window=('kaiser', beta))
    if np.isfinite(coefficients).all():
        return coefficients
    # Keep the usual coefficients (and persisted plan digests) when SciPy's
    # window is in range. At large beta use the generator's scaled Bessel form.
    from .window_signals import window_samples
    window = window_samples('kaiser', taps, beta=beta)
    offsets = np.arange(taps) - (taps - 1) // 2
    coefficients = window * np.sinc(offsets * cutoff)
    return coefficients / np.sum(coefficients)


def resample_rational(x, up, down, *, rate=None, start=None, half_width=10, beta=5.0, boundary='zero', override_clock=False, return_filter=False):
    """Conversión L/M con FIR polifásico simétrico, alineado al primer instante.

    Fuente: scipy.signal.resample_poly. La extensión fuera del registro es
    explícita; la compensación de retardo corresponde a procesamiento offline.
    """
    from scipy.signal import resample_poly
    _discrete(x)
    require_uniform_grid(x.metadata)
    up=positive_integer(up,'L');down=positive_integer(down,'M');half_width=positive_integer(half_width,'Semilongitud por fase')
    divisor=math.gcd(up,down);up//=divisor;down//=divisor
    if boundary not in ('zero','line'):raise ValueError('Elegí extensión nula o lineal.')
    if boundary=='line' and x.values.size<2:raise ValueError('La extensión lineal requiere al menos dos muestras.')
    beta=float(beta)
    if not math.isfinite(beta) or beta<0:raise ValueError('Beta Kaiser debe ser finito y no negativo.')
    known_rate=x.metadata.get('sample_rate_hz')
    known_start=x.metadata.get('time_start_s')
    if not override_clock:
        if known_rate is not None:
            known_rate=positive_finite(known_rate,'Fs registrada')
            if rate is not None and not math.isclose(float(rate),known_rate,rel_tol=1e-12,abs_tol=0):
                raise ValueError('Fs difiere del reloj registrado. Activá la reinterpretación explícita para usar otra tasa.')
            rate=known_rate
        if known_start is not None:
            known_start=float(known_start)
            if start is not None and float(start)!=known_start:
                raise ValueError('El tiempo inicial difiere del reloj registrado. Activá la reinterpretación explícita para cambiarlo.')
            start=known_start
    rate=positive_finite(rate if rate is not None else known_rate or 0,'Fs de entrada')
    output_rate=positive_finite(rate*(up/down),'Fs de salida')
    if start is not None:
        start = float(start)
        if not math.isfinite(start):
            raise ValueError('El tiempo inicial debe ser finito.')
    count=(int(x.values.size)*up+down-1)//down
    taps=1 if up==down else 2*half_width*max(up,down)+1
    ensure_working_set(count+int(x.values.size)+taps,live_arrays=16)
    from .system_clock import CLOCK_MAPPING, validate_clock_resolution
    if start is not None:
        validate_clock_resolution(start,output_rate,count)
    checkpoint()
    if up==down:values=x.values.copy();kernel=np.ones(1)
    else:
        kernel = resampling_fir(taps, max(up, down), beta)
        padding = 'constant' if boundary == 'zero' else 'line'

        def interpolate(component):
            return resample_poly(component, up, down, window=kernel, padtype=padding)

        values = _filter_real_components(x.values, count, interpolate)
    checkpoint()
    metadata=dict(operation='resample_rational',up=up,down=down,input_rate_hz=rate,sample_rate_hz=output_rate,
        input_origin=int(x.origin),input_length=int(x.values.size),antialias_filter=up!=down,filter_taps=taps,kaiser_beta=beta,
        boundary=boundary,delay='linear-phase FIR delay compensated; offline processing',
        output_length_rule='ceil(input_length * up / down)',
        scope='Finite FIR transition band; no guarantee of ideal band limitation. Edges depend on the chosen extension.')
    if start is not None:
        metadata.update(time_start_s=start, time_mapping=CLOCK_MAPPING)
    result=Signal(_finite_output(values,'El cambio de tasa racional'),0,1,x.units,f'{x.name}_{up}_{down}','discrete','',metadata)
    if not return_filter:return result
    from .filters import Transfer
    try:
        system=Transfer(kernel*up,[1],name='FIR antialias · rejilla intermedia',sample_period_s=(1/rate)/up,roc={'mode':'right'})
        return result,system,None
    except (ValueError,OverflowError) as exc:return result,None,str(exc)
