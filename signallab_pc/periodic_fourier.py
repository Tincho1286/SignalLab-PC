"""Transform pairs for ordinary waveforms defined by a continuous cycle."""

import sympy as sp
from sympy.calculus.util import continuous_domain

from .jobs import checkpoint
from .periodic_signals import ImpulseTrain, continuous_periodic_components, repeat, wrapped_interval, wrapped_period


def _reject_nonintegrable_pole(branch, time, lower, upper):
    from .cas_integrals import NonintegrablePole, nonintegrable_pole

    point = nonintegrable_pole(branch, time, lower, upper)
    if point is not None:
        raise NonintegrablePole(time, point)


def _slice_cycle(pieces, period, start, time, lower, upper):
    """Yield the pieces of an interval no longer than one period."""
    offset = period*sp.floor((lower-start)/period)
    for lo,hi,branch in pieces:
        for shift in (offset,offset+period):
            left,right = sp.Max(lower,lo+shift),sp.Min(upper,hi+shift)
            if left < right:
                yield left,right,branch.subs(time,time-shift)


def _bounded_cycle(value, time):
    if value.free_symbols - {time} or value.has(ImpulseTrain, sp.DiracDelta):
        return None
    wrapping = wrapped_period(value, time)
    if wrapping is None:
        return None
    period, start, cycle = wrapping
    end = start+period
    cycle = sp.piecewise_fold(cycle.rewrite(sp.Piecewise))
    window = sp.Interval.open(start, end)
    try:
        from .periodic_support import axis_regions
        regions = axis_regions(cycle, time, window) if isinstance(cycle, sp.Piecewise) else [(cycle, window)]
    except (NotImplementedError, TypeError, ValueError):
        return None
    pieces = []
    for branch, region in regions:
        checkpoint()
        for part in (region.args if isinstance(region, sp.Union) else (region,)):
            if isinstance(part, sp.FiniteSet) or part == sp.S.EmptySet:
                continue
            if not isinstance(part, sp.Interval):
                return None
            interior = sp.Interval.open(part.start, part.end)
            try:
                continuous = all(continuous_domain(component, time, interior) == interior
                                 for component in branch.as_real_imag())
            except (NotImplementedError, TypeError, ValueError):
                return None
            if not continuous:
                _reject_nonintegrable_pole(branch, time, part.start, part.end)
                return None
            pieces.append((part.start, part.end, branch))
    if not pieces:
        return None
    pieces.sort(key=lambda piece: piece[0])
    starts, stops, branches = zip(*pieces)
    if starts != (start, *stops[:-1]) or stops[-1] != end:
        return None
    limits = []
    for index, (lower, _, branch) in enumerate(pieces):
        checkpoint()
        left = sp.limit(branches[index-1], time, stops[index-1], dir='-')
        right = sp.limit(branch, time, lower, dir='+')
        if left.is_finite is not True or right.is_finite is not True:
            _reject_nonintegrable_pole(branches[index-1], time, starts[index-1], stops[index-1])
            _reject_nonintegrable_pole(branch, time, lower, stops[index])
            return None
        limits.append((left, right))
    return period, start, pieces, limits


def periodic_fourier_pair(value, time, frequency):
    """Return the exact line spectrum and its canonical inverse at the jumps."""
    cycle = _bounded_cycle(value, time)
    if cycle is not None:
        return _cycle_fourier(cycle, time, frequency)
    components = continuous_periodic_components(value, time)
    if components is None or len(components) < 2:
        return None
    from .impulse_pairs import fourier_pairs

    spectra, waveforms = [], []
    for _, waveform in components:
        checkpoint()
        if waveform.has(sp.Mod):
            cycle = _bounded_cycle(waveform, time)
            pair = _cycle_fourier(cycle, time, frequency) if cycle is not None else None
            if pair is None:
                return None
            spectrum, waveform = pair
        else:
            spectrum, rest = fourier_pairs(waveform, time, frequency)
            if rest != 0:
                return None
        spectra.append(spectrum)
        waveforms.append(waveform)
    return sp.Add(*spectra), sp.Add(*waveforms)


def cycle_spectrum(cycle, variable, output, *, inverse=False):
    """Evaluate the comb weight with the correct sign and normalization."""
    period, _, pieces, _ = cycle
    weight = sp.S.Zero
    kernel = sp.exp((sp.I if inverse else -sp.I)*output*variable)
    for lower, upper, branch in pieces:
        checkpoint()
        area = sp.integrate(branch*kernel, (variable, lower, upper))
        if area.has(sp.Integral, sp.oo, -sp.oo, sp.zoo, sp.nan):
            return None
        weight += area
    spacing = 2*sp.pi/period
    divisor = 2*sp.pi if inverse else sp.S.One
    return spacing*weight*ImpulseTrain(output, spacing)/divisor


