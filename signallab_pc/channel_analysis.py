"""Reference-based analysis of synchronous discrete channels."""
import numpy as np

from .channels import ChannelBatch, _selection, aligned, statistics
from .experimental_comparison import record_reference
from .jobs import checkpoint
from .resources import ensure_working_set
from .statistical_spectra import cross_spectra
from .stochastic_covariance import covariance_matrix, correlation_pair
from .spectral_scaling import restore_scalar
from .system_clock import common_rate


FLOOR = 1e-12


def _validate(x, y):
    aligned(x, y, same_units=True)
    a, b = record_reference(x.metadata), record_reference(y.metadata)
    for field, label in [('representation', 'representación'), ('center_hz', 'frecuencia central'),
                         ('amplitude_units', 'unidad'), ('calibration_watts_per_unit2', 'calibración')]:
        if a[field] != b[field]:
            raise ValueError(f'Revisá la {label} de ambos canales antes de compararlos.')
    if x.metadata.get('normalization') != y.metadata.get('normalization'):
        raise ValueError('Los canales usan normalizaciones diferentes.')


def _fmt(number):
    return 'N/D' if number is None else f'{number:.7g}'


def _ratio(numerator, denominator, exponent):
    with np.errstate(all='ignore'):
        value = numerator / denominator
    z = complex(restore_scalar(value.real, exponent),restore_scalar(value.imag, exponent))
    if not np.isfinite(z) or (z == 0 and numerator != 0):
        return None
    return [float(z.real), float(z.imag)]


