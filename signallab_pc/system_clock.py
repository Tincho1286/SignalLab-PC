"""Physical sampling context, independent of digital frequency in rad/sample."""
from copy import deepcopy
from numbers import Real
import math

UNSET=object()
CLOCK_MAPPING = 't = time_start_s + (n-origin)/sample_rate_hz'


def require_uniform_grid(metadata):
    if metadata.get('irregular_time_grid'):
        raise ValueError('El registro tiene instantes de muestreo explícitos. Interpolá los datos sobre una rejilla uniforme antes de aplicar esta operación.')


def observation_times(timestamps, count):
    """Validate explicit acquisition times before reusing them as physical coordinates."""
    import numpy as np
    values = np.asarray(timestamps)
    if values.shape != (count,) or values.dtype.kind not in 'iuf':
        raise ValueError('Ingresá un tiempo real en segundos por observación.')
    times = values.astype(float, copy=False)
    if not np.isfinite(times).all() or not np.all(times[:-1] < times[1:]):
        raise ValueError('Ingresá un tiempo finito y estrictamente creciente para cada observación.')
    return times

def validate_period(period,domain='digital'):
    if period is None:return None
    if isinstance(period,bool) or domain!='digital':raise ValueError('El período físico sólo corresponde a un sistema discreto y debe ser un número positivo.')
    period=float(period)
    if not math.isfinite(period) or period<=0:raise ValueError('El período T debe ser positivo y finito.')
    return period

def validate_clock_resolution(start,rate,count):
    start=float(start);rate=float(rate)
    if not math.isfinite(start) or not math.isfinite(rate) or rate<=0:
        raise ValueError('El reloj requiere un tiempo inicial finito y una tasa positiva.')
    validate_time_step(start,1/rate,count)


def validate_time_step(start,step,count):
    if not math.isfinite(start) or not math.isfinite(step) or step<=0:
        raise ValueError('El reloj requiere un inicio finito y un paso positivo.')
    from .model import validate_uniform_axis
    try:
        validate_uniform_axis(float(start), float(step), count)
    except ValueError as exc:
        raise ValueError('El reloj de salida excede la resolución o el rango numérico.') from exc


def reconstruction_hold_end(origin, step, last, factor):
    """The last retained sample extends to the next representable hold edge."""
    lower = origin + step * last
    upper = origin + step * (last + factor)
    return max(upper, math.nextafter(lower, math.inf))


def common_period(*systems):
    periods=[system.sample_period_s for system in systems if system.sample_period_s is not None]
    if not periods:return None
    if any(not math.isclose(period,periods[0],rel_tol=1e-12,abs_tol=0) for period in periods):raise ValueError('Los sistemas registran distintos períodos de muestreo. Igualá su reloj antes de conectarlos; no se cambia la tasa automáticamente.')
    return periods[0]

def _clock_number(value, label, *, positive=False):
    """Accept scalar numbers and legacy JSON decimal strings, including exponents."""
    message = f'{label} debe ser real, finito' + (' y positivo.' if positive else '.')
    if isinstance(value, bool) or not isinstance(value, (str, Real)):
        raise ValueError(message)
    try:
        value = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(message) from exc
    if not math.isfinite(value) or (positive and value <= 0):
        raise ValueError(message)
    return value


def common_rate(*sources):
    rates=[_clock_number(rate,'Fs registrada',positive=True) for source in sources
           if (rate:=source.metadata.get('sample_rate_hz')) is not None]
    if not rates:return None
    if any(not math.isclose(rate,rates[0],rel_tol=1e-12,abs_tol=0) for rate in rates[1:]):
        raise ValueError('Las secuencias registran distintas tasas de muestreo. Igualá sus relojes antes de combinarlas.')
    return rates[0]

def _start(source):
    value = source.metadata.get('time_start_s')
    if value is not None:
        value = _clock_number(value, 'El inicio del reloj')
    return value