def _cycle_fourier(cycle, time, frequency):
    spectrum = cycle_spectrum(cycle, time, frequency)
    if spectrum is None:
        return None
    period, start, pieces, limits = cycle
    end = start+period
    entries = []
    for (lower, upper, branch), (left, right) in zip(pieces, limits):
        checkpoint()
        midpoint = sp.simplify((left+right)/2)
        if sp.simplify(branch.subs(time, lower)-midpoint) != 0:
            entries.append((midpoint, sp.Eq(time, lower)))
        entries.append((branch, time < upper if upper != end else True))

    return spectrum, repeat(sp.Piecewise(*entries), time, period, start)


def periodic_laplace(value, time, output):
    """Use the cycle starting at zero and sum its causal repetitions."""
    cycle = _bounded_cycle(value, time)
    if cycle is not None:
        return _cycle_laplace(cycle, time, output)
    components = continuous_periodic_components(value, time)
    if components is None or len(components) < 2:
        return None
    terms = []
    for _, waveform in components:
        checkpoint()
        if waveform.has(sp.Mod):
            cycle = _bounded_cycle(waveform, time)
            term = _cycle_laplace(cycle, time, output) if cycle is not None else None
        else:
            term = sp.laplace_transform(waveform, time, output, noconds=True)
        if term is None or term.has(sp.LaplaceTransform):
            return None
        terms.append(term)
    return sp.Add(*terms)


def _cycle_laplace(cycle, time, output):
    period, start, pieces, _ = cycle
    kernel = sp.exp(-output*time)
    terms = []
    for left,right,branch in _slice_cycle(pieces,period,start,time,sp.S.Zero,period):
        checkpoint()
        area = sp.integrate(branch*kernel, (time,left,right), conds='none')
        if area.has(sp.Integral, sp.oo, -sp.oo, sp.zoo, sp.nan):
            return None
        terms.append(area)
    return sp.Add(*terms)/(1-sp.exp(-output*period))


def finite_laplace_piece(value,time,output,lower,upper):
    from .cas_integrals import (NonintegrablePole, complete_exceptional_values, finite_singularities,
                                nonintegrable_pole, one_sided_intervals)

    singularities = finite_singularities(value,time,lower,upper)
    pole = nonintegrable_pole(value,time,lower,upper,poles=singularities)
    if pole is not None:
        raise NonintegrablePole(time,pole)
    distance = sp.Dummy('distance',positive=True)
    integrals = []
    for start,stop in one_sided_intervals(lower,upper,singularities):
        if start in singularities or stop in singularities:
            coordinate = start+distance if start in singularities else stop-distance
            density = sp.simplify(value.subs(time,coordinate))
            integrals.append(sp.Integral(density*sp.exp(-output*coordinate),(distance,0,stop-start)))
        else:
            integrals.append(sp.Integral(value*sp.exp(-output*time),(time,start,stop)))

    def integrate_at(frequency):
        terms = []
        for integral in integrals:
            checkpoint()
            item = integral.subs(output,frequency)
            try:
                term = item.doit()
            except (ValueError,TypeError,NotImplementedError):
                term = item
            # Preserve the integral when the backend needs complex-branch
            # markers that cannot be transferred as ordinary expressions.
            terms.append(item if term.has(sp.exp_polar,sp.polar_lift) else term)
        return sp.Add(*terms)

    result = complete_exceptional_values(integrate_at(output),output,sp.S.Complexes,integrate_at)
    return result.xreplace({output>-sp.oo:sp.true,output<sp.oo:sp.true,-sp.oo<output:sp.true,sp.oo>output:sp.true})


def imaginary_axis(value,parameter,frequency):
    expression=value.subs(parameter,sp.I*frequency)
    return expression.replace(lambda node:isinstance(node,(sp.Equality,sp.Unequality)),sp.simplify)


def periodic_integral(value, time, lower, upper, *, laplace_variable=None):
    """Reuse full cycles where possible, or split a finite span at its wraps."""
    lower, upper = sp.sympify(lower, strict=True), sp.sympify(upper, strict=True)

    def integrate(pieces):
        terms=[]
        for left,right,branch in pieces:
            checkpoint()
            area=(sp.integrate(branch,(time,left,right)) if laplace_variable is None
                  else finite_laplace_piece(branch,time,laplace_variable,left,right))
            terms.append(area)
        return sp.Add(*terms)

    cycle = _bounded_cycle(value,time)
    if cycle is None:
        pieces = wrapped_interval(value,time,lower,upper)
        return None if pieces is None else integrate(pieces)
    period,start,pieces,_ = cycle
    cycles = sp.floor((upper-lower)/period)
    if not isinstance(cycles,sp.Integer):
        return None
    whole = integrate(_slice_cycle(pieces,period,start,time,lower,lower+period)) if cycles else sp.S.Zero
    remainder = integrate(_slice_cycle(pieces,period,start,time,lower,upper-cycles*period))
    if laplace_variable is None or not cycles:
        return cycles*whole+remainder
    factor = sp.exp(-laplace_variable*period)
    repeat_count = sp.Piecewise((cycles,sp.Eq(factor,1)),((1-factor**cycles)/(1-factor),True))
    return whole*repeat_count+factor**cycles*remainder


