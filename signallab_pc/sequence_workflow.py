"""Connect existing discrete signal operations to the project workflow engine."""

from types import SimpleNamespace

from . import operations as ops
from .communications_data import integer, real
from .operation_provenance import content_digest
from .system_clock import combined_clock
from .window_signals import WINDOW_NORMALIZATION, WINDOW_PARAMETERS, WINDOWS, generate_window, window_specification
from .windowing import multiply_signals


NAMES = {
    'signal_gain': 'Ajustar amplitud de una secuencia',
    'signal_sum': 'Sumar dos secuencias',
    'signal_product': 'Multiplicar secuencias punto a punto',
    'signal_convolution': 'Convolucionar secuencias',
    'signal_correlation': 'Correlacionar secuencias',
    'signal_window': 'Generar una ventana',
    'signal_taper': 'Aplicar una ventana',
    'spectral_filter': 'Filtrar en frecuencia por ventanas',
}
ARITIES = {**dict.fromkeys(NAMES, (2,)), 'signal_gain': (1,), 'signal_window': (0,)}
_WINDOW_KEYS = frozenset(key for _, key in WINDOWS)
_INDEX_MIN = -(1 << 63)
_INDEX_MAX = (1 << 63)-1


def _window_settings(options):
    window = options.get('window', 'hamming')
    if not isinstance(window, str) or window not in _WINDOW_KEYS:
        raise ValueError('Elegí una ventana disponible.')
    names = {'window', 'window_length', 'origin', 'symmetric'}
    settings = {}
    if window in WINDOW_PARAMETERS:
        name, label, default = WINDOW_PARAMETERS[window]
        names.add(name)
        settings[name] = real(options.get(name, default), label)
    if options.keys()-names:
        raise ValueError('Revisá los parámetros de la ventana elegida.')
    symmetric = options.get('symmetric', True)
    length = integer(options.get('window_length', 51), 'Longitud L')
    window_specification(window, length, symmetric=symmetric, **settings)
    origin = integer(options.get('origin', 0), 'Índice inicial', minimum=_INDEX_MIN, maximum=_INDEX_MAX-length+1)
    return {'window':window, 'window_length':length, 'origin':origin, 'symmetric':symmetric, **settings}


def _pair(value, label):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f'{label} requiere un par real e imaginario.')
    return [real(part, label) for part in value]


