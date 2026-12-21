"""Bit-exact quantization of sampled records with measured error statistics."""

from dataclasses import dataclass
from fractions import Fraction
import json
import math

import numpy as np

from .descriptive_statistics import describe_record
from .execution import ExecutionContext
from .fixed_application import format_document, parse_rational, read_format
from .fixed_point import OVERFLOW_POLICIES, cast
from .input_files import decode_finite_json
from .model import Signal
from .operation_provenance import content_digest, encoded_digest, verify_inputs
from .precision import Encoding, ratio_text
from .resources import ResourceLimitError
from .signal_semantics import require_temporal
from .system_clock import reindex_clock, indexed_clock


MAX_SAMPLES = 131072
MAX_PROFILES = 32
MAX_CASTS = 524288
MAX_VECTOR_WORD_BITS = 256
_BLOCK = 512


@dataclass(frozen=True, slots=True)
class QuantizationSpec:
    encoding: Encoding
    overflow: str = 'saturate'
    amplitude: Fraction = Fraction(1)
    reference_float: str | None = 'float32'

    def __post_init__(self):
        if (not isinstance(self.encoding, Encoding) or self.encoding.kind != 'fixed'
                or self.encoding.width > MAX_VECTOR_WORD_BITS):
            raise ValueError(f'La cuantización de registros admite formatos IQ y UIQ de hasta {MAX_VECTOR_WORD_BITS} bits.')
        if self.overflow not in OVERFLOW_POLICIES or self.reference_float not in (None, 'float16', 'float32', 'float64'):
            raise ValueError('Política de desborde o referencia flotante no admitida.')
        if (type(self.amplitude) is not Fraction
                or max(self.amplitude.numerator.bit_length(), self.amplitude.denominator.bit_length()) > 256):
            raise ValueError('La escala de entrada debe ser un racional con numerador y denominador de hasta 256 bits.')

    def document(self):
        return {'format': format_document(self.encoding), 'overflow': self.overflow,
                'amplitude': str(self.amplitude), 'reference_float': self.reference_float}

    @classmethod
    def from_document(cls, document):
        if not isinstance(document, dict) or set(document) != {'format', 'overflow', 'amplitude', 'reference_float'}:
            raise ValueError('Cada perfil requiere formato, desborde, escala y referencia flotante.')
        return cls(read_format(document['format']), document['overflow'],
                   parse_rational(document['amplitude']), document['reference_float'])


def _decibels(power, error):
    if not power:
        return {'db': None, 'status': 'minus_infinity' if error else 'undefined'}
    if not error:
        return {'db': None, 'status': 'plus_infinity'}
    ratio = power / error
    return {'db': 10*(math.log10(ratio.numerator)-math.log10(ratio.denominator)), 'status': 'finite'}


def _error_signal(source, errors, metadata):
    values = []
    for error in errors:
        try:
            value = float(error)
        except OverflowError:
            return None
        if error and (value == 0 or not math.isfinite(value)):
            return None
        values.append(value)
    return source.copy_with(values=values, name='Error de cuantización', metadata=metadata, expression='')


@dataclass(frozen=True, slots=True)
class QuantizedRecord:
    specification: QuantizationSpec
    source_sha256: str
    output_sha256: str
    error_sha256: str | None
    output: Signal
    error: Signal | None
    codes: tuple[int, ...]
    _metrics_json: str

    @property
    def metrics(self):
        return decode_finite_json(self._metrics_json)

    def document(self):
        return {'schema': 1, 'kind': 'quantized-record', 'profile': self.specification.document(),
                'source_sha256': self.source_sha256, 'output_sha256': self.output_sha256,
                'error_sha256': self.error_sha256, 'origin': self.output.origin,
                'axis_units': self.output.units, 'clock': reindex_clock(self.output.metadata, 0, len(self.codes)),
                'amplitude_units': self.output.metadata.get('amplitude_units'), 'codes': list(self.codes),
                'metrics': self.metrics}


