"""Finite experimental nodes for the existing transactional workflow planner."""

from dataclasses import asdict

from .experimental_dsp import ConversionPlan, OscillatorState, convert_record
from .experimental_comparison import record_reference
from .experimental_editing import select_interval
from .experimental_generation import GeneratorPlan, MAX_RECORD_SAMPLES, generate_signal
from .experimental_measurements import measure_record, normalize_record
from .experimental_signal import ExperimentalClock, _finite
from .multirate_stream import PolyphasePlan
from .operation_provenance import content_digest, encoded_digest
from .resources import ResourceLimitError
from .signal_semantics import comparison_traits
from .system_clock import reindex_clock
from .wavelet_study import WaveletRequest, study_wavelet


NAMES = {
    'exp_generate': 'Generar un registro experimental',
    'exp_interval': 'Seleccionar un intervalo de muestras',
    'exp_convert': 'Convertir frecuencia y tasa (DDC/DUC)',
    'exp_measure': 'Medir un registro experimental',
    'exp_normalize': 'Normalizar un registro',
    'exp_wavelet': 'Reconstruir o reducir ruido con wavelets',
}
ARITIES = {name: (0,) if name == 'exp_generate' else (1,) for name in NAMES}
ARITIES['exp_wavelet'] = (1, 2)


def generation_plan(options):
    settings = dict(options)
    if 'tones' in settings and isinstance(settings['tones'], (list, tuple)):
        tones = []
        for tone in settings['tones']:
            if isinstance(tone, dict):
                if tone.keys() != {'amplitude', 'frequency_hz', 'phase_rad'}:
                    raise ValueError('Cada tono requiere amplitud, frecuencia y fase.')
                tone = (tone['amplitude'], tone['frequency_hz'], tone['phase_rad'])
            tones.append(tone)
        settings['tones'] = tones
    try:
        plan = GeneratorPlan(**settings)
    except TypeError as error:
        raise ValueError('Revisá los parámetros del generador experimental.') from error
    if plan.samples > MAX_RECORD_SAMPLES:
        raise ResourceLimitError('La generación supera el máximo de un registro finito.')
    return plan


def conversion_plan(options):
    return ConversionPlan(options['mode'], options['offset_hz'],
                          PolyphasePlan.antialias(options['up'], options['down'], phase=options['phase']),
                          phase_rad=options['phase_rad'], output_origin=options['output_origin'])


def parameters(operation, options):
    if operation == 'exp_wavelet':
        try:
            return asdict(WaveletRequest(**options))
        except TypeError as error:
            raise ValueError('Revisá los parámetros del estudio wavelet.') from error
    if operation == 'exp_generate':
        generation_plan(options)
        return options
    if operation == 'exp_interval':
        start, stop = options.get('first_sample', 0), options.get('stop_sample')
        if (options.keys()-{'first_sample', 'stop_sample'} or type(start) is not int or start < 0
                or stop is not None and (type(stop) is not int or stop <= start)):
            raise ValueError('El intervalo usa desplazamientos enteros [inicio, fin).')
        return {'first_sample': start, 'stop_sample': stop}
    if operation == 'exp_convert':
        settings = dict(mode='ddc', offset_hz=0., up=1, down=1, phase=0, phase_rad=0., output_origin=0, flush=False)
        if options.keys()-settings.keys() or type(options.get('flush', False)) is not bool:
            raise ValueError('La conversión requiere parámetros DDC/DUC y un modo de vaciado válido.')
        settings.update(options)
        conversion_plan(settings)
        return settings
    if operation == 'exp_measure':
        peaks = options.get('maximum_peaks', 20)
        zero = options.get('zero_component')
        if options.keys()-{'maximum_peaks', 'zero_component'} or type(peaks) is not int or not 0 <= peaks <= 1024:
            raise ValueError('Elegí hasta 1024 picos.')
        if zero not in (None, 'real', 'imag'):
            raise ValueError('Para cruces por cero elegí la parte real o imaginaria.')
        return {'maximum_peaks': peaks, 'zero_component': zero}
    mode = options.get('mode', 'peak')
    if options.keys()-{'mode', 'target'} or mode not in ('peak', 'energy', 'power'):
        raise ValueError('Normalizá por pico, energía o potencia.')
    return {'mode': mode, 'target': _finite(options.get('target', 1.), 'Objetivo', positive=True)}


def accepts_source(operation, info, position, options=None):
    if operation == 'exp_wavelet':
        return (info['kind'] == 'signal' and info.get('domain') in ('discrete', 'continuous')
                and info.get('data_kind') == 'temporal' and (position == 0 or (options or {}).get('mode') == 'denoise'))
    temporal = info['kind'] == 'signal' and info.get('domain') == 'discrete' and info.get('data_kind') == 'temporal'
    required = operation in ('exp_interval', 'exp_convert')
    return temporal and (not required or (info.get('physical_clock') or {}).get('sample_rate_hz') is not None)


