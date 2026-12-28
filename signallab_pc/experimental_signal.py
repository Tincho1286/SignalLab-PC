"""Clocked experimental records and bounded sample blocks, independent of Qt.

The finite representation remains :class:`Signal`. A block is a transport
envelope, not a second scientific record type. Unknown physical sample losses
are never represented as zeros or as an inferred number of missing samples.
"""

from dataclasses import asdict, dataclass
from datetime import datetime
import json
import math
from numbers import Number
from typing import Literal

import numpy as np

from .execution import ExecutionContext
from .model import Signal
from .resources import ResourceLimitError
from .signal_semantics import require_temporal
from .system_clock import validate_clock_resolution


MAX_BLOCK_SAMPLES = 262_144
MAX_METADATA_BYTES = 64 * 1024
MIN_INDEX = -(2**63)
MAX_INDEX = 2**63 - 1
DISCONTINUITIES = ('continuous', 'gap', 'restart')


def _finite(value, label, *, positive=False):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError(f'{label} debe ser un número real.')
    try:
        result = float(value)
    except OverflowError as error:
        raise ValueError(f'{label} excede el rango numérico.') from error
    if not math.isfinite(result) or positive and result <= 0:
        raise ValueError(f'{label} debe ser finito' + (' y positivo.' if positive else '.'))
    return result


def _index(value, label='El índice'):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)) or not MIN_INDEX <= value <= MAX_INDEX:
        raise ValueError(f'{label} debe ser un entero de 64 bits.')
    return int(value)


def _text(value, label, *, empty=False):
    if not isinstance(value, str) or (not empty and not value.strip()) or len(value) > 2048:
        raise ValueError(f'{label} debe ser texto de longitud válida.')
    return value


def _json_document(value):
    if not isinstance(value, dict):
        raise ValueError('Se esperaba un objeto JSON de configuración.')
    try:
        raw = json.dumps(value, allow_nan=False, sort_keys=True, separators=(',', ':'))
    except (TypeError, ValueError, RecursionError) as error:
        raise ValueError('La configuración debe ser JSON finito y acotado.') from error
    if len(raw.encode('utf-8')) > MAX_METADATA_BYTES:
        raise ResourceLimitError('Los metadatos experimentales exceden el límite por bloque.')
    return raw


@dataclass(frozen=True, slots=True)
class ExperimentalClock:
    sample_rate_hz: float
    anchor_index: int = 0
    anchor_time_s: float | None = None
    source: Literal['synthetic', 'hardware', 'host', 'recorded', 'unknown'] = 'unknown'
    uncertainty_s: float | None = None
    timestamp_utc: str | None = None

    def __post_init__(self):
        object.__setattr__(self, 'sample_rate_hz', _finite(self.sample_rate_hz, 'Fs', positive=True))
        object.__setattr__(self, 'anchor_index', _index(self.anchor_index))
        if self.source not in ('synthetic', 'hardware', 'host', 'recorded', 'unknown'):
            raise ValueError('Origen del reloj desconocido.')
        if self.anchor_time_s is not None:
            object.__setattr__(self, 'anchor_time_s', _finite(self.anchor_time_s, 'Tiempo de referencia'))
        if self.uncertainty_s is not None:
            uncertainty = _finite(self.uncertainty_s, 'Incertidumbre temporal')
            if uncertainty < 0:
                raise ValueError('La incertidumbre temporal no puede ser negativa.')
            object.__setattr__(self, 'uncertainty_s', uncertainty)
        if self.timestamp_utc is not None:
            try:
                stamp = datetime.fromisoformat(_text(self.timestamp_utc, 'Marca UTC'))
            except ValueError as error:
                raise ValueError('Se requiere una marca temporal ISO 8601 con zona horaria.') from error
            if stamp.utcoffset() is None:
                raise ValueError('La marca temporal debe incluir la zona horaria.')

    def time_at(self, index):
        index = _index(index)
        if self.anchor_time_s is None:
            return None
        result = self.anchor_time_s + (index - self.anchor_index) / self.sample_rate_hz
        if not math.isfinite(result):
            raise ValueError('El reloj no representa este índice.')
        return result

    def validate(self, start, count):
        start = _index(start)
        if type(count) is not int or count < 1:
            raise ValueError('La cantidad de muestras debe ser entera y positiva.')
        _index(start + count - 1, 'El último índice')
        time = self.time_at(start)
        if time is not None:
            validate_clock_resolution(time, self.sample_rate_hz, count)
        return time


