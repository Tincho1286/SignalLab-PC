"""Presentation metadata for the existing workflow request schema."""

from dataclasses import dataclass
from math import pi

from .communications_experiment import ExperimentSpec
from .descriptive_statistics import PROJECTIONS
from .fixed_filter import STRUCTURE_LABELS
from .fixed_point import OVERFLOW_POLICIES
from .fourier_phase import DFT_REFERENCES
from .probability import FAMILIES
from .state_control import MAX_PLACEMENT_STATES
from .state_modes import MAX_PBH_STATES
from .state_simulation import MAX_INITIAL_VALUES
from .statistical_inference import FIT_FAMILIES
from .window_signals import WINDOW_PARAMETERS, WINDOWS


_LABELS = {
    'length': 'Longitud de la DFT N (puntos)', 'centered': 'Centrar el eje de frecuencia',
    'phase_reference': 'Referencia de fase', 'restore_origin': 'Restaurar índice inicial',
    'alignment': 'Alinear registros', 'start': 'Frecuencia angular inicial', 'stop': 'Frecuencia angular final',
    'count': 'Cantidad de puntos o muestras', 'kind': 'Tipo', 'taps': 'Longitud FIR (coeficientes)',
    'factor': 'Factor de amplitud', 'offset': 'Desplazamiento de amplitud',
    'symmetric': 'Malla simétrica', 'repeat': 'Repetir la ventana cada L muestras',
    'alpha': 'Fracción de coseno α', 'nw': 'Semiancho de banda × longitud NW',
    'attenuation_db': 'Atenuación de lóbulos (dB)',
    'f1_rad': 'Primer corte (rad/muestra)', 'f2_rad': 'Segundo corte (rad/muestra)', 'window': 'Ventana',
    'beta': 'β de Kaiser', 'sample_period_s': 'Período de muestreo (s)', 'mode': 'Modo',
    'design': 'Diseño de adaptación', 'method': 'Método', 'frequency_hz': 'Frecuencia (Hz)',
    'source_ohm': 'Resistencia de fuente (Ω)', 'load_ohm_pairs': 'Impedancia de carga (Ω)',
    'load_ohm': 'Impedancia de carga (Ω)', 'frequencies_hz': 'Rejilla de frecuencias (Hz)',
    'velocity_factor': 'Factor de velocidad', 'solution': 'Índice de solución (desde 0)',
    'renormalize_internal': 'Renormalizar las referencias internas', 'link': 'Presupuesto RF',
    'transmitted_dbm': 'Potencia transmitida (dBm)', 'carrier_hz': 'Portadora (Hz)',
    'bandwidth_hz': 'Ancho de banda (Hz)', 'flat_bandwidth_hz': 'Ancho de banda plana (Hz)',
    'max_relative_variation': 'Variación compleja relativa máxima', 'propagation': 'Propagación',
    'gain_db': 'Ganancia (dB)', 'loss_db': 'Pérdida (dB)', 'noise_figure_db': 'Figura de ruido (dB)',
    'shadow_std_db': 'Desviación de sombra (dB)', 'source_temperature_k': 'Temperatura de fuente (K)',
    'temperature_k': 'Temperatura física (K)', 'required_snr_db': 'SNR requerida (dB)',
    'tx_antenna_dbi': 'Ganancia de antena TX (dBi)', 'rx_antenna_dbi': 'Ganancia de antena RX (dBi)',
    'transmit_stages': 'Etapas de transmisión', 'receive_stages': 'Etapas de recepción',
    'distance_m': 'Distancia (m)', 'reference_distance_m': 'Distancia de referencia (m)',
    'reference_loss_db': 'Pérdida de referencia (dB)', 'exponent': 'Exponente de pérdida',
    'specification': 'Configuración del enlace', 'bit_count': 'Cantidad de bits', 'order': 'Orden',
    'symbol_rate_hz': 'Tasa de símbolos (símbolos/s)', 'constellation': 'Constelación', 'pulse': 'Pulso',
    'normalization': 'Normalización', 'labeling': 'Mapeo de bits', 'rotation_rad': 'Rotación (rad)',
    'samples_per_symbol': 'Muestras por símbolo', 'span_symbols': 'Duración del pulso (símbolos)',
    'rolloff': 'Factor de roll-off', 'eb_n0_db': 'Eb/N₀ (dB)', 'synchronization': 'Sincronización',
    'sample_offset': 'Desplazamiento (muestras)', 'phase_rad': 'Fase (rad)', 'pilot_symbols': 'Símbolos de piloto',
    'duty': 'Fracción del período en alto (0 a 1)', 'expression': 'Fórmula en t (segundos)',
    'search_first': 'Primera muestra de búsqueda', 'search_last': 'Última muestra de búsqueda',
    'minimum_score': 'Puntuación mínima', 'minimum_margin': 'Margen mínimo', 'allow_padding': 'Permitir relleno de bits',
    'channel_pipeline': 'Cadena de canal', 'stages': 'Etapas', 'reference': 'Referencia de ruido',
    'level_db': 'Nivel (dB)', 'domain': 'Dominio', 'symbol_energy': 'Energía de símbolo',
    'bits_per_symbol': 'Bits por símbolo', 'signal_power': 'Potencia de la señal', 'paths': 'Trayectorias',
    'delay_samples': 'Retardo (muestras)', 'gain_real': 'Parte real de la ganancia',
    'gain_imag': 'Parte imaginaria de la ganancia', 'normalize_power': 'Normalizar potencia',
    'average_power': 'Potencia media', 'k_linear': 'Factor K lineal', 'los_phase_rad': 'Fase de línea directa (rad)',
    'max_doppler_hz': 'Doppler máximo (Hz)', 'sfo_ppm': 'Error de reloj (ppm)', 'linewidth_hz': 'Ancho de línea (Hz)',
    'q_gain_db': 'Ganancia Q relativa a I (dB)', 'q_phase_rad': 'Error angular de Q (rad)', 'dc_i': 'DC en I',
    'dc_q': 'DC en Q', 'tones': 'Tonos', 'amplitude': 'Amplitud', 'center_hz': 'Frecuencia central (Hz)',
    'power': 'Potencia de interferencia', 'sir_db': 'SIR (dB)', 'sinr_db': 'SINR (dB)',
    'noise_snr_db': 'SNR del ruido (dB)', 'noise_seed': 'Semilla del ruido',
    'role': 'Registro para recuperar', 'resistance_ohm': 'Resistencia (Ω)', 'capacitance_f': 'Capacidad (F)',
    'period_s': 'Período de muestreo (s)', 'formats': 'Formatos IQ', 'input': 'Entrada', 'output': 'Salida',
    'coefficient': 'Coeficiente', 'state': 'Estado', 'product': 'Producto', 'accumulator': 'Acumulador',
    'integer_bits': 'Bits enteros', 'fractional_bits': 'Bits fraccionarios', 'signed': 'Con signo',
    'rounding': 'Redondeo', 'structure': 'Realización', 'overflow': 'Desborde', 'initial': 'Estado inicial',
    'tail': 'Ceros al final', 'keep_sections': 'Conservar secciones de segundo orden',
    'trace_states': 'Registrar traza de estados', 'operation': 'Método', 'poles': 'Polos objetivo',
    'q': 'Matriz Q', 'r': 'Matriz R', 'interpolation': 'Interpolación', 'separate': 'Separar componentes',
    'omega_rad': 'Frecuencias angulares', 'family': 'Familia', 'channel': 'Canal (desde 1)',
    'component': 'Componente', 'parameters': 'Parámetros', 'mean': 'Media', 'std': 'Desviación estándar',
    'seed': 'Semilla', 'origin': 'Índice inicial', 'rate_hz': 'Frecuencia de muestreo (Hz)',
    'amplitude_units': 'Unidad de amplitud', 'estimator': 'Estimador', 'trials': 'Ensayos por observación',
    'confidence': 'Nivel de confianza (entre 0 y 1)', 'iid': 'Observaciones independientes',
    'rate': 'Frecuencia de muestreo (Hz)', 'segment': 'Longitud del segmento (muestras)', 'overlap': 'Solape (muestras)',
    'remove_mean': 'Quitar la media', 'sidedness': 'Lateralidad', 'samples': 'Cantidad de muestras',
    'replicas': 'Réplicas', 'batch': 'Réplicas por bloque', 'metric': 'Estadístico', 'block_length': 'Longitud del bloque',
    'low': 'Extremo inferior', 'high': 'Extremo superior', 'probabilities': 'Probabilidades',
    'successes': 'Éxitos', 'population': 'Tamaño poblacional', 'draws': 'Extracciones', 'shape': 'Forma',
    'scale': 'Escala', 'ratio': 'Relación de amplitudes', 'log_mean': 'Media en escala logarítmica',
    'log_std': 'Desviación en escala logarítmica', 'df': 'Grados de libertad',
    'df_num': 'Grados de libertad del numerador', 'df_den': 'Grados de libertad del denominador', 'location': 'Ubicación',
}


