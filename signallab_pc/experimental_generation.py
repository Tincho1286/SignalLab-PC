"""Deterministic, clocked generators shared by finite and incremental experiments."""

from dataclasses import dataclass, field
import math

import numpy as np
from scipy.signal import max_len_seq

from .execution import ExecutionContext
from .experimental_signal import (
    ExperimentalClock, ExperimentalContext, MAX_BLOCK_SAMPLES, SampleBlock,
    _finite, _index, _json_document, concatenate_blocks,
)
from .resources import ResourceLimitError


GENERATOR_KINDS = (
    'tone', 'exponential', 'multitone', 'chirp_linear', 'chirp_exponential',
    'chirp_quadratic', 'gaussian', 'pulse_train', 'burst', 'prbs', 'mls',
)
MAX_RECORD_SAMPLES = 16_777_216
MAX_STREAM_SAMPLES = 2**40


@dataclass(frozen=True, slots=True)
class GeneratorPlan:
    kind: str
    sample_rate_hz: float
    samples: int
    first_index: int = 0
    start_s: float = 0.0
    representation: str = 'iq'
    amplitude: float = 1.0
    units: str = 'arbitrary'
    center_hz: float | None = None
    frequency_hz: float = 0.0
    end_frequency_hz: float = 0.0
    phase_rad: float = 0.0
    exponential_rate_per_s: float = 0.0
    tones: tuple = ()
    pulse_start: int = 0
    pulse_width: int = 1
    pulse_period: int = 2
    gaussian_center_s: float = 0.0
    gaussian_sigma_s: float = 1.0
    phase_continuous: bool = True
    order: int = 7
    seed: int = 1
    taps: tuple = ()
    context: ExperimentalContext = field(init=False, repr=False)

    def __post_init__(self):
        if self.kind not in GENERATOR_KINDS:
            raise ValueError('Generador experimental desconocido.')
        if type(self.samples) is not int or not 1 <= self.samples <= MAX_STREAM_SAMPLES:
            raise ValueError(f'La generación admite entre 1 y {MAX_STREAM_SAMPLES} muestras.')
        clock = ExperimentalClock(self.sample_rate_hz, self.first_index, self.start_s, 'synthetic', 0.0)
        # Validate both ends without materializing a potentially long axis.
        clock.validate(self.first_index, 1)
        clock.validate(self.first_index + self.samples - min(2, self.samples), min(2, self.samples))
        rate = clock.sample_rate_hz
        amplitude = _finite(self.amplitude, 'Amplitud')
        if amplitude < 0:
            raise ValueError('La amplitud debe ser no negativa; usá la fase para invertir el signo.')
        phase = _finite(self.phase_rad, 'Fase')
        configuration = {'generator': self.kind, 'sample_count': self.samples,
                         'first_index': clock.anchor_index, 'amplitude': amplitude}
        if self.kind in ('prbs', 'mls'):
            self._binary_configuration(configuration)
        elif self.kind == 'multitone':
            self._tone_configuration(configuration, rate)
        else:
            configuration.update(frequency_hz=self._frequency(self.frequency_hz, rate), phase_rad=phase)
            self._shape_configuration(configuration, rate)
        context = ExperimentalContext(clock, self.representation, center_hz=self.center_hz,
                                      amplitude_units=self.units,
                                      sample_format='rf64_le' if self.representation == 'real' else 'cf64_le',
                                      configuration_json=_json_document(configuration))
        object.__setattr__(self, 'context', context)

    @staticmethod
    def _frequency(value, rate):
        frequency = _finite(value, 'Frecuencia de banda base')
        if not -rate / 2 <= frequency < rate / 2:
            raise ValueError('La frecuencia debe estar en [−Fs/2, Fs/2) Hz.')
        return frequency

    def _tone_configuration(self, configuration, rate):
        if not isinstance(self.tones, (tuple, list)) or not 1 <= len(self.tones) <= 64:
            raise ValueError('Indicá entre 1 y 64 tonos como (amplitud, Hz, rad).')
        tones = []
        for tone in self.tones:
            if not isinstance(tone, (tuple, list)) or len(tone) != 3:
                raise ValueError('Cada tono requiere amplitud, frecuencia en Hz y fase en radianes.')
            amplitude, frequency, phase = tone
            tones.append((_finite(amplitude, 'Amplitud del tono'), self._frequency(frequency, rate),
                          _finite(phase, 'Fase del tono')))
        object.__setattr__(self, 'tones', tuple(tones))
        configuration['tones'] = tones

    def _binary_configuration(self, configuration):
        if type(self.order) is not int or not 2 <= self.order <= 31:
            raise ValueError('El registro PRBS/MLS admite un orden entero de 2 a 31.')
        if type(self.seed) is not int or not 0 < self.seed < 2**self.order:
            raise ValueError('La semilla del LFSR debe caber en el registro y ser distinta de cero.')
        if not isinstance(self.taps, (tuple, list)) or any(type(tap) is not int or not 1 <= tap < self.order for tap in self.taps):
            raise ValueError('Los taps deben estar entre 1 y orden−1.')
        if len(set(self.taps)) != len(self.taps) or self.kind == 'mls' and self.taps:
            raise ValueError('MLS usa taps primitivos predefinidos. Para taps propios usá PRBS sin posiciones repetidas.')
        object.__setattr__(self, 'taps', tuple(self.taps))
        configuration.update(order=self.order, seed=self.seed, taps=list(self.taps),
                             bit_mapping='0→−A, 1→+A', period=2**self.order - 1 if not self.taps else None)

    def _shape_configuration(self, configuration, rate):
        if self.kind.startswith('chirp_'):
            end = self._frequency(self.end_frequency_hz, rate)
            initial = configuration['frequency_hz']
            if self.kind == 'chirp_exponential' and (initial == 0 or end == 0 or (initial < 0) != (end < 0)):
                raise ValueError('El chirp exponencial requiere frecuencias no nulas con el mismo signo.')
            configuration['end_frequency_hz'] = end
            configuration['sweep_time_s'] = _finite(self.samples / rate, 'Duración de barrido', positive=True)
        if self.kind == 'exponential':
            configuration['exponential_rate_per_s'] = _finite(self.exponential_rate_per_s, 'Tasa exponencial')
        if self.kind == 'gaussian':
            configuration['gaussian_center_s'] = _finite(self.gaussian_center_s, 'Centro gaussiano')
            configuration['gaussian_sigma_s'] = _finite(self.gaussian_sigma_s, 'Desvío gaussiano', positive=True)
        if self.kind in ('pulse_train', 'burst'):
            start = _index(self.pulse_start, 'Inicio de pulso')
            width = _index(self.pulse_width, 'Ancho de pulso')
            period = _index(self.pulse_period, 'Período de pulso')
            if not 0 <= start < self.samples or width < 1 or start + width > self.samples:
                raise ValueError('El comienzo y ancho del primer pulso deben caber en el registro.')
            if self.kind == 'pulse_train' and period < width:
                raise ValueError('El período debe ser al menos el ancho del pulso.')
            if type(self.phase_continuous) is not bool:
                raise ValueError('La continuidad de fase debe activarse o desactivarse explícitamente.')
            configuration.update(pulse_start=start, pulse_width=width,
                                 pulse_period=period, phase_continuous=self.phase_continuous)


