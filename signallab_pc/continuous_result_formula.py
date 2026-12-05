"""Algebraic descriptions of the piecewise-linear convolution model."""
from hashlib import sha256

import numpy as np

from . import continuous
from .distributions import dirac_terms
from .finite_formula import _difference, correlation_formula, literal
from .model import Signal


def attach(result, left, right=None):
    """Describe the model between lags, using four exact segment integrals per cubic."""
    right = left if right is None else right
    operation = result.metadata.get('operation')
    correlation = operation != 'continuous_convolution'
    periodic = operation == 'periodic_continuous_correlation'
    variable = 'tau' if correlation else 't'
    lhs = 'r(tau)' if correlation else 'y(t)'
    count = len(result.values) if periodic else len(result.values)-1
    start, step = result.origin, result.step
    period = count*step if periodic else None
    scale = result.metadata.get('normalization')
    normalized = scale == 'energy' or result.metadata.get('normalized')
    scope = ('Las señales x(t) e y(t) son las entradas interpoladas linealmente y repetidas cada T segundos.' if periodic else
             'Se usan los interpolantes lineales de las entradas, con extensión nula.')
    u = f'({_difference(variable, start)}/{literal(step)})'
    if correlation:
        display, display_text = correlation_formula(continuous=True,periodic=periodic,
                                                    normalization='energy' if normalized else scale,periodic_span=period)
    else:
        display, display_text = 'Integral(x(q)*h(t-q),(q,-oo,oo))', '∫ (−∞ a ∞) x(q) · h(t−q) dq'
    parameters = [('Origen', literal(start)+' s'), ('Ancho de cada tramo', literal(step)+' s')]
    if periodic:
        parameters.append(('Período', literal(period)+' s'))
    else:
        scope += f' El término regular es nulo fuera de {literal(start)} ≤ {variable} ≤ {literal(start+count*step)} s.'
    base_source = None
    if dirac_terms(left) or dirac_terms(right):
        # Shifts by a Dirac may place additional knots between grid points.
        # Display the exact decomposition without fitting across those knots.
        display = ('Conv(x_regular, conjugate(y_regular(-t)))(tau) + '
                   'Conv(x_regular,y_impulsos_reflejados)(tau) + '
                   'Conv(x_impulsos,conjugate(y_regular(-t)))(tau) + '
                   'Conv(x_impulsos,y_impulsos_reflejados)(tau)' if correlation else
                   'Conv(x_regular,h_regular)(t) + Conv(x_regular,h_impulsos)(t) + '
                   'Conv(x_impulsos,h_regular)(t) + Conv(x_impulsos,h_impulsos)(t)')
        display_text = display
        scope = ('Los subíndices regular e impulsos indican las dos partes de cada entrada. '
                 'Los impulsos desplazan y escalan el término regular. Cada par de impulsos aporta otro en la suma '
                 'de sus posiciones, con la referencia conjugada y reflejada para correlación.')
        source = None
    elif count <= 48 and step/3 > 0:
        # Reuse the exact integrator on a grid with two extra points between
        # each pair of knots. This samples the input interpolants themselves.
        def refined(signal):
            values = signal.values
            if periodic:
                values = np.r_[values, values[0]]
            a, b = values[:-1], values[1:]
            thirds = np.column_stack((a, (2/3)*a+b/3, a/3+(2/3)*b)).reshape(-1)
            samples = thirds if periodic else np.r_[thirds, values[-1]]
            return Signal(samples, 0, step/3, 's', domain='continuous')

        try:
            x, y = refined(left), refined(right)
            if periodic:
                samples = continuous.periodic_correlation(x, y, normalization=scale).values
                samples = np.r_[samples, samples[0]]
            elif correlation:
                samples = continuous.correlation(x, y, normalized=result.metadata.get('normalized', False)).values
            else:
                samples = continuous.convolution(x, y).values
        except (ValueError, ArithmeticError):
            source = None
        else:
            coordinate = f'Mod({u},{count})' if periodic else u
            pieces = []
            # Cubic Lagrange basis on normalized interval nodes 0, 1, 2, 3.
            for segment in range(count):
                v = f'(3*{_difference(coordinate, segment)})'
                terms = []
                for k, coefficient in enumerate(samples[3*segment:3*segment+4]):
                    if coefficient:
                        factors = '*'.join(_difference(v, j) for j in range(4) if j != k)
                        divisor = (-6, 2, -2, 6)[k]
                        terms.append(f'{literal(coefficient)}*{factors}/({divisor})')
                if terms:
                    pieces.append(f"({'+'.join(terms)},And({segment}<={coordinate},{coordinate}<{segment+1}))")
            source = 'Piecewise('+','.join([*pieces,'(0,True)'])+')' if pieces else '0'
            report_source = source.replace(coordinate,u) if periodic else source
            if len(report_source) <= 1200:
                display = report_source
                display_text = None
                if periodic:
                    base_source = report_source
                    scope += f' La expresión por tramos se lee en {literal(start)} ≤ τ < {literal(start+period)} s.'
    else:
        source = None
    if normalized:
        interval = 'en un período' if periodic else 'en todo su soporte'
        scope += f' Eₓ y Eᵧ son las energías de las entradas {interval}.'
    elif scale == 'mean':
        scope += ' La escala divide por la duración del período.'
    if source is None and not (dirac_terms(left) or dirac_terms(right)):
        scope += ' El resultado se determina integrando los segmentos lineales que se solapan para cada retardo o instante.'
    result.metadata['calculated_formula'] = dict(source=source, display=display, display_text=display_text, lhs=lhs,
        variable=variable, scope=scope, parameters=parameters, terms=count,
        first_coefficients=[],shape=[result.origin,result.step,len(result.values)],
        fingerprint=sha256(memoryview(result.values).cast('B')).hexdigest() if source else None)
    if periodic:
        result.metadata['calculated_formula'].update(
            base_source=base_source,repetition=f'r(tau+{literal(period)}) = r(tau)')
    return result