def parameter_label(name):
    if name in _EXPERIMENTAL_LABELS:
        return _EXPERIMENTAL_LABELS[name]
    return _LABELS.get(name, name.replace('_', ' ').capitalize())


_EXPERIMENTAL_LABELS = {
    'experiment': 'Ajustes de B', 'frequency_reference': 'Referencia de frecuencia',
    'amplitude_reference': 'Referencia de amplitud', 'time_shift_s': 'Sumar al tiempo de B (s)',
    'clock_ppm': 'Corrección de la tasa de B (ppm)', 'frequency_shift_hz': 'Traslado adicional de B (Hz)',
    'sample_rate_hz': 'Tasa de muestreo (Hz)', 'first_index': 'Primer índice n₀', 'start_s': 'Tiempo de n₀ (s)',
    'representation': 'Representación', 'units': 'Unidad de amplitud',
    'first_sample': 'Desplazamiento inicial (muestras)', 'stop_sample': 'Desplazamiento final excluido',
    'end_frequency_hz': 'Frecuencia final (Hz)', 'exponential_rate_per_s': 'Tasa exponencial (1/s)',
    'gaussian_center_s': 'Centro de la envolvente (s)', 'gaussian_sigma_s': 'Desvío de la envolvente (s)',
    'pulse_start': 'Inicio del pulso (muestras)', 'pulse_width': 'Ancho de pulso (muestras)',
    'pulse_period': 'Período de pulsos (muestras)', 'phase_continuous': 'Conservar fase entre pulsos',
    'offset_hz': 'Frecuencia a trasladar (Hz)', 'up': 'Factor de expansión L', 'down': 'Factor de diezmado M',
    'phase': 'Fase del cambio de tasa (índice)', 'output_origin': 'Primer índice de salida',
    'flush': 'Incluir cola FIR', 'maximum_peaks': 'Máximo de picos', 'zero_component': 'Componente para cruces por cero',
    'target': 'Objetivo de normalización',
    'window_length': 'Longitud de ventana (muestras)', 'nfft': 'Puntos de FFT por ventana',
    'frame': 'Número de ventana (desde 1)', 'boundary': 'Tratamiento de extremos',
    'frequency_unit': 'Unidad de frecuencia', 'spectral_phase': 'Referencia de fase del espectro',
    'block_size': 'Muestras por bloque',
}


