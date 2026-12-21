"""Recover compact polynomial pieces from the weights of a Fourier comb."""

import sympy as sp

from .jobs import checkpoint
from .periodic_signals import ImpulseTrain, affine_train_term
from .resources import ensure_working_set


def _compact_pieces(weight, frequency, time, zero_is_line):
    folded = sp.piecewise_fold(weight)
    ordinary = folded
    if isinstance(folded, sp.Piecewise):
        nonzero_axis = sp.S.Reals - sp.FiniteSet(0)
        try:
            regions = [(branch, region) for branch, region in folded.as_expr_set_pairs(domain=nonzero_axis)
                       if region != sp.S.EmptySet]
        except (NotImplementedError, TypeError, ValueError):
            return None
        if len(regions) != 1 or regions[0][1] != nonzero_axis:
            return None
        ordinary = regions[0][0]
    if ordinary.free_symbols - {frequency}:
        return None

    ordinary = ordinary.replace(lambda node:node.func in (sp.sin,sp.cos), lambda node:node.rewrite(sp.exp))
    delayed = {}
    for term in sp.Add.make_args(sp.expand(sp.cancel(ordinary))):
        checkpoint()
        constant = sp.S.One
        exponent = sp.S.Zero
        power = sp.S.Zero
        for factor in sp.Mul.make_args(sp.factor_terms(term)):
            if not factor.has(frequency):
                constant *= factor
            elif factor.func == sp.exp:
                exponent += factor.args[0]
            else:
                base, degree = factor.as_base_exp()
                if base != frequency or not isinstance(degree, sp.Integer):
                    return None
                power += degree
        if power >= 0 or constant.is_finite is not True:
            return None
        # (i*w)^(-k) times a shift gives a truncated power away from w=0.
        # Requiring all right-hand polynomials to cancel removes the singular
        # terms at w=0 and leaves an ordinary compact-support transform.
        delay = sp.simplify(sp.I*sp.diff(exponent, frequency))
        phase = sp.expand(exponent+sp.I*frequency*delay)
        if delay.has(frequency) or phase.has(frequency) or delay.is_real is not True or delay.is_finite is not True:
            return None
        order = int(-power)
        ensure_working_set(order**2, bytes_per_sample=1024, live_arrays=8)
        coefficient = constant*sp.exp(phase)*sp.I**order/sp.factorial(order-1)
        delayed[delay] = delayed.get(delay, sp.S.Zero) + coefficient*(time-delay)**(order-1)

    if sp.expand(sp.Add(*delayed.values())) != 0:
        return None
    stops = sorted(delayed)
    pieces = []
    branch = sp.S.Zero
    for left, right in zip(stops, stops[1:]):
        checkpoint()
        branch = sp.expand(branch+delayed[left])
        if branch != 0:
            pieces.append((left, right, branch))
    if zero_is_line:
        area = sp.Add(*(sp.integrate(branch,(time,left,right)) for left,right,branch in pieces))
        actual_dc = folded.subs(frequency,0)
        if actual_dc.has(sp.zoo,sp.nan):
            # The compact-support expression has a unique continuous extension.
            # Only use it when no explicit conflicting value was supplied.
            if isinstance(folded, sp.Piecewise):
                return None
            actual_dc = area
        mismatch = sp.simplify(actual_dc-area)
        if isinstance(folded, sp.Piecewise) and mismatch.is_zero is False:
            raise ValueError('El valor puntual del peso del impulso de Dirac difiere del límite o es discontinuo.')
        if actual_dc.is_finite is not True or mismatch != 0:
            return None
    return pieces


def _periodize(pieces, time, spacing, origin, area):
    if not pieces:
        return sp.S.Zero
    period = 2*sp.pi/spacing
    start = pieces[0][0]
    end = start+period
    changes = {start:sp.S.Zero,end:sp.S.Zero}
    copies = 0
    for left, right, branch in pieces:
        begin = sp.floor((left-start)/period)
        beyond = sp.ceiling((right-start)/period)
        if not isinstance(begin,sp.Integer) or not isinstance(beyond,sp.Integer):
            return None
        copies += int(beyond-begin)
        ensure_working_set(copies, bytes_per_sample=4096, live_arrays=8)
        for index in range(int(begin),int(beyond)):
            checkpoint()
            offset = period*index
            low = sp.Max(start,left-offset)
            high = sp.Min(end,right-offset)
            if high <= low:
                continue
            adjusted = branch.subs(time,time+offset)*sp.exp(-sp.I*origin*offset)
            changes[low] = changes.get(low,sp.S.Zero)+adjusted
            changes[high] = changes.get(high,sp.S.Zero)-adjusted

    points = sorted(changes)
    intervals = []
    branch = sp.S.Zero
    for left, right in zip(points,points[1:]):
        branch = sp.expand(branch+changes[left])
        intervals.append((left,right,branch))
    before = intervals[-1][2].subs(time,end)*sp.exp(-sp.I*origin*period)
    formula = []
    scale = area/spacing
    for left,right,branch in intervals:
        checkpoint()
        after = branch.subs(time,left)
        difference = sp.simplify(before-after)
        if difference != 0:
            formula.append((sp.simplify(scale*(after+difference/2)),sp.Eq(time,left)))
        formula.append((sp.expand(scale*branch),time<right if right!=end else True))
        before = branch.subs(time,right)
    phase = start+sp.Mod(time-start,period)
    return sp.exp(sp.I*origin*(time-phase))*sp.Piecewise(*formula).subs(time,phase)