def validate_clock_group(sources, *, analysis_rate=None, require_matching_fields=False):
    """Check all known anchors without attributing an unknown clock to a record."""
    sources = tuple(sources)
    if require_matching_fields:
        for field in ('sample_rate_hz', 'time_start_s'):
            if len({s.metadata.get(field) is None for s in sources}) > 1:
                raise ValueError('Falta el reloj o el inicio físico de un canal. Revisá la alineación.')
    recorded = common_rate(*sources)
    if analysis_rate is not None:
        analysis_rate = _clock_number(analysis_rate, 'Fs de análisis', positive=True)
        if recorded is not None and not math.isclose(analysis_rate, recorded, rel_tol=1e-12):
            raise ValueError('La frecuencia de muestreo no coincide con los registros.')
    anchors = {}
    reference = None
    message = 'Los tiempos físicos registrados no corresponden a los mismos índices. Revisá los orígenes de las entradas.'
    for source in sources:
        start = _start(source)
        origin = int(source.origin)
        rate = analysis_rate if analysis_rate is not None else common_rate(source)
        if rate is not None:
            # Live processors may supply a clock anchor without a sample vector.
            count = len(source.values) if hasattr(source, 'values') else getattr(source, 'sample_count', 1)
            validate_clock_resolution(start or 0., rate, count)
        if start is None:
            continue
        # Equal indices with conflicting timestamps contradict each other even
        # when neither record has a sampling rate.
        previous, previous_rate = anchors.setdefault(origin, (start, rate))
        if (rate is None or previous_rate is None) and previous != start:
            raise ValueError(message)
        if rate is None:
            anchors[origin] = (start, None)
            continue
        if reference is None:
            reference = origin, start
        first, left = reference
        offset = (origin-first)/(analysis_rate or recorded)
        interval = 1/rate
        if not math.isfinite(offset) or not math.isfinite(interval):
            raise ValueError('La alineación del reloj excede el rango numérico.')
        try:
            error = abs(math.fsum((start, -left, -offset)))
        except OverflowError as exc:
            raise ValueError(message) from exc
        tolerance = min(interval / 4, max(interval * 1e-9, math.ulp(left)+math.ulp(start)))
        if error > tolerance:
            raise ValueError(message)
    return recorded if all(s.metadata.get('sample_rate_hz') is not None for s in sources) else None


def validate_discrete_clocks(first, second):
    """For index alignment, a shared index must map to the same time."""
    return validate_clock_group((first, second))


def _irregular_combination(first, second, origin, count, mode):
    """Check common indices without inventing instants for zero-filled gaps or lags."""
    clock = {'irregular_time_grid': True}
    if mode not in ('product', 'sum'):
        return clock
    import numpy as np
    parts = []
    for source in (first, second):
        metadata = source.metadata
        if not metadata.get('irregular_time_grid') and metadata.get('sample_rate_hz') is not None:
            raise ValueError('Para combinar registros regulares e irregulares, interpolá ambos sobre una rejilla común.')
        if 'observation_times_s' in metadata:
            times = observation_times(metadata['observation_times_s'],len(source.values))
            parts.append((int(source.origin),times))
    if not parts or origin is None:
        return clock
    parts.sort(key=lambda pair:pair[0])
    start, times = parts[0]
    if len(parts) == 2:
        other, right = parts[1]
        offset = other-start
        if offset > len(times):
            return clock
        overlap = min(len(times)-offset,len(right))
        if not np.array_equal(times[offset:offset+overlap],right[:overlap]):
            raise ValueError('Los tiempos de adquisición difieren para un mismo índice de las dos señales.')
        if overlap < len(right):
            if times[-1] >= right[overlap]:
                raise ValueError('Los tiempos de adquisición combinados no son estrictamente crecientes.')
            times = np.concatenate((times,right[overlap:]))
    begin = int(origin)-start
    if 0 <= begin and begin+count <= len(times):
        clock['observation_times_s'] = times[begin:begin+count].tolist()
    return clock


