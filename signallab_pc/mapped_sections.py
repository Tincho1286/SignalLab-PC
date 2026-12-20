"""Keep ill-conditioned mapped poles separated in the digital realization."""
import numpy as np

from .filters import Transfer
from .polynomial_roots import polynomial_roots, repeated_denominators


def _rows(roots):
    # Real poles get independent first-order sections, even when repeated.
    # A rounded quadratic can already split a double root near |z|=1.
    real = sorted((float(r.real) for r in roots if not r.imag), key=abs)
    pairs = sorted((r for r in roots if r.imag > 0), key=abs)
    if len(real)+2*len(pairs) != len(roots):
        raise ValueError('No se pudieron emparejar los polos o ceros conjugados de la conversión.')
    return [[1., -2*r.real, abs(r)**2] for r in pairs] + [[1., -r, 0.] for r in real]


def _consistent(original, rebuilt):
    length = max(len(original), len(rebuilt))
    x = np.pad(original, (0, length-len(original)))
    y = np.pad(rebuilt, (0, length-len(rebuilt)))
    return np.max(abs(x-y)) <= 2e-9*np.max(abs(x))


def preserve_poles(source, result, period, method):
    if (len(source.a)==len(result.a)==2 and source.a[1].real != 0
            and abs(result.a[1]) == 1 and not result.advance):
        raise ValueError('El período T no permite distinguir el polo convertido del círculo unitario.')
    if (result.advance or len(result.a) < 3 or not np.any(result.b)
            or np.any(source.a.imag) or np.any(source.b.imag)):
        return result
    # Loss of significant digits at DC or Nyquist is a warning sign even
    # without an exact multiplicity in the binary analog coefficients.
    normalized = result.a.real / np.max(abs(result.a.real))
    edge = min(abs(np.polyval(normalized, p)) for p in (-1., 1.))
    if edge > 1e-9*np.sum(abs(normalized)) and not repeated_denominators(source.a):
        return result
    from .transfer_plane import effective_plane_system
    analog = effective_plane_system(source)
    poles = polynomial_roots(analog.a)
    active = np.trim_zeros(result.b, 'f')
    delay = len(result.b) - len(active)
    if method == 'impulse':
        mapped = np.exp(poles*period)
        zeros = polynomial_roots(active)
    else:
        if len(analog.b)>len(analog.a) or delay:
            return result
        def warp(values):
            return (2+values*period)/(2-values*period)
        mapped = warp(poles)
        finite = warp(polynomial_roots(analog.b))
        zeros = np.r_[finite, -np.ones(len(poles)-len(finite))]
    if not np.isfinite(mapped).all() or not np.isfinite(zeros).all():
        raise ValueError('Los polos o ceros convertidos exceden el rango numérico.')
    if np.any((poles.real != 0) & (abs(mapped) == 1)):
        raise ValueError('El período T no permite distinguir un polo convertido del círculo unitario.')
    numerator = [[0., 1., 0.]]*delay + _rows(zeros)
    denominator = _rows(mapped)
    rows = np.zeros((max(len(numerator), len(denominator)), 6))
    rows[:, 0] = rows[:, 3] = 1.
    if numerator:
        rows[:len(numerator), :3] = numerator
    rows[0, :3] *= active[0].real
    rows[:len(denominator), 3:] = denominator
    candidate = Transfer([1], [1], 'digital', result.name, sos=rows,
                         sample_period_s=period, roc=result.roc)
    if not (_consistent(result.a, candidate.a) and _consistent(result.b, candidate.b)):
        raise ValueError('La realización por secciones pierde precisión al convertir el filtro. Revisá T y el orden.')
    return candidate
