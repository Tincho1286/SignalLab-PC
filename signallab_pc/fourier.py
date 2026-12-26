"""Fourier numérica del registro finito y estimadores espectrales calibrados."""
import math
import numpy as np
from scipy.signal import get_window

from .model import Signal
from .engine import evaluate_expression
from .operations import _discrete, _finite_output
from .resources import ensure_working_set
from .sampling import positive_integer, positive_finite
from .jobs import checkpoint
from .spectral_scaling import bounded, centered_bounded, restore_scalar, restore_scale


def grid(start, stop, count):
    count = positive_integer(count, "Puntos de salida")
    start, stop = float(start), float(stop)
    if not math.isfinite(start) or not math.isfinite(stop) or stop <= start or count < 2:
        raise ValueError("La rejilla requiere extremos finitos crecientes y al menos dos puntos.")
    ensure_working_set(count, live_arrays=10)
    step = (stop-start)/(count-1)
    values = start+step*np.arange(count)
    if not np.isfinite(values).all() or np.any(np.diff(values) <= 0):
        raise ValueError("El paso de la rejilla no se distingue con precisión float64.")
    return values


def _sum(values, input_axis, output_axis, sign=-1, factors=(), *, phase_shift=None, trapezoidal=False):
    """Suma compleja por bloques: no construye una matriz N por M completa."""
    ensure_working_set(int(len(values)+len(output_axis)), live_arrays=10)
    rows, cols = min(128, len(output_axis)), min(2048, len(values))
    ensure_working_set(int(rows*cols), live_arrays=4)
    values, exponent = bounded(values)
    if trapezoidal:
        # Weight the endpoints before rounding the result back to its original scale.
        values = values.copy()
        values[[0,-1]] *= .5
    result = np.zeros(len(output_axis), dtype=complex)
    for start in range(0, len(output_axis), rows):
        checkpoint(start/len(output_axis))
        target = output_axis[start:start+rows]
        accumulator = np.zeros(len(target), dtype=complex)
        for offset in range(0, len(values), cols):
            checkpoint()
            phase = np.multiply.outer(target, input_axis[offset:offset+cols])
            if not np.all(np.isfinite(phase)):
                raise ValueError("El producto de coordenadas excede el rango numérico de fase.")
            accumulator += np.exp(sign*1j*phase) @ values[offset:offset+cols]
        if phase_shift is not None:
            # Rotate before restoring the scale; either final component may be smaller.
            accumulator *= phase_shift[start:start+rows]
        result[start:start+rows] = accumulator
    checkpoint(1)
    return _finite_output(restore_scale(result,exponent,*factors), "La transformada")


def _dtft_sum(values, omega, first, start, stop):
    from .fourier_phase import dtft_angles

    local, shift = dtft_angles(omega, start, stop, first)
    return _sum(values, np.arange(values.size, dtype=float), local, phase_shift=shift)


def dtft(x, start=-math.pi, stop=math.pi, count=1025):
    _discrete(x)
    from .system_clock import spectrum_clock
    timing = spectrum_clock(x)
    omega = grid(start, stop, count)
    step = (float(stop)-float(start))/(count-1)
    values = _dtft_sum(x.values, omega, int(x.origin), float(start), float(stop))
    result = Signal(values, float(start), step, 'rad/muestra', f'DTFT_{x.name}', 'frequency', '',
        {"operation": "DTFT", **timing, "input_length": int(x.values.size),
         "frequency_bounds": [float(start), float(stop)],
         "convention": "sum x[n] exp(-j*w*n); finite record, zero outside"})
    from .quality_steps import numeric_fourier
    from .finite_formula import dtft_formula
    result.metadata['derivation']=numeric_fourier(x,result)
    result.metadata['derivation_operation']=result.metadata['operation']
    result.metadata['calculated_formula']=dtft_formula(x.values,int(x.origin))
    return result