def combined_clock(first, second, origin, count, *, mode):
    """Propagate sampling context based on how the output is indexed."""
    if first.metadata.get('irregular_time_grid') or second.metadata.get('irregular_time_grid'):
        return _irregular_combination(first,second,origin,count,mode)
    if mode in ('sum', 'product'):
        rate = validate_discrete_clocks(first, second)
        if mode == 'product':
            # An index-defined mask applies to the first record's grid.
            rate = first.metadata.get('sample_rate_hz')
            start = _start(first)
        else:
            start = (_start(first) + (origin-first.origin)/rate
                     if rate is not None and all(_start(x) is not None for x in (first, second)) else None)
    else:
        rate = common_rate(first, second)
        left, right = _start(first), _start(second)
        if any(source.metadata.get('sample_rate_hz') is None for source in (first, second)):
            return {}
        start = None
        if left is not None and right is not None:
            if mode == 'convolution':
                start = left + right
            else:
                shift = origin - (first.origin-second.origin)
                if mode == 'periodic_correlation':
                    shift = shift % count
                start = math.fsum((left, -right, shift/rate))
    if rate is None:
        return {}
    clock = {'sample_rate_hz': float(rate)}
    if start is not None:
        validate_clock_resolution(start, rate, count)
        clock.update(time_start_s=start, time_mapping=CLOCK_MAPPING)
    return clock


def lag_clock(rate, origin, count):
    """A lag is a time difference with its zero fixed at equal sample indices."""
    if rate is None:
        return {}
    start = origin / rate
    validate_clock_resolution(start, rate, count)
    return dict(sample_rate_hz=rate, time_start_s=start, time_mapping=CLOCK_MAPPING)


def reindex_clock(metadata, offset, count, *, stride=1):
    """Carry the rate and shift a known first instant by an input sample offset."""
    rate = metadata.get('sample_rate_hz')
    start = metadata.get('time_start_s')
    clock = {}
    if start is not None:
        start = _clock_number(start, 'El inicio del reloj')
    if rate is None:
        if start is not None and offset == 0:
            clock['time_start_s'] = start
        return clock
    rate = _clock_number(rate,'Fs registrada',positive=True)
    stride = _clock_number(stride, 'El paso del reloj', positive=True)
    output_rate = _clock_number(rate/stride,'Fs de salida',positive=True)
    clock['sample_rate_hz'] = output_rate
    if start is not None:
        shifted = start + offset/rate
        validate_clock_resolution(shifted, output_rate, count)
        clock.update(time_start_s=shifted, time_mapping=CLOCK_MAPPING)
    else:
        validate_clock_resolution(0., output_rate, count)
    return clock


def indexed_clock(metadata, offset, count, *, source_count=None):
    """Preserve observation times only for samples inside the acquired record."""
    clock = reindex_clock(metadata, offset, count)
    for key in ('irregular_time_grid', 'clock_is_nominal'):
        if metadata.get(key):
            clock[key] = True
    if 'observation_times_s' in metadata:
        raw = metadata['observation_times_s']
        if source_count is None:
            if not isinstance(raw, (list, tuple)):
                raise ValueError('El reloj del registro debe contener un tiempo por muestra.')
            source_count = len(raw)
        times = observation_times(raw, source_count)
        if 0 <= offset and offset + count <= source_count:
            clock['observation_times_s'] = times[offset:offset+count].tolist()
        elif not clock.get('clock_is_nominal'):
            # Synthetic samples have no measured time. Never infer Fs from padding.
            clock['irregular_time_grid'] = True
    return clock


def update_segment_clock(metadata, source, offset, count):
    """Replace the original clock, including keys invalidated by cropping."""
    if 'experimental' in source.metadata:
        from .experimental_signal import SampleBlock
        first = SampleBlock.from_signal(source, start=offset, stop=offset+1)
        origin = int(source.origin) + offset
        first.context.clock.validate(origin, count)
        clock = first.context.signal_metadata(origin, first.discontinuity, first.lost_before)
    else:
        clock = indexed_clock(source.metadata, offset, count, source_count=len(source.values))
    for key in ('sample_rate_hz', 'time_start_s', 'time_mapping', 'observation_times_s'):
        metadata.pop(key, None)
    metadata.update(clock)


def spectrum_clock(source,metadata=None):
    metadata=source.metadata if metadata is None else metadata
    clock = indexed_clock(metadata, 0, source.values.size, source_count=source.values.size)
    clock.pop('time_mapping', None)
    return {'input_origin':int(source.origin), 'input_clock':clock}


