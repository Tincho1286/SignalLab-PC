"""Finite interpolation kernels with one rounding for subnormal contributions."""
from fractions import Fraction
import math

import numpy as np

from .jobs import checkpoint


_MIN_NORMAL = np.finfo(float).tiny


def subnormal_product(product, sample, weight):
    return (np.abs(product) < _MIN_NORMAL) & (sample != 0) & (weight != 0) & (np.abs(weight) != 1)


def _rounded(total):
    value = float(total)
    if value == 0 and total:
        raise FloatingPointError('La suma no nula queda por debajo de float64; no se sustituye por cero.')
    return value


def weighted_sum(coefficients, values):
    """Compensated sum with exact products when their range would affect accuracy."""
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        real = coefficients * values.real
        imag = coefficients * values.imag
    unsafe = (~np.isfinite(real) | ~np.isfinite(imag)
              | subnormal_product(real, values.real, coefficients)
              | subnormal_product(imag, values.imag, coefficients))
    try:
        if unsafe.any():
            raise OverflowError
        return complex(math.fsum(real), math.fsum(imag))
    except OverflowError:
        def component(samples):
            total = Fraction()
            for i, (weight, value) in enumerate(zip(coefficients, samples)):
                if i % 256 == 0:
                    checkpoint()
                total += Fraction(float(weight)) * Fraction(float(value))
            return _rounded(total)

        return complex(component(values.real), component(values.imag))


def _blend(left, right, wl, wr, exact_weight, check, erased=None):
    """Keep small residuals in either quadrature, even with a large other component."""
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        a,b=wl*left,wr*right
        result=a+b
        same=left==right
        result[same]=left[same]
        unsafe=~np.isfinite(result)
        if erased is not None:unsafe |= erased
        components=('real','imag') if np.iscomplexobj(left) else ('real',)
        for name in components:
            x,y,z=getattr(a,name),getattr(b,name),getattr(result,name)
            l,r=getattr(left,name),getattr(right,name)
            # Nearby same-sign endpoints have an exact binary difference.
            # Anchor at the nearer sample instead of rounding both products.
            close=(np.signbit(l)==np.signbit(r)) & (np.maximum(abs(l),abs(r))<=2*np.minimum(abs(l),abs(r)))
            if close.any():
                delta=r[close]-l[close]
                z[close]=np.where(wr[close]<=wl[close],l[close]+wr[close]*delta,r[close]-wl[close]*delta)
            unsafe |= subnormal_product(x,l,wl) | subnormal_product(y,r,wr)
            # An error of a few ulps in a weight can dominate the residual.
            unsafe |= (np.signbit(x)!=np.signbit(y)) & (abs(z)<1e-5*np.maximum(abs(x),abs(y)))
    for j in np.flatnonzero(unsafe & ~same):
        check()
        value=linear_value(left[j],right[j],exact_weight(j))
        result[j]=value if np.iscomplexobj(result) else value.real
    return result


def linear_grid(values, factor, *, stride=1):
    """Read positions k*stride/factor through the last input without extrapolating."""
    if factor==1 or len(values)==1:
        return values[::stride].copy()
    count=(len(values)-1)*factor//stride+1
    result=np.empty(count,dtype=np.result_type(values.dtype,np.float64))
    for start in range(0,count,16384):
        checkpoint()
        out=result[start:start+16384]
        left,r=np.divmod(np.arange(start,start+len(out),dtype=np.int64)*stride,factor)
        right=np.minimum(left+1,len(values)-1)
        out[:]=_blend(values[left],values[right],(factor-r)/factor,r/factor,
                      lambda j:Fraction(int(r[j]),int(factor)),checkpoint)
    return result


def linear_interpolator(axis,positions,check=checkpoint):
    """Prepare Cartesian weights once for all channels on a bounded ascending grid."""
    right=np.searchsorted(axis,positions,side='right').clip(1,len(axis)-1)
    left=right-1
    start,stop=axis[left],axis[right]
    with np.errstate(over='ignore',under='ignore',invalid='ignore'):
        span=stop-start
        wl=(stop-positions)/span
        wr=(positions-start)/span
    erased=((wl==0)&(positions!=stop))|((wr==0)&(positions!=start))|~np.isfinite(span)

    def weight(index):
        origin=Fraction(float(start[index]))
        return (Fraction(float(positions[index]))-origin)/(Fraction(float(stop[index]))-origin)

    def trace(samples):
        return _blend(samples[left],samples[right],wl,wr,weight,check,erased)

    return trace


def linear_record(axis,values,positions,check=checkpoint):
    """Interpolate a finite record in chunks with zero extension."""
    positions=np.asarray(positions,dtype=float)
    flat=positions.reshape(-1)
    output=np.zeros(flat.size,dtype=np.result_type(values.dtype,np.float64))
    for start in range(0,len(flat),16384):
        check()
        points=flat[start:start+16384]
        inside=(points>=axis[0])&(points<=axis[-1])
        if not inside.any():continue
        target=output[start:start+len(points)]
        if len(axis)==1:
            target[inside]=values[0]
        else:
            target[inside]=linear_interpolator(axis,points[inside],check)(values)
    return output.reshape(positions.shape)


def linear_value(left, right, weight):
    """Blend two complex values with an exact fractional position."""
    def blend(a, b):
        return _rounded((1 - weight) * Fraction(float(a)) + weight * Fraction(float(b)))

    return complex(blend(left.real, right.real), blend(left.imag, right.imag))