def dtft_with_dft(x,start,stop,count):
    """Misma DTFT independiente; DFT sobre sus propias frecuencias, sin interpolar."""
    spectrum=dtft(x,start,stop,count)
    from .fourier_phase import bin_frequency, bin_range, dft_values
    n = x.values.size
    first, last = bin_range(float(start), float(stop), n)
    size = max(0, last-first+1)
    ensure_working_set(int(n+size), live_arrays=10)
    indices = np.arange(size, dtype=np.int64)+first
    omega = bin_frequency(indices, n)
    if np.any(np.diff(omega) <= 0):
        raise ValueError('La precisión numérica no distingue todos los bins solicitados.')
    values = dft_values(x.values, n, int(x.origin))[indices % n]
    values = _finite_output(values,'Los bins de la DFT')
    return spectrum,(omega,values)


def discrete_series(x):
    _discrete(x)
    from .system_clock import complex_baseband_clock,spectrum_clock
    n = x.values.size
    ensure_working_set(int(n), live_arrays=8)
    origin=x.origin%n
    samples, exponent = bounded(x.values)
    coefficients = np.fft.fft(np.roll(samples,origin) if origin else samples)
    coefficients = restore_scale(coefficients,exponent,1/n)
    timing=spectrum_clock(x)
    timing['input_units'] = x.units
    timing['input_clock'].update(complex_baseband_clock(x.metadata,timing['input_clock'].get('sample_rate_hz')))
    if isinstance(units:=x.metadata.get('amplitude_units'),str):
        timing['amplitude_units']=units
    from .fourier_phase import remember_real_input
    result = Signal(_finite_output(coefficients, "La serie discreta"), 0, 1, "k", f"DFS_{x.name}", "discrete", "",
                  {"operation": "discrete_fourier_series", "period_samples": int(n),
                   **timing, "convention": "c[k]=(1/N) sum over one period x[n] exp(-j*2*pi*k*n/N)"})
    return remember_real_input(x.values, result)


def check_series_kind(coefficients,domain):
    operation=coefficients.metadata.get('operation')
    if domain=='continuous' and operation=='discrete_fourier_series':
        raise ValueError('Estos coeficientes pertenecen a una serie discreta. Abrí Reconstruir en Serie discreta.')
    if domain=='discrete' and operation=='continuous_fourier_series':
        raise ValueError('Estos coeficientes pertenecen a una serie continua. Abrí Reconstruir en Serie continua.')


def synthesize_discrete(coefficients):
    if coefficients.metadata.get("operation") != "discrete_fourier_series":
        raise ValueError("Cargá coeficientes producidos por Serie discreta.")
    if coefficients.domain!='discrete' or coefficients.units not in ('n','k') or coefficients.metadata.get('distribution'):
        raise ValueError('La síntesis discreta necesita coeficientes c[k] sobre un eje de índices enteros.')
    n = coefficients.values.size
    if coefficients.metadata.get('period_samples',n)!=n:
        raise ValueError('La serie discreta necesita sus N coeficientes completos para reconstruir un período.')
    origin = coefficients.metadata.get('input_origin',0)
    if type(origin) is not int:
        raise ValueError('El índice inicial registrado para la serie debe ser entero.')
    ensure_working_set(int(n), live_arrays=8)
    bins, exponent = bounded(coefficients.values)
    first=coefficients.origin%n
    ordered=np.roll(bins,first) if first else bins
    values=np.fft.ifft(ordered)
    if origin%n:
        values=np.roll(values,-(origin%n))
    values = restore_scale(values,exponent,n)
    from .fourier_phase import restore_real_input
    values = restore_real_input(coefficients, values)
    from .system_clock import inverse_spectrum_clock
    from .finite_formula import synthesis_formula
    clock = inverse_spectrum_clock(coefficients,origin,n)
    if isinstance(units:=coefficients.metadata.get('amplitude_units'),str):
        clock['amplitude_units']=units
    units = coefficients.metadata.get('input_units') or 'n'
    if not isinstance(units, str):
        raise ValueError('La unidad del eje de origen de la serie debe ser texto.')
    return Signal(_finite_output(values, "La síntesis"), origin, 1, units, "Síntesis_DFS", "discrete", "",
                  {**clock, "operation": "discrete_series_synthesis", "period_samples": int(n),
                   "calculated_formula":synthesis_formula(coefficients.values,coefficients.origin)})