@dataclass(frozen=True)
class Choice:
    labels: dict
    default: str
    custom: bool = False


@dataclass(frozen=True)
class Optional:
    field: object
    omit: bool = False


@dataclass(frozen=True)
class Sequence:
    field: object
    initial: tuple = ()


@dataclass(frozen=True)
class ComplexGrid:
    mode: str
    initial: object
    dimension: int = 1


@dataclass(frozen=True)
class Variant:
    selector: str | None
    choices: Choice
    branches: dict


def choice(default, **labels):
    return Choice(labels, default)


def initial(spec):
    if isinstance(spec, Choice):
        return spec.default
    if isinstance(spec, Optional):
        return None
    if isinstance(spec, Sequence):
        return [initial(item) for item in spec.initial]
    if isinstance(spec, ComplexGrid):
        return spec.initial
    if isinstance(spec, Variant):
        selected = spec.choices.default
        values = initial(spec.branches[selected])
        return {spec.selector: selected, **values} if spec.selector is not None else values
    if isinstance(spec, dict):
        return {name: initial(field) for name, field in spec.items() if not isinstance(field, Optional) or not field.omit}
    return spec


def visible_parameter(name, spec):
    return name not in ('schema', 'external_input') and (name != 'operation' or spec != 'simulate')


def variant_selector(spec):
    return spec.selector or '$variant'