def finite_harmonic_spectrum(value, time, frequency):
    """Integrate bounded harmonic intervals, including the resonant frequencies."""
    from .harmonic_measures import _exponential_terms
    from .periodic_support import finite_periodic_correction

    if not value.has(sp.Piecewise) or value.has(sp.DiracDelta, ImpulseTrain, sp.Mod):
        return None
    if any(condition.free_symbols - {time} for piece in value.atoms(sp.Piecewise)
           for _, condition in piece.args):
        return None
    split = finite_periodic_correction(value, time, require_wrap=False)
    if split is None or split[0] != 0:
        return None
    terms = []
    for branch, left, right in split[1]:
        checkpoint()
        harmonics = _exponential_terms(branch, time)
        if harmonics is None:
            return None
        length = right - left
        center = (right + left) / 2
        for slope, weight in harmonics:
            carrier = slope / sp.I
            if carrier.is_real is not True:
                return None
            offset = frequency - carrier
            # Integrate around the midpoint. Keep the removable value explicit
            # so the CAS uses the same convention as the plotted spectrum.
            area = sp.Piecewise((length, sp.Eq(offset, 0)),
                                (2 * sp.sin(offset * length / 2) / offset, True))
            terms.append(weight * sp.exp(-sp.I * offset * center) * area)
    return sp.Add(*terms)


def windowed_periodic_fourier(value,time,frequency,*,retain_integrals=False):
    """Transform a periodic waveform with a finite portion replaced or removed."""
    if value.has(ImpulseTrain,sp.DiracDelta):return None
    from .periodic_support import finite_periodic_correction
    split=finite_periodic_correction(value,time,require_wrap=False)
    if split is None:return None
    exterior,correction=split
    spectrum=sp.S.Zero
    if exterior!=0:
        base=periodic_fourier_pair(exterior,time,frequency)
        if base is None:return None
        spectrum=base[0]
    parameter=sp.Dummy('laplace_frequency')
    terms=[]
    for branch,left,right in correction:
        checkpoint()
        if branch==0:continue
        area=(periodic_integral(branch,time,left,right,laplace_variable=parameter) if branch.has(sp.Mod)
              else finite_laplace_piece(branch,time,parameter,left,right))
        if area is None or area.has(sp.nan,sp.oo,sp.zoo):return None
        if area.has(sp.Integral) and (not retain_integrals or exterior!=0):return None
        terms.append(area)
    return spectrum+sp.factor_terms(imaginary_axis(sp.Add(*terms),parameter,frequency))


def has_nonzero_periodic_tail(value,time):
    from .periodic_support import split_periodic_support
    parts=split_periodic_support(value,time)
    if parts is None:return False
    for branch,left,right in parts:
        if left.is_finite and right.is_finite:continue
        cycle=_bounded_cycle(branch,time)
        if cycle is None:continue
        # An interior zero is not evidence of an identically zero waveform.
        # On a continuous piece a single nonzero witness is sufficient.
        for lower,upper,piece in cycle[2]:
            checkpoint()
            if piece.is_zero is False:
                return True
            if piece.is_zero is True:
                continue
            for point in ((lower+upper)/2, (3*lower+upper)/4, (lower+3*upper)/4):
                if piece.subs(time,point).is_zero is False:
                    return True
            # All three probes can be roots of a nonzero polynomial.
            if piece.is_polynomial(time):
                from .cas_algebra import check_polynomial_size

                check_polynomial_size(piece, time)
                if any(c.is_zero is False for c in sp.Poly(piece, time).coeffs()):
                    return True
    return False


def gated_periodic_laplace(value, time, output):
    """Laplace from zero with an exact ROC for a gated periodic waveform."""
    if value.has(ImpulseTrain,sp.DiracDelta):
        return None
    from .periodic_support import split_periodic_support
    split=split_periodic_support(value,time,preserve_addends=True)
    if split is None:
        return None
    finite=[]
    tail=sp.S.Zero
    for branch,left,right in split:
        start=sp.Max(0,left)
        if start>=right or branch==0:
            continue
        if right==sp.oo:
            transformed=periodic_laplace(branch.subs(time,time+start),time,output)
            if transformed is None and not branch.has(time):
                transformed=branch/output
            if transformed is None:
                return None
            tail=sp.exp(-output*start)*transformed
        else:
            transformed=(periodic_integral(branch,time,start,right,laplace_variable=output) if branch.has(sp.Mod)
                         else finite_laplace_piece(branch,time,output,start,right))
            if transformed is None or transformed.has(sp.Integral,sp.nan,sp.oo,sp.zoo):
                return None
            finite.append(transformed)
    return sp.Add(*finite),tail
