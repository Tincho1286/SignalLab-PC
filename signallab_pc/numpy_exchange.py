"""Exchange a single numeric NPY vector without deserializing Python objects."""

from io import BytesIO
from pathlib import Path
from tokenize import TokenError

import numpy as np
from numpy.lib import format as npy_format

from .atomic_file import atomic_binary_file
from .execution import ExecutionContext
from .input_files import regular_binary_file
from .model import Signal
from .resources import ensure_working_set


_HEADER_BYTES = 10_000
_BLOCK_BYTES = 1024**2
_READ_HEADER = {(1, 0): npy_format.read_array_header_1_0, (2, 0): npy_format.read_array_header_2_0}
_SAMPLE_BYTES = {'b': {1}, 'i': {1, 2, 4, 8}, 'u': {1, 2, 4, 8}, 'f': {2, 4, 8}, 'c': {8, 16}}
_AXES = {'discrete': ('n',), 'continuous': ('s',), 'frequency': ('rad/s', 'rad/muestra')}


def _read_layout(stream, size, *, matrix=False):
    try:
        version = npy_format.read_magic(stream)
    except ValueError as error:
        raise ValueError('Identificador de archivo NPY inválido.') from error
    parse = _READ_HEADER.get(version)
    if parse is None:
        raise ValueError('Se admite el formato NPY 1.0 o 2.0 para vectores numéricos.')
    prefix_size = 2 if version == (1, 0) else 4
    prefix = stream.read(prefix_size)
    header_size = int.from_bytes(prefix, 'little')
    if len(prefix) != prefix_size or not 0 < header_size <= _HEADER_BYTES:
        raise ValueError('La cabecera NPY debe ocupar hasta 10.000 bytes.')
    header = stream.read(header_size)
    if len(header) != header_size:
        raise ValueError('La cabecera NPY está incompleta.')
    try:
        shape, fortran, dtype = parse(BytesIO(prefix + header), max_header_size=_HEADER_BYTES)
    except (ValueError, TypeError, SyntaxError, TokenError, OverflowError, RecursionError) as error:
        raise ValueError('La cabecera NPY no describe un vector compatible.') from error
    if matrix and (len(shape) not in (1,2) or any(type(d) is not int or d<=0 for d in shape)):
        raise ValueError('Se requiere un vector o matriz NPY sin dimensiones vacías.')
    if not matrix and (len(shape) != 1 or type(shape[0]) is not int or shape[0] <= 0):
        raise ValueError('El archivo NPY debe contener un vector numérico no vacío de una dimensión.')
    if dtype.itemsize not in _SAMPLE_BYTES.get(dtype.kind, ()):
        raise ValueError('El NPY debe contener números de precisión compatible o valores booleanos.')
    count = shape[0] if len(shape)==1 else shape[0]*shape[1]
    if stream.tell() + count * dtype.itemsize != size:
        raise ValueError('El tamaño del archivo NPY no coincide con las muestras declaradas.')
    return (shape,fortran,dtype) if matrix else (count,dtype)


def load_numpy_signal(path, execution=None, *, domain='discrete', origin=0, step=None, units=None):
    """Read a vector and attach an explicit axis, or use n=0,1,… by default."""
    axes = _AXES.get(domain)
    if axes is None or (units is not None and units not in axes):
        raise ValueError('Las unidades del eje NPY deben corresponder al dominio de la señal.')
    if domain != 'discrete' and step is None:
        raise ValueError('Indicá el paso del eje en las unidades elegidas para el archivo NPY.')
    ctx = execution if execution is not None else ExecutionContext()
    ctx.checkpoint()
    path = Path(path)
    with regular_binary_file(path, 'Se requiere un archivo NumPy regular.') as (stream, info):
        count, dtype = _read_layout(stream, info.st_size)
        budget = ensure_working_set(count, bytes_per_sample=64, live_arrays=1)
        with ctx.reserve(budget):
            values = np.empty(count, dtype=dtype)
            raw = memoryview(values.view(np.uint8))
            for offset in range(0, len(raw), _BLOCK_BYTES):
                ctx.checkpoint()
                chunk = raw[offset:offset + _BLOCK_BYTES]
                if stream.readinto(chunk) != len(chunk):
                    raise ValueError('Las muestras del NPY están incompletas.')
            if stream.read(1):
                raise ValueError('El tamaño del NPY cambió durante la lectura.')
            if dtype.kind in 'iu' and dtype.itemsize == 8:
                limit = 1 << 53
                if values.max() > limit or (dtype.kind == 'i' and values.min() < -limit):
                    raise ValueError('El archivo contiene enteros fuera del rango exacto garantizado (±2⁵³).')
            result = Signal(values, origin, 1 if step is None else step,
                            units or axes[0], path.stem, domain)
    ctx.checkpoint()
    return result


def save_numpy_signal(signal: Signal, path, execution=None):
    """Write the samples as a portable NPY vector. The axis belongs to the project."""
    ctx = execution if execution is not None else ExecutionContext()
    ctx.checkpoint()
    samples = np.asarray(signal.values, dtype='<c16', order='C')
    header = npy_format.header_data_from_array_1_0(samples)
    elements = _BLOCK_BYTES // samples.itemsize
    with atomic_binary_file(path, before_commit=ctx.checkpoint) as stream:
        npy_format.write_array_header_1_0(stream, header)
        for offset in range(0, samples.size, elements):
            ctx.checkpoint()
            block = samples[offset:offset + elements]
            if not np.isfinite(block).all():
                raise ValueError('La exportación NPY requiere muestras finitas.')
            stream.write(memoryview(block).cast('B'))
