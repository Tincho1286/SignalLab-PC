"""Continuous Fourier series commands for the worksheet."""
import sympy as sp

from .cas_transforms import _split_domain,bind_axes
from .series_algebra import K,analyze
from .symbolic import T


COMMANDS=frozenset(('fourier_coefficient','fourier_series'))


def coordinate_scope(calculator, name):
    return bind_axes(calculator,(T,K) if name=='fourier_coefficient' else (T,))


def calculate(calculator,name,args,domains,context_start):
    if not 3<=len(args)<=5 or not isinstance(args[0],sp.Expr) or args[1]!=T:
        raise ValueError(f'Usá {name}(señal,t,k[,T[,t0]]) con una expresión escalar en t.')
    expression,_,harmonic=args[:3]
    scalar=name=='fourier_coefficient'
    if not (isinstance(harmonic,sp.Integer) or scalar and harmonic==K):
        raise ValueError('Usá k o un índice armónico entero.' if scalar else 'Ingresá un número entero no negativo de armónicos para cada lado.')
    if not scalar and harmonic<0:
        raise ValueError('La cantidad K de armónicos a cada lado debe ser un entero no negativo.')
    on_axis,parameters=_split_domain(domains[0],T,expression)
    if parameters is sp.false or sp.And(*domains[2:]) is sp.false:
        raise ValueError('La entrada de la serie no está definida en las condiciones dadas.')
    period=args[3] if len(args)>=4 else None
    start=args[4] if len(args)==5 else sp.S.Zero
    series=analyze(expression,period=period,start=start,condition=on_axis)
    target=K if scalar and harmonic==K else None if scalar else T
    context={}
    if target is not None:
        context['coordinate_variable']=target.name
    context['numeric_origin']=any(c.get('numeric_origin') for c in calculator.contexts[context_start:])
    calculator.contexts[context_start:]=[context]
    calculator.domain_restrictions.extend((parameters,*domains[2:]))
    calculator.operation_notices.append(f'Período T = {series.period} s, con inicio en t = {series.start} s y fase referida a t = 0.')
    if not series.evaluated:
        calculator.operation_notices.append('Quedan integrales de coeficientes sin resolver.')
    return series.at(harmonic) if scalar else series.partial(harmonic)
