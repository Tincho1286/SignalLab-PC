"""Acquisition of stopped analog traces from a documented Tektronix profile."""

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
import math
import re
from time import monotonic

import numpy as np

from .execution import ExecutionContext
from .experimental_signal import ExperimentalClock, ExperimentalContext, _json_document
from .instrument_scpi import InstrumentError, InstrumentIdentity, ReadOnlyScpi
from .model import Signal
from .resources import ResourceLimitError


PROFILE = 'tektronix-mdo3000-analog'
MODEL = re.compile(r'MDO3(?:0[1235]|10)[24]\Z')
CHANNEL = re.compile(r'CH[1-4]\Z')
MANUAL = 'Tektronix 077-0510-09'
WAVEFORM_QUERY = 'CURVE?'
SETUP_QUERIES = ('HEADER?', 'ACQUIRE:STATE?', 'DATA:SOURCE?')
PREAMBLE_QUERIES = {
    'encoding': 'WFMOUTPRE:ENCDG?',
    'representation': 'WFMOUTPRE:BN_FMT?',
    'byte_order': 'WFMOUTPRE:BYT_OR?',
    'width': 'WFMOUTPRE:BYT_NR?',
    'point_format': 'WFMOUTPRE:PT_FMT?',
    'count': 'WFMOUTPRE:NR_PT?',
    'origin': 'WFMOUTPRE:XZERO?',
    'step': 'WFMOUTPRE:XINCR?',
    'x_units': 'WFMOUTPRE:XUNIT?',
    'offset': 'WFMOUTPRE:YZERO?',
    'multiplier': 'WFMOUTPRE:YMULT?',
    'y_units': 'WFMOUTPRE:YUNIT?',
}
SCOPE_QUERIES = (*SETUP_QUERIES, *PREAMBLE_QUERIES.values(), WAVEFORM_QUERY)
MAX_TRACE_POINTS = 1_048_576


@dataclass(frozen=True, slots=True)
class ScopeCapture:
    signal: Signal
    identity: InstrumentIdentity
    profile: str
    channel: str
    simulated: bool
    data_sha256: str


def _number(value, name, *, positive=False):
    try:
        parsed = float(value)
    except ValueError as error:
        raise InstrumentError('response', f'La lectura de {name} no es numérica.') from error
    if not math.isfinite(parsed) or positive and parsed <= 0:
        raise InstrumentError('response', f'La lectura de {name} está fuera de rango.')
    return parsed


def _verify_source(scpi, requested):
    if scpi.text('HEADER?').split()[-1].upper() not in ('0', 'OFF'):
        raise InstrumentError('configuration', 'El perfil requiere respuestas sin encabezado. Revisá HEADER en el equipo.')
    if scpi.text('ACQUIRE:STATE?').upper() not in ('0', 'OFF', 'STOP'):
        raise InstrumentError('configuration', 'Detené la adquisición en el panel del osciloscopio antes de leer la traza.')
    channel = scpi.text('DATA:SOURCE?').upper()
    if not CHANNEL.fullmatch(channel) or requested is not None and channel != requested:
        raise InstrumentError('configuration', 'La fuente de la traza debe ser el canal analógico seleccionado en el equipo.')
    return channel


def _trace_format(preamble, max_points):
    if (preamble['encoding'].upper() not in ('BIN', 'BINARY') or preamble['point_format'].upper() != 'Y'
            or preamble['x_units'].strip('"') != 's'):
        raise InstrumentError('configuration', 'Prepará una traza analógica Y(t) en formato binario. El perfil no interpreta envolventes.')
    width = {'1': 1, '2': 2}.get(preamble['width'])
    kind = {'RI': 'i', 'RP': 'u'}.get(preamble['representation'].upper())
    order = {'MSB': '>', 'LSB': '<'}.get(preamble['byte_order'].upper())
    units = preamble['y_units'].strip('"')
    if width is None or kind is None or order is None or not units or len(units) > 24:
        raise InstrumentError('response', 'Formato entero o unidades de la traza no admitidos por el perfil.')
    count_text = preamble['count']
    if not count_text.isascii() or not count_text.isdigit() or len(count_text) > 9 or int(count_text) < 1:
        raise InstrumentError('response', 'La cantidad de puntos anunciada por el osciloscopio es inválida.')
    count = int(count_text)
    if count > max_points:
        raise ResourceLimitError(f'La traza tiene {count:,} puntos. Reducí el intervalo de transferencia en el osciloscopio.')
    return np.dtype(order+kind+str(width)), count, units