def complex_baseband_clock(metadata,sample_rate):
    """Retain an I/Q clock without carrying a modulation or a channel claim."""
    if metadata.get('communications_representation')!='complex_baseband':
        return {}
    from .communications_data import integer,real
    result={'communications_representation':'complex_baseband'}
    rate=metadata.get('symbol_rate_hz')
    stride=metadata.get('samples_per_symbol')
    center=metadata.get('center_frequency_hz')
    if rate is not None:
        result['symbol_rate_hz']=rate=real(rate,'Tasa de símbolos',positive=True)
    if stride is not None:
        result['samples_per_symbol']=stride=integer(stride,'Muestras por símbolo',maximum=1<<53)
    if center is not None:
        result['center_frequency_hz']=real(center,'Frecuencia central en Hz')
    if rate is not None and stride is not None and sample_rate is not None:
        clock=real(sample_rate,'Frecuencia de muestreo en Hz',positive=True)
        if not math.isclose(rate*stride,clock,rel_tol=1e-12):
            raise ValueError('La frecuencia de muestreo no coincide con el reloj I/Q declarado.')
    return result


def inverse_spectrum_clock(spectrum,start,count):
    clock=spectrum.metadata.get('input_clock',{})
    if not isinstance(clock,dict):raise ValueError('El reloj de origen del espectro no es válido.')
    rate=clock.get('sample_rate_hz')
    origin=spectrum.metadata.get('input_origin')
    if rate is None:
        period=spectrum.metadata.get('period_s') if spectrum.data_kind=='frequency_response' else None
        if period is not None:
            rate=1/validate_period(period)
            clock={'time_start_s':0.}
            origin=0
    if type(origin) is int:
        return indexed_clock({**clock,'sample_rate_hz':rate},start-origin,count)
    return reindex_clock({'sample_rate_hz':rate},0,count)


def input_metadata(system,source):
    return input_period_metadata(system.sample_period_s,source)


def input_period_metadata(period,source):
    if source.domain!='discrete':raise ValueError('La entrada del filtro discreto debe ser una secuencia.')
    from .signal_semantics import require_temporal
    require_temporal(source)
    return input_period_clock(period, source.metadata, source.values.size)


def input_period_clock(period, declared, count):
    """Apply the discrete system clock to already identified temporal metadata."""
    if period is not None:
        require_uniform_grid(declared)
    metadata=dict(declared);rate=metadata.get('sample_rate_hz')
    if rate is not None:
        rate=float(rate)
        if not math.isfinite(rate) or rate<=0:raise ValueError('La entrada debe registrar una tasa de muestreo positiva y finita.')
        if period is not None and not math.isclose(1/rate,period,rel_tol=1e-12,abs_tol=0):raise ValueError('La tasa de la señal no coincide con el período T del sistema. Revisá el reloj o cambiá la tasa antes de filtrar.')
    elif period is not None:
        rate=1/period
        if not math.isfinite(rate):raise ValueError('La tasa 1/T excede el rango numérico disponible.')
        metadata['sample_rate_hz']=rate
    metadata.update(reindex_clock(metadata, 0, count))
    return metadata

def signature(editor):
    mode=getattr(editor,'definition_mode',None);formula=getattr(editor,'transfer_formula',None)
    return (editor.domain.currentIndex(),editor.b.text(),editor.a.text(),mode.currentIndex() if mode is not None else None,formula.text() if formula is not None else None)

def selected_domain(editor, digital_index=None):
    if digital_index is None:
        digital_index = getattr(editor,'digital_domain_index',1)
    return 'digital' if editor.domain.currentIndex() == digital_index else 'analog'


def editor_period(editor, *, digital_index=None):
    field=getattr(editor,'sample_period',None)
    if field is not None:
        if selected_domain(editor,digital_index)!='digital':return UNSET
        if not field.text().strip():return None
        from .numeric_input import real_field
        return validate_period(real_field(field))
    if getattr(editor,'_clock_signature',None)==signature(editor):return editor._clock_period
    return UNSET

def remember_period(editor,period):
    field=getattr(editor,'sample_period',None)
    if field is not None:field.setText('' if period is None else repr(float(period)))
    elif getattr(editor,'action',None)=='convert' and period is not None:editor.fields['period'].setText(repr(float(period)))
    editor._clock_period=period;editor._clock_signature=signature(editor)

def apply_period(system,period):
    if system is None or system.domain!='digital' or period is UNSET or period==system.sample_period_s:return system
    result=deepcopy(system)
    result.sample_period_s=validate_period(period)
    return result
