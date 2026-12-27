"""Algebraic and numerical contracts for recurrences with explicit prehistory."""
import math
import unittest

import numpy as np
import sympy as sp

from signallab_pc.cas_engine import restore
from signallab_pc.difference_equations import solve, summary
from signallab_pc.symbolic import N, Z, parse


class RecurrenceContracts(unittest.TestCase):
    def test_short_nonrational_segments_and_isolated_poles(self):
        from signallab_pc.difference_equations import unilateral
        signal = sp.Piecewise((sp.sin(N**2),N<4),(0,True))
        expected = sum(sp.sin(k*k)*Z**-k for k in range(4))
        self.assertEqual(sp.cancel(unilateral(signal,0)-expected),0)
        for signal in (sp.Piecewise((1/N,sp.Eq(N,0)),(0,True)),
                       sp.Piecewise((sp.sin(N**2)/N,N<4),(0,True))):
            with self.assertRaisesRegex(ValueError,'n=0'):
                unilateral(signal,0)
        ramp_down = sp.Heaviside(3-N,sp.Rational(1,2))
        self.assertEqual(sp.cancel(unilateral(ramp_down,0)-1-1/Z-1/Z**2-1/(2*Z**3)),0)

    def test_irrational_and_complex_residuals_survive_cancellation(self):
        from signallab_pc.difference_equations import numerical
        for exponent, term, expected in (
            (12, 'sqrt(2)', math.sqrt(2)),
            (40, 'pi', math.pi),
            (40, 'i*sqrt(2)', 1j*math.sqrt(2)),
            (40, 'sqrt(2)*10^-40', math.sqrt(2)*1e-40),
        ):
            large = f'10^{exponent}'
            request = dict(coefficients=['1','1'], initial=[large], rest=False,
                           expression=f'{large}+{term}', count=3)
            for evaluate in (numerical, solve):
                samples = [complex(*v) for v in evaluate(request)['numeric_samples']]
                self.assertEqual(samples, [expected, 10.**exponent, expected])

    def test_long_cycle_and_unknown_gain_preserve_history(self):
        long_cycle = solve(dict(coefficients=['1','-1'], initial=['5'], rest=False,
                                start=0, count=21, expression='Repeat(n,n,17)'))
        self.assertFalse(long_cycle['closed_form'])
        self.assertIsNone(long_cycle['unilateral_output'])
        exact = restore(long_cycle['cas_encoded'])
        for n in (0, 16, 17, 20, 51):
            cycles, remainder = divmod(n+1, 17)
            expected = 5 + 136*cycles + remainder*(remainder-1)//2
            self.assertEqual(exact.subs(N,n).doit(), expected)
            if n < 21:
                self.assertEqual(long_cycle['numeric_samples'][n], [expected,0])

        symbolic = solve(dict(coefficients=['1','-a'], initial=['2'], rest=False,
                              start=1, count=6, expression='Repeat(2*n+1,n,3,-1)'))
        self.assertIsNone(symbolic['numeric_samples'])
        exact = restore(symbolic['cas_encoded']).subs('a',sp.Rational(1,2))
        previous = sp.Integer(2)
        for k in range(6):
            previous = previous/2 + (3,-1,1)[k%3]
            self.assertEqual(sp.simplify(exact.subs(N,k+1)-previous),0)

    def test_resonant_forcing_starts_after_negative_history(self):
        result = solve(dict(coefficients=['1','-1/2'], initial=['5'], rest=False,
                            start=-3, count=10, expression='Step(n-3)*(.5)^n'))
        exact = restore(result['cas_encoded'])
        for n in range(-3,7):
            expected = 5*sp.Rational(1,2)**(n+4) + max(n-2,0)*sp.Rational(1,2)**n
            self.assertEqual(sp.simplify(exact.subs(N,n)-expected),0)
            self.assertEqual(result['numeric_samples'][n+3],[float(expected),0])

    def test_numeric_mode_rejects_unresolved_parameters_and_conditions(self):
        from signallab_pc.difference_equations import numerical
        request = dict(coefficients=['1','-1'], initial=['0'], rest=False,
                       expression='n', count=5)
        for change in ({'coefficients':['1','-a']}, {'initial':['a']}, {'expression':'a*n'},
                       {'input_conditions':['a>0']}):
            with self.assertRaisesRegex(ValueError,'parámetros|condiciones'):
                numerical({**request,**change})

    def test_finite_non_geometric_inputs_do_not_require_an_infinite_tail(self):
        for expression, samples, tail in [
            ('where(n<4,1/(n+1),2)', [1,sp.S.Half,sp.Rational(1,3),sp.Rational(1,4)], 2),
            ('where(n<4,sqrt(n+1),0)', [1,sp.sqrt(2),sp.sqrt(3),2], 0),
            ('where(n<4,2^(n^2),0)', [1,2,16,512], 0),
        ]:
            with self.subTest(expression=expression):
                result = solve(dict(coefficients=['1','-1'], expression=expression, count=3))
                exact = restore(result['cas_encoded'])
                self.assertTrue(result['closed_form'])
                self.assertFalse(exact.has(sp.Sum))
                for n in range(8):
                    expected = sum(samples[:n+1])+max(0,n+1-len(samples))*tail
                    self.assertEqual(sp.simplify(exact.subs(N,n)-expected),0)

    def test_periodic_first_order_response_wraps_past_origin_and_includes_history(self):
        for leading in (1,2):
            result = solve(dict(coefficients=[str(leading),'-1'], initial=['5'],
                                rest=False, start=-2, count=7, expression='Repeat(2*n+1,n,3,-1)'))
            exact = restore(result['cas_encoded'])
            self.assertTrue(result['closed_form'])
            self.assertFalse(exact.has(sp.Sum,sp.I))
            previous = sp.Integer(5)
            for k in range(15):
                previous = (previous+(3,-1,1)[k%3])/leading
                self.assertEqual(sp.simplify(exact.subs(N,k-2)-previous),0)
                if k<7:
                    self.assertEqual(result['numeric_samples'][k],[float(previous),0])
            z_input = (3-1/Z+1/Z**2)/(1-1/Z**3)
            self.assertEqual(sp.cancel(parse(result['unilateral_output'])-(z_input+5)/(leading-1/Z)),0)

    def test_delayed_impulses_and_fractional_step_edges_use_integer_support(self):
        from signallab_pc.difference_equations import unilateral
        for expression, expected in [
            ('step(2*n-1)-step(2*n-5)',1/Z+1/Z**2),
            ('impulse(2*n-4)',1/Z**2),
            ('step(n-1)*step(4-n)',sum(Z**(-k) for k in range(1,5))),
        ]:
            self.assertEqual(sp.cancel(unilateral(parse(expression),0)-expected),0)

    def test_source_precision_survives_subtraction_and_feedback(self):
        from signallab_pc.difference_equations import numerical
        request = dict(coefficients=['1','1'], initial=['10^40'], rest=False,
                       expression='10^40+1', count=6)
        expected = [[1.,0.], [1e40,0.]]*3
        for evaluate in (solve, numerical):
            result = evaluate(request)
            self.assertEqual(result['numeric_samples'], expected)
            self.assertIn('doble precisión', result['residual_check']['scope'])
        for initial, forcing, tap, first in (
            ('10^40-1', '10^40', '1', [1.,0.]),
            ('10^40', '10^40+2', '1+10^(-40)', [1.,0.]),
            ('1', '1+10^(-40)', '1', [1e-40,0.]),
            ('10^40*i', '10^40*i+3-2*i', '1', [3.,-2.]),
        ):
            with self.subTest(forcing=forcing):
                result = numerical(dict(request, coefficients=['1',tap], initial=[initial],
                                        expression=forcing, count=1))
                self.assertEqual(result['numeric_samples'], [first])

    def test_piecewise_feedback_retains_invisible_low_digits(self):
        from signallab_pc.difference_equations import numerical
        # y[-1] = A+1 rounds to A on display. y[0] still needs its last digit.
        request = dict(coefficients=['3','3'], start=-1, count=4,
                       expression='where(n<0,3*(10^60+1),3*10^60)')
        self.assertEqual(numerical(request)['numeric_samples'],
                         [[1e60,0.],[-1.,0.]]*2)

    def test_long_fractional_feedback_preserves_fixed_point(self):
        from signallab_pc.difference_equations import numerical
        request = dict(coefficients=['1','-1/3'], initial=['10^30'], rest=False,
                       expression='2', count=5300)
        result = numerical(request)
        self.assertEqual(result['numeric_samples'][-1], [3.,0.])

    def test_combined_quadratic_modes_reproduce_period_three_exactly(self):
        # Subtract consecutive equations to get y[n] = y[n-3].
        # At n0 the history gives y[n0] = A - (A - 1) = 1.
        request = dict(coefficients=['1','1','1'], initial=['-1','10^100'],
                       expression='10^100', rest=False, start=-2, count=6)
        result = solve(request)
        exact = restore(result['cas_encoded'])
        expected = [1,10**100,-1]*2
        self.assertEqual([sp.simplify(exact.subs(N,k)) for k in range(-2,4)], expected)
        self.assertEqual(result['numeric_samples'], [[float(v),0] for v in expected])
        self.assertTrue(result['symbolic_check']['verified'])
        self.assertEqual(result['residual_check']['absolute_max'], 0)

    def test_large_initial_terms_cancel_without_erasing_small_output(self):
        from signallab_pc.difference_equations import numerical
        for power in (20, 100, 250):
            large = '10^'+str(power)
            for history in (['-1',large], [large,'-1']):
                request = dict(coefficients=['1','1','1'], rest=False,
                               initial=history, expression=large, count=1)
                result = numerical(request)
                self.assertEqual(result['numeric_samples'], [[1.,0.]])
                self.assertEqual(result['residual_check']['absolute_max'], 0)

    def test_complex_accumulation_and_overflow(self):
        from signallab_pc.difference_equations import numerical
        from signallab_pc.transform_samples import NumericSamplingError
        request = dict(coefficients=['1','i','1'], initial=['10^220','-2+3*i'],
                       expression='10^220*i', rest=False, count=1)
        self.assertEqual(numerical(request)['numeric_samples'], [[2.,-3.]])
        with self.assertRaises(NumericSamplingError):
            numerical(dict(coefficients=['1','10^200'], initial=['10^200'],
                           expression='0', rest=False, count=1))

    def test_residual_is_local_even_after_a_large_transient(self):
        from signallab_pc.equation_checks import difference
        # An independent trace drops a tiny but fully resolved input sample.
        request = dict(expression='where(n<1,10^250,10^(-250))')
        result = dict(numeric_samples=[[1e250,0],[0,0]], origin=0,
                      coefficients=['1'], initial=[])
        check = difference(request, result)
        self.assertEqual(check['normalized_max'], 1)
        self.assertEqual(check['absolute_max'], 1e-250)
        self.assertEqual(check['worst_index'], 1)
        self.assertFalse(check.get('normalized_equation', False))

    def test_complex_history_can_cancel_products_larger_than_binary64(self):
        from signallab_pc.equation_checks import difference
        # (1+i)A * (1-i)A + (-2A) * A = 0, with A² beyond binary64.
        a = 2.**600
        arrays = (np.array([complex(a,a),-2*a]), np.array([a]),
                  np.array([complex(a,-a)]), np.array([2.**300]))
        result = dict(numeric_samples=[[a,-a]], origin=-7)
        check = difference({}, result, arrays=arrays)
        self.assertEqual(check['absolute_max'], 2.**300)
        self.assertEqual(check['normalized_max'], 2.**-902)
        self.assertEqual(check['worst_index'], -7)
        arrays[-1][0] = 0
        self.assertEqual(difference({}, result, arrays=arrays)['absolute_max'], 0)
        arrays[-1][0] = 2.**-600
        self.assertNotIn('normalized_max', difference({}, result, arrays=arrays))

    def test_out_of_range_absolute_residual_not_reported_as_zero(self):
        from signallab_pc.equation_checks import difference
        for value in (2.**600, 2.**-600):
            arrays = (np.array([value]), np.array([]), np.array([value]), np.array([0.]))
            check = difference({}, dict(numeric_samples=[[value,0]], origin=0), arrays=arrays)
            self.assertIsNone(check['absolute_max'])
            self.assertEqual(check['normalized_max'], 1)

    def test_both_modes_report_the_same_normalized_equation(self):
        from signallab_pc.difference_equations import numerical
        request = dict(coefficients=['2','-1'], expression='1', count=4)
        numeric = numerical(request)
        exact = solve(request)
        self.assertEqual(numeric['numeric_samples'], [[.5,0],[.75,0],[.875,0],[.9375,0]])
        self.assertEqual(numeric['residual_check'], exact['residual_check'])
        self.assertTrue(numeric['residual_check']['normalized_equation'])
        self.assertEqual(numeric['residual_check']['absolute_max'], 0)

    def test_overlapping_piecewise_conditions_use_first_matching_interval(self):
        request = dict(coefficients=['1', '-1/2'], start=-3, count=9, rest=False,
                       initial=['3'], expression='Piecewise((2,n<=-1),(4,n<2),(0,True))')
        result = solve(request)
        self.assertTrue(result['closed_form'])
        symbolic = restore(result['cas_encoded'])
        zero_state = parse(result['zero_state'])
        zero_input = parse(result['zero_input'])
        samples = np.array([complex(*pair) for pair in result['numeric_samples']])
        previous = sp.Integer(3)
        for k in range(9):
            n = k-3
            previous = previous/2+(2 if n<=-1 else 4 if n<2 else 0)
            self.assertEqual(sp.simplify(symbolic.subs(N,n)-previous), 0)
            self.assertEqual(sp.simplify(zero_input.subs(N,n)-3*sp.Rational(1,2)**(k+1)), 0)
            self.assertEqual(sp.simplify(zero_state.subs(N,n)+zero_input.subs(N,n)-previous), 0)
            self.assertAlmostEqual(samples[k].real, float(previous))
        self.assertEqual(result['residual_check']['interval'], [-3, 5])
        self.assertLess(result['residual_check']['normalized_max'], 1e-14)
        self.assertIn('Aportes de la memoria y la entrada', summary(request, result).plain_text())

    def test_polynomial_times_geometric_and_repeated_roots_match_a_closed_sum(self):
        request = dict(coefficients=['1', '-1', '1/4'], start=2, count=8,
                       expression='(n-2)*(1/2)^(n-2)')
        result = solve(request)
        self.assertTrue(result['closed_form'])
        exact = restore(result['cas_encoded'])
        state = parse(result['system_expression'])
        self.assertEqual(sp.cancel(state-1/(1-1/(2*Z))**2), 0)
        for k in range(13):
            expected = sp.binomial(k+2, 3)*sp.Rational(1,2)**k
            self.assertEqual(sp.simplify(exact.subs(N,k+2)-expected), 0)
        self.assertEqual(len(result['numeric_samples']), 8)

    def test_nonrational_forcing_keeps_a_finite_convolution_and_accurate_samples(self):
        request = dict(coefficients=['2', '-1'], start=1, count=8,
                       rest=False, initial=['-1'], expression='sin(n^2)')
        result = solve(request)
        exact = restore(result['cas_encoded'])
        self.assertFalse(result['closed_form'])
        self.assertTrue(exact.has(sp.Sum))
        self.assertIsNone(result['unilateral_output'])
        self.assertIn('suma finita', summary(request,result).plain_text())
        previous = -1.
        for index, pair in enumerate(result['numeric_samples'], 1):
            previous = (math.sin(index**2)+previous)/2
            self.assertAlmostEqual(complex(*pair).real, previous, places=13)
            self.assertAlmostEqual(float(exact.subs(N,index).doit().evalf()), previous, places=13)

    def test_symbolic_gain_and_zero_forcing_have_clear_residual_status(self):
        result = solve(dict(coefficients=['1','-a'], expression='0', count=4,
                            rest=False, initial=['3']))
        self.assertEqual(result['parameters'], ['a'])
        self.assertIsNone(result['numeric_samples'])
        exact = restore(result['cas_encoded'])
        a, = exact.free_symbols-{N}
        self.assertEqual(sp.simplify(exact.subs(N,2)-3*a**3), 0)
        result = solve(dict(coefficients=['1','-1/2'], expression='0', count=4))
        np.testing.assert_array_equal(result['numeric_samples'], np.zeros((4,2)))
        self.assertEqual(result['residual_check']['normalized_max'], 0)

    def test_bad_prehistory_coefficients_and_support_are_rejected_explicitly(self):
        base = dict(coefficients=['2','-1'], expression='n', start=-2, count=4,
                    rest=False, initial=['0'])
        for change, reason in [
            ({'coefficients':['0','0']}, 'todos sus coeficientes'),
            ({'coefficients':['0','1']}, 'a₀ no puede'),
            ({'coefficients':['1','n']}, 'requiere una constante'),
            ({'coefficients':['1','oo']}, 'debe ser finito'),
            ({'count':0}, 'cantidad de muestras'),
            ({'initial':[]}, 'Cargá 1 valores'),
            ({'initial':['n']}, 'requiere una constante'),
            ({'expression':'cos(t)'}, 'Usá n'),
            ({'expression':'Piecewise((1,n<0))'}, 'sin definir.*n=0'),
            ({'expression':'Piecewise((1,n>=0))'}, 'sin definir.*n=-2'),
        ]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, reason):
                solve({**base, **change})