def parameters(operation, options):
    if operation=='spectral_filter':
        if options.keys()-{'window_length'}:raise ValueError('Indicá solamente la longitud de la ventana FFT.')
        from .experimental_signal import MAX_BLOCK_SAMPLES
        return {'window_length':integer(options.get('window_length',1024),'Longitud FFT',minimum=2,maximum=MAX_BLOCK_SAMPLES//2)}
    if operation == 'signal_window':
        return _window_settings(options)
    if operation == 'signal_taper':
        repeat = options.get('repeat', False)
        if options.keys()-{'repeat'} or type(repeat) is not bool:
            raise ValueError('Indicá si la ventana se repite.')
        return {'repeat':repeat}
    if operation == 'signal_gain':
        if options.keys() - {'factor', 'offset'}:
            raise ValueError('El ajuste de amplitud admite factor y desplazamiento.')
        return {'factor': _pair(options.get('factor', [1, 0]), 'Factor'),
                'offset': _pair(options.get('offset', [0, 0]), 'Desplazamiento')}
    if operation in ('signal_sum', 'signal_product'):
        if options:
            raise ValueError('La operación punto a punto se alinea por índice.')
        return {}
    mode = options.get('mode', 'linear')
    if mode not in ('linear', 'circular'):
        raise ValueError('Elegí una operación lineal o circular.')
    if operation == 'signal_convolution' and options.keys() <= {'mode'}:
        return {'mode': mode}
    if operation == 'signal_correlation' and options.keys() <= {'mode', 'normalization'}:
        scale = options.get('normalization', 'sum')
        if scale in ('sum', 'energy') or mode == 'circular' and scale == 'mean':
            return {'mode': mode, 'normalization': scale}
    raise ValueError('Revisá los parámetros y la normalización de la operación.')


def window_units(units):
    return units in (None, '1', 'arbitrary')


def accepts_source(operation, info, position, options=None):
    temporal = info['kind'] == 'signal' and info.get('domain') == 'discrete' and info.get('data_kind') == 'temporal'
    if operation=='spectral_filter' and position==1:
        return (info['kind']=='signal' and info.get('domain')=='frequency' and info.get('units')=='rad/muestra'
                and info.get('data_kind') in ('frequency_response','frequency_values'))
    if not temporal or operation != 'signal_taper' or position != 1:
        return temporal
    return info.get('units') == 'n' and window_units(info.get('comparison_traits', (None,))[0])


def _support(operation, options, first, second):
    left, right = first.get('origin'), second.get('origin')
    n, m = first['count'], second['count']
    known = left is not None and right is not None
    if operation == 'signal_sum':
        if not known:
            raise ValueError('La suma necesita los índices iniciales para reservar su intervalo. Guardá las dos secuencias y cargalas como entradas.')
        start = min(left, right)
        return start, max(left+n, right+m)-start
    if operation in ('signal_product', 'signal_taper'):
        return left, n
    if options['mode'] == 'circular':
        if operation == 'signal_correlation' and n != m:
            raise ValueError('La correlación circular requiere períodos de igual largo.')
        return 0, max(n, m)
    if not known:
        return None, n+m-1
    start = left+right if operation == 'signal_convolution' else left-right-m+1
    return start, n+m-1


def _output_clock(operation, options, first, second, start, count):
    modes = {'signal_sum': 'sum', 'signal_product': 'product', 'signal_taper': 'product', 'signal_convolution': 'convolution',
             'signal_correlation': 'periodic_correlation' if options.get('mode') == 'circular' else 'correlation'}
    left = SimpleNamespace(origin=first.get('origin', 0), metadata=dict(first.get('physical_clock') or {}))
    right = SimpleNamespace(origin=second.get('origin', 0), metadata=dict(second.get('physical_clock') or {}))
    if start is None or 'origin' not in first or 'origin' not in second:
        right.metadata.pop('time_start_s', None)
        if modes[operation] != 'product':
            left.metadata.pop('time_start_s', None)
    return combined_clock(left, right, start, count, mode=modes[operation])


def plan_step(operation, options, inputs):
    if operation == 'signal_window':
        count = options['window_length']
        output = dict(kind='signal', domain='discrete', data_kind='temporal', count=count, units='n',
                      origin=options['origin'], step=1, physical_clock={},
                      comparison_traits=(None, WINDOW_NORMALIZATION, None, None, None))
        return output, 8192+64*count, 0
    if not all(accepts_source(operation, entry, index) for index, entry in enumerate(inputs)):
        if operation=='spectral_filter':raise ValueError('Conectá muestras temporales discretas y H en rad/muestra.')
        if operation == 'signal_taper':
            raise ValueError('Conectá una secuencia temporal discreta y una ventana de coeficientes adimensionales.')
        raise ValueError('Conectá secuencias temporales discretas. Los coeficientes espectrales necesitan una inversa.')
    output = dict(inputs[0])
    output.pop('experimental_reference', None)
    if operation=='spectral_filter':
        from .spectral_filter_workflow import response_grid
        from .system_clock import input_period_clock,validate_period
        response=inputs[1];response_grid(response['count'],response['step'])
        clock=input_period_clock(validate_period(response.get('response_period_s')),output.get('physical_clock') or {},output['count'])
        output['physical_clock']={key:clock[key] for key in ('sample_rate_hz','time_start_s','irregular_time_grid') if key in clock}
        output['comparison_traits']=(output['comparison_traits'][0],None,None,None,None)
        return output,4096+64*output['count'],sum(4096+16*entry['count'] for entry in inputs)
    if len(inputs) == 1:
        output['comparison_traits'] = (output['comparison_traits'][0], None, None, None, None)
    else:
        first, second = inputs
        if operation in ('signal_sum', 'signal_product', 'signal_taper') and first['units'] != second['units']:
            raise ValueError('Las dos secuencias deben usar el mismo tipo de eje.')
        start, count = _support(operation, options, first, second)
        if start is not None and not -(1 << 63) <= start <= start+count-1 < (1 << 63):
            raise ValueError('El soporte resultante excede el rango de índices de 64 bits.')
        output.update(count=count, physical_clock=_output_clock(operation, options, first, second, start, count))
        output.pop('origin', None)
        if start is not None:
            output['origin'] = start
        if operation == 'signal_correlation' and options['mode'] == 'circular':
            output['units'] = 'retardo'
        unit = first['comparison_traits'][0] if operation == 'signal_taper' else None
        output['comparison_traits'] = (unit, options.get('normalization'), None, None, None)
    return output, 4096+64*output['count'], sum(4096+16*entry['count'] for entry in inputs)


def work_bytes(operation, options, inputs, output):
    if operation=='spectral_filter':return 160*(sum(entry['count'] for entry in inputs)+output['count']+options['window_length'])
    arrays = 14 if operation == 'signal_window' else 10
    return 16*arrays*(output['count']+sum(entry['count'] for entry in inputs))


def _gain(source, options):
    result = ops.scale_amplitude(source, complex(*options['factor']), offset=complex(*options['offset']))
    # Retain the ordinary sample clock and units. A new numeric operation
    # must not claim the input's verified transform or calibrated RF state.
    fields = ('sample_rate_hz', 'time_start_s', 'time_mapping', 'amplitude_units',
              'irregular_time_grid', 'observation_times_s', 'clock_is_nominal',
              'operation', 'amplitude', 'vertical_offset', 'input_expression')
    result.metadata = {field: result.metadata[field] for field in fields if field in result.metadata}
    return result


def _pair_result(operation, options, left, right):
    if operation=='spectral_filter':
        from .spectral_filter_workflow import finite
        return finite(left,right,options['window_length'])
    if operation == 'signal_sum':
        return ops.add_sequences(left, right)
    if operation == 'signal_product':
        return multiply_signals(left, right)
    if operation == 'signal_taper':
        result = multiply_signals(left, right, repeat_window=options['repeat'])
        result.name = 'Señal enventanada'
        result.metadata.update(operation='signal_taper', repeat=options['repeat'], window_length=len(right.values))
        if 'amplitude_units' in left.metadata:
            result.metadata['amplitude_units'] = left.metadata['amplitude_units']
        return result
    circular = options['mode'] == 'circular'
    if operation == 'signal_correlation':
        return ops.correlation(left, right, circular=circular, normalization=options['normalization'])
    return (ops.circular_convolution if circular else ops.linear_convolution)(left, right)


def run_step(project, operation, options, keys, context):
    inputs = [project.describe(key) for key in keys]
    output, _, _ = plan_step(operation, options, inputs)

    def calculate():
        if operation == 'signal_window':
            settings = dict(options)
            return generate_window(settings.pop('window'), settings.pop('window_length'), **settings)
        values = [project.get(key) for key in keys]
        return _gain(values[0], options) if len(values) == 1 else _pair_result(operation, options, *values)

    result = context.run(calculate, work_bytes=work_bytes(operation, options, inputs, output))
    checkpoint = context.checkpoint
    parents = tuple(dict.fromkeys(keys))
    proof = content_digest(result, checkpoint), tuple(project.record_digest(key, checkpoint) for key in parents), checkpoint
    return (project.add(result, operation=NAMES[operation], parents=parents, verification=proof),)