def parameter_help_keys(path):
    canonical = tuple(part for part in path if '=' not in part)
    return ('.'.join(path), '.'.join(canonical)) if canonical != path else ('.'.join(path),)


def parameter_names(spec, path=(), label='Parámetros de la etapa'):
    """Yield each configurable label and its location, including hidden variants."""
    if isinstance(spec, Variant):
        name = variant_selector(spec)
        yield (*path, name), parameter_label(name) if spec.selector else label
        for value, branch in spec.branches.items():
            yield from parameter_names(branch, (*path, f'{name}={value}'), label)
    elif isinstance(spec, dict):
        for name, field in spec.items():
            if visible_parameter(name, field):
                yield from parameter_names(field, (*path, name), parameter_label(name))
    elif isinstance(spec, Optional):
        if isinstance(spec.field, (dict, Variant)):
            yield path, label
        yield from parameter_names(spec.field, path, label)
    elif isinstance(spec, Sequence):
        yield path, label
        yield from parameter_names(spec.field, (*path, '[]'), 'Elemento de '+label)
    else:
        yield path, label


_PASS = choice('lowpass', lowpass='Pasabajos', highpass='Pasaaltos')
_BANDS = Choice({**_PASS.labels, 'bandpass': 'Pasabanda', 'bandstop': 'Rechazabanda'}, 'lowpass')
_WINDOW = Choice({key: label for label, key in WINDOWS}, 'hamming', custom=True)
_PSD_WINDOW = Choice({key: _WINDOW.labels[key] for key in ('boxcar', 'hann', 'hamming', 'blackman', 'kaiser')}, 'hann')
_PROJECTION = Choice(dict(zip(PROJECTIONS, ('Real', 'Imaginaria', 'Módulo', 'Fase'))), 'real')
_PAIR = ComplexGrid('scalar', [100., 0.])
_PROPAGATION = {
    'model': Optional(Variant('kind', choice('free_space', free_space='Espacio libre', log_distance='Log-distancia'),
                              {'free_space': {'distance_m': 1., 'carrier_hz': Optional(100e6)},
                               'log_distance': {'distance_m': 10., 'carrier_hz': Optional(100e6),
                                                'reference_distance_m': 1., 'exponent': 2.,
                                                'reference_loss_db': Optional(20.)}}), omit=True),
    'gain_db': -20., 'shadow_std_db': 0., 'seed': 2026,
}
_RF_STAGES = Sequence(Variant(None, choice('active', active='Ganancia y ruido', passive='Pérdida pasiva'), {
    'active': {'name': 'Amplificador', 'gain_db': 10., 'noise_figure_db': 1.},
    'passive': {'name': 'Atenuador', 'loss_db': 3., 'temperature_k': 290.},
}))
_RF_LINK = {
    'transmitted_dbm': -108., 'carrier_hz': 100e6, 'bandwidth_hz': 4000., 'propagation': _PROPAGATION,
    'tx_antenna_dbi': 0., 'rx_antenna_dbi': 0., 'transmit_stages': _RF_STAGES, 'receive_stages': _RF_STAGES,
    'source_temperature_k': 290., 'required_snr_db': 0.,
}