def attach_combination(result, left, right, *, product):
    """Evaluate the same zero-extended interpolants used by sum and product."""
    if result.domain != 'continuous':
        return result
    count = len(left.values)+len(right.values)
    sign = '*' if product else '+'
    source = None
    scope = ('Producto de dos interpolantes lineales con extensión nula, evaluado en la rejilla de la primera señal.' if product else
             'Suma de dos interpolantes lineales con extensión nula. Conserva los impulsos Dirac de ambas entradas.')
    display = f'L_x(t){sign}L_v(t)'
    if count <= 96 and len(dirac_terms(result)) <= 32:
        def interpolant(signal):
            axis = [literal(float(value)) for value in signal.axis]
            values = [literal(value) for value in signal.values]
            rows = []
            for a,b,x,y in zip(axis[:-1],axis[1:],values[:-1],values[1:]):
                if x!='0' or y!='0':
                    line=f'({x}*(({b})-t)+{y}*(t-({a})))/(({b})-({a}))'
                    rows.append(f'({line},And(({a})<=t,t<({b})))')
            rows.append(f'({values[-1]},Eq(t,{axis[-1]}))')
            return 'Piecewise('+','.join([*rows,'(0,True)'])+')'
        source = f'({interpolant(left)}){sign}({interpolant(right)})'
        for instant,weight in dirac_terms(result):
            source += f'+{literal(weight)}*DiracDelta({_difference("t",instant)})'
        if len(source)<=1200:
            display=source
    intervals = [(name,f'{literal(signal.origin)} ≤ t ≤ {literal(float(signal.axis[-1]))}')
                 for name,signal in (('Soporte de x',left),('Soporte de v',right))]
    result.metadata['calculated_formula'] = dict(source=source,display=display,lhs='y(t)',variable='t',scope=scope,
        parameters=intervals,terms=count,first_coefficients=[],shape=[result.origin,result.step,len(result.values)],
        fingerprint=sha256(memoryview(result.values).cast('B')).hexdigest() if source else None)
    return result
