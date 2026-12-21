"""A transform input retains its support, exact values and completion policy."""
from dataclasses import dataclass
from copy import deepcopy
import sympy as sp
from .calculation_notes import capture


@dataclass(frozen=True)
class Definition:
    source:str
    expression:sp.Expr
    variable:sp.Symbol
    domain:str
    support:tuple|None=None
    support_kind:str='signal_support'
    extensions:tuple=()
    conditions:tuple=()

    def metadata(self):
        from .cas_engine import encode
        return {'schema_version':1,'source':self.source,'effective_expression':str(self.expression),
            'encoded_expression':encode(self.expression),'variable':str(self.variable),'domain':self.domain,
            'support':{'lower':str(self.support[0]),'upper':str(self.support[1]),'kind':self.support_kind} if self.support else None,
            'extensions':deepcopy(list(self.extensions)),'input_conditions':list(self.conditions),
            'extension_policy':'finite_equal_two_sided_real_limits','outside_support':'zero' if self.support_kind=='signal_support' and self.support else None}

    def integral_expression(self, *, cancel=True):
        """Isolated ordinary point values have zero measure, unlike impulses."""
        from .periodic_signals import ImpulseTrain,PVCot
        if self.expression.has(sp.DiracDelta,ImpulseTrain,PVCot):return self.expression
        def strip(piece):
            if piece.has(sp.DiracDelta) or piece.args[-1].cond is not sp.true or any(condition.free_symbols-{self.variable} for _,condition in piece.args):return piece
            kept=[]
            for value,condition in piece.args:
                if condition is not sp.true:
                    try:region=condition.as_set()
                    except (NotImplementedError,ValueError,TypeError):region=None
                    if isinstance(region,sp.FiniteSet):continue
                kept.append((value,condition))
            return sp.Piecewise(*kept) if kept else piece
        value=self.expression.replace(lambda v:isinstance(v,sp.Piecewise),strip)
        # Exact rational cancellation is valid almost everywhere for ordinary
        # integrals. Distribution coefficients keep their explicit definition.
        return value if not cancel or value.has(sp.DiracDelta) else sp.factor_terms(sp.cancel(value))


def _ordered_integer_gates(expression, gates):
    """Sweep affine step and impulse changes on one integer axis."""
    from .jobs import checkpoint
    from .resources import ensure_working_set
    index = None
    active, changes = {}, {}
    for gate in gates:
        checkpoint()
        step = gate.func == sp.Heaviside
        argument = gate.args[0] if step else gate.args[0]-gate.args[1]
        if len(argument.free_symbols) != 1 or (not step and len(gate.args) != 2):
            return None
        symbol, = argument.free_symbols
        if symbol.is_integer is not True or (index is not None and symbol != index):
            return None
        index = symbol
        # Do not expand a high power just to decide whether a gate is affine.
        coefficient = argument.coeff(index)
        constant = argument - coefficient*index
        if (coefficient.is_Rational is not True or not coefficient
                or constant.is_Rational is not True):
            return None
        root = -constant/coefficient
        left = sp.S.One if step and coefficient < 0 else sp.S.Zero
        right = sp.S.One if step and coefficient > 0 else sp.S.Zero
        active[gate] = left
        if root.is_integer:
            middle = gate.args[1] if step else sp.S.One
            if middle != left:
                changes.setdefault(root, {})[gate] = middle
            if middle != right:
                changes.setdefault(root+1, {})[gate] = right
        elif left != right:
            changes.setdefault(sp.ceiling(root), {})[gate] = right
    ensure_working_set((len(changes)+1)*(1+int(sp.count_ops(expression))),
                       bytes_per_sample=96,live_arrays=2)
    cases = []
    for boundary in sorted(changes):
        checkpoint()
        cases.append((expression.xreplace(active), index < boundary))
        active.update(changes[boundary])
    return sp.Piecewise(*cases, (expression.xreplace(active), True), evaluate=False)


def fold_discrete_gates(expression):
    """Give inactive steps and impulses their zero branch before evaluation."""
    if expression.has(sp.Heaviside, sp.KroneckerDelta):
        gates = expression.atoms(sp.Heaviside, sp.KroneckerDelta)
        if len(gates)>1 and not expression.has(sp.Piecewise):
            ordered = _ordered_integer_gates(expression, gates)
            if ordered is not None:
                return ordered
        expression = expression.replace(
            lambda node: node.func in (sp.Heaviside, sp.KroneckerDelta),
            lambda node: node.rewrite(sp.Piecewise),
        )
        return sp.piecewise_fold(expression)
    return expression


def _integer_progression(group):
    """Extract the first residue and stride of a rational affine family."""
    if not isinstance(group,sp.ImageSet) or group.base_set!=sp.S.Integers:
        return None
    k,=group.lamda.variables
    term=sp.expand(group.lamda.expr)
    if not (term.coeff(k).is_Rational and (term-term.coeff(k)*k).is_Rational):
        return None
    integers=group.intersect(sp.S.Integers)
    if not isinstance(integers,sp.ImageSet):
        return None
    k,=integers.lamda.variables
    term=sp.expand(integers.lamda.expr)
    step=abs(term.coeff(k))
    offset=term.subs(k,0)
    if step.is_Integer and step>0 and offset.is_Integer:
        return offset%step,step