def ctft(x, start, stop, count):
    omega=grid(start,stop,count)
    return ctft_on_grid(x,omega,(float(stop)-float(start))/(len(omega)-1))


def ctft_on_grid(x, omega, step):
    if x.domain != "continuous" or x.step <= 0:
        raise ValueError("La CTFT numérica requiere un registro temporal con paso positivo en segundos.")
    from .distributions import dirac_terms
    impulses=dirac_terms(x)
    values = _sum(x.values,x.axis,omega,factors=(x.step,)) if np.any(x.values) else np.zeros(omega.size,dtype=complex)
    for position,weight in impulses:values+=weight*np.exp(-1j*omega*position)
    result = Signal(_finite_output(values, "La CTFT"), float(omega[0]),step,"rad/s",f"CTFT_{x.name}","frequency","",
        {"operation": "CTFT_rectangle", "input_start": x.origin, "input_step": x.step,
         "input_dirac_terms": [[t,[float(w.real),float(w.imag)]] for t,w in impulses],
         "convention": "dt*sum regular(tk) exp(-j*w*tk) plus exact Fourier terms of Dirac impulses, when present; finite regular window quadrature"})
    from .finite_formula import ctft_formula
    result.metadata['calculated_formula'] = ctft_formula(x,impulses)
    from .quality_steps import numeric_fourier
    result.metadata['derivation']=numeric_fourier(x,result)
    result.metadata['derivation_operation']=result.metadata['operation']
    return result


def is_power_spectrum(source):
    return source.metadata.get('operation') in {'energy_density','spectral_density','welch','periodogram'}


def require_complex_spectrum(source):
    if source.data_kind in ('z_samples','laplace_samples'):
        raise ValueError('Este registro evalúa un contorno del plano complejo. Para invertir Fourier, cargá un espectro de Fourier.')
    if source.data_kind=='spectral_measurement':
        raise ValueError('Una medida acumulada no es X: no conserva amplitud compleja ni fase para una inversa.')
    if source.data_kind=='cross_density':
        raise ValueError('La densidad espectral cruzada describe la relación entre dos registros. La inversa de una señal requiere su espectro original X.')
    if source.data_kind=='irregular_periodogram':
        raise ValueError('Lomb–Scargle normalizado describe la fracción de error explicada por cada senoide. La inversa requiere el espectro complejo original.')
    if is_power_spectrum(source):
        raise ValueError('La inversa necesita el espectro complejo original X. La densidad espectral conserva el módulo al cuadrado y pierde la fase.')


def _inverse_quadrature(values, frequency, time, step):
    if len(values) < 2:
        raise ValueError('Fourier inversa por cuadratura requiere al menos dos frecuencias. Para líneas espectrales usá la inversa algebraica.')
    return _sum(values,frequency,time,sign=1,factors=(step,1/math.tau),trapezoidal=True)


def ictft(spectrum, start, stop, count):
    from .distributions import regular_only
    regular_only(spectrum,'La Fourier inversa numérica de muestras; usá la inversa algebraica para distribuciones')
    require_complex_spectrum(spectrum)
    if spectrum.domain != "frequency" or spectrum.units != "rad/s" or spectrum.step <= 0:
        raise ValueError("La inversa requiere un espectro con eje uniforme en rad/s y paso positivo.")
    from .inverse_frequency_domain import require_defined_samples
    require_defined_samples(spectrum)
    time = grid(start, stop, count)
    values = _inverse_quadrature(spectrum.values,spectrum.axis,time,spectrum.step)
    from .inverse_fourier_report import numeric_model
    model=numeric_model('quadrature',spectrum.origin,spectrum.step,spectrum.values)
    result = Signal(_finite_output(values, "La inversa de Fourier"), float(time[0]), (float(stop)-float(start))/(len(time)-1),
                  "s", "ICTFT", "continuous", "",
                  {"operation": "ICTFT", "inverse_model":model, "convention": "Trapezoidal quadrature over finite frequency window; 1/(2*pi)"})
    from .quality_steps import numeric_fourier
    result.metadata['derivation']=numeric_fourier(spectrum,result)
    result.metadata['derivation_operation']=result.metadata['operation']
    return result


