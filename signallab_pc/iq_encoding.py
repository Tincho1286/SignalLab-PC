"""Explicit SIGMF/raw encodings for real or interleaved I/Q sample frames."""

from dataclasses import dataclass
import re

import numpy as np

from .experimental_signal import _finite


_DATATYPE = re.compile(r'([cr])([fiu])(8|16|32|64)(?:_(le|be))?\Z')


@dataclass(frozen=True, slots=True)
class IQEncoding:
    datatype: str
    scale: float = 1.
    code_offset: float = 0.

    def __post_init__(self):
        match = _DATATYPE.fullmatch(self.datatype) if isinstance(self.datatype, str) else None
        if match is None:
            raise ValueError('Formato IQ inválido. Indicá tipo, bits y endianness explícitos.')
        _, kind, digits, order = match.groups()
        bits = int(digits)
        if (kind == 'f' and bits not in (32, 64) or kind != 'f' and bits not in (8, 16, 32)
                or (bits == 8) != (order is None)):
            raise ValueError('La codificación admite enteros de 8, 16 o 32 bits y flotantes de 32 o 64 bits.')
        object.__setattr__(self, 'scale', _finite(self.scale, 'Escala de códigos', positive=True))
        object.__setattr__(self, 'code_offset', _finite(self.code_offset, 'Desplazamiento de código'))

    @property
    def complex(self):
        return self.datatype[0] == 'c'

    @property
    def dtype(self):
        _, kind, bits, order = _DATATYPE.fullmatch(self.datatype).groups()
        endian = '>' if order == 'be' else '<' if order == 'le' else '|'
        return np.dtype(f'{endian}{kind}{int(bits)//8}')

    @property
    def frame_bytes(self):
        return self.dtype.itemsize * (2 if self.complex else 1)

    @property
    def default_units(self):
        return 'count' if self.dtype.kind in ('i', 'u') and self.scale == 1 and self.code_offset == 0 else 'arbitrary'

    def decode(self, payload):
        if len(payload) % self.frame_bytes:
            raise ValueError('El archivo termina en una muestra incompleta.')
        values = np.frombuffer(payload, dtype=self.dtype).astype(np.float64)
        with np.errstate(over='ignore', invalid='ignore'):
            if self.code_offset:
                values -= self.code_offset
            if self.scale != 1.:
                values *= self.scale
        if not np.isfinite(values).all():
            raise ValueError('El registro contiene códigos no finitos o excede el rango numérico.')
        if not self.complex:
            return values
        result = np.empty(len(values)//2, dtype=np.complex128)
        result.real = values[::2]
        result.imag = values[1::2]
        return result

    def encode(self, values):
        data = np.asarray(values, dtype=np.complex128)
        if data.ndim != 1 or not np.isfinite(data).all():
            raise ValueError('Se requiere un vector de muestras finitas.')
        if not self.complex and np.any(data.imag != 0):
            raise ValueError('Una codificación real requiere componente imaginaria nula.')
        dtype = self.dtype
        components = np.empty(len(data)*(2 if self.complex else 1), dtype=np.float64)
        if self.complex:
            components[::2] = data.real
            components[1::2] = data.imag
        else:
            components[:] = data.real
        with np.errstate(over='ignore', invalid='ignore', under='ignore'):
            if self.scale != 1.:
                components /= self.scale
            if self.code_offset:
                components += self.code_offset
        if not np.isfinite(components).all():
            raise ValueError('La escala solicitada produce códigos no finitos.')
        if dtype.kind in ('i', 'u'):
            np.rint(components, out=components)
            limits = np.iinfo(dtype)
            if np.any(components < limits.min) or np.any(components > limits.max):
                raise ValueError('Las muestras exceden el rango entero del formato. Cambiá la escala o el tipo.')
        elif np.any(np.abs(components) > np.finfo(dtype).max):
            raise ValueError('Las muestras exceden el rango flotante del formato.')
        return components.astype(dtype).tobytes()