def _carrier(turns, phase, representation):
    angle = math.tau * np.remainder(turns, 1.0) + math.remainder(phase, math.tau)
    if representation == 'real':
        return np.cos(angle)
    return np.exp(1j * angle)


def _tone_turns(indices, cycles_per_sample):
    # Bound the magnitude of each product on long streams. The radix is a
    # power of two, so multiplying the frequency by it is exact in binary.
    radix = 1 << 20
    if len(indices) and (-radix <= indices[0] <= indices[-1] < radix):
        return indices * cycles_per_sample
    high, low = np.divmod(indices, radix)
    return low * cycles_per_sample + high * math.remainder(cycles_per_sample * radix, 1.0)


def _chirp_turns(kind, indices, count, initial, final, rate):
    initial_normalized = initial / rate
    final_normalized = final / rate
    fraction = indices / count
    if kind == 'chirp_linear':
        return _tone_turns(indices, initial_normalized) + indices * (final_normalized - initial_normalized) * fraction / 2
    if kind == 'chirp_quadratic':
        return _tone_turns(indices, initial_normalized) + indices * (final_normalized - initial_normalized) * fraction**2 / 3
    if initial == final:
        return _tone_turns(indices, initial_normalized)
    log_ratio = math.log(abs(final)) - math.log(abs(initial))
    if log_ratio == 0:
        return _tone_turns(indices, initial_normalized)
    if abs(log_ratio) < 1:
        return initial_normalized * count * (np.expm1(log_ratio * fraction) / log_ratio)
    if log_ratio < 0:
        return initial_normalized * count * (np.expm1(log_ratio * fraction) / log_ratio)
    # Factoring by the final frequency avoids overflow of exp(log_ratio).
    return final_normalized * count * np.exp(log_ratio * (fraction - 1)) * (-np.expm1(-log_ratio * fraction)) / log_ratio


