"""Private bounded protocol for the external native-driver process."""

import json
import struct


MAX_HEADER = 256 * 1024
MAX_BINARY = 8 * 1024**2
VERSION = 1


class DriverError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def read_exact(stream, size):
    data = bytearray(size)
    view = memoryview(data)
    position = 0
    while position < size:
        count = stream.readinto(view[position:])
        if not count:
            raise EOFError('El proceso de controladores cerró el canal.')
        position += count
    return bytes(data)


def read_frame(stream):
    size, binary_size = struct.unpack('!II', read_exact(stream, 8))
    if not 0 < size <= MAX_HEADER or binary_size > MAX_BINARY:
        raise ValueError('El encabezado o contenido del mensaje excede el protocolo.')
    document = json.loads(read_exact(stream, size))
    if not isinstance(document, dict):
        raise ValueError('Se esperaba un mensaje de controladores.')
    return document, read_exact(stream, binary_size)


def write_frame(stream, document, binary=b''):
    encoded = json.dumps(document, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode('ascii')
    if not 0 < len(encoded) <= MAX_HEADER or len(binary) > MAX_BINARY:
        raise ValueError('El mensaje de controladores supera el tamaño admitido.')
    stream.write(struct.pack('!II', len(encoded), len(binary)))
    stream.write(encoded)
    if binary:
        stream.write(binary)
    stream.flush()
