import unittest
import numpy as np
import sympy as sp
from scipy.integrate import quad
from signallab_pc.continuous_expression import sample_continuous
from signallab_pc.engine import ExpressionError, evaluate_expression
from signallab_pc.model import Signal
from signallab_pc.operations import correlation
from signallab_pc.continuous import periodic_correlation
from signallab_pc.symbolic import execute,parse,T,TAU

def temporal(values,origin=0,step=.25):return Signal(values,origin,step,'s','x','continuous')

class CorrelationVariantsTests(unittest.TestCase):
    def test_algebraic_preview_tracks_one_sided_support_and_impulse_weights(self):
        from signallab_pc.cas_engine import restore

        for left, origin, expected in (
            ('Step(t)*exp(-t)', -3, lambda tau: np.where(tau >= -2, np.exp(-tau-2), 0)),
            ('Step(-t)*exp(t)', -11, lambda tau: np.where(tau <= -2, np.exp(tau+2), 0)),
            ('0', -5, np.zeros_like),
        ):
            with self.subTest(left=left):
                result = execute(dict(operation='continuous_correlation', left=left, right='Dirac(t-2)',
                                      plot_window=[]))
                self.assertTrue(result['evaluated'])
                grid = result['plot']
                self.assertEqual(grid['origin'], origin)
                self.assertEqual(len(grid['samples']), 1001)
                tau = origin + np.arange(1001)*grid['step']
                actual = np.array(grid['samples'])[:, 0]
                np.testing.assert_allclose(actual, expected(tau), atol=1e-13)
                self.assertEqual(float(restore(result['cas_encoded']).subs(TAU, -2)), expected(-2.))
        result = execute(dict(operation='continuous_correlation', left='Dirac(t-1)+2*Dirac(t+1)',
                              right='Step(t)*exp(-t)', plot_window=[-2, 2]))
        curve = restore(result['cas_encoded'])
        for lag in (-2, -1, 0, 1, 2):
            expected = sum(weight*np.exp(lag-position) for position, weight in ((1, 1), (-1, 2))
                           if lag <= position)
            self.assertAlmostEqual(float(curve.subs(TAU, lag)), expected)
        self.assertEqual(result['plot']['origin'], -2)

    def test_periodic_nonharmonic_signals_use_the_actual_integral(self):
        from signallab_pc.cas_engine import restore

        for left, right, expected in (('Abs(sin(pi*t))', '1', 2/sp.pi),
                                      ('sin(2*pi*t)^2', 'sin(2*pi*t)^2', sp.Rational(1, 4)
                                       + sp.cos(4*sp.pi*TAU)/8)):
            result = execute(dict(operation='continuous_correlation', left=left, right=right,
                                  period='1', plot_window=[]))
            self.assertEqual(sp.simplify(restore(result['cas_encoded'])-expected), 0)
            self.assertEqual(result['plot']['origin'], -.5)
            self.assertAlmostEqual(result['plot']['step']*1000, 1.)
        with self.assertRaisesRegex(ValueError, 'período común'):
            execute(dict(operation='continuous_correlation', left='t', right='1', period='1'))

    def test_periodic_algebraic_correlations_use_only_matching_harmonics(self):
        from signallab_pc.cas_engine import restore
        cases=(
            ('cos(2*pi*t)','cos(2*pi*t)', '1',sp.cos(2*sp.pi*TAU)/2),
            ('2+3*exp(i*2*pi*t)+exp(-i*2*pi*t)',
             '1+i*exp(i*2*pi*t)+2*exp(i*4*pi*t)','1',2-3*sp.I*sp.exp(2*sp.pi*sp.I*TAU)),
            ('cos(2*pi*t)','cos(4*pi*t)','1',sp.S.Zero),
            ('exp(i*pi*t)','2*exp(i*pi*t)','4',8*sp.exp(sp.I*sp.pi*TAU)),
        )
        for left,right,period,expected in cases:
            with self.subTest(left=left,right=right,period=period):
                result=execute(dict(operation='continuous_correlation',left=left,right=right,period=period))
                self.assertTrue(result['evaluated'])
                self.assertIn('ortogonalidad',result['scope'])
                self.assertEqual(sp.simplify(restore(result['cas_encoded'])-expected),0)
        pending=execute(dict(operation='continuous_correlation',left='ImpulseTrain(t,1)',
                             right='cos(2*pi*t)',period='1'))
        self.assertFalse(pending['evaluated'])
        self.assertIn('Integral(',pending['result'])
        self.assertNotIn('ortogonalidad',pending['scope'])

    def test_discrete_circular_origins_against_definition(self):
        x=Signal([1+2j,3,-1,2j],-3);h=Signal([2,-1j,1,4],2)
        result=correlation(x,h,circular=True)
        expected=[sum(x.values[j]*np.conj(h.values[(int(x.origin)+j-lag-int(h.origin))%4]) for j in range(4)) for lag in range(4)]
        np.testing.assert_allclose(result.values,expected,atol=1e-12)
        np.testing.assert_allclose(correlation(x,h,circular=True,normalization='mean').values,np.array(expected)/4)
        energy=np.sqrt(np.sum(abs(x.values)**2)*np.sum(abs(h.values)**2))
        np.testing.assert_allclose(correlation(x,h,circular=True,normalization='energy').values,np.array(expected)/energy)
    def test_discrete_auto_normalized(self):
        x=Signal([1,2j,3],-7);result=correlation(x,normalization='energy')
        self.assertAlmostEqual(result.values[2].real,1)
        np.testing.assert_allclose(result.values,np.conj(result.values[::-1]),atol=1e-12)
    def test_periodic_continuous_constant(self):
        x=temporal([2]*4);result=periodic_correlation(x)
        np.testing.assert_allclose(result.values,4)
        np.testing.assert_allclose(periodic_correlation(x,normalization='energy').values,1)
        np.testing.assert_allclose(periodic_correlation(temporal([2]*4,step=.5),normalization='mean').values,4)
    def test_periodic_continuous_independent_quadrature(self):
        x=temporal([1+2j,-1,3j,2],.2);h=temporal([2j,1,-1j,3],-.3)
        result=periodic_correlation(x,h);period=4*x.step
        def at(source,time):
            phase=((time-source.origin)/source.step)%4
            return np.interp(phase,np.arange(5),np.r_[source.values,source.values[0]])
        for lag,value in zip(result.axis,result.values):
            fn=lambda t:at(x,t)*np.conj(at(h,t-lag))
            reference=quad(lambda t:fn(t).real,x.origin,x.origin+period,points=x.axis[1:],epsabs=1e-12)[0]+1j*quad(lambda t:fn(t).imag,x.origin,x.origin+period,points=x.axis[1:],epsabs=1e-12)[0]
            self.assertAlmostEqual(abs(value-reference),0,places=10)
        self.assertAlmostEqual(result.origin,.5)
    def test_periodic_continuous_energy_and_bound(self):
        x=temporal([1+2j,-1,3j,2]);r=periodic_correlation(x,normalization='energy')
        self.assertAlmostEqual(r.values[0].real,1);self.assertLessEqual(np.max(abs(r.values)),1+1e-12)
        np.testing.assert_allclose(r.values[1:],np.conj(r.values[:0:-1]),atol=1e-12)
    def test_invalid_normalization_or_period(self):
        with self.assertRaises(ValueError):periodic_correlation(temporal([0,0]),normalization='energy')
        with self.assertRaises(ValueError):periodic_correlation(temporal([1,2]),temporal([1,2,3]))
        with self.assertRaises(ValueError):correlation(Signal([1]),circular=False,normalization='mean')
    def test_symbolic_bilateral(self):
        result=execute(dict(operation='continuous_correlation',left='exp(-t^2)',right='exp(-t^2)'))
        self.assertTrue(result['evaluated']);self.assertEqual(sp.simplify(parse(result['result'])-sp.sqrt(sp.pi/2)*sp.exp(-TAU**2/2)),0)
    def test_symbolic_period_and_complex_conjugation(self):
        result=execute(dict(operation='continuous_correlation',left='sin(t)',right='i*sin(t)',period='2*pi'))
        self.assertTrue(result['evaluated']);self.assertEqual(sp.simplify(parse(result['result'])+sp.I*sp.pi*sp.cos(TAU)),0)

    def test_exported_overlap_bounds_sample_the_triangle(self):
        from signallab_pc.cas_engine import restore
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload
        from signallab_pc.result_expressions import expression_result

        pulse = 'Heaviside(t)-Heaviside(t-1)'
        result = execute(dict(operation='continuous_correlation', left=pulse, right=pulse, plot_window=[]))
        for name in ('Min(', 'Max('):
            self.assertIn(name, result['result'])
            self.assertNotIn(name, result['display_result'])
        record = {'result': result}
        expression = expression_result(record)
        self.assertEqual(expression.source, result['display_result'])
        plotted = parse(result['plot']['expression']).subs(T, TAU)
        self.assertEqual(sp.simplify(sp.piecewise_fold(plotted - parse(expression.source))), 0)
        sampled = sample_continuous(expression.source.replace('tau', 't'), -2, .25, 17)
        np.testing.assert_allclose(sampled.values, np.maximum(0, 1-abs(sampled.axis)))
        imported = restore(import_result({'payload': payload(record), 'cell': 1})['encoded_value'])
        tau = next(iter(imported.free_symbols))
        expected = sp.Piecewise((1 + tau, (-1 < tau) & (tau <= 0)),
                                (1 - tau, (0 < tau) & (tau < 1)), (0, True))
        difference = sp.piecewise_fold(imported - expected)
        pieces = difference.as_expr_set_pairs(domain=sp.S.Reals)
        self.assertEqual(sp.Union(*(domain for _, domain in pieces)), sp.S.Reals)
        for branch, domain in pieces:
            if isinstance(domain, sp.FiniteSet):
                for point in domain:
                    self.assertEqual(branch.subs(tau, point), 0)
            else:
                self.assertEqual(sp.simplify(branch), 0)

    def test_shifted_unequal_rectangles_keep_conjugation_and_exact_overlap(self):
        spec = dict(left='Step(t-3)-Step(t-6)', right='2*i*(Step(t+1)-Step(t))', causal=False)
        # [3,6] intersects [t,t+1] for convolution and [tau-1,tau]
        # for correlation. The complex amplitude is conjugated only in the latter.
        for operation, variable, edges, weights in (
            ('continuous_convolution', T, (2,3,5,6), (T-2, 1, 6-T)),
            ('continuous_correlation', TAU, (3,4,6,7), (3-TAU, -1, TAU-7)),
        ):
            with self.subTest(operation=operation):
                result = execute(dict(spec, operation=operation))
                intervals = [(2*sp.I*weight, (lo < variable) & (variable <= hi))
                             for weight, lo, hi in zip(weights, edges, edges[1:])]
                exact = sp.Piecewise(*intervals, (0, True))
                shown = parse(result['display_result'])
                self.assertFalse(shown.has(sp.Min, sp.Max))
                self.assertEqual(sp.simplify(sp.piecewise_fold(shown - exact)), 0)

    def test_ordered_extrema_with_scalars_three_arguments_and_real_powers(self):
        n = np.arange(-2, 3)
        expected = [min(3, max(1, k*k, -2*k)) for k in n]
        np.testing.assert_array_equal(evaluate_expression('mIn(3,MaX(1,n^2,-2*n))', n), expected)
        with self.assertRaisesRegex(ExpressionError, 'requiere argumentos reales'):
            evaluate_expression('Max(n, i)', n)
        with self.assertRaisesRegex(ExpressionError, 'al menos un argumento'):
            evaluate_expression('Min() + n', n)

    def test_periodic_preview_contains_one_period_and_preserves_complex_samples(self):
        result = execute(dict(operation='continuous_correlation', left='sin(t)', right='i*sin(t)',
                              period='2*pi', plot_window=[]))
        grid = result['plot']
        axis = grid['origin'] + grid['step']*np.arange(len(grid['samples']))
        self.assertAlmostEqual(axis[0], -np.pi)
        self.assertAlmostEqual(axis[-1], np.pi)
        np.testing.assert_allclose([complex(*pair) for pair in grid['samples']], -1j*np.pi*np.cos(axis), atol=1e-12)

    def test_convolution_preview_preserves_dirac_position_and_area(self):
        result = execute(dict(operation='continuous_convolution', left='2*Dirac(t-3)',
                              right='Dirac(t-4)', plot_window=[]))
        grid = result['plot']
        self.assertEqual(grid['dirac_terms'], [[7.0, [2.0, 0.0]]])
        self.assertLess(grid['origin'], 7)
        np.testing.assert_array_equal(grid['samples'], 0)

    def test_preview_retains_formula_if_graph_needs_a_parameter(self):
        result = execute(dict(operation='continuous_convolution', left='a*Dirac(t)',
                              right='exp(-t)', plot_window=[0, 2]))
        self.assertTrue(result['evaluated'])
        self.assertNotIn('plot', result)
        self.assertIn('Asigná valores', result['plot_notice'])

if __name__=='__main__':unittest.main()