@dataclass(frozen=True, slots=True)
class ExperimentalContext:
    clock: ExperimentalClock
    representation: Literal['real', 'iq'] = 'iq'
    center_hz: float | None = None
    bandwidth_hz: float | None = None
    amplitude_units: str = 'arbitrary'
    sample_format: str = 'cf64_le'
    scale: float = 1.0
    gain_db: float | None = None
    full_scale: float | None = None
    calibrated_watts_per_unit2: float | None = None
    device: str = 'synthetic'
    index_basis: Literal['sample_clock', 'observed'] = 'sample_clock'
    configuration_json: str = '{}'

    def __post_init__(self):
        if not isinstance(self.clock, ExperimentalClock):
            raise ValueError('Se requiere un contrato de reloj experimental.')
        if self.representation not in ('real', 'iq') or self.index_basis not in ('sample_clock', 'observed'):
            raise ValueError('Representación o base de índice experimental inválida.')
        for name in ('amplitude_units', 'sample_format', 'device'):
            _text(getattr(self, name), name)
        for name in ('center_hz', 'bandwidth_hz', 'gain_db', 'full_scale', 'calibrated_watts_per_unit2'):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _finite(value, name, positive=name in ('bandwidth_hz', 'full_scale', 'calibrated_watts_per_unit2')))
        object.__setattr__(self, 'scale', _finite(self.scale, 'Escala de conversión', positive=True))
        if not isinstance(self.configuration_json, str) or len(self.configuration_json) > MAX_METADATA_BYTES:
            raise ValueError('La configuración debe ser JSON de longitud acotada.')
        try:
            configuration = json.loads(self.configuration_json)
        except (ValueError, RecursionError) as error:
            raise ValueError('Configuración JSON inválida.') from error
        object.__setattr__(self, 'configuration_json', _json_document(configuration))

    @property
    def configuration(self):
        return json.loads(self.configuration_json)

    @property
    def nyquist_interval_hz(self):
        rate = self.clock.sample_rate_hz
        return (-rate / 2, rate / 2)

    def document(self):
        result = asdict(self)
        result['configuration'] = json.loads(result.pop('configuration_json'))
        result['schema'] = 1
        return result

    def signal_metadata(self, index, discontinuity='continuous', lost_before=0):
        details = {'experimental': self.document(), 'sample_rate_hz': self.clock.sample_rate_hz,
                   'amplitude_units': self.amplitude_units, 'discontinuity': discontinuity, 'lost_before': lost_before}
        if self.representation == 'iq':
            details['communications_representation'] = 'complex_baseband'
            if self.center_hz is not None:
                details['center_frequency_hz'] = self.center_hz
        start = self.clock.time_at(index)
        if start is not None:
            details['time_start_s'] = start
        return details

    @classmethod
    def from_document(cls, document):
        if not isinstance(document, dict) or type(document.get('schema')) is not int or document['schema'] != 1:
            raise ValueError('Versión del contrato experimental desconocida.')
        args = dict(document)
        args.pop('schema')
        try:
            return cls(clock=ExperimentalClock(**args.pop('clock')), configuration_json=_json_document(args.pop('configuration')), **args)
        except (KeyError, TypeError) as error:
            raise ValueError('Contrato experimental incompleto o inválido.') from error


