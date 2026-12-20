"""Factored recurrence for digital systems with exact multiple poles."""
import numpy as np
from scipy.signal import lfilter, lfiltic

from .jobs import checkpoint
from .polynomial_roots import repeated_denominators


class RepeatedFilter:
    """B(q) and the initial forcing feed a cascade of 1/A_i(q), q=z^-1."""

    @classmethod
    def build(cls, b, a):
        factors = repeated_denominators(a)
        if not factors:
            return None
        result = cls(b, a, factors)
        if np.count_nonzero(b) > 1:
            from .transfer_plane import _cancel_common
            reduced = _cancel_common(tuple(b), tuple(a), 0)
            if reduced is not None:
                numerator, denominator, advance = reduced
                if advance:
                    raise ValueError('La transferencia reducida requiere un avance temporal.')
                stages = repeated_denominators(np.asarray(denominator))
                if not stages and len(denominator)>1:
                    stages = (denominator,)
                result.forced = cls(numerator, denominator, stages)
                result.size += result.forced.size
        return result

    def __init__(self, b, a, factors):
        self.factors = factors
        self.order = max(len(b), len(a)) - 1
        # A direct-form II transposed initial state is a finite forcing
        # polynomial added to B(q)X(q) before division by A(q).
        self.b = np.pad(np.asarray(b, dtype=complex), (0, self.order+1-len(b)))
        self.b.setflags(write=False)
        self.size = self.order + sum(len(f)-1 for f in factors)
        self.original_size = self.size
        self.forced = None

    def start(self, initial=None):
        memory = np.zeros(self.size, dtype=complex)
        if initial is not None:
            memory[:self.order] = initial
        return memory

    def from_history(self, inputs=(), outputs=()):
        """Recover each stage's history by applying A_i to its past outputs."""
        from .rational_frequency import ZERO, add, complex_float, exact, mul
        memory = self.start()
        if np.any(inputs):
            memory[:self.order] = lfiltic(self.b, [1.], [], inputs)
        if not np.any(outputs):
            return memory
        length = self.original_size - self.order
        past = [exact(v) for v in outputs[:length]]
        past.extend([ZERO]*(length-len(past)))
        cursor = self.original_size
        for factor in reversed(self.factors):
            checkpoint()
            taps = [exact(v) for v in factor]
            degree = len(taps)-1
            cursor -= degree
            for i in range(degree):
                total = ZERO
                for lag in range(i+1, degree+1):
                    total = add(total, mul(taps[lag], past[lag-i-1]))
                memory[cursor+i] = -complex_float(total)
            for i in range(len(past)-degree):
                if i % 128 == 0:
                    checkpoint()
                for lag in range(1, degree+1):
                    past[i] = add(past[i], mul(taps[lag], past[i+lag]))
            del past[-degree:]
        if not np.isfinite(memory).all():
            raise FloatingPointError('El historial de la cascada excede la precisión numérica.')
        return memory

    def process(self, values, state, check=checkpoint):
        """Return a new state only after all stages succeeded."""
        if self.forced is None:
            return self._run(values, state, check)
        # Cancelling a pole in H does not cancel the corresponding mode of
        # an arbitrary initial condition. Carry the two memories separately.
        cut = self.original_size
        output, forced = self.forced._run(values, state[cut:], check)
        memory = state[:cut]
        if np.any(memory):
            natural, memory = self._run(np.zeros_like(values), memory, check)
            output = output + natural
            if not np.isfinite(output).all():
                raise FloatingPointError('La respuesta total excede el rango numérico finito.')
        return output, np.concatenate((memory, forced))

    def _run(self, values, state, check):
        updated = np.empty(self.original_size, dtype=complex)
        cursor = self.order
        check()
        if cursor:
            output, updated[:cursor] = lfilter(self.b, [1.], values, zi=state[:cursor])
        else:
            output = self.b[0] * values
        for denominator in self.factors:
            check()
            end = cursor + len(denominator) - 1
            output, updated[cursor:end] = lfilter([1.], denominator, output, zi=state[cursor:end])
            cursor = end
        if not np.isfinite(output).all() or not np.isfinite(updated).all():
            raise FloatingPointError('La cascada de polos repetidos excede el rango numérico finito.')
        return output, updated
