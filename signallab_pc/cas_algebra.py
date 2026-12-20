"""Polynomial coefficient operations and representations of complex scalars."""

import sympy as sp

from .cas_domains import bare
from .jobs import checkpoint
from .resources import ensure_working_set


POLYNOMIAL_COMMANDS = frozenset(('collect', 'coeff', 'coeffs', 'poly_div', 'div', 'rem'))
COMPLEX_COMMANDS = frozenset(('rectangular', 'polar', 'exponential', 'from_polar'))


def _scalar(value):
    if (not isinstance(value, sp.Expr) or isinstance(value, sp.MatrixExpr)
            or value.has(sp.nan, sp.zoo, sp.oo, -sp.oo) or value.is_finite is False):
        raise ValueError('Ingresá una expresión escalar finita.')
    return value


def _degree_bound(value, variable):
    if not value.has(variable):
        return 0
    if value == variable:
        return 1
    if value.is_Add:
        return max(_degree_bound(term, variable) for term in value.args)
    if value.is_Mul:
        return sum(_degree_bound(factor, variable) for factor in value.args)
    if value.is_Pow and isinstance(value.exp, sp.Integer) and value.exp >= 0:
        return int(value.exp) * _degree_bound(value.base, variable)
    raise ValueError('La expresión debe ser un polinomio en la variable elegida. Podés usar cancel para reducir una fracción con factores comunes.')


def check_polynomial_size(value, variable):
    # Inspect the degree before expanding products or constructing dense vectors.
    degree = _degree_bound(_scalar(value), variable)
    ensure_working_set(degree+1, bytes_per_sample=512, live_arrays=8)
    checkpoint()
    return degree


def _poly(value, variable):
    check_polynomial_size(value, variable)
    return sp.Poly(value, variable, domain='EX')


def _division(name, args):
    from sympy.polys.polyerrors import BasePolynomialError

    if len(args)<2 or name=='poly_div' and (len(args)!=3 or not isinstance(args[2],sp.Symbol)):
        raise ValueError(f'Usá {name}(dividendo,divisor,x) con una variable libre.')
    left,right=map(_scalar,args[:2])
    generators=args[2:]
    if len(generators)==1 and isinstance(generators[0],sp.Symbol):
        dividend,divisor=(_poly(value,generators[0]) for value in (left,right))
    else:
        # Keep the inferred and multivariate polynomial domains accepted by
        # the original div/rem commands, including explicit generator lists.
        variables=generators[0] if len(generators)==1 and isinstance(generators[0],(list,tuple,sp.Tuple)) else generators
        for variable in variables or (left.free_symbols|right.free_symbols):
            if isinstance(variable,sp.Symbol):
                for value in (left,right):
                    if generators or value.is_polynomial(variable):
                        check_polynomial_size(value,variable)
        try:
            (dividend,divisor),_=sp.parallel_poly_from_expr([left,right],*generators)
        except BasePolynomialError as error:
            raise ValueError('Indicá los polinomios que querés dividir y una variable libre, por ejemplo div(x^2+1,x-1,x).') from error
    if divisor.is_zero:
        raise ValueError('El divisor es el polinomio nulo. Ingresá un divisor distinto de cero.')
    quotient,remainder=dividend.div(divisor)
    pair=quotient.as_expr(),remainder.as_expr()
    condition=sp.Ne(bare(divisor.LC()),0)
    if name=='rem':
        return pair[1],condition
    return list(pair) if name=='poly_div' else pair,condition


def polynomial(name, args):
    if name in ('poly_div','div','rem'):
        return _division(name,args)
    length = 3 if name == 'coeff' else 2
    if len(args) != length or not isinstance(args[1], sp.Symbol):
        syntax = {'coeff': 'coeff(polinomio,x,potencia)',
                  'coeffs': 'coeffs(polinomio,x)', 'collect': 'collect(polinomio,x)'}[name]
        raise ValueError(f'Usá {syntax} con una variable libre. Si tiene un valor asignado, liberala con purge.')
    variable = args[1]
    if name == 'coeff' and (not isinstance(args[2], sp.Integer) or args[2] < 0):
        raise ValueError('La potencia solicitada debe ser un entero no negativo.')

    dividend = _poly(args[0], variable)
    if name == 'collect':
        return dividend.as_expr(), sp.true
    if name == 'coeff':
        return dividend.nth(int(args[2])), sp.true
    return dividend.all_coeffs(), sp.true


def complex_form(name, args):
    if name == 'from_polar':
        if len(args) != 2:
            raise ValueError('Usá from_polar(módulo,fase) con la fase en radianes.')
        radius, phase = args
        if isinstance(radius, sp.Expr) and radius.is_zero is True and phase is sp.nan:
            # Reconstruct the zero phasor from the pair returned by polar(0).
            return sp.S.Zero, sp.true, None
        for part, label in zip(args, ('módulo', 'fase')):
            _scalar(part)
            if part.is_real is False:
                raise ValueError(f'El {label} debe ser real y finito.' if label == 'módulo' else 'La fase debe ser real y finita, en radianes.')
        if radius.is_negative is True:
            raise ValueError('El módulo debe ser mayor o igual que cero.')
        condition = sp.And(sp.Contains(bare(radius), sp.Interval(0, sp.oo)) if radius.is_nonnegative is not True else sp.true,
                           sp.Contains(bare(phase), sp.S.Reals) if phase.is_real is not True else sp.true)
        return radius*sp.cos(phase)+sp.I*radius*sp.sin(phase), condition, None

    if len(args) != 1:
        raise ValueError(f'Usá {name}(valor) con una expresión escalar compleja.')
    value = _scalar(args[0])
    if name == 'rectangular':
        real, imaginary = value.as_real_imag()
        return real+sp.I*imaginary, sp.true, None
    if name == 'polar':
        return [sp.Abs(value), sp.arg(value)], sp.true, None
    if value.is_zero is True:
        return value, sp.true, None
    # Keep the unsimplified form for display. Stored values remain ordinary
    # complex expressions, with no hold wrapper or change of branch.
    form = sp.Mul(sp.Abs(value), sp.exp(sp.I*sp.arg(value), evaluate=False), evaluate=False)
    if value.is_zero is None:
        form = sp.Piecewise((0, sp.Eq(value,0)), (form, True), evaluate=False)
    return value, sp.true, form
