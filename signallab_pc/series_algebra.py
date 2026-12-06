"""Exact Fourier coefficients on a half-open continuous period."""
from dataclasses import dataclass

import sympy as sp

from .jobs import checkpoint
from .periodic_signals import period_value,start_value,wrapped_interval
from .resources import ensure_working_set
from .symbolic import T


K=sp.Symbol('k',integer=True)


@dataclass(frozen=True)
class ContinuousSeries:
    coefficient:sp.Expr
    period:sp.Expr
    start:sp.Expr
    inferred:bool

    def at(self,k):
        return self.coefficient.subs(K,k)

    @property
    def evaluated(self):
        from sympy.core.function import AppliedUndef
        return not self.coefficient.has(sp.Integral,sp.Sum,sp.Limit,AppliedUndef)

    def coefficients(self,harmonics):
        if not isinstance(harmonics,sp.Integer) or harmonics<0:
            raise ValueError('La cantidad K de armónicos a cada lado debe ser un entero no negativo.')
        ensure_working_set(int(2*harmonics+1),bytes_per_sample=4096,live_arrays=4)
        result={}
        for k in range(-int(harmonics),int(harmonics)+1):
            checkpoint()
            result[k]=self.at(k)
        return result

    def partial(self,harmonics, *, values=None):
        if not self.evaluated:
            if not isinstance(harmonics,sp.Integer) or harmonics<0:
                raise ValueError('La cantidad K de armónicos a cada lado debe ser un entero no negativo.')
            return sp.Sum(self.coefficient*sp.exp(2*sp.pi*sp.I*K*T/self.period),(K,-harmonics,harmonics))
        values=self.coefficients(harmonics) if values is None else values
        terms=[values[0]]
        for k in range(1,int(harmonics)+1):
            checkpoint()
            negative,positive=values[-k],values[k]
            angle=2*sp.pi*k*T/self.period
            if negative==sp.conjugate(positive):
                real,imag=positive.as_real_imag()
                terms.append(2*real*sp.cos(angle)-2*imag*sp.sin(angle))
            else:
                terms.append(negative*sp.exp(-sp.I*angle)+positive*sp.exp(sp.I*angle))
        return sp.Add(*terms)


def _exponential_coefficient(value, period, start):
    from .harmonic_measures import _exponential_terms
    tones=_exponential_terms(value,T)
    if tones is None:
        return None
    result=[]
    for slope,weight in tones:
        checkpoint()
        order=sp.simplify(slope*period/(2*sp.pi*sp.I))
        if isinstance(order,sp.Integer):
            result.append(weight*sp.KroneckerDelta(K,order))
        else:
            difference=slope-2*sp.pi*sp.I*K/period
            mean=sp.exp(difference*start)*(sp.exp(difference*period)-1)/(difference*period)
            result.append(weight*sp.Piecewise((1,sp.Eq(difference,0)),(mean,True)))
    return sp.Add(*result)


def _check_poles(value,lower,upper):
    if value.free_symbols-{T}:
        return
    try:
        poles=sp.singularities(value,T).intersect(sp.Interval(lower,upper))
    except (TypeError,ValueError,NotImplementedError):
        return
    if not isinstance(poles,sp.FiniteSet):
        return
    for point in poles:
        for side,bound in (('-',lower),('+',upper)):
            if point==bound:
                continue
            checkpoint()
            try:
                limit=sp.limit((T-point)*value,T,point,dir=side)
            except (TypeError,ValueError,NotImplementedError):
                continue
            if limit.is_infinite is True or limit.is_finite is True and limit.is_zero is False:
                raise ValueError('El intervalo contiene un polo no integrable. Definí un período con una señal integrable.')


def _finite_integral(value, lower, upper):
    from .cas_integrals import integrate
    fallback=sp.Integral(value,(T,lower,upper))
    try:
        result=integrate(value,(T,lower,upper))
    except (TypeError,ValueError,NotImplementedError):
        return fallback
    if result.has(sp.nan,sp.zoo,sp.oo,-sp.oo):
        if isinstance(result,sp.Piecewise):
            return fallback
        raise ValueError('La integral de un período no tiene un valor finito.')
    return result


def _integral(value, lower, upper, kernel):
    if value==0:
        return sp.S.Zero
    _check_poles(value,lower,upper)
    integrand=value*kernel
    result=_finite_integral(integrand,lower,upper)
    if result.has(sp.Integral,sp.Sum):
        return result
    candidates=set()
    for power in result.atoms(sp.Pow):
        base=power.base
        if power.exp.is_negative is not True or base.free_symbols!={K} or base.is_zero is False:
            continue
        try:
            zeros=sp.solveset(base,K,domain=sp.S.Integers)
        except (TypeError,ValueError,NotImplementedError):
            continue
        if isinstance(zeros,sp.FiniteSet):
            candidates.update(zeros)
    branches=[]
    for index in sorted(candidates,key=sp.default_sort_key):
        checkpoint()
        if result.subs(K,index).has(sp.nan,sp.zoo,sp.oo,-sp.oo):
            # A closed form for generic k can divide by a removable zero.
            # Evaluate the original coefficient at that index, not the quotient.
            branches.append((_finite_integral(integrand.subs(K,index),lower,upper),sp.Eq(K,index)))
    return sp.Piecewise(*branches,(result,True)) if branches else result