def _active_branches(expression,variable,lower,upper):
    from .periodic_support import axis_regions
    from .z_direct_pairs import intervals
    try:
        parts=axis_regions(expression,variable)
    except (ValueError,TypeError,NotImplementedError):
        return None
    active=[]
    for branch,region in parts:
        spans=intervals(region.intersect(sp.Interval(lower,upper)))
        if spans is None:
            return None
        for start,stop in spans:
            active.append((start,stop,branch))
    if expression.args[-1].cond is not sp.true:
        cursor=lower
        for start,stop,_ in sorted(active,key=lambda part:part[0]):
            if start>cursor:
                break
            cursor=stop+1
            if stop==upper:
                return active
        missing = (f'El primer índice sin valor es n={cursor}.' if cursor != -sp.oo else
                   'Hay índices sin valor hacia −∞.')
        raise ValueError(f'La señal por tramos quedó sin definir en parte del soporte. {missing} '
                         'Agregá el tramo que falta o acotá el soporte.')
    return active


def _note_reduced_samples(expression,variable,reduced,progressions,lower,upper):
    """Record each affected residue class without materializing a long support."""
    from .calculation_notes import record_extension
    k=sp.Symbol('k',integer=True)
    for offset,step in progressions:
        start=sp.ceiling((lower-offset)/step)
        end=sp.floor((upper-offset)/step)
        if start>end:
            continue
        representative=offset+step*(start if start.is_finite else end if end.is_finite else 0)
        if not expression.subs(variable,representative).has(sp.nan,sp.zoo,sp.oo,-sp.oo):
            continue
        if start==end:
            record_extension(expression,variable,representative,reduced.subs(variable,representative))
        else:
            point=offset+step*k
            record_extension(expression,variable,point,reduced.subs(variable,point),
                             family=(k,start,end))