@dataclass(frozen=True, slots=True)
class SampleBlock:
    values: np.ndarray
    first_index: int
    context: ExperimentalContext
    discontinuity: Literal['continuous', 'gap', 'restart'] = 'continuous'
    lost_before: int | None = 0

    def __post_init__(self):
        if not isinstance(self.context, ExperimentalContext):
            raise ValueError('Se requiere contexto experimental.')
        object.__setattr__(self, 'first_index', _index(self.first_index))
        if not isinstance(self.values, (np.ndarray, list, tuple)) or isinstance(self.values, np.ndarray) and self.values.ndim == 0 or not 1 <= len(self.values) <= MAX_BLOCK_SAMPLES:
            raise ResourceLimitError(f'Cada bloque debe contener entre 1 y {MAX_BLOCK_SAMPLES} muestras.')
        if isinstance(self.values, (list, tuple)) and any(not isinstance(value, Number) or isinstance(value, (bool, np.bool_)) for value in self.values):
            raise ValueError('El bloque requiere muestras escalares numéricas.')
        values = np.asarray(self.values)
        if values.ndim != 1 or values.dtype.kind not in 'iufc':
            raise ValueError('El bloque requiere un vector de muestras numéricas finitas.')
        if self.context.representation == 'real' and np.iscomplexobj(values):
            if np.any(values.imag != 0):
                raise ValueError('Un flujo real no admite componente Q.')
            values = values.real
        dtype = np.float64 if self.context.representation == 'real' else np.complex128
        from .communications_data import immutable_array
        values = immutable_array(values,dtype)
        if not np.isfinite(values).all():
            raise ValueError('El bloque requiere muestras finitas en el formato interno.')
        if self.discontinuity not in DISCONTINUITIES:
            raise ValueError('Discontinuidad experimental desconocida.')
        lost = self.lost_before
        if lost is not None and (type(lost) is not int or lost < 0 or lost > MAX_INDEX):
            raise ValueError('La pérdida debe ser una cantidad no negativa o desconocida.')
        if self.discontinuity == 'continuous' and lost != 0 or self.discontinuity == 'gap' and lost == 0:
            raise ValueError('La pérdida y la marca de discontinuidad no coinciden.')
        if lost is None and self.context.index_basis != 'observed':
            raise ValueError('Una pérdida desconocida requiere índices observados, no un reloj absoluto supuesto.')
        if lost is None and self.context.clock.anchor_time_s is not None and (self.discontinuity != 'restart' or self.context.clock.anchor_index != self.first_index):
            raise ValueError('La pérdida desconocida requiere descartar el anclaje temporal o registrar uno nuevo.')
        self.context.clock.validate(self.first_index, len(values))
        object.__setattr__(self, 'values', values)

    @property
    def next_index(self):
        return self.first_index + len(self.values)

    def to_signal(self, name='x', *, metadata=None):
        """The existing finite Signal contract is the exchange boundary."""
        details = {k: v for k, v in (metadata or {}).items() if k not in ('time_start_s', 'center_frequency_hz', 'communications_representation')}
        details.update(self.context.signal_metadata(self.first_index, self.discontinuity, self.lost_before))
        return Signal(self.values, self.first_index, name=name, metadata=details)

    @classmethod
    def from_signal(cls, source, *, context=None, start=0, stop=None):
        from .distributions import regular_only
        from .system_clock import require_uniform_grid
        require_temporal(source)
        require_uniform_grid(source.metadata)
        regular_only(source, 'El registro experimental')
        if source.domain != 'discrete' or source.step != 1 or source.metadata.get('distribution'):
            raise ValueError('Se necesita un registro discreto regular.')
        if type(start) is not int or stop is not None and type(stop) is not int:
            raise ValueError('El intervalo debe expresarse en índices enteros relativos al registro.')
        stop = len(source.values) if stop is None else stop
        if not 0 <= start < stop <= len(source.values):
            raise ValueError('El intervalo no está contenido en el registro.')
        if context is None:
            if 'experimental' in source.metadata:
                context = ExperimentalContext.from_document(source.metadata['experimental'])
            else:
                rate = source.metadata.get('sample_rate_hz')
                context = ExperimentalContext(ExperimentalClock(rate, source.origin, source.metadata.get('time_start_s'), 'recorded'),
                                              center_hz=source.metadata.get('center_frequency_hz'),
                                              amplitude_units=source.metadata.get('amplitude_units', 'arbitrary'))
        if not isinstance(context, ExperimentalContext):
            raise ValueError('Se requiere contexto experimental.')
        if source.metadata.get('sample_rate_hz') is not None and context.clock.sample_rate_hz != source.metadata['sample_rate_hz']:
            raise ValueError('El reloj experimental no coincide con Fs del registro.')
        if 'time_start_s' in source.metadata:
            expected = context.clock.time_at(source.origin)
            actual = _finite(source.metadata['time_start_s'], 'Tiempo de origen')
            if expected is None or not math.isclose(expected, actual, rel_tol=0, abs_tol=min(.25/context.clock.sample_rate_hz, max(math.ulp(actual), math.ulp(expected))*2)):
                raise ValueError('El reloj experimental no coincide con el origen temporal del registro.')
        if source.metadata.get('center_frequency_hz') is not None and source.metadata['center_frequency_hz'] != context.center_hz:
            raise ValueError('La frecuencia central experimental no coincide con la del registro.')
        if source.metadata.get('amplitude_units') is not None and source.metadata['amplitude_units'] != context.amplitude_units:
            raise ValueError('Las unidades de amplitud del registro y del contexto experimental deben coincidir.')
        return cls(source.values[start:stop], source.origin + start, context,
                   source.metadata.get('discontinuity', 'continuous') if not start else 'continuous',
                   source.metadata.get('lost_before', 0) if not start else 0)


def concatenate_blocks(blocks, *, name='x', context=None, max_samples=4_194_304):
    """Finite contiguous capture; gaps and empty captures are explicit errors."""
    ctx = context or ExecutionContext()
    if type(max_samples) is not int or not 1 <= max_samples <= 16_777_216:
        raise ValueError('Límite de captura finita inválido.')
    from .experimental_stream import StreamContinuity
    continuity = StreamContinuity()
    pieces = []
    first = None
    with ctx.reserve(max_samples * 64):
        for block in blocks:
            ctx.checkpoint()
            if first is None:
                first = block
            elif block.discontinuity != 'continuous' or block.context != first.context:
                raise ValueError('La captura tiene discontinuidades o cambios de reloj; guardá segmentos separados.')
            continuity.accept(block)
            if continuity.received_samples > max_samples:
                raise ResourceLimitError('La captura excede el límite finito admitido.')
            pieces.append(block.values)
        if first is None:
            raise ValueError('No se recibieron muestras.')
        data = np.concatenate(pieces)
        first.context.clock.validate(first.first_index, len(data))
        details = first.context.signal_metadata(first.first_index, first.discontinuity, first.lost_before)
        signal = Signal(data, first.first_index, name=name, metadata=details)
        ctx.checkpoint()
        return signal