def _analytic_block(plan, settings, start, stop):
    indices = np.arange(start, stop, dtype=np.int64)
    rate = plan.context.clock.sample_rate_hz
    representation = plan.context.representation
    amplitude = settings['amplitude']
    if plan.kind == 'multitone':
        result = np.zeros(len(indices), dtype=np.float64 if representation == 'real' else np.complex128)
        for gain, frequency, phase in settings['tones']:
            result += gain * _carrier(_tone_turns(indices, frequency / rate), phase, representation)
        return amplitude * result
    initial = settings['frequency_hz'] / rate
    if plan.kind.startswith('chirp_'):
        turns = _chirp_turns(plan.kind, indices, plan.samples, settings['frequency_hz'], settings['end_frequency_hz'], rate)
    else:
        turns = _tone_turns(indices, initial)
    if plan.kind in ('pulse_train', 'burst'):
        local = indices - settings['pulse_start']
        inside = local >= 0
        if plan.kind == 'pulse_train':
            local %= settings['pulse_period']
        envelope = inside & (local < settings['pulse_width'])
        if not settings['phase_continuous']:
            turns = _tone_turns(local, initial)
    elif plan.kind == 'gaussian':
        distance = (indices / rate - settings['gaussian_center_s']) / settings['gaussian_sigma_s']
        envelope = np.exp(-0.5 * distance**2)
    elif plan.kind == 'exponential':
        # Combine the gain with the exponential before conversion to float64.
        if amplitude == 0:
            return np.zeros(len(indices))
        envelope = np.exp(math.log(amplitude) + (indices / rate) * settings['exponential_rate_per_s'])
        amplitude = 1.0
    else:
        envelope = 1.0
    return amplitude * envelope * _carrier(turns, settings['phase_rad'], representation)


def generate_blocks(plan: GeneratorPlan, block_size=8192, *, execution=None):
    """Emit a finite stream. Oscillator phase and LFSR state span block boundaries."""
    if not isinstance(plan, GeneratorPlan):
        raise TypeError('Se requiere un plan de generación experimental.')
    if type(block_size) is not int or not 1 <= block_size <= MAX_BLOCK_SAMPLES:
        raise ValueError(f'El bloque debe tener entre 1 y {MAX_BLOCK_SAMPLES} muestras.')
    execution = execution or ExecutionContext()
    settings = plan.context.configuration
    binary = plan.kind in ('prbs', 'mls')
    state = [(plan.seed >> bit) & 1 for bit in range(plan.order)] if binary else None
    for start in range(0, plan.samples, block_size):
        count = min(block_size, plan.samples - start)
        with execution.reserve(count * 128):
            if binary:
                bits, state = max_len_seq(plan.order, state=state, length=count, taps=plan.taps or None)
                values = settings['amplitude'] * (2 * bits - 1)
            else:
                with np.errstate(over='ignore', under='ignore', invalid='ignore'):
                    values = _analytic_block(plan, settings, start, start + count)
            if not np.isfinite(values).all():
                raise ValueError('La generación produjo valores fuera del rango numérico.')
            block = SampleBlock(values, plan.context.clock.anchor_index + start, plan.context)
            execution.checkpoint()
        yield block


def generate_signal(plan: GeneratorPlan, *, block_size=8192, execution=None):
    """Generate the existing finite Signal record for tools and projects."""
    if not isinstance(plan, GeneratorPlan):
        raise TypeError('Se requiere un plan de generación experimental.')
    if plan.samples > MAX_RECORD_SAMPLES:
        raise ResourceLimitError('El registro supera el límite de Signal. Generá por bloques para guardarlo directamente.')
    return concatenate_blocks(generate_blocks(plan, block_size, execution=execution), name=f'x · {plan.kind}',
                              context=execution, max_samples=plan.samples)