def continuous_series(expression, start, period, samples, harmonics):
    period = positive_finite(period, "Periodo T")
    samples = positive_integer(samples, "Celdas por periodo")
    if isinstance(harmonics, bool) or not isinstance(harmonics, int) or harmonics < 0:
        raise ValueError("K debe ser un entero no negativo.")
    count = 2*harmonics+1
    ensure_working_set(samples+count, live_arrays=10)
    start = float(start)
    step = period/samples
    first = start + step/2
    end = start + period
    if not math.isfinite(end) or not start < first < end or first + step*(samples-1) >= end:
        raise ValueError("Los centros de celda no se distinguen con la precisión disponible.")
    from .continuous_expression import sample_continuous
    from .distributions import dirac_terms
    source = sample_continuous(expression, first, step, samples, support=(start, end), right_open=True)
    impulses = dirac_terms(source)
    k = np.arange(-harmonics, harmonics+1, dtype=np.int64)
    coeff = np.zeros(count, dtype=complex)
    if source.metadata.get('regular_expression') != '0':
        if samples < count:
            raise ValueError(f'Para K={harmonics} usá al menos {count} celdas por período (2K+1) '
                             'para distinguir los armónicos de la parte regular.')
        # Midpoint quadrature is a DFT with the phase referred to global t=0.
        # Reduce the start before adding half a cell to retain the fractional turn.
        offset = math.remainder(start, period)/period + .5/samples
        values, exponent = bounded(source.values)
        checkpoint()
        bins = np.fft.fft(values)
        checkpoint()
        rotated = bins[k % samples] * np.exp(-1j*math.tau*(k*offset))
        coeff = restore_scale(rotated, exponent, 1/samples)
    for position, weight in impulses:
        checkpoint()
        cycles = math.remainder(position, period)/period
        coeff += weight*np.exp(-1j*math.tau*(k*cycles))/period
    return Signal(_finite_output(coeff, "La serie continua"), -harmonics, 1, "k", "Coeficientes_FS", "discrete", expression,
                  {"operation": "continuous_fourier_series", "period_s": period, "period_start_s": start,
                   "cells": samples, "harmonics_each_side": harmonics,
                   "input_dirac_terms":[[t,[float(w.real),float(w.imag)]] for t,w in impulses],
                   "convention": "Midpoint quadrature of the ordinary part on one period plus exact Dirac weights; impulses use [start,start+T). c[k]=(1/T) integral x(t) exp(-j*k*w0*t) dt"})


def _harmonic_origin_phase(time, period, cycles, origin):
    """Keep the integer harmonic index exact even beyond binary64 precision."""
    if abs(origin) < 2**14:
        return np.exp(1j*math.tau*(origin*cycles))
    from fractions import Fraction

    exact_period = Fraction(period)

    def angles():
        for index, value in enumerate(time):
            if index % 1024 == 0:
                checkpoint()
            turns = (Fraction(float(value))*origin / exact_period) % 1
            yield math.tau*float(turns)

    return np.exp(1j*np.fromiter(angles(), dtype=float, count=len(time)))


