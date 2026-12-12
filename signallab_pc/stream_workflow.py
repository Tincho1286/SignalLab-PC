"""Workflow contracts for continuous sources and terminal monitors."""

from .stream_generation import ContinuousGenerator


MONITOR_VIEWS = {'scope_time': 'time', 'scope_frequency': 'fft', 'scope_iq': 'iq'}
NAMES = {'stream_generate': 'Generar señal en vivo', 'scope_time': 'Visor temporal',
         'scope_frequency': 'Visor de espectro', 'scope_iq': 'Visor de constelación I/Q'}
ARITIES = {name: (0,) if name == 'stream_generate' else (1,) for name in NAMES}


def parameters(operation, options):
    if operation == 'stream_generate':
        kind = options.get('kind', 'tone')
        common = {'kind', 'sample_rate_hz', 'representation', 'amplitude'}
        specific = {'tone': {'frequency_hz', 'phase_rad'}, 'square': {'frequency_hz', 'phase_rad', 'duty'},
                    'noise': {'seed'}, 'expression': {'expression'}}
        if not isinstance(kind, str) or kind not in specific or options.keys() - (common | specific[kind]):
            raise ValueError('Los parámetros no corresponden al generador seleccionado.')
        defaults = {'frequency_hz': 1000., 'phase_rad': 0., 'duty': .5, 'seed': None,
                    'expression': 'cos(2*pi*1000*t)'}
        result = dict(kind=kind, sample_rate_hz=48_000., representation='real', amplitude=1.)
        result.update((key, defaults[key]) for key in specific[kind])
        result.update(options)
        ContinuousGenerator(**result)
        return result
    if operation == 'scope_frequency':
        length = options.get('length', 1024)
        if options.keys()-{'length'} or type(length) is not int or not 2 <= length <= 65_536:
            raise ValueError('Indicá entre 2 y 65.536 muestras para la FFT del visor.')
        return {'length': length}
    if options:
        raise ValueError('El visor usa la salida del bloque conectado.')
    return {}


def accepts_source(operation, info, position, options):
    return (operation in MONITOR_VIEWS and position == 0 and info.get('kind') == 'signal'
            and info.get('domain') == 'discrete'
            and info.get('data_kind') == 'temporal')


def plan_step(operation, options, inputs):
    if operation == 'stream_generate':
        raise ValueError('El generador es continuo. Iniciá el flujo en vivo para recibir sus muestras.')
    source = inputs[0]
    if not accepts_source(operation, source, 0, options):
        raise ValueError('El visor requiere una secuencia temporal discreta.')
    count = source['count']
    return dict(source), 4096+64*count, 4096+16*count


def run_step(project, operation, options, keys, context):
    context.checkpoint()
    value = project.get(keys[0])
    return (project.add(value, title=NAMES[operation]+' · '+value.name,
                        operation=NAMES[operation], parents=keys),)
