"""Bounded Chebyshev terms shared by numerical and symbolic expressions."""
import operator

import numpy as np
from numpy.polynomial.chebyshev import chebval


def _degree(value):
    try:
        degree=operator.index(value)
    except TypeError:
        try:
            degree=int(value)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError('ChebyshevT requiere un grado entero entre 0 y 32.') from error
        if value!=degree:raise ValueError('ChebyshevT requiere un grado entero entre 0 y 32.')
    if not 0<=degree<=32:raise ValueError('ChebyshevT requiere un grado entero entre 0 y 32.')
    return degree


def numeric_term(degree, x):
    coefficients=np.zeros(_degree(degree)+1)
    coefficients[-1]=1
    return chebval(x,coefficients)


def symbolic_term(degree, x):
    from sympy import chebyshevt
    return chebyshevt(_degree(degree),x)