def synthesize_continuous(coefficients, start, stop, count):
    if coefficients.metadata.get("operation") != "continuous_fourier_series":
        raise ValueError("Cargá coeficientes de Serie continua.")
    if coefficients.domain!='discrete' or coefficients.units not in ('n','k') or coefficients.metadata.get('distribution'):raise ValueError('La síntesis requiere coeficientes c[k] con índice armónico entero, no pesos de líneas espectrales.')
    if coefficients.metadata.get('period_s') is None:
        raise ValueError('Indicá el período T de los coeficientes para reconstruir la señal.')
    period = positive_finite(coefficients.metadata['period_s'], 'Período T')
    time = grid(start, stop, count)
    cycles = np.fmod(time, period)/period
    shift = _harmonic_origin_phase(time, period, cycles, coefficients.origin)
    values = _sum(coefficients.values, np.arange(coefficients.values.size), math.tau*cycles,
                  sign=1, phase_shift=shift)
    from .finite_formula import synthesis_formula
    units = coefficients.metadata.get('amplitude_units')
    return Signal(values, float(time[0]), (float(stop)-float(start))/(len(time)-1), "s", "Síntesis_FS", "continuous", "",
                  {"operation": "continuous_series_synthesis", "harmonics": int(coefficients.values.size),
                   **({'amplitude_units': units} if isinstance(units, str) else {}),
                   "calculated_formula":synthesis_formula(coefficients.values,int(coefficients.origin),period=period),
                   "convention": "Finite sum of harmonics; may exhibit Gibbs near jumps"})


def psd_sample_rate(requested, recorded):
    rate = requested if requested is not None else recorded
    if rate is None:
        raise ValueError('Indicá Fs para estimar la densidad espectral.')
    rate = positive_finite(rate, 'Fs')
    if recorded is not None and not math.isclose(rate, positive_finite(recorded, 'Fs registrada'),
                                                  rel_tol=1e-12, abs_tol=0):
        raise ValueError('Fs no coincide con el reloj de la señal. Ajustá el reloj de la entrada antes de calcular su PSD.')
    return rate