def analyze(expression, *, period=None, start=sp.S.Zero, condition=sp.true):
    from .expression_definition import prepare
    from .impulse_pairs import distribution_parts
    from .signal_period import expression_period,formula_period
    from .symbolic import N,S,W,Z

    definition=prepare(expression,T,'continuous')
    value=definition.integral_expression()
    if value.has(N,S,W,Z,K) or any(symbol.name=='k' for symbol in value.free_symbols):
        raise ValueError('Ingresá una señal en t. El nombre k corresponde al índice armónico de salida.')
    inferred=period is None
    if inferred:
        period=formula_period(expression,'continuous') if isinstance(expression,str) else expression_period(value,T)
        if period is None or period==0:
            raise ValueError('No se pudo determinar un período de la señal. Indicá T en segundos.')
    period=period_value(period)
    start=start_value(start)
    stop=start+period
    if condition is not sp.true:
        from .inverse_frequency_domain import exclusions
        try:
            missing=exclusions(condition,sp.Interval.Ropen(start,stop),T) if not condition.free_symbols-{T} else None
        except (TypeError,ValueError,NotImplementedError):
            missing=None
        if missing is not sp.S.EmptySet and not isinstance(missing,sp.FiniteSet):
            raise ValueError('La definición debe cubrir un período completo. Completá los tramos que faltan dentro del intervalo.')
    else:
        missing=sp.S.EmptySet
    kernel=sp.exp(-2*sp.pi*sp.I*K*T/period)
    ordinary,lines=distribution_parts(value,T,start,stop,right_open=True)
    if any(missing.contains(point) is not sp.false for point,_ in lines):
        raise ValueError('La definición deja sin valor el peso de un impulso dentro del período.')
    regular=_exponential_coefficient(ordinary,period,start) if not ordinary.has(sp.Piecewise,sp.Mod) else None
    if regular is None:
        pieces=wrapped_interval(ordinary,T,start,stop) if ordinary.has(sp.Mod) else None
        if pieces is None:
            pieces=[(start,stop,ordinary)]
        regular=sp.Add(*(_integral(branch,left,right,kernel) for left,right,branch in pieces))/period
    impulses=sp.Add(*(area*kernel.subs(T,point) for point,area in lines))/period
    result=regular+impulses
    if not result.has(sp.Integral,sp.Sum,sp.Limit):
        result=sp.factor_terms(result)
    return ContinuousSeries(result,period,start,inferred)


def execute(request):
    from math import isfinite
    from .cas_engine import encode,restore
    from .signal_notation import source
    from .symbolic import parse

    period=request.get('period')
    start=parse(request.get('start','0'))
    harmonics=parse(request['harmonics'])
    source_expression=request['expression']
    on_axis=parameters=sp.true
    if request.get('input_domain'):
        from .cas_transforms import _split_domain
        source_expression=parse(source_expression)
        on_axis,parameters=_split_domain(restore(request['input_domain']),T,source_expression)
        if parameters is sp.false:
            raise ValueError('La expresión guardada no está definida bajo las condiciones de origen.')
    series=analyze(source_expression,period=parse(period) if period else None,start=start,condition=on_axis)
    values=series.coefficients(harmonics) if series.evaluated else None
    expression=series.partial(harmonics,values=values)
    numeric=None
    numeric_period=None
    if values and parameters is sp.true and not any(value.free_symbols for value in values.values()):
        converted=[]
        for value in values.values():
            checkpoint()
            try:
                real,imag=value.as_real_imag()
                re,im=float(real),float(imag)
            except (TypeError,ValueError,OverflowError):
                break
            if not (isfinite(re) and isfinite(im)):
                break
            converted.append([re,im])
        else:
            period_value_float=float(series.period)
            if isfinite(period_value_float) and period_value_float>0:
                numeric=converted
                numeric_period=period_value_float
    return {'operation':'fourier_series','result':source(expression),'output_variable':'t','evaluated':series.evaluated,
            'cas_encoded':encode(expression) if series.evaluated else None,
            'cas_domain_condition':encode(parameters) if parameters is not sp.true else None,
            'coefficient':source(series.coefficient),'coefficient_encoded':encode(series.coefficient) if series.evaluated else None,
            'period_exact':source(series.period),'period_inferred':series.inferred,
            'period_start':source(series.start),'harmonics':int(harmonics),'numeric_coefficients':numeric,'numeric_period':numeric_period,
            'scope':'Suma de los armónicos elegidos. El análisis usa un intervalo cerrado a izquierda y abierto a derecha y refiere la fase a t=0.'}