def _exponential_delays(weight, frequency):
    from .harmonic_measures import _exponential_terms

    modes=_exponential_terms(weight,frequency)
    if modes is None:
        return None
    delays=[]
    for rate,coefficient in modes:
        delay=sp.simplify(sp.I*rate)
        if delay.is_real is not True or delay.is_finite is not True or coefficient.is_finite is not True:
            return None
        delays.append((delay,coefficient))
    return delays


def _band_limited_comb(weight, train, frequency, time, geometry):
    """Invert a finite change to a uniform comb, including disjoint bands."""
    from .periodic_signals import weighted_lines

    if not weight.has(sp.Piecewise, sp.Heaviside):
        return None
    folded = sp.piecewise_fold(weight.rewrite(sp.Piecewise))
    if not isinstance(folded, sp.Piecewise):
        return None
    try:
        pairs = folded.as_expr_set_pairs(domain=sp.S.Reals)
        if sp.Union(*(region for _, region in pairs)) != sp.S.Reals:
            return None
        tails = {value for value, region in pairs
                 if region.inf == -sp.oo or region.sup == sp.oo}
        if len(tails) != 1:
            return None
        background, = tails
        if background.has(frequency) or background.is_finite is not True:
            return None
        support = sp.Union(*(region.closure for value, region in pairs if value != background))
    except (NotImplementedError, ValueError, TypeError):
        return None

    spacing, origin, area = geometry
    # Work on closed components separately. A very wide gap between two
    # passbands must not require enumerating the rejected harmonics.
    components = support.args if isinstance(support, sp.Union) else (support,)
    lines = []
    for region in components:
        checkpoint()
        if region == sp.S.EmptySet:
            continue
        if isinstance(region, sp.FiniteSet):
            spans = [(point, point) for point in region]
        elif isinstance(region, sp.Interval):
            spans = [(region.start, region.end)]
        else:
            return None
        for start, stop in spans:
            # Include both boundaries so a jump on a spectral line is checked.
            selected = weighted_lines((weight-background)*train, frequency, start, stop, right_open=False)
            if selected is None:
                return None
            ensure_working_set(len(lines)+len(selected), bytes_per_sample=1024, live_arrays=8)
            lines.extend(selected)
    base = background*area/spacing*sp.exp(sp.I*origin*time)*ImpulseTrain(time, 2*sp.pi/spacing)
    return base + sp.Add(*(mass*sp.exp(sp.I*position*time) for position, mass in lines))/(2*sp.pi)


def _carrier(weight, frequency):
    """Find a common center from affine reciprocal powers without solving a polynomial."""
    center = None
    for power in weight.atoms(sp.Pow):
        if not (power.exp.is_Integer and power.exp.is_negative and power.base.has(frequency)):
            continue
        checkpoint()
        slope = power.base.diff(frequency)
        if slope.has(frequency) or slope.is_zero is not False:
            continue
        root = sp.simplify(-power.base.subs(frequency, 0)/slope)
        if root.free_symbols or root.is_real is not True or root.is_finite is not True:
            continue
        if center is not None and center != root:
            return None
        center = root
    return center


def inverse_weighted_comb(term, frequency, time):
    trains = term.atoms(ImpulseTrain)
    if len(trains) != 1:
        return None
    train, = trains
    weight = term.extract_multiplicatively(train)
    geometry = affine_train_term(train,frequency)
    if (weight is None or geometry is None or not weight.has(frequency)
            or weight.has(ImpulseTrain,sp.DiracDelta)):
        return None
    spacing, origin, area = geometry
    if (spacing.free_symbols or origin.free_symbols or spacing.is_positive is not True
            or spacing.is_finite is not True or origin.is_finite is not True):
        return None
    finite = _band_limited_comb(weight, train, frequency, time, geometry)
    if finite is not None:
        return finite
    delays=_exponential_delays(weight,frequency)
    if delays is not None:
        period=2*sp.pi/spacing
        return sp.Add(*(coefficient*area/spacing*sp.exp(sp.I*origin*(time-delay))*ImpulseTrain(time-delay,period)
                        for delay,coefficient in delays))
    # For u = w - carrier, the comb starts at origin - carrier. Retaining
    # that offset is essential when the carrier lies between spectral lines.
    carrier = _carrier(weight, frequency)
    centers = (carrier, sp.S.Zero, origin)
    for center in dict.fromkeys(centers):
        if center is None:
            continue
        relative = sp.simplify(origin-center)
        zero_is_line = (relative/spacing).is_integer
        if zero_is_line is None:
            continue
        shifted = weight.subs(frequency,frequency+center) if center != 0 else weight
        pieces = _compact_pieces(shifted,frequency,time,zero_is_line)
        if pieces is not None:
            result = _periodize(pieces,time,spacing,sp.S.Zero if zero_is_line else relative,area)
            return None if result is None else sp.exp(sp.I*center*time)*result
    return None