def spectral_density(x, rate, *, method="welch", segment=256, overlap=128,
                     window="hann", beta=5.0, remove_mean=False):
    _discrete(x)
    from .system_clock import require_uniform_grid
    require_uniform_grid(x.metadata)
    rate = psd_sample_rate(rate, x.metadata.get('sample_rate_hz'))
    if method not in {"welch", "bartlett", "periodogram", "legacy"}:
        raise ValueError("Estimador desconocido.")
    if method == 'bartlett':
        overlap, window, beta = 0, 'boxcar', 0.
    elif method != "welch":
        segment, overlap = int(x.values.size), 0
    segment = positive_integer(segment, "Longitud de segmento")
    if segment > x.values.size or isinstance(overlap, bool) or not isinstance(overlap, int) or not 0 <= overlap < segment:
        raise ValueError("Se requiere segmento ≤ N y solape entero entre 0 y segmento−1.")
    step = rate / segment
    if step == 0:
        raise ValueError('La separación entre bins de la PSD queda fuera del rango representable.')
    if window not in {"boxcar", "hann", "hamming", "blackman", "kaiser"}:
        raise ValueError("Ventana desconocida.")
    if not math.isfinite(beta) or beta < 0:
        raise ValueError("Beta debe ser finito y no negativo.")
    ensure_working_set(segment, live_arrays=14)
    from .window_signals import generate_window
    weights = generate_window(window,segment,beta=beta).values.real
    energy = float(np.sum(weights**2))
    if not math.isfinite(energy) or energy <= 0:
        raise ValueError("La ventana tiene energía nula o no finita; cambiá ventana o segmento.")
    hop = segment-overlap
    blocks = 1+(x.values.size-segment)//hop
    power = np.zeros(segment)
    power_exponent = np.zeros(segment, dtype=np.int64)
    normalization=math.sqrt(segment) if method=='legacy' else math.sqrt(rate)*math.sqrt(energy)
    norm_mantissa,norm_exponent=math.frexp(normalization)
    for block in range(blocks):
        checkpoint(block/blocks)
        values = x.values[block*hop:block*hop+segment]
        # Remove the offset before scaling to the size of the fluctuations.
        # Dividing the raw samples by their peak can erase a weak AC signal.
        values, exponent = centered_bounded(values) if remove_mean else bounded(values, normalize=True)
        if np.any(values):
            transformed = np.fft.fft(values*weights)
            if remove_mean and window == 'boxcar':
                transformed[0] = 0
            amplitude, shifts = np.frexp(abs(transformed)/norm_mantissa)
            bin_exponent = 2*(shifts.astype(np.int64)+exponent-norm_exponent)
            # Sum power with a separate binary scale per bin. A block may
            # exceed float64 by itself while the average remains finite.
            combined = np.where(amplitude == 0, power_exponent,
                                np.where(power == 0, bin_exponent, np.maximum(power_exponent, bin_exponent)))
            with np.errstate(over='ignore',under='ignore',invalid='ignore'):
                power = (np.ldexp(power, power_exponent-combined)
                         + np.ldexp(amplitude**2, bin_exponent-combined))
            power_exponent = combined
    with np.errstate(over='ignore',under='ignore'):
        power = np.ldexp(power/blocks, power_exponent)
    if not np.isfinite(power).all():
        raise FloatingPointError("La potencia espectral excede float64.")
    checkpoint(1)
    # Work from Fs directly. Its reciprocal can overflow even with resolvable bins.
    origin = -(segment // 2) / segment * rate
    from .finite_formula import literal, periodogram_formula
    divisor = str(segment) if method=='legacy' else f'{literal(rate)}*{literal(energy)}'
    formula = periodogram_formula(x.values,weights,rate=rate,power_divisor=divisor,segment=segment,hop=hop,
                                  blocks=blocks,remove_mean=remove_mean)
    return Signal(np.fft.fftshift(power), origin, step, "Hz", f"PSD_{method}_{x.name}", "frequency", "",
                  {"operation": "spectral_density", "estimator": method, "density_units": "amplitude²/Hz" if method != "legacy" else "amplitude²",
                   "sample_rate_hz": rate, "window": window, "segment": segment, "overlap": overlap,
                   "real_input": not bool(np.any(x.values.imag)),
                   "segments_used": int(blocks), "unused_tail": int(x.values.size-((blocks-1)*hop+segment)),
                   "remove_segment_mean": bool(remove_mean), "sidedness": "two-sided, FFT-shifted",
                   "convention": "Symmetric window; mean of |FFT(window*x)|²/(Fs*sum(window²)); legacy uses /N",
                   "calculated_formula":formula})


def energy_density(spectrum):
    from .distributions import regular_only
    regular_only(spectrum,'La densidad de energía de valores de X(ω)')
    if spectrum.data_kind=='spectral_measurement':raise ValueError('Una fracción acumulada no es un espectro complejo.')
    if spectrum.domain != "frequency":raise ValueError("La densidad espectral requiere un espectro, no un registro temporal.")
    if spectrum.units not in {'rad/s','rad/muestra'}:raise ValueError('Definí el eje del espectro en rad/s o rad/muestra.')
    if spectrum.metadata.get('distribution') or spectrum.metadata.get('operation') in {'continuous_fourier_series','discrete_fourier_series'}:
        raise ValueError('Los coeficientes de serie y los pesos de deltas describen una señal periódica. Usá Potencia periódica y líneas espectrales; no se puede elevar una delta al cuadrado como una muestra ordinaria.')
    if is_power_spectrum(spectrum):raise ValueError('La entrada ya es una densidad. Cargá una señal o su espectro complejo X.')
    if spectrum.data_kind=='frequency_response':
        raise ValueError('H describe la respuesta de un filtro. Para obtener densidad de energía, cargá una señal o su espectro X.')
    if spectrum.data_kind not in {'spectrum','frequency_values'}:
        raise ValueError('La densidad de energía requiere los valores complejos de X(ω) sobre un eje angular.')
    values = _finite_output(abs(spectrum.values)**2, "La densidad de energía")
    from .finite_formula import energy_density_formula
    return Signal(values, spectrum.origin, spectrum.step, spectrum.units, "Densidad_energía", "frequency", "",
                  {"operation": "energy_density", "discrete_spectrum": bool(spectrum.metadata.get("discrete_spectrum")) or spectrum.metadata.get("operation") in {"DFT","stft"}, "convention": "|X|²; integral dω/(2π) over shown band is partial energy",
                   "calculated_formula":energy_density_formula(spectrum)})


def is_complete_dft(spectrum):
    return (spectrum.domain=='frequency' and spectrum.units=='rad/muestra'
            and spectrum.metadata.get('operation')=='DFT' and spectrum.step>0
            and np.isclose(spectrum.values.size*spectrum.step,math.tau,rtol=1e-10,atol=0))


def energy_report(spectrum, source=None, density=None):
    """Explain finite-band quadrature and the conditions for a Parseval check."""
    if density is None:density=energy_density(spectrum)
    if density.step<=0:raise ValueError('La integración requiere un eje creciente con paso positivo.')
    count=density.values.size;start=density.origin;stop=start+(count-1)*density.step
    scaled_power, exponent = bounded(density.values)
    power = scaled_power.real
    area = restore_scalar(np.trapezoid(power), exponent, density.step, 1/math.tau)
    if not np.isfinite(area):raise ValueError('La integral de energía excede el rango numérico.')
    lines=['Densidad espectral de energía','D(ω) = |X(ω)|²','E = integral D(ω) dω / (2π)',
           '',f'Intervalo representado: [{start:.12g}, {stop:.12g}] {spectrum.units}',
           f'Puntos: {count}',f'Paso angular: {density.step:.12g} {spectrum.units}',
           f'Energía integrada en ese intervalo: {area:.12g}']
    if count<2:lines+=['Un solo punto da un intervalo de ancho cero.']
    if is_complete_dft(spectrum):
        energy = restore_scalar(np.sum(power), exponent, 1/count)
        if not np.isfinite(energy):raise ValueError('La suma de Parseval excede el rango numérico.')
        lines+=['','Parseval de la DFT',f'Suma |X[k]|²/N = {energy:.12g}',
                'La suma de Parseval cubre todo el período. La integral de arriba cubre el intervalo dibujado.']
    if source is not None and source.domain=='discrete':
        from .operations import finite_measures
        energy=finite_measures(source).energy
        lines+=['','Comparación temporal',f'Suma |x[n]|² = {energy:.12g}']
        if np.isclose(stop-start,2*np.pi,rtol=1e-10,atol=0):
            difference=abs(area-energy)
            lines += [f'Diferencia absoluta: {difference:.12g}']
            if energy:lines += [f'Diferencia relativa: {difference/energy:.6g}']
            if count-1<source.values.size:
                lines+=['La comprobación de Parseval requiere al menos N+1 frecuencias para N muestras en un período de 2π.']
        else:lines+=['El intervalo elegido difiere de un período de 2π. La integral se informa para ese intervalo.']
    elif source is not None and source.domain=='continuous':
        from .distributions import dirac_terms
        if dirac_terms(source):
            lines+=['','Entrada con impulso ideal','La entrada tiene impulsos Dirac. La integral describe la banda mostrada. La energía ordinaria total de la señal no está definida.']
            return '\n'.join(lines)
        values, exponent = bounded(source.values)
        energy = restore_scalar(np.sum(values.real**2+values.imag**2), 2*exponent, source.step)
        if not np.isfinite(energy):raise ValueError('La energía temporal excede el rango numérico.')
        lines+=['','Referencia temporal',f'Suma rectangular Δt·Σ|x(tk)|² = {energy:.12g}',
                'La integral de frecuencia es parcial. Una banda mayor que 2π/Δt puede incluir réplicas del registro muestreado.']
    return '\n'.join(lines)
