"""Shared request boundary for instrument capture in Python, CLI and Qt."""

from dataclasses import dataclass

from .instrument_scope import CHANNEL, MAX_TRACE_POINTS, capture_scope
from .instrument_virtual import VirtualInstrument
from .instrument_visa import visa_address
from .instrument_isolation import open_isolated_visa


@dataclass(frozen=True, slots=True)
class ScopeRequest:
    channel: str | None = None
    max_points: int = MAX_TRACE_POINTS
    timeout_ms: int = 3000
    visa_resource: str | None = None
    backend: str = 'ivi'

    def __post_init__(self):
        if self.channel is not None and (not isinstance(self.channel, str) or not CHANNEL.fullmatch(self.channel)):
            raise ValueError('Elegí un canal analógico entre CH1 y CH4.')
        if type(self.max_points) is not int or not 1 <= self.max_points <= MAX_TRACE_POINTS:
            raise ValueError(f'El máximo de puntos debe estar entre 1 y {MAX_TRACE_POINTS:,}.')
        if type(self.timeout_ms) is not int or not 1 <= self.timeout_ms <= 30000:
            raise ValueError('El plazo por consulta debe estar entre 1 y 30.000 ms.')
        if self.backend not in ('ivi', 'py'):
            raise ValueError('Elegí un backend VISA IVI o PyVISA-py.')
        if self.visa_resource is not None:
            visa_address(self.visa_resource)


def read_scope(request: ScopeRequest, *, execution=None, driver_python=None):
    if not isinstance(request, ScopeRequest):
        raise TypeError('La lectura requiere una solicitud de captura instrumental.')
    options = dict(channel=request.channel, max_points=request.max_points,
                   timeout_ms=request.timeout_ms, execution=execution)
    if request.visa_resource is None:
        return capture_scope(VirtualInstrument(), **options)
    with open_isolated_visa(request.visa_resource, backend=request.backend, timeout_ms=request.timeout_ms,
                            execution=execution,python=driver_python) as transport:
        return capture_scope(transport, **options)
