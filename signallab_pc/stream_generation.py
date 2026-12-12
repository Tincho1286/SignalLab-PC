"""Clocked sources for continuous, bounded-block acquisition."""

from dataclasses import dataclass, field
from math import sqrt

import numpy as np

from .engine import evaluate_expression
from .execution import ExecutionContext
from .experimental_generation import _carrier, _tone_turns
from .experimental_signal import MAX_BLOCK_SAMPLES, ExperimentalClock, ExperimentalContext, SampleBlock, _finite, _json_document


@dataclass(frozen=True, slots=True)
class ContinuousGenerator:
    kind: str
    sample_rate_hz: float = 48_000.
    center_hz: float | None = None
    representation: str = 'real'
    amplitude: float = 1.
    frequency_hz: float = 1000.
    phase_rad: float = 0.
    duty: float = .5
    seed: int | None = None
    expression: str = ''
    context: ExperimentalContext = field(init=False, repr=False)

    def __post_init__(self):
        clock = ExperimentalClock(self.sample_rate_hz, anchor_time_s=0., source='synthetic', uncertainty_s=0.)
        rate = clock.sample_rate_hz
        amplitude = _finite(self.amplitude, 'Amplitud')
        if amplitude < 0:
            raise ValueError('La amplitud debe ser no negativa.')
        if self.kind not in ('tone', 'square', 'noise', 'expression'):
            raise ValueError('Elegí una forma de onda admitida.')
        details = {'generator': self.kind, 'amplitude': amplitude, 'continuous': True}
        if self.kind in ('tone', 'square'):
            frequency = _finite(self.frequency_hz, 'Frecuencia en banda base')
            if not -rate/2 <= frequency < rate/2:
                raise ValueError('La frecuencia debe estar entre −Fs/2 (inclusive) y Fs/2 (exclusive).')
            details.update(frequency_hz=frequency, phase_rad=_finite(self.phase_rad, 'Fase'))
        if self.kind == 'square':
            if not 0 < _finite(self.duty, 'Fracción en alto') < 1 or self.representation != 'real':
                raise ValueError('La onda cuadrada es real y su fracción en alto debe estar entre 0 y 1.')
            details['duty'] = self.duty
        if self.kind == 'noise':
            if self.seed is not None and (type(self.seed) is not int or not 0 <= self.seed < 2**64):
                raise ValueError('La semilla debe ser un entero de 0 a 2^64−1.')
            details['seed'] = self.seed
        if self.kind == 'expression':
            if not isinstance(self.expression, str) or not 0 < len(self.expression.strip()) <= 4096:
                raise ValueError('Ingresá una fórmula en t de hasta 4096 caracteres.')
            details['expression'] = self.expression
        object.__setattr__(self, 'context', ExperimentalContext(clock, self.representation,
            center_hz=self.center_hz, amplitude_units='arbitrary',
            sample_format='cf64_le' if self.representation == 'iq' else 'rf64_le',
            configuration_json=_json_document(details)))

    def blocks(self, block_size, *, execution=None):
        if type(block_size) is not int or not 1 <= block_size <= MAX_BLOCK_SAMPLES:
            raise ValueError(f'Indicá entre 1 y {MAX_BLOCK_SAMPLES} muestras por bloque.')
        context = execution or ExecutionContext()
        rng = np.random.default_rng(self.seed) if self.kind == 'noise' else None
        start = 0
        while True:
            with context.reserve(block_size * 128):
                context.checkpoint()
                values = self._samples(start, block_size, rng)
                block = SampleBlock(values, start, self.context)
            yield block
            start += block_size

    def _samples(self, start, size, rng):
        if self.kind == 'noise':
            if self.representation == 'iq':
                pairs = rng.standard_normal((size, 2))
                values = (pairs[:, 0] + 1j*pairs[:, 1])/sqrt(2)
            else:
                values = rng.standard_normal(size)
        else:
            indices = np.arange(start, start+size, dtype=np.int64)
            if self.kind == 'expression':
                values = evaluate_expression(self.expression, indices/self.sample_rate_hz)
                if self.representation == 'real':
                    if np.any(values.imag != 0):
                        raise ValueError('La fórmula genera valores complejos. Elegí la salida I/Q.')
                    values = values.real
            else:
                turns = _tone_turns(indices, self.frequency_hz/self.sample_rate_hz)
                if self.kind == 'square':
                    values = np.where(np.remainder(turns+self.phase_rad/(2*np.pi), 1.) < self.duty, 1., -1.)
                else:
                    values = _carrier(turns, self.phase_rad, self.representation)
        return self.amplitude * values
