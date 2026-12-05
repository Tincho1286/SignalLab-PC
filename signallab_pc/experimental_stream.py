"""Bounded, cancellable transport and explicit sample-loss accounting."""

from collections import deque
from dataclasses import dataclass
from threading import Condition
from time import monotonic

from .execution import ExecutionContext
from .experimental_signal import SampleBlock
from .resources import ResourceLimitError


@dataclass(frozen=True, slots=True)
class StreamProgress:
    received_samples: int
    blocks: int
    known_lost_samples: int
    unknown_loss_events: int
    restarts: int
    next_index: int | None


class StreamContinuity:
    """Single consumer's clock/sequence guard; failed checks never move state."""

    def __init__(self):
        self._context = None
        self._progress = StreamProgress(0, 0, 0, 0, 0, None)

    @property
    def progress(self):
        return self._progress

    @property
    def received_samples(self):
        return self._progress.received_samples

    def accept(self, block):
        if not isinstance(block, SampleBlock):
            raise TypeError('Se esperaba un bloque experimental.')
        last = self._progress
        lost = block.lost_before
        restart = block.discontinuity == 'restart'
        if self._context is not None and not restart:
            if self._context != block.context:
                raise ValueError('Cambio de reloj/configuración sin reinicio explícito del flujo.')
            delta = block.first_index - last.next_index
            if lost is None:
                if delta != 0:
                    raise ValueError('Una pérdida desconocida conserva únicamente los índices observados.')
            elif delta != lost:
                raise ValueError('La discontinuidad no coincide con los índices: bloque perdido, repetido o desordenado.')
        self._progress = StreamProgress(last.received_samples + len(block.values), last.blocks + 1,
                                        last.known_lost_samples + (lost or 0), last.unknown_loss_events + int(lost is None),
                                        last.restarts + int(restart), block.next_index)
        self._context = block.context
        return self._progress


@dataclass(frozen=True, slots=True)
class QueueProgress:
    queued_blocks: int
    queued_samples: int
    queued_bytes: int
    accepted_samples: int
    delivered_samples: int
    rejected_samples: int
    peak_bytes: int
    closed: bool


class BoundedBlockQueue:
    """Finite FIFO. Backpressure is the default; opt-in reject is counted.

    Byte limits bound retained sample payload, not driver allocations or all
    Python memory. No implicit dropping or replacement of a pending block.
    """

    def __init__(self, *, max_blocks=8, max_bytes=32 * 1024**2):
        if type(max_blocks) is not int or not 1 <= max_blocks <= 1024:
            raise ValueError('El límite de bloques debe estar entre 1 y 1024.')
        if type(max_bytes) is not int or not 1 <= max_bytes <= 512 * 1024**2:
            raise ValueError('El presupuesto de cola debe estar entre 1 byte y 512 MiB.')
        self.max_blocks = max_blocks
        self.max_bytes = max_bytes
        self._queue = deque()
        self._condition = Condition()
        self._bytes = self._samples = self._accepted = self._delivered = self._rejected = self._peak = 0
        self._closed = False

    @property
    def progress(self):
        with self._condition:
            return QueueProgress(len(self._queue), self._samples, self._bytes, self._accepted,
                                 self._delivered, self._rejected, self._peak, self._closed)

    def close(self):
        """Wake waiters. The consumer can drain previously admitted samples."""
        with self._condition:
            self._closed = True
            self._condition.notify_all()

    def _wait(self, context, stop):
        context.checkpoint()
        duration = .025 if stop is None else min(.025, stop - monotonic())
        if duration <= 0:
            raise TimeoutError('Se agotó el plazo de espera de la cola experimental.')
        self._condition.wait(duration)

    @staticmethod
    def _deadline(timeout):
        import math
        if timeout is None:
            return None
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout < 0:
            raise ValueError('El tiempo de espera debe ser finito y no negativo.')
        return monotonic() + timeout

    def put(self, block, *, context=None, timeout=None, policy='wait'):
        if not isinstance(block, SampleBlock):
            raise TypeError('La cola requiere un bloque experimental.')
        if policy not in ('wait', 'reject'):
            raise ValueError('Política de saturación desconocida.')
        size = block.values.nbytes
        if size > self.max_bytes:
            raise ResourceLimitError('El bloque por sí solo excede el presupuesto de la cola.')
        ctx = context or ExecutionContext()
        stop = self._deadline(timeout)
        with self._condition:
            while True:
                ctx.checkpoint()
                if self._closed:
                    raise RuntimeError('El flujo ya está cerrado.')
                if len(self._queue) < self.max_blocks and self._bytes + size <= self.max_bytes:
                    self._queue.append(block)
                    count = len(block.values)
                    self._accepted += count
                    self._samples += count
                    self._bytes += size
                    self._peak = max(self._peak, self._bytes)
                    self._condition.notify_all()
                    return True
                if policy == 'reject':
                    self._rejected += len(block.values)
                    return False
                self._wait(ctx, stop)

    def get(self, *, context=None, timeout=None):
        """Return the next block, or None after the closed queue drains."""
        ctx = context or ExecutionContext()
        stop = self._deadline(timeout)
        with self._condition:
            while True:
                ctx.checkpoint()
                if self._queue:
                    block = self._queue.popleft()
                    count = len(block.values)
                    self._samples -= count
                    self._bytes -= block.values.nbytes
                    self._delivered += count
                    self._condition.notify_all()
                    return block
                if self._closed:
                    return None
                self._wait(ctx, stop)
