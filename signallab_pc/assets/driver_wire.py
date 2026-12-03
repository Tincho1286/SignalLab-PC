"""Private bounded protocol for the external native-driver process."""

import json
import math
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
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('Clave repetida en el mensaje de controladores.')
            result[key]=value
        return result
    def real(value):
        number=float(value)
        if not math.isfinite(number):raise ValueError('Número no finito en el mensaje de controladores.')
        return number
    def constant(value):
        raise ValueError('Constante no admitida en el mensaje de controladores: '+value)
    try:
        document = json.loads(read_exact(stream, size),object_pairs_hook=pairs,parse_float=real,parse_constant=constant)
    except RecursionError as error:
        raise ValueError('El encabezado de controladores tiene demasiados niveles.') from error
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