_CHANNELS = {
    'carrier': ('Portadora', dict(frequency_hz=0., phase_rad=0.)),
    'timing': ('Desfase de muestreo', dict(delay_samples=0., sfo_ppm=0.)),
    'phase_noise': ('Ruido de fase', dict(linewidth_hz=1., seed=2026)),
    'iq_imbalance': ('Desequilibrio I/Q', dict(q_gain_db=0., q_phase_rad=0., dc_i=0., dc_q=0.)),
    'awgn': ('Ruido blanco aditivo', dict(reference=choice('snr', snr='SNR', es_n0='Es/N₀', eb_n0='Eb/N₀'),
                                         level_db=10., seed=2026,
                                         domain=choice('complex', complex='Complejo', real='Real'),
                                         symbol_energy=Optional(1.), bits_per_symbol=Optional(1),
                                         signal_power=Optional(1.))),
    'multipath': ('Multitrayecto', dict(paths=Sequence(dict(delay_samples=0, gain_real=1., gain_imag=0.),
                                                        (dict(delay_samples=0, gain_real=1., gain_imag=0.),)),
                                        normalize_power=False)),
    'fading': ('Desvanecimiento', dict(paths=Sequence(dict(delay_samples=0, average_power=1., k_linear=0., los_phase_rad=0.),
                                                     (dict(delay_samples=0, average_power=1., k_linear=0., los_phase_rad=0.),)),
                                      seed=2026, max_doppler_hz=Optional(10.))),
    'propagation': ('Propagación', _PROPAGATION),
    'interference': ('Interferencia', dict(model=Variant('kind', choice('tones', tones='Tonal', band='Banda limitada'), {
        'tones': dict(tones=Sequence(dict(frequency_hz=100., amplitude=1., phase_rad=0.),
                                     (dict(frequency_hz=100., amplitude=1., phase_rad=0.),))),
        'band': dict(bandwidth_hz=100., center_hz=0., seed=2026),
    }), power=Optional(1.), sir_db=Optional(12.), noise_snr_db=Optional(20.), noise_seed=2026,
        sinr_db=Optional(10., omit=True))),
}
_CHANNEL = Variant('kind', Choice({name: label for name, (label, _) in _CHANNELS.items()}, 'carrier'),
                   {name: {'parameters': spec, 'external_input': None} for name, (_, spec) in _CHANNELS.items()})

_COMMUNICATIONS = ExperimentSpec(bit_count=128).document()
_COMMUNICATIONS.update(
    constellation={**_COMMUNICATIONS['constellation'], 'family': choice('psk', psk='PSK', qam='QAM'),
                   'labeling': choice('gray', gray='Gray', natural='Natural'),
                   'normalization': choice('unit_energy', unit_energy='Energía media unitaria', raw='Escala geométrica')},
    pulse={**_COMMUNICATIONS['pulse'], 'family': choice('rrc', rrc='RRC', rc='RC', rectangular='Rectangular'),
           'rolloff': Optional(.25),
           'normalization': choice('unit_energy', unit_energy='Energía unitaria', unit_peak='Pico unitario')},
    synchronization={**_COMMUNICATIONS['synchronization'],
                     'mode': choice('ideal', ideal='Ideal', assisted='Asistida', estimated='Estimada'),
                     'sample_offset': Optional(0), 'phase_rad': Optional(0.), 'search_last': Optional(0)},
    eb_n0_db=Optional(6.),
    channel_pipeline=Optional(dict(schema=1, seed=Optional(2026), stages=Sequence(_CHANNEL)), omit=True),
)
_IQ = dict(integer_bits=2, fractional_bits=14, signed=True,
           rounding=choice('nearest_even', nearest_even='Al par más cercano', nearest_up='Empates hacia arriba',
                           truncate='Truncar', floor='Hacia abajo', ceil='Hacia arriba', round='Al más cercano'))

_LAW_DEFAULTS = dict(mean=0., std=1., p=.5, trials=10, successes=3, population=10, draws=5, rate=1.,
                     low=0, high=1, probabilities=Sequence(.5, (.5, .5)), scale=1., shape=1., alpha=1., beta=1.,
                     ratio=1., log_mean=0., log_std=1., df=3., df_num=3., df_den=5., location=0.)
_LAW = {name: {'parameters': {key: _LAW_DEFAULTS[key] for key, _, _ in family.parameters}}
        for name, family in FAMILIES.items()}
_LAW['uniform'] = {'parameters': dict(low=0., high=1.)}
_FAMILIES = Choice({name: item.label for name, item in FAMILIES.items()}, 'normal')
_FIT = Choice({name: _FAMILIES.labels[name] for name in FIT_FAMILIES}, 'normal')
_FIR = dict(taps=63, f1_rad=pi / 4, window=_WINDOW, beta=8.6, sample_period_s=Optional(.001))
_PSD = dict(rate=Optional(32.), segment=256, beta=0., remove_mean=False,
            sidedness=Choice({'one-sided': 'Unilateral', 'two-sided': 'Bilateral'}, 'two-sided'))