def _study(source, spec, context, source_hash, *, distributions):
    codes, errors = [], []
    total_error = absolute_error = error_power = source_power = float_power = Fraction(0)
    max_error = max_relative = Fraction(0)
    overflow_count = float_overflows = relative_count = 0
    float_format = Encoding(spec.reference_float) if spec.reference_float is not None else None
    for index, value in enumerate(source.values.real):
        if index % _BLOCK == 0:
            context.checkpoint()
        original = Fraction.from_float(float(value)) * spec.amplitude
        try:
            fixed = cast(original, spec.encoding, spec.overflow)
        except OverflowError as exc:
            raise OverflowError(f'Desborde en n={source.origin + index}: {exc}') from exc
        diff = fixed.word.value - original
        overflow_count += fixed.overflow
        codes.append(fixed.word.code)
        errors.append(diff)
        total_error += diff
        absolute_error += abs(diff)
        max_error = max(max_error, abs(diff))
        error_power += diff**2
        source_power += original**2
        if original:
            relative_count += 1
            max_relative = max(max_relative, abs(diff / original))
        if float_format is not None:
            represented = float_format.encode(original)['value']
            if represented is None:
                float_overflows += 1
            else:
                float_power += (represented - original)**2
    count = len(codes)
    low, high = spec.encoding.code_range
    resolution = Fraction(1, 2**spec.encoding.fractional_bits)
    metrics = {
        'count': count, 'overflow_count': overflow_count, 'max_absolute_error_exact': ratio_text(max_error),
        'mean_absolute_error_exact': ratio_text(absolute_error / count), 'bias_exact': ratio_text(total_error / count),
        'mean_squared_error_exact': ratio_text(error_power / count), 'signal_power_exact': ratio_text(source_power / count),
        'max_relative_error_exact': ratio_text(max_relative) if relative_count else None,
        'relative_error_excludes_zeros': count-relative_count, 'snr': _decibels(source_power, error_power),
        'resolution_exact': ratio_text(resolution),
        'code_range': [low, high], 'range_exact': [ratio_text(low*resolution), ratio_text(high*resolution)],
        'range_to_lsb_db': 20*math.log10(max(abs(low), abs(high))) if low or high else None,
    }
    if float_format is not None:
        metrics['float_comparison'] = {'format': spec.reference_float, 'overflow_count': float_overflows,
            'mse_exact': ratio_text(float_power/count) if not float_overflows else None,
            'snr': _decibels(source_power, float_power) if not float_overflows else {'db': None, 'status': 'overflow'}}
    metadata = indexed_clock(source.metadata, 0, count, source_count=count)
    if 'amplitude_units' in source.metadata:
        metadata['amplitude_units'] = source.metadata['amplitude_units']
    metadata['profile'] = spec.document()
    metadata['source_sha256'] = source_hash
    output = source.copy_with(values=[math.ldexp(float(code), -spec.encoding.fractional_bits) for code in codes],
                              name='Señal cuantizada · '+spec.encoding.name, expression='',
                              metadata={**metadata, 'operation': 'fixed_quantization'})
    error_metadata = {**metadata, 'operation': 'fixed_quantization_error'}
    if 'observation_times_s' in metadata:
        error_metadata['observation_times_s'] = metadata['observation_times_s'].copy()
    error = _error_signal(source, errors, error_metadata)
    if distributions:
        normalized = np.fromiter((float(diff/max_error) if max_error else 0. for diff in errors), float, count)
        normalized_record = Signal(normalized, origin=source.origin)
        stats = describe_record(normalized_record, probabilities=(.05, .5, .95), execution=context)
        counts, edges = np.histogram(normalized, bins=24, range=(-1, 1))
        metrics['distribution'] = {'normalization_exact': ratio_text(max_error), 'bin_edges': edges.tolist(),
                                   'bin_counts': counts.tolist(), 'normalized_quantiles': stats['quantiles']}
    return QuantizedRecord(spec, source_hash, content_digest(output, context.checkpoint),
                           content_digest(error, context.checkpoint) if error is not None else None,
                           output, error, tuple(codes), json.dumps(metrics, allow_nan=False))