def complete_discrete_support(expression,variable,lower,upper):
    """Check isolated poles and periodic holes before integer simplification.

    The continuous extension locates candidates only. An explicit sample or
    an inactive branch still takes precedence over its surrounding formula.
    """
    if not expression.has(variable):
        return expression
    active=None
    if isinstance(expression,sp.Piecewise) and expression.args[-1].cond is not sp.true:
        active=_active_branches(expression,variable,lower,upper)
        if active:
            # A real gap between two consecutive integers is not a missing
            # sample. Prevent SymPy from inserting an unreachable NaN there.
            expression=sp.Piecewise(*expression.args,(0,True),evaluate=False)
    real=sp.Dummy('coordinate',real=True)
    try:
        continuous=expression.xreplace({variable:real})
        points=sp.singularities(continuous,real,domain=sp.S.Reals)
    except (NotImplementedError,ValueError,TypeError):
        return expression
    progressions=[]
    for group in (points.args if isinstance(points,sp.Union) else (points,)):
        if not isinstance(group,sp.FiniteSet):
            progression=_integer_progression(group)
            if progression is not None:
                progressions.append(progression)
            continue
        for point in group:
            if point.is_integer is not True or (point>=lower) is not sp.true or (point<=upper) is not sp.true:
                continue
            value=expression.subs(variable,point)
            if value.has(sp.nan,sp.zoo,sp.oo,-sp.oo):
                raise ValueError('La secuencia no tiene un valor finito en '+str(variable)+'='+str(point)+'. No es una indeterminación removible; definí esa muestra explícitamente por tramos o corregí el soporte.')
    if points is sp.S.EmptySet and expression.has(sp.sin,sp.cos,sp.tan) and (
            not continuous.has(real) or not continuous.has(sp.sin,sp.cos,sp.tan)):
        # Equal trigonometric factors can cancel on the real axis before
        # either factor collapses to zero on the integer lattice.
        from .algebraic_carriers import continuous_envelope
        if not continuous.has(real) or continuous_envelope(continuous,real):
            return continuous.xreplace({real:variable})
    if not progressions:
        return expression
    if isinstance(expression,sp.Piecewise):
        if active is None:
            active=_active_branches(expression,variable,lower,upper)
        if active:
            cases=[(complete_discrete_support(branch,variable,start,stop),
                    sp.And(variable>=start,variable<=stop)) for start,stop,branch in active]
            return sp.Piecewise(*cases,(0,True),evaluate=False)
    from .signal_period import expression_period
    from .singularities import finite_extension
    from .jobs import checkpoint
    from .resources import ensure_working_set
    # A period of the real function also repeats the two one-sided limits.
    # A period inferred only from integer samples would not prove that.
    period=expression_period(continuous,real)
    periodic=period is not None and period.is_Rational and period>0
    if not periodic or lower.is_finite and upper.is_finite:
        from .algebraic_carriers import cancel_harmonic_quotient
        reduced=cancel_harmonic_quotient(continuous,real)
        if reduced is not None:
            result=reduced.xreplace({real:variable})
            _note_reduced_samples(expression,variable,result,progressions,lower,upper)
            return result
    if not periodic and not (lower.is_finite and upper.is_finite):
        raise ValueError('Hay singularidades repetidas sin un período comprobado. Acotá el soporte o definí las muestras por tramos.')
    if periodic:
        period=sp.Integer(period.p)
    replacements={}
    for offset,step in progressions:
        stride=sp.gcd(step,period) if periodic else step
        first=offset%stride
        if lower.is_finite:
            first=lower+(first-lower)%stride
        elif upper.is_finite:
            first=upper-(upper-first)%stride
            stride=-stride
        count=int(period/abs(stride)) if periodic else None
        if lower.is_finite and upper.is_finite:
            active=int((upper-first)//stride)+1
            count=min(count,active) if periodic else active
        if count<=0:
            continue
        ensure_working_set(count,bytes_per_sample=1024,live_arrays=8)
        for index in range(count):
            checkpoint()
            point=first+index*stride
            key=point%period if periodic else point
            if key in replacements:
                continue
            if expression.subs(variable,point).has(sp.nan,sp.zoo,sp.oo,-sp.oo):
                try:
                    replacements[key]=finite_extension(expression,variable,point)
                except ValueError as exc:
                    raise ValueError(f'La secuencia no tiene un valor finito en {variable}={point}. Definí esa muestra por tramos o corregí el soporte.') from exc
    if not replacements:
        return expression
    phase=sp.Mod(variable,period) if periodic else variable
    cases=[(v,sp.Eq(phase,k)) for k,v in replacements.items()]
    # Keep the same proven cycle in the default branch so Z and DTFT
    # can use their existing periodic pairs without an infinite sum.
    return sp.Piecewise(*cases,(expression.subs(variable,phase),True),evaluate=False)


def prepare(source,variable,domain,support=None,conditions=(),support_kind='signal_support'):
    from .symbolic import scalar_formula
    from .singularities import resolve_finite_support
    with capture() as records:
        if isinstance(source,sp.Expr):
            from .impulse_pairs import complete_products
            expression=scalar_formula(complete_products(source))
            expression=expression.xreplace({axis:variable for axis in expression.free_symbols if axis.name==variable.name and axis!=variable})
        else:
            expression=scalar_formula(source)
        from .periodic_signals import PVCot
        if expression.has(PVCot) and domain not in ('frequency','periodic_frequency'):
            raise ValueError('PVCot representa un valor principal en frecuencia. Usalo en una herramienta de Fourier.')
        if domain=='discrete' and expression.has(sp.DiracDelta):
            raise ValueError('Un impulso discreto debe depender de n, como Dirac(n-a) o impulse(n-a). Las derivadas de Dirac pertenecen al dominio continuo.')
        if domain!='discrete' and expression.has(sp.KroneckerDelta):
            raise ValueError('KroneckerDelta representa un impulso discreto. Para una entrada continua usá Dirac(t-a); en frecuencia, Dirac(w-a).')
        if domain=='discrete' and support is not None:
            # Apply support gates before checking samples: a pole in an inactive
            # branch is not a sample of the indicated sequence.
            expression = fold_discrete_gates(expression)
            # Repeated holes can number in the millions. First try a single
            # identity valid on the real axis, keeping the original support.
            if all(edge.is_finite for edge in support) and not expression.has(sp.Piecewise) and any(
                    p.exp.is_negative and p.base.has(sp.sin,sp.cos) for p in expression.atoms(sp.Pow)):
                expression=complete_discrete_support(expression,variable,*support)
            expression=resolve_finite_support(expression,variable,*support)
            expression=complete_discrete_support(expression,variable,*support)
        if not expression.free_symbols and expression.has(sp.nan,sp.zoo,sp.oo,-sp.oo):raise ValueError('La entrada no representa una expresión finita definida.')
    return Definition(str(source),expression,variable,domain,support,support_kind,tuple(dict(r) for r in records.values()),tuple(map(str,conditions)))


def attach(result,definition,*,exact=None,condition=None):
    if exact is not None and result.get('evaluated'):
        from .cas_engine import encode
        from .periodic_signals import ImpulseTrain,PVCot
        result['cas_encoded']=encode(exact)
        if exact.has(sp.DiracDelta,ImpulseTrain,PVCot):result['distribution']=True
        if condition is not None and condition is not sp.true:
            result['cas_domain_condition']=encode(condition)
    result['input_definition']=definition.metadata()
    if definition.extensions:
        from .transform_status import merge_notes
        result['calculation_notes']=merge_notes(result.get('calculation_notes',[]),definition.extensions)
    from .transform_status import finalize
    return finalize(result)
