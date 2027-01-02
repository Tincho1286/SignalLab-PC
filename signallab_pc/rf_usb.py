"""Convert explicitly requested USB sweeps into existing SignalLab records."""
from dataclasses import dataclass
import struct

import numpy as np

from .assets.native_rf import validate
from .driver_runtime import DriverClient
from .execution import ExecutionContext
from .model import Signal
from .rf_network import RFNetwork
from .rf_storage import store_network


@dataclass(frozen=True)
class Sweep:
    frequencies: np.ndarray
    primary: np.ndarray
    transmission: np.ndarray | None
    metadata: dict

    def save(self, project):
        name = self.metadata['instrument']
        start = self.frequencies[0]
        step = (self.frequencies[-1] - start) / (len(self.frequencies) - 1)
        if self.transmission is None:
            spectrum = Signal(self.primary, origin=start, step=step, units='Hz', domain='frequency',
                              name=name + ' · nivel (dBm)', metadata={**self.metadata, 'amplitude_units': 'dBm'})
            return (project.add(spectrum, operation='Espectro USB'),)
        network = RFNetwork(self.frequencies, self.primary.reshape(-1, 1, 1), name=name + ' · S11',
                            reference_ohm=50, metadata=self.metadata)
        transmission = Signal(self.transmission, origin=start, step=step, units='Hz', domain='frequency',
                              name=name + ' · S21', metadata={**self.metadata, 'parameter': 'S21'})
        with project.stage_records(before_commit=ExecutionContext().checkpoint) as staged:
            key = store_network(staged, network, operation='Reflexión USB')
            trace = staged.add(transmission, operation='Transmisión USB')
        return key, trace


def parse_sweep(model, start, stop, points, identity, data):
    validate(model, start, stop, points)
    if not isinstance(identity, str) or not identity.strip() or len(identity) > 256:
        raise ValueError('Identificación del equipo inválida.')
    frequencies = np.linspace(start, stop, points)
    metadata = {'instrument': {'tinysa': 'tinySA', 'nanovna': 'NanoVNA', 'v2': 'VNA V2'}[model],
                'identity': identity, 'calibration': 'raw' if model == 'v2' else 'device'}
    if model == 'v2':
        if len(data) != 32 * points:
            raise ValueError('El VNA devolvió una cantidad incorrecta de bytes.')
        values = np.array(list(struct.iter_unpack('<6iH6x', data)))
        indices = values[:, 6]
        if not np.array_equal(np.sort(indices), np.arange(points)):
            raise ValueError('El barrido del VNA tiene índices duplicados o ausentes.')
        a, b, c, d, e, f = values[np.argsort(indices), :6].T
        reference = a + 1j * b
        if np.any(reference == 0):
            raise ValueError('El canal de referencia del VNA es cero. Revisá la conexión.')
        return Sweep(frequencies, (c + 1j * d) / reference, (e + 1j * f) / reference, metadata)
    rows = data.decode('ascii').splitlines()
    widths = (2, 3) if model == 'tinysa' else (5,)
    if len(rows) != points or any(len(row.split()) not in widths for row in rows):
        raise ValueError('El equipo devolvió un barrido incompleto o de otro formato.')
    try:
        values = np.array([row.split()[:widths[0]] for row in rows], dtype=float)
    except ValueError as error:
        raise ValueError('El equipo devolvió datos no numéricos. Revisá el modo de medición.') from error
    if not np.all(np.isfinite(values)) or not np.allclose(values[:, 0], frequencies, rtol=0, atol=1):
        raise ValueError('El equipo devolvió valores inválidos o frecuencias distintas de las solicitadas.')
    if model == 'tinysa':
        return Sweep(frequencies, values[:, 1], None, metadata)
    return Sweep(frequencies, values[:, 1] + 1j * values[:, 2], values[:, 3] + 1j * values[:, 4], metadata)


def discover():
    with DriverClient(bundled_rf=True) as client:
        ports, payload = client.call('rf_ports')
    if payload or not isinstance(ports, list) or any(
            not isinstance(row, list) or len(row) != 2 or not all(isinstance(s, str) for s in row)
            for row in ports):
        raise ValueError('El controlador devolvió una lista de puertos inválida.')
    return ports


def measure(port, model, start, stop, points, *, baud=115200):
    validate(model, start, stop, points)
    with DriverClient(bundled_rf=True) as client:
        identity, data = client.call('rf_scan', dict(port=port, model=model, start=start, stop=stop, points=points, baud=baud),
                                     timeout_ms=30000)
    return parse_sweep(model, start, stop, points, identity, data)
