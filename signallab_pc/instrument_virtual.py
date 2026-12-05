"""Deterministic message transport for offline instrument qualification."""

from .instrument_scope import PREAMBLE_QUERIES, WAVEFORM_QUERY
from .instrument_scpi import InstrumentError


def _binary_block(data):
    length = str(len(data)).encode('ascii')
    return b'#'+str(len(length)).encode('ascii')+length+data+b'\n'


class VirtualInstrument:
    endpoint = 'virtual:tek-mdo3000'
    simulated = True

    def __init__(self, *, replies=None, faults=None, fragment_size=128):
        if type(fragment_size) is not int or fragment_size < 1:
            raise ValueError('El simulador requiere fragmentos de respuesta de al menos un byte.')
        setup = {'encoding': 'BINARY', 'representation': 'RI', 'byte_order': 'MSB', 'width': '2',
                 'point_format': 'Y', 'count': '6', 'origin': '-0.00125', 'step': '0.00025',
                 'x_units': '"s"', 'offset': '0.125', 'multiplier': '0.0025', 'y_units': '"V"'}
        codes = (0, 100, -100, 10, 13, 250)
        payload = b''.join(code.to_bytes(2, 'big', signed=True) for code in codes)
        self.replies = {query: setup[key].encode('ascii')+b'\n' for key, query in PREAMBLE_QUERIES.items()}
        self.replies.update({'*IDN?': b'TEKTRONIX,MDO3014,SIMULATED,SLAB-1\n',
                             'HEADER?': b'0\n', 'ACQUIRE:STATE?': b'0\n', 'DATA:SOURCE?': b'CH1\n',
                             WAVEFORM_QUERY: _binary_block(payload)})
        self.replies.update(replies or {})
        self.faults = dict(faults or {})
        self.sent = []
        self.closed = False
        self._fragment_size = fragment_size
        self._pending = memoryview(b'')

    def send(self, query, timeout_ms):
        if self.closed:
            raise OSError('El simulador está desconectado.')
        if self._pending:
            raise OSError('La consulta anterior dejó bytes sin leer.')
        self.sent.append(query)
        fault = self.faults.get(query)
        if fault == 'timeout':
            raise TimeoutError('El instrumento virtual agotó su plazo.')
        if fault == 'disconnect':
            self.close()
            raise InstrumentError('disconnected', 'Se interrumpió la conexión virtual.')
        reply = self.replies.get(query, b'')
        self._pending = memoryview(reply[:-3] if fault == 'truncated' else reply)

    def read(self, size, timeout_ms, *, text=False):
        if self.closed:
            raise OSError('El simulador está desconectado.')
        count = min(size, self._fragment_size)
        result = bytes(self._pending[:count])
        self._pending = self._pending[len(result):]
        return result

    def close(self):
        self._pending = memoryview(b'')
        self.closed = True
