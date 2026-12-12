"""Reference integrals, direct finite sums and transfer through CAS state."""
import unittest

import numpy as np
import sympy as sp
from scipy.integrate import quad

from signallab_pc.cas_engine import calculate, empty_state, restore
from signallab_pc.cas_import import import_result
from signallab_pc.cas_transfer import payload
from signallab_pc.model import Signal
from signallab_pc.result_expressions import expression_result
from signallab_pc.symbolic import T, TAU, execute


class SignalProductsWorksheet(unittest.TestCase):
    def setUp(self):
        self.state = empty_state()
        self.cell = 0

    def evaluate(self, source):
        self.cell += 1
        self.answer = calculate(dict(source=source,state=self.state,cell=self.cell))
        self.state = self.answer['state']
        return restore(self.state['results'][str(self.cell)])

    def import_signal(self, value):
        self.cell += 1
        self.state = import_result(dict(payload=payload(value),state=self.state,cell=self.cell))['state']

    def test_causal_convolution_and_desktop_share_the_exact_definition(self):
        value = self.evaluate('convolve(exp(-t),exp(-2*t),t)')
        expected = sp.Piecewise((sp.exp(-T)-sp.exp(-2*T),T>0),(0,True))
        self.assertEqual(sp.simplify(sp.piecewise_fold(value-expected)),0)
        desktop = execute(dict(operation='continuous_convolution',left='exp(-t)',right='exp(-2*t)'))
        self.assertEqual(value,restore(desktop['cas_encoded']))
        self.assertEqual(self.answer['coordinate_variable'],'t')
        self.assertEqual(self.evaluate('convolve(Dirac(t-1),Dirac(t-2),t)'),sp.DiracDelta(T-3))
        self.assertEqual(self.evaluate('convolve(Dirac(t+1),Dirac(t),t)'),0)
        self.assertEqual(self.evaluate('convolve(Dirac(t+1),Dirac(t),t,bilateral)'),sp.DiracDelta(T+1))
        from signallab_pc.periodic_signals import ImpulseTrain
        self.assertEqual(self.evaluate('convolve(Dirac(t-1),ImpulseTrain(t,2),t,bilateral)'),ImpulseTrain(T-1,2))

    def test_shifted_correlation_and_periodic_complex_quadrature(self):
        value = self.evaluate('correlate(Step(t-2)-Step(t-3),i*(Step(t)-Step(t-1)),t)')
        expected = sp.Piecewise((-sp.I*(TAU-1),(1<TAU)&(TAU<=2)),
                                (-sp.I*(3-TAU),(2<TAU)&(TAU<3)),(0,True))
        pieces = sp.piecewise_fold(value-expected).as_expr_set_pairs(domain=sp.S.Reals)
        self.assertEqual(sp.Union(*(domain for _,domain in pieces)),sp.S.Reals)
        for term, domain in pieces:
            if isinstance(domain,sp.FiniteSet):
                for point in domain:
                    self.assertEqual(term.subs(TAU,point),0)
            else:
                self.assertEqual(sp.simplify(term),0)
        self.assertFalse(value.has(sp.Min,sp.Max))
        self.assertEqual(self.answer['coordinate_variable'],'tau')
        periodic = self.evaluate('correlate(cos(t)^2,i*cos(t)^2,t,pi)')
        reference = quad(lambda t: -np.cos(t)**2*np.cos(t-.3)**2,0,np.pi)[0]*1j
        self.assertAlmostEqual(complex(periodic.subs(TAU,.3)),reference,places=12)
        with self.assertRaisesRegex(ValueError,'no es un período común'):
            self.evaluate('correlate(cos(t),cos(t),t,pi)')
        with self.assertRaisesRegex(ValueError,'no es un período común'):
            self.evaluate('correlate(exp(-t),exp(-t),t,2*pi)')

    def test_invalid_input_keeps_state_and_divergent_output_cannot_be_reused(self):
        self.evaluate('7')
        with self.assertRaisesRegex(ValueError,'primera señal por tramos'):
            self.evaluate('convolve(piecewise((1,t>1)),exp(-t),t)')
        self.assertEqual(self.state['ans'],1)
        self.evaluate('convolve(t,t,t,bilateral)')
        self.assertIn(self.answer['result_status'],('undefined','extended','pending'))
        self.assertIsNone(expression_result({'cas_answer':self.answer}))
        self.assertTrue(any('no finito' in notice for notice in self.answer['notices']))

    def test_sample_indices_and_complex_correlation_use_independent_sum(self):
        x = [1,2j,3]
        h = [1j,-2]
        rate = 8.
        self.import_signal(Signal(x,-2,metadata={'sample_rate_hz':rate,'time_start_s':-.25}))
        self.import_signal(Signal(h,4,metadata={'sample_rate_hz':rate,'time_start_s':.5}))
        result = self.evaluate('correlate_samples(r1,r2)')
        lags = list(range(-7,-3))
        expected = [sum(v*np.conj(dict(zip(range(4,6),h)).get(n-k,0)) for n,v in zip(range(-2,1),x))
                    for k in lags]
        self.assertEqual(list(result[:,0]),lags)
        np.testing.assert_allclose([complex(value) for value in result[:,1]],expected)
        self.assertEqual(self.answer['result_status'],'approximate')
        record = self.answer['sample_record']
        self.assertEqual(record['axis_unit'],'retardo k')
        self.assertEqual(record['header']['metadata']['sample_rate_hz'],rate)
        self.assertEqual(record['header']['metadata']['time_start_s'],-.875)
        self.assertEqual(list(self.evaluate('convolve_samples([1,2],[1,1])')[:,0]),[0,1,2])

    def test_equal_tables_keep_separate_input_clocks(self):
        self.import_signal(Signal([1,2],metadata={'sample_rate_hz':8.}))
        self.import_signal(Signal([1,2],metadata={'sample_rate_hz':16.}))
        with self.assertRaisesRegex(ValueError,'muestreo'):
            self.evaluate('convolve_samples(r1,r2)')
        self.assertEqual(self.state['ans'],2)