def _plan_conversion(source, options):
    plan = conversion_plan(options)
    rate = source['physical_clock']['sample_rate_hz']
    ratio = plan.rate_plan
    output_rate = _finite(rate*(ratio.up/ratio.down), 'Fs convertida', positive=True)
    OscillatorState.start(rate if plan.mode == 'ddc' else output_rate, plan.offset_hz, plan.phase_rad)
    size = plan.output_count(source['count'], flush=options['flush'])
    clock = {'sample_rate_hz': output_rate}
    if (time := source['physical_clock'].get('time_start_s')) is not None:
        time += (ratio.phase/ratio.up)/rate
        clock['time_start_s'] = time
    ExperimentalClock(output_rate, plan.output_origin, clock.get('time_start_s')).validate(plan.output_origin, size)
    return clock, plan.output_origin, size


def plan_step(operation, options, inputs):
    if operation == 'exp_generate':
        plan = generation_plan(options)
        clock, count = plan.context.clock, plan.samples
        data = dict(kind='signal', domain='discrete', origin=clock.anchor_index, units='n', count=count,
                    data_kind='temporal', comparison_traits=(plan.units, None, None, None, None),
                    physical_clock={'sample_rate_hz': clock.sample_rate_hz, 'time_start_s': clock.anchor_time_s},
                    experimental_reference=record_reference(plan.context.signal_metadata(clock.anchor_index)))
        return data, 4096+64*count, 0
    if operation == 'exp_wavelet':
        source = inputs[0]
        if any(not accepts_source(operation, entry, index, options) for index, entry in enumerate(inputs)):
            raise ValueError('Elegí una señal temporal. La segunda entrada solo se usa como referencia al reducir ruido.')
        if len(inputs) == 2:
            fields = ('domain', 'units', 'origin', 'step', 'count', 'physical_clock', 'comparison_traits')
            if any(source.get(field) != inputs[1].get(field) for field in fields):
                raise ValueError('La referencia limpia debe compartir eje, reloj y unidad con la entrada.')
        count = source['count']
        return dict(source), 8192+64*count, 4096+16*count*len(inputs)
    source, = inputs
    if not accepts_source(operation, source, 0):
        raise ValueError('Usá un registro temporal discreto. Selección y conversión requieren Fs.')
    count = source['count']
    decoded = 4096+16*count
    if operation == 'exp_measure':
        return {'kind': 'calculation'}, 8192+320*options['maximum_peaks']+(count*192 if options['zero_component'] else 0), decoded
    output = dict(source)
    if operation == 'exp_interval':
        first = options['first_sample']
        stop = options['stop_sample'] if options['stop_sample'] is not None else count
        if not 0 <= first < stop <= count:
            raise ValueError('El intervalo pedido no está contenido en el registro.')
        output.update(origin=source.get('origin', 0)+first, count=stop-first,
                      physical_clock=reindex_clock(source['physical_clock'], first, stop-first))
    elif operation == 'exp_convert':
        clock, origin, size = _plan_conversion(source, options)
        output.update(origin=origin, count=size, units='n', physical_clock=clock)
        output['comparison_traits'] = (source['comparison_traits'][0] or 'arbitrary', None, None, None, None)
        reference = dict(source.get('experimental_reference', {}))
        center = reference.get('center_hz')
        shift = options['offset_hz'] if options['mode'] == 'ddc' else -options['offset_hz']
        reference.update(representation='iq', bandwidth_hz=None, calibration_watts_per_unit2=None,
                         amplitude_units=output['comparison_traits'][0], center_hz=None if center is None else center+shift)
        output['experimental_reference'] = reference
    else:
        traits = comparison_traits('discrete', 'temporal', {
            'amplitude_units': '1', 'normalization': {'mode': options['mode'], 'target': options['target'],
                'source_amplitude_units': source['comparison_traits'][0] or 'arbitrary'},
        })
        output['comparison_traits'] = traits
        output['experimental_reference'] = dict(source.get('experimental_reference', {}), amplitude_units='1',
                                               calibration_watts_per_unit2=None)
    return output, 4096+64*output['count'], decoded


def run_step(project, operation, options, keys, context):
    checkpoint = context.checkpoint
    source = project.get(keys[0]) if keys else None
    if operation == 'exp_generate':
        output = generate_signal(generation_plan(options), execution=context)
    elif operation == 'exp_interval':
        output = select_interval(source, options['first_sample'], options['stop_sample'], execution=context)
    elif operation == 'exp_convert':
        output = convert_record(source, conversion_plan(options), flush=options['flush'], execution=context)
    elif operation == 'exp_measure':
        output = measure_record(source, **options, execution=context)
    elif operation == 'exp_wavelet':
        reference = project.get(keys[1]) if len(keys) == 2 else None
        output = study_wavelet(source, WaveletRequest(**options), reference=reference, execution=context).signal
    else:
        output = normalize_record(source, **options, execution=context)
    digest = (encoded_digest('calculation', output, checkpoint) if isinstance(output, dict)
              else content_digest(output, checkpoint))
    parents = tuple(project.record_digest(key, checkpoint) for key in keys)
    return (project.add(output, title=NAMES[operation], operation=operation, parents=keys,
                        verification=(digest, parents, checkpoint)),)
