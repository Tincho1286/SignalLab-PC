"""Connect existing discrete signal operations to the project workflow engine."""

from types import SimpleNamespace

from . import operations as ops
from .communications_data import real
from .operation_provenance import content_digest
from .system_clock import combined_clock
from .windowing import multiply_signals


NAMES = {
    'signal_gain': 'Ajustar amplitud de una secuencia',
    'signal_sum': 'Sumar dos secuencias',
    'signal_product': 'Multiplicar secuencias punto a punto',
    'signal_convolution': 'Convolucionar secuencias',
    'signal_correlation': 'Correlacionar secuencias',
}
ARITIES = {key: (1,) if key == 'signal_gain' else (2,) for key in NAMES}


def _pair(value, label):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f'{label} requiere un par real e imaginario.')
    return [real(part, label) for part in value]


def parameters(operation, options):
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


def accepts_source(operation, info, position, options=None):
    return info['kind'] == 'signal' and info.get('domain') == 'discrete' and info.get('data_kind') == 'temporal'


def _support(operation, options, first, second):
    left, right = first.get('origin'), second.get('origin')
    n, m = first['count'], second['count']
    known = left is not None and right is not None
    if operation == 'signal_sum':
        if not known:
            raise ValueError('La suma necesita los índices iniciales para reservar su intervalo. Guardá las dos secuencias y cargalas como entradas.')
        start = min(left, right)
        return start, max(left+n, right+m)-start
    if operation == 'signal_product':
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
    modes = {'signal_sum': 'sum', 'signal_product': 'product', 'signal_convolution': 'convolution',
             'signal_correlation': 'periodic_correlation' if options.get('mode') == 'circular' else 'correlation'}
    left = SimpleNamespace(origin=first.get('origin', 0), metadata=dict(first.get('physical_clock') or {}))
    right = SimpleNamespace(origin=second.get('origin', 0), metadata=dict(second.get('physical_clock') or {}))
    if start is None or 'origin' not in first or 'origin' not in second:
        right.metadata.pop('time_start_s', None)
        if operation != 'signal_product':
            left.metadata.pop('time_start_s', None)
    return combined_clock(left, right, start, count, mode=modes[operation])


def plan_step(operation, options, inputs):
    if not all(accepts_source(operation, entry, index) for index, entry in enumerate(inputs)):
        raise ValueError('Conectá secuencias temporales discretas. Los coeficientes espectrales necesitan una inversa.')
    output = dict(inputs[0])
    output.pop('experimental_reference', None)
    if len(inputs) == 1:
        output['comparison_traits'] = (output['comparison_traits'][0], None, None, None, None)
    else:
        first, second = inputs
        if operation in ('signal_sum', 'signal_product') and first['units'] != second['units']:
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
        output['comparison_traits'] = (None, options.get('normalization'), None, None, None)
    return output, 4096+64*output['count'], sum(4096+16*entry['count'] for entry in inputs)


def work_bytes(operation, options, inputs, output):
    return 160*(output['count']+sum(entry['count'] for entry in inputs))


def _gain(source, options):
    result = ops.scale_amplitude(source, complex(*options['factor']), offset=complex(*options['offset']))
    # Retain the ordinary sample clock and units. A new numeric operation
    # must not claim the input's verified transform or calibrated RF state.
    fields = ('sample_rate_hz', 'time_start_s', 'time_mapping', 'amplitude_units',
              'operation', 'amplitude', 'vertical_offset', 'input_expression')
    result.metadata = {field: result.metadata[field] for field in fields if field in result.metadata}
    return result


def _pair_result(operation, options, left, right):
    if operation == 'signal_sum':
        return ops.add_sequences(left, right)
    if operation == 'signal_product':
        return multiply_signals(left, right)
    circular = options['mode'] == 'circular'
    if operation == 'signal_correlation':
        return ops.correlation(left, right, circular=circular, normalization=options['normalization'])
    return (ops.circular_convolution if circular else ops.linear_convolution)(left, right)


def run_step(project, operation, options, keys, context):
    inputs = [project.describe(key) for key in keys]
    output, _, _ = plan_step(operation, options, inputs)

    def calculate():
        values = [project.get(key) for key in keys]
        return _gain(values[0], options) if len(values) == 1 else _pair_result(operation, options, *values)

    result = context.run(calculate, work_bytes=work_bytes(operation, options, inputs, output))
    checkpoint = context.checkpoint
    parents = tuple(dict.fromkeys(keys))
    proof = content_digest(result, checkpoint), tuple(project.record_digest(key, checkpoint) for key in parents), checkpoint
    return (project.add(result, operation=NAMES[operation], parents=parents, verification=proof),)