def quantify(source: Signal, profiles, *, context=None, distributions=True):
    """Evaluate an explicit set of profiles. The whole batch is returned atomically."""
    ctx = context if context is not None else ExecutionContext()
    if (not isinstance(profiles, (tuple, list)) or not 1 <= len(profiles) <= MAX_PROFILES
            or any(not isinstance(spec, QuantizationSpec) for spec in profiles)):
        raise ValueError(f'Ingresá de uno a {MAX_PROFILES} perfiles de cuantización.')
    if not isinstance(source, Signal) or source.domain != 'discrete':
        raise ValueError('La cuantización de registros requiere una señal discreta real.')
    require_temporal(source)
    count = len(source.values)
    if count > MAX_SAMPLES or count*len(profiles) > MAX_CASTS:
        raise ResourceLimitError(f'El estudio admite {MAX_SAMPLES} muestras y {MAX_CASTS} conversiones por lote.')
    estimate = 2048*count + 192*count*len(profiles)
    with ctx.reserve(estimate):
        if np.any(source.values.imag):
            raise ValueError('La cuantización requiere muestras reales. Seleccioná primero real, imaginaria o módulo.')
        input_hash = content_digest(source, ctx.checkpoint)
        results = []
        for index, spec in enumerate(profiles):
            results.append(_study(source, spec, ctx, input_hash, distributions=distributions))
            ctx.checkpoint(min(99, 100*(index+1)//len(profiles)))
        verify_inputs((source,), (input_hash,), ctx.checkpoint)
        return tuple(results)


def store_quantization(project, source: Signal, results, *, source_id=None, source_parents=(), context=None, tool=None):
    ctx = context if context is not None else ExecutionContext()
    source_hash = content_digest(source, ctx.checkpoint)
    if not results or any(result.source_sha256 != source_hash for result in results):
        raise ValueError('La entrada del estudio cambió. Volvé a calcular el lote.')
    estimate = 256 * sum(len(result.codes) for result in results)
    with ctx.reserve(estimate), project.stage_records(before_commit=ctx.checkpoint) as staged:
        key = source_id
        if key is None:
            parents = tuple(dict.fromkeys(source_parents))
            if any(parent not in staged._records for parent in parents):
                raise ValueError('El origen de la entrada ya no está en el proyecto.')
            parent_hashes = tuple(staged._record_digest(staged._records[parent], ctx.checkpoint) for parent in parents)
            key = staged.add(source, operation='Entrada de cuantización', tool=tool, parents=parents,
                             verification=(source_hash, parent_hashes, ctx.checkpoint))
        receipts = []
        for result in results:
            signal_key = staged.add(result.output, operation='Cuantización de punto fijo', parents=[key], tool=tool,
                                    verification=(result.output_sha256, (source_hash,), ctx.checkpoint))
            parents = [signal_key]
            hashes = [result.output_sha256]
            error_key = None
            if result.error is not None:
                error_key = staged.add(result.error, operation='Error de cuantización', parents=[key, signal_key], tool=tool,
                    verification=(result.error_sha256, (source_hash, result.output_sha256), ctx.checkpoint))
                parents.append(error_key)
                hashes.append(result.error_sha256)
            document = result.document()
            receipt = staged.add(document, title='Códigos exactos · '+result.specification.encoding.name,
                                 operation='Medidas de cuantización', parents=parents, tool=tool,
                                 verification=(encoded_digest('calculation', document, ctx.checkpoint), hashes, ctx.checkpoint))
            receipts.append({'result_id': receipt, 'signal_id': signal_key, 'error_id': error_key})
    return {'source_id': key, 'profiles': receipts}