def _spectrum(x, y, result, lines):
    fs = common_rate(x)
    n = len(x.values)
    if not fs or n < 8:
        lines.append('El espectro cruzado requiere Fs y al menos ocho muestras por canal.')
        return None
    spectra = cross_spectra(y, x, segment=min(256, n//2), keep_scaled=True)
    settings = dict(spectra.coherence)
    coherence = settings.pop('values')
    result['welch'] = settings
    if settings['unrepresentable_outputs']:
        lines.append('Densidades fuera de rango · '+', '.join(settings['unrepresentable_outputs'])+
                     '. Las relaciones se calculan antes de recuperar las unidades físicas.')
    syy, sxx, syx, exponent = spectra.scaled_products
    tx, ty, tc = (np.max(abs(v))*FLOOR for v in (sxx, syy, syx))
    bins = result['bins'] = []
    lines.extend([f"Welch · {settings['segments_used']} segmentos Hann de {settings['segment']} muestras"
                  f" · {settings['overlap']} compartidas · {settings['unused_tail']} al final sin usar",
                  'f (Hz) | fase Y respecto de X (rad) | coherencia² | H1 | H2'])
    for i, c in enumerate(syx):
        valid = sxx[i] > tx and syy[i] > ty
        phase = float(np.angle(c)) if valid and abs(c) > tc else None
        h1 = _ratio(c, sxx[i], exponent) if sxx[i] > tx else None
        h2 = _ratio(syy[i], c.conjugate(), exponent) if phase is not None else None
        gamma = coherence[i] if valid and coherence is not None else None
        freq = settings['start_hz'] + i*settings['step_hz']
        bins.append(dict(hz=freq, phase_rad=phase, coherence_squared=gamma, h1=h1, h2=h2))
        lines.append(' | '.join(_fmt(v) for v in
                     (freq, phase, gamma, complex(*h1) if h1 else None, complex(*h2) if h2 else None)))
    return spectra.cross


def _pair(x, y, baseline, lines, save):
    lag = len(x.values)-1
    raw, normalized = correlation_pair(y, x, max_lag=lag)
    if raw is not None:
        save(raw, 'Correlación cruzada')
        if raw.metadata.get('underflowed_samples'):
            lines.append(raw.metadata['scope'])
    else:
        lines.append('Correlación en unidades físicas fuera del rango numérico. Se omite esa curva.')
    delay = None
    if normalized is not None:
        save(normalized, 'Correlación normalizada')
        magnitude = abs(normalized.values)
        peaks = np.flatnonzero(np.isclose(magnitude, magnitude.max(), rtol=1e-10, atol=1e-14))
        if peaks.size == 1 and all(np.any(v != v[0]) for v in (x.values, y.values)):
            delay = int(peaks[0])-lag
    else:
        lines.append('La correlación normalizada requiere energía distinta de cero en ambas señales.')
    fs = common_rate(x)
    seconds = delay/fs if delay is not None and fs else None
    lines.append(f'Retardo del pico · {_fmt(delay)} muestras' + (f' · {_fmt(seconds)} s' if fs else ''))
    if delay is None:
        lines.append('No hay un retardo único medible. Revisá si hay empates o canales constantes.')
    result = dict(delay_samples=delay, delay_s=seconds, measures=statistics(y), differences={})
    for key, name in [('rms','Amplitud RMS'), ('power','Potencia media'), ('energy','Energía discreta')]:
        a, b = baseline[key].get('value'), result['measures'][key].get('value')
        delta = b-a if a is not None and b is not None else None
        result['differences'][key] = delta
        lines.append(f'{name} · X {_fmt(a)} · Y {_fmt(b)} · Y − X {_fmt(delta)}')
    cross = _spectrum(x, y, result, lines)
    if cross is not None:
        save(cross, 'Densidad espectral cruzada')
    return result


def compare(base, keys, reference):
    keys = tuple(keys)
    if not reference:
        raise ValueError('Elegí el canal de referencia X.')
    if len(set(keys)) != len(keys):
        raise ValueError('Evitá repetir canales de comparación.')
    ids = (reference, *(k for k in keys if k != reference))
    if len(ids) < 2:
        raise ValueError('Marcá otro canal para compararlo con X.')
    rows = _selection(base, ids)
    if any(r['kind'] != 'temporal' or r['domain'] != 'discrete' or r['count'] < 2 for r in rows):
        raise ValueError('Elegí señales temporales discretas de al menos dos muestras.')
    ensure_working_set(sum(r['count'] for r in rows), live_arrays=14)
    signals = [base.get(k) for k in ids]
    x = signals[0]
    for y in signals[1:]:
        _validate(x, y)
    matrices = covariance_matrix(signals)
    names = matrices['channels'] = [f"{i} · {r['title']}" for i,r in enumerate(rows,1)]
    lines = [f'X · {names[0]} · {len(x.values)} muestras · {x.metadata.get("amplitude_units") or "unidad sin declarar"}',
             'Un retardo positivo indica que Y llega después de X. Se busca el máximo de |Ryx|.',
             'H1 = Syx/Sxx · H2 = Syy/conj(Syx). N/D indica una estimación indefinida o fuera de rango.',
             'Se descartan denominadores de hasta 10⁻¹² del máximo de su espectro. Revisá la coherencia antes de interpretar la fase.']
    for key, title in [('covariance','Covarianza muestral'), ('correlation','Correlación centrada')]:
        matrix = matrices[key]
        lines.append(title + ' · ' + ' | '.join(names))
        for i, name in enumerate(names):
            cells = zip(matrix['real'][i], matrix['imag'][i], strict=True)
            lines.append(name+' · '+' | '.join(_fmt(complex(a,b) if None not in (a,b) else None) for a,b in cells))
    baseline = statistics(x)
    data = dict(schema=1, reference={'result_id':reference}, baseline=baseline, matrices=matrices, outputs=[], floor=FLOOR)
    prepared = base.snapshot()
    results = []
    for i, y in enumerate(signals[1:], 1):
        checkpoint((i-1)/(len(ids)-1))
        lines.extend(['', f'Y · {names[i]} frente a {names[0]}'])
        def save(signal, label):
            results.append(prepared.add(signal, title=f'{label} · {names[i]} frente a {names[0]}',
                                        operation='channel_comparison', parents=[ids[i], reference]))
        data['outputs'].append(dict(source={'result_id':ids[i]},**_pair(x, y, baseline, lines, save)))
    results.append(prepared.add(dict(report='\n'.join(lines), calculated_data=data),
                                title=f'Comparación con {names[0]}', operation='channel_comparison', parents=ids))
    checkpoint()
    return ChannelBatch(base, prepared, tuple(results))