def _scope_context(scpi, identity, channel, preamble, sample_rate, origin, units, digest, dtype):
    details = {'profile': PROFILE, 'manual': MANUAL, 'device': asdict(identity), 'endpoint': scpi.endpoint,
               'channel': channel, 'simulated': scpi.simulated, 'payload_sha256': digest, 'preamble': preamble,
               'received_utc': datetime.now(timezone.utc).isoformat()}
    clock = ExperimentalClock(sample_rate, 0, origin, 'synthetic' if scpi.simulated else 'hardware')
    return ExperimentalContext(clock, representation='real', amplitude_units=units, sample_format=dtype.str,
                               device=identity.model, configuration_json=_json_document(details))


def capture_scope(transport, *, channel=None, max_points=MAX_TRACE_POINTS, timeout_ms=3000, execution=None):
    """Read a paused waveform without altering acquisition, trigger or output settings."""
    ctx = execution or ExecutionContext()
    deadline = monotonic()+30.
    ctx = replace(ctx, deadline=min(ctx.deadline, deadline) if ctx.deadline is not None else deadline)
    with ReadOnlyScpi(transport, SCOPE_QUERIES, timeout_ms=timeout_ms, execution=ctx) as scpi:
        if channel is not None and (not isinstance(channel, str) or not CHANNEL.fullmatch(channel)):
            raise ValueError('Elegí un canal analógico CH1 a CH4.')
        if type(max_points) is not int or not 1 <= max_points <= MAX_TRACE_POINTS:
            raise ValueError('El límite de puntos supera la capacidad de una captura del osciloscopio.')
        identity = scpi.identify()
        if identity.manufacturer.upper() != 'TEKTRONIX' or not MODEL.fullmatch(identity.model.upper()):
            raise InstrumentError('profile', 'El equipo no coincide con el perfil analógico Tektronix MDO3000.')
        source = _verify_source(scpi, channel)
        preamble = {key: scpi.text(query) for key, query in PREAMBLE_QUERIES.items()}
        dtype, count, units = _trace_format(preamble, max_points)
        start = _number(preamble['origin'], 'origen')
        step = _number(preamble['step'], 'paso', positive=True)
        offset = _number(preamble['offset'], 'desplazamiento')
        multiplier = _number(preamble['multiplier'], 'escala', positive=True)
        with ctx.reserve(count*40):
            payload = scpi.block(WAVEFORM_QUERY, expected_bytes=count*dtype.itemsize)
            _verify_source(scpi, source)
            if any(scpi.text(query) != preamble[key] for key, query in PREAMBLE_QUERIES.items()):
                raise InstrumentError('changed', 'La configuración cambió durante la transferencia. Volvé a leer la traza.')
            with np.errstate(over='ignore', invalid='ignore'):
                values = np.frombuffer(payload, dtype=dtype).astype(np.float64)*multiplier + offset
            if not np.isfinite(values).all():
                raise InstrumentError('response', 'La escala declarada produce una amplitud no finita.')
            digest = sha256(payload).hexdigest()
            context = _scope_context(scpi, identity, source, preamble, 1/step, start, units, digest, dtype)
            context.clock.validate(0, count)
            metadata = context.signal_metadata(0)
            metadata.update(instrument_profile=PROFILE, source_simulated=scpi.simulated,
                            instrument_channel=source, instrument_payload_sha256=digest)
            name = f'{identity.model} · {source}' + (' · virtual' if scpi.simulated else '')
            signal = Signal(values, name=name, metadata=metadata)
            ctx.checkpoint()
        return ScopeCapture(signal, identity, PROFILE, source, scpi.simulated, digest)