_COMPARISON_GRID = dict(start=0., stop=pi, count=2001)
_COMPARISON_EXPERIMENT = dict(
    time_shift_s=0., clock_ppm=0., phase_rad=0., frequency_shift_hz=0., gain=1.,
    frequency_reference=choice('baseband', baseband='Banda base', center='Trasladar B al centro de A'),
    amplitude_reference=choice('native', native='Amplitud registrada', calibrated='Potencia calibrada'),
)
_GENERATOR_MODE = choice('tone', tone='Tono', exponential='Exponencial', multitone='Multitono',
                         chirp_linear='Chirp lineal', chirp_exponential='Chirp exponencial',
                         chirp_quadratic='Chirp cuadrático', gaussian='Pulso gaussiano',
                         pulse_train='Tren de pulsos', burst='Ráfaga', prbs='PRBS', mls='MLS')
_SAMPLE_GRID = dict(sample_rate_hz=8000., samples=1024, first_index=0, start_s=0.,
                    representation=choice('iq', iq='I/Q', real='Real'),
                    amplitude=1., units='arbitrary', center_hz=Optional(433e6))
_CARRIER = dict(frequency_hz=1000., phase_rad=0.)
_GENERATOR_SHAPE = dict(
    tone=_CARRIER, exponential={**_CARRIER, 'exponential_rate_per_s': -1.},
    multitone=dict(tones=Sequence(_CARRIER | {'amplitude': 1.}, (dict(frequency_hz=1000., phase_rad=0., amplitude=1.),))),
    **{kind: _CARRIER | {'end_frequency_hz': 2000.} for kind in ('chirp_linear', 'chirp_exponential', 'chirp_quadratic')},
    gaussian=_CARRIER | dict(gaussian_center_s=.064, gaussian_sigma_s=.01),
    pulse_train=_CARRIER | dict(pulse_start=0, pulse_width=8, pulse_period=16, phase_continuous=True),
    burst=_CARRIER | dict(pulse_start=0, pulse_width=32, phase_continuous=True),
    prbs=dict(order=7, seed=1, taps=Sequence(1)),
    mls=dict(order=7, seed=1),
)

_WAVELET_FIELDS = dict(wavelet=choice('db4', db4='Daubechies 4', haar='Haar', db2='Daubechies 2',
                                       sym4='Symlet 4', coif1='Coiflet 1'),
                       extension=choice('symmetric', symmetric='Simétrica', periodization='Periódica',
                                        zero='Ceros', reflect='Reflexión'), level=Optional(3), detail=1)

_STFT_FIELDS = dict(window_length=Optional(32), overlap=Optional(16), nfft=Optional(128),
                    window=choice('hann', hann='Hann', hamming='Hamming', boxcar='Rectangular',
                                  blackman='Blackman', bartlett='Bartlett', kaiser='Kaiser'), beta=5.,
                    boundary=choice('centered', centered='Completar ambos extremos', tail='Completar el final'))
_STFT_FRAME = dict(frame=1, frequency_unit=choice('angular', angular='Frecuencia angular', hz='Hz'))
_SEQUENCE_MODES = choice('linear', linear='Lineal', circular='Circular')

