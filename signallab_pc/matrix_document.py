"""Bounded rectangular complex matrix exchange using real/imaginary pairs."""

import numpy as np

from .resources import ResourceLimitError


def finite_matrix(value, label, limit, *, square=False):
    matrix = np.asarray(value)
    if matrix.ndim != 2 or 0 in matrix.shape or (square and matrix.shape[0] != matrix.shape[1]):
        shape = 'cuadrada no vacía' if square else 'bidimensional no vacía'
        raise ValueError(f'{label} debe ser una matriz {shape}.')
    if max(matrix.shape) > limit:
        raise ResourceLimitError(f'{label} admite hasta {limit} filas y columnas.')
    matrix = np.asarray(matrix, dtype=complex)
    if not np.isfinite(matrix).all():
        raise ValueError(f'{label} requiere valores finitos.')
    return matrix


def encode_pairs(matrix):
    return [[[value.real,value.imag] for value in row] for row in matrix]


def decode_pairs(value, limit):
    if not isinstance(value, list) or not value or not isinstance(value[0], list) or not value[0]:
        raise ValueError('La matriz requiere filas de pares [real, imaginaria].')
    rows, columns = len(value), len(value[0])
    if max(rows, columns) > limit:
        raise ResourceLimitError(f'La matriz admite hasta {limit} filas y columnas.')
    matrix = np.empty((rows,columns),dtype=complex)
    try:
        for i,row in enumerate(value):
            if not isinstance(row,list) or len(row) != columns:
                raise ValueError('Todas las filas deben tener la misma cantidad de columnas.')
            for j,pair in enumerate(row):
                if (not isinstance(pair,list) or len(pair) != 2
                        or any(type(part) not in (int,float) for part in pair)):
                    raise ValueError('Cada celda requiere un par [real, imaginaria].')
                matrix[i,j] = complex(*pair)
    except OverflowError as error:
        raise ValueError('Las celdas deben ser representables con precisión float64.') from error
    return matrix