def _compact_cycle(weight, frequency, time, *, lattice=None):
    """Invert the spectrum of one finite cycle, including a modulated envelope."""
    def on_line(point):
        if lattice is None:
            return False
        origin,spacing = lattice
        return ((origin-point)/spacing).is_integer is not False

    center = _carrier(weight, frequency)
    if center is not None and center != 0:
        pieces = _compact_pieces(weight.subs(frequency,frequency+center),frequency,time,on_line(center))
        if pieces is not None:
            return [(a,b,h*sp.exp(sp.I*center*time)) for a,b,h in pieces]
    return _compact_pieces(weight,frequency,time,on_line(sp.S.Zero))


def _half_periodic_shape(weight,period,direction,frequency,time,origin):
    if weight==0:return sp.S.Zero
    delays=_exponential_delays(weight,frequency)
    if delays is not None:
        return sp.Add(*(coefficient*sp.exp(sp.I*origin*(time-delay))
                        *sp.Heaviside(direction*(time-delay)+period/2,1)*ImpulseTrain(time-delay,period)
                        for delay,coefficient in delays))
    spacing=2*sp.pi/period
    pieces=_compact_cycle(weight,frequency,time,lattice=(origin,spacing))
    if pieces is None:return None
    if not pieces:return sp.S.Zero
    start=pieces[0][0]
    end=pieces[-1][1]
    if (period-end+start).is_nonnegative is not True:return None
    shape=_periodize(pieces,time,spacing,origin,spacing)
    if shape is None:return None
    if direction==1:
        return sp.Piecewise((0,time<start),(pieces[0][2].subs(time,start)/2,sp.Eq(time,start)),(shape,True))
    return sp.Piecewise((shape,time<end),(pieces[-1][2].subs(time,end)/2,sp.Eq(time,end)),(0,True))


def inverse_principal_spectrum(value,frequency,time):
    """Recover polynomial half-periods from matching line and PV weights."""
    from .periodic_signals import PVCot
    from .periodic_generalized import cotangent_geometry

    def lattice(period,origin):
        # Shifting a cotangent or a comb by an integer spacing preserves it.
        return sp.simplify(period),sp.Mod(origin,2*sp.pi/period)

    remaining=[]
    weights={}
    line_weights={}
    for term in sp.Add.make_args(sp.expand_mul(value)):
        checkpoint()
        principal=term.atoms(PVCot)
        if principal:
            if len(principal)!=1:return None
            node,=principal
            weight=term.extract_multiplicatively(node)
            if weight is None or weight.has(PVCot,ImpulseTrain,sp.DiracDelta):return None
            geometry=cotangent_geometry(node,frequency)
            if geometry is None:
                return None
            period,origin,sign=geometry
            key=lattice(period,origin)
            weights[key]=weights.get(key,sp.S.Zero)+sign*weight
        else:
            trains=term.atoms(ImpulseTrain)
            if len(trains)==1:
                train,=trains
                weight=term.extract_multiplicatively(train)
                geometry=affine_train_term(train,frequency)
                if weight is not None and geometry is not None and not weight.has(sp.DiracDelta,ImpulseTrain):
                    spacing,origin,area=geometry
                    if spacing.is_positive is not True or spacing.is_finite is not True or origin.is_finite is not True:
                        return None
                    key=lattice(2*sp.pi/spacing,origin)
                    line_weights[key]=line_weights.get(key,sp.S.Zero)+area*weight
                    continue
            remaining.append(term)

    known=[]
    for (period,origin),principal_weight in weights.items():
        checkpoint()
        total=period*line_weights.pop((period,origin),sp.S.Zero)/sp.pi
        difference=2*sp.I*principal_weight
        # The sum of cycle weights multiplies the comb. Their difference
        # sets the sign of the cotangent for the right and left tails.
        right=_half_periodic_shape(sp.simplify((total+difference)/2),period,1,frequency,time,origin)
        left=_half_periodic_shape(sp.simplify((total-difference)/2),period,-1,frequency,time,origin)
        if right is None or left is None:return None
        known.extend((right,left))
        remaining.append(-total/2)
    remaining.extend(weight*ImpulseTrain(frequency-origin,2*sp.pi/period)
                     for (period,origin),weight in line_weights.items())
    leftover=sp.simplify(sp.Add(*remaining))
    if leftover!=0 and not leftover.has(ImpulseTrain,sp.DiracDelta):
        compact=_compact_cycle(leftover,frequency,time)
        if compact is not None:
            known.extend(branch*(sp.Heaviside(time-start)-sp.Heaviside(time-stop)) for start,stop,branch in compact)
            leftover=sp.S.Zero
    return sp.Add(*known),leftover