FIELDS = {
    'stream_generate': Variant('kind', choice('tone', tone='Senoide', square='Cuadrada', noise='Ruido gaussiano', expression='Fórmula en t'), {
        'tone': dict(sample_rate_hz=48000., representation=choice('real', real='Real', iq='I/Q'),
                     amplitude=1., frequency_hz=1000., phase_rad=0.),
        'square': dict(sample_rate_hz=48000., amplitude=1., frequency_hz=1000., phase_rad=0., duty=.5),
        'noise': dict(sample_rate_hz=48000., representation=choice('real', real='Real', iq='I/Q'),
                      amplitude=1., seed=Optional(1)),
        'expression': dict(sample_rate_hz=48000., representation=choice('real', real='Real', iq='I/Q'),
                           amplitude=1., expression='cos(2*pi*1000*t)'),
    }),
    'scope_time': {},
    'scope_frequency': dict(length=1024),
    'scope_iq': {},
    'dft': dict(length=Optional(1024), centered=True, phase_reference=Choice(DFT_REFERENCES, 'sample_indices')),
    'idft': dict(restore_origin=True),
    'compare': Variant('alignment', choice('index', index='Por índice', physical='Por reloj físico', experimental='Modelo–experimento'),
                       {'index': _COMPARISON_GRID, 'physical': _COMPARISON_GRID,
                        'experimental': dict(experiment=_COMPARISON_EXPERIMENT)}),
    'design_fir': Variant('kind', _BANDS, {
        kind: ({**_FIR, 'f2_rad': pi / 2} if kind in ('bandpass', 'bandstop') else _FIR)
        for kind in _BANDS.labels
    }),
    'apply_fir': dict(mode=choice('same', same='Longitud de entrada', full='Convolución completa',
                                 valid='Solo solapamiento completo')),
    'measure': {},
    'signal_gain': dict(factor=ComplexGrid('scalar', [1., 0.]), offset=ComplexGrid('scalar', [0., 0.])),
    'signal_sum': {},
    'signal_product': {},
    'signal_window': Variant('window', Choice(_WINDOW.labels, _WINDOW.default), {
        window: dict(window_length=51, origin=0, symmetric=True, **(
            {WINDOW_PARAMETERS[window][0]: WINDOW_PARAMETERS[window][2]} if window in WINDOW_PARAMETERS else {}
        )) for window in _WINDOW.labels
    }),
    'signal_taper': dict(repeat=False),
    'spectral_filter': dict(window_length=1024),
    'signal_convolution': dict(mode=_SEQUENCE_MODES),
    'signal_correlation': Variant('mode', _SEQUENCE_MODES, {
        'linear': dict(normalization=choice('sum', sum='Suma', energy='Coeficiente energético')),
        'circular': dict(normalization=choice('sum', sum='Suma', energy='Coeficiente energético', mean='Promedio por período')),
    }),
    'exp_generate': Variant('kind', _GENERATOR_MODE, {
        kind: {**_SAMPLE_GRID, **shape} for kind, shape in _GENERATOR_SHAPE.items()
    }),
    'exp_interval': dict(first_sample=0, stop_sample=Optional(1024)),
    'exp_convert': dict(mode=choice('ddc', ddc='DDC · Mezclar y cambiar tasa', duc='DUC · Cambiar tasa y mezclar'),
                        offset_hz=0., up=1, down=2, phase=0, phase_rad=0., output_origin=0, flush=False),
    'exp_measure': dict(maximum_peaks=20, zero_component=Optional(choice('real', real='Real', imag='Imaginaria'))),
    'exp_normalize': dict(mode=choice('peak', peak='Pico', energy='Energía', power='Potencia media'), target=1.),
    'exp_wavelet': Variant('mode', choice('reconstruct', reconstruct='Reconstruir', denoise='Reducir ruido'), {
        'reconstruct': dict(_WAVELET_FIELDS, selection=choice('all', all='Todas las bandas',
                                                            approximation='Solo aproximación', detail='Solo un detalle')),
        'denoise': dict(_WAVELET_FIELDS, selection=choice('all', all='Todos los detalles', detail='Solo un detalle'),
                        threshold_mode=choice('soft', soft='Suave', hard='Duro'), threshold=Optional(1.)),
    }),
    'exp_stft': Variant('mode', choice('reconstruct', reconstruct='Reconstruir', frame='Espectro de una ventana',
                                      density='Densidad de una ventana'), {
        'reconstruct': dict(_STFT_FIELDS),
        'frame': dict(_STFT_FIELDS, **_STFT_FRAME, spectral_phase=Choice({'global':'Origen del registro', 'local':'Inicio de ventana'}, 'global')),
        'density': dict(_STFT_FIELDS, **_STFT_FRAME),
    }),
    'exp_filter': dict(block_size=8192),
    'rf_match': dict(design=dict(method=choice('quarter_wave', quarter_wave='Cuarto de onda', l='Red L', stub='Stub'),
                                 frequency_hz=100e6, source_ohm=50., load_ohm_pairs=_PAIR,
                                 frequencies_hz=Sequence(100e6, (99998000., 100e6, 100002000.)),
                                 velocity_factor=1., stub=choice('open', open='Abierto', short='En corto')), solution=0),
    'rf_cascade': dict(renormalize_internal=False),
    'rf_flat_link': dict(link=_RF_LINK, source_ohm=50., load_ohm=_PAIR, flat_bandwidth_hz=4000.,
                         max_relative_variation=.01),
    'communications_link': dict(specification=_COMMUNICATIONS),
    'communications_from_rf': dict(specification={**_COMMUNICATIONS, 'symbol_rate_hz': 2000.}),
    'communications_compare': {},
    'communications_signal': dict(role=choice('observed', observed='Observada por el receptor', symbols='Símbolos',
                                              pilot='Piloto', upsampled='Sobremuestreada', tx='Transmitida',
                                              matched='Tras el filtro adaptado', channel_output='Salida del canal',
                                              awgn='Ruido aditivo')),
    'design_rc': dict(kind=_PASS, resistance_ohm=1000., capacitance_f=.001, stages=1),
    'discretize_bilinear': dict(period_s=.001),
    'fixed_realize': dict(formats={**dict.fromkeys(('input', 'coefficient', 'state', 'output'), _IQ),
                                   'product': Optional(_IQ), 'accumulator': Optional(_IQ)},
                          structure=Choice(STRUCTURE_LABELS, 'transposed_ii'),
                          overflow=Choice(dict(zip(OVERFLOW_POLICIES, ('Saturar', 'Envolver', 'Detener'))), 'saturate'),
                          initial=Sequence('0'), tail=0, keep_sections=True, trace_states=False),
    'fixed_signal': dict(role=choice('output', output='Salida cuantizada', reference='Referencia de coma flotante',
                                     storage_reference='Referencia con coeficientes cuantizados')),
    'state_from_transfer': dict(period_s=Optional(.001, omit=True)),
    'state_feedback': Variant('operation', choice('place', place='Asignar polos', lqr='Diseñar regulador LQR'), {
        'place': dict(schema=1, poles=ComplexGrid('vector', [[-2., 0.]], MAX_PLACEMENT_STATES)),
        'lqr': dict(schema=1, q=ComplexGrid('matrix', [[[1., 0.]]], MAX_PBH_STATES),
                    r=ComplexGrid('matrix', [[[1., 0.]]], MAX_PBH_STATES)),
    }),
    'state_feedback_model': {},
    'state_simulate': dict(schema=1, operation='simulate', initial=ComplexGrid('vector', [], MAX_INITIAL_VALUES),
                           interpolation=choice('hold', hold='Retención constante', linear='Lineal'), separate=False),
    'state_trajectory': dict(component=0, family=choice('outputs', outputs='Salidas', inputs='Entradas', states='Estados'),
                             channel=1),
    'state_actuator_sensitivity': dict(omega_rad=Sequence(1., (0., .25, 1., 2., 8.))),
    'random_iid': Variant('family', _FAMILIES, {
        name: {**branch, 'count': 512, 'seed': 2026, 'origin': 0, 'rate_hz': Optional(32.),
               'amplitude_units': Optional('V')} for name, branch in _LAW.items()
    }),
    'stat_fit': dict(family=_FIT, estimator=choice('ml', ml='Máxima verosimilitud', moments='Método de momentos'),
                     component=_PROJECTION, iid=False, confidence=Optional(.95), trials=Optional(10)),
    'psd': Variant('method', choice('welch', welch='Welch', bartlett='Bartlett', periodogram='Periodograma'), {
        'welch': {**_PSD, 'overlap': 128, 'window': _PSD_WINDOW},
        'bartlett': {key: value for key, value in _PSD.items() if key != 'beta'},
        'periodogram': {**_PSD, 'window': Choice(_PSD_WINDOW.labels, 'boxcar')},
    }),
    'monte_carlo_fir': dict(seed=2026, samples=128, replicas=128, batch=16, confidence=.95,
                           metric=choice('variance', variance='Varianza', mean='Media')),
    'bootstrap_uncertainty': dict(seed=2026, block_length=2, replicas=1000, confidence=.95, iid=False,
                                  metric=choice('mean', mean='Media', variance='Varianza', probability='Probabilidad'),
                                  low=Optional(0.), high=Optional(1.)),
}
