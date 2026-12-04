import unittest

import sympy as sp

from signallab_pc import continuous, operations
from signallab_pc.cas_import import import_result
from signallab_pc.cas_transfer import payload
from signallab_pc.continuous_result_formula import attach
from signallab_pc.finite_formula import sections, stored
from signallab_pc.model import Signal


def cas_model(model):
    record = {'result':{'result':model['source'],'evaluated':True,
                        'display_result':model['source'],'display_numeric':True,
                        'output_variable':model['variable'],'scope':model['scope']}}
    from signallab_pc.cas_engine import restore
    imported = import_result({'payload':payload(record),'cell':1})
    value = restore(imported['encoded_value'])
    return value,next(iter(value.free_symbols))


class CorrelationFormulaTests(unittest.TestCase):
    def test_finite_and_circular_cas_formulas_use_actual_conjugated_lags(self):
        x = Signal([1+2j,3],-2)
        y = Signal([4,2-1j],1)
        for circular in (False,True):
            result = operations.correlation(x,y,circular=circular)
            value,k = cas_model(stored(result))
            points = dict(zip(result.axis,result.values))
            for lag in range(-7,5):
                expected = points.get(lag%len(points) if circular else lag,0)
                self.assertAlmostEqual(complex(value.subs(k,lag)),expected)

    def test_report_defines_the_coefficients_and_repeats_one_full_period(self):
        result = operations.correlation(Signal(list(range(1,65)), -4), circular=True)
        definition, details = sections(result)
        self.assertEqual(len(definition.formulas), 2)
        self.assertIn('r₀[m]', definition.formulas[0].text)
        self.assertNotIn('Mod', definition.formulas[0].expression)
        self.assertEqual(definition.formulas[1].expression, 'r[k+64] = r[k]')
        self.assertIn('r[-1] = r[63]', details.paragraphs[0])
        self.assertIn('r₀[m] es el valor', details.paragraphs[1])
        self.assertAlmostEqual(float(dict(details.rows)['r₀[0]']), result.values[0].real)

    def test_continuous_formula_matches_analytic_triangle_autocorrelation_off_grid(self):
        triangle = Signal([0,1,0],origin=0,step=1,units='s',domain='continuous')
        model = stored(attach(continuous.correlation(triangle),triangle))
        expression,tau = cas_model(model)
        for lag in (sp.Rational(-7,5),sp.Rational(-2,7),sp.Rational(1,2),sp.Rational(9,5),sp.Rational(8,3)):
            u = abs(float(lag))
            expected = (4-6*u*u+3*u**3)/6 if u < 1 else max(0,2-u)**3/6
            self.assertAlmostEqual(float(expression.subs(tau,lag)),expected,places=13)

    def test_periodic_continuous_formula_preserves_time_origin_and_scale(self):
        # Triangular wave over the half-open grid [0, 2). Its correlation
        # is the periodization of the autocorrelation of a single triangle.
        x = Signal([0,1],origin=2,step=1,units='s',domain='continuous')
        y = Signal([0,2],origin=1,step=1,units='s',domain='continuous')
        result = continuous.periodic_correlation(x,y,normalization='mean')
        attach(result,x,y)
        expression,tau = cas_model(stored(result))
        report = sections(result)[0]
        self.assertNotIn('Mod(',report.formulas[0].expression)
        self.assertEqual(report.formulas[1].expression,'r(tau+2) = r(tau)')
        for lag in (sp.Rational(3,2),sp.Rational(-1,2),sp.Rational(5,2)):
            u = (float(lag)-1)%2
            def pulse(z):
                d = abs(z)
                return (4-6*d*d+3*d**3)/6 if d<1 else max(0,2-d)**3/6
            self.assertAlmostEqual(float(expression.subs(tau,lag)),pulse(u)+pulse(u-2),places=13)

    def test_continuous_sum_model_preserves_both_input_grids_and_zero_extension(self):
        from signallab_pc.continuous_result_formula import attach_combination
        from signallab_pc.signal_combinations import sum_signals
        left = Signal([2,4],origin=0,step=2,units='s',domain='continuous')
        right = Signal([1,3],origin=1,step=1,units='s',domain='continuous')
        result = attach_combination(sum_signals(left,right),left,right,product=False)
        value,t = cas_model(stored(result))
        for point,expected in ((-1,0),(.5,2.5),(1.5,5.5),(2,7),(3,0)):
            self.assertAlmostEqual(float(value.subs(t,point)),expected)
        edited = result.copy_with(values=result.values+1)
        self.assertIsNone(stored(edited))
