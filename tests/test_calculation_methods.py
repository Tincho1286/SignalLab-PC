"""Oracles for equivalent methods and their deadline/cancellation contract."""

import math
import unittest
from threading import Event
from unittest.mock import Mock, patch

import numpy as np

from signallab_pc import calculation_mode, jobs
from signallab_pc.calculation_mode import CalculationMode, resolve


class CalculationMethodsTest(unittest.TestCase):
    def test_exact_numeric_and_automatic_timeout(self):
        exact,numeric=Mock(return_value='closed'),Mock(return_value='samples')
        self.assertEqual(resolve(CalculationMode.ALGEBRAIC,exact,numeric).value,'closed')
        numeric.assert_not_called()
        exact.reset_mock()
        self.assertEqual(resolve(CalculationMode.NUMERIC,exact,numeric).value,'samples')
        exact.assert_not_called()
        numeric.reset_mock()
        with patch.object(calculation_mode,'monotonic',side_effect=[0,31]):
            result=resolve(CalculationMode.AUTOMATIC,lambda check:check(),numeric)
        self.assertEqual(result.value,'samples')
        self.assertTrue(result.fallback)
        self.assertIn('30 segundos',result.notice)

    def test_domain_error_and_cancellation_do_not_run_numeric(self):
        numeric=Mock()
        def fail(check):
            raise ValueError('Dominio indefinido')
        with self.assertRaisesRegex(ValueError,'Dominio indefinido'):
            resolve(CalculationMode.AUTOMATIC,fail,numeric)
        event=Event()
        jobs.bind(event,None)
        try:
            def cancel(check):
                event.set()
                check()
            with self.assertRaises(jobs.OperationCancelled):
                resolve(CalculationMode.AUTOMATIC,cancel,numeric)
        finally:
            jobs.clear()
        numeric.assert_not_called()

    def test_fourier_gaussian_and_ideal_band(self):
        from signallab_pc.fourier_numerical import calculate
        output=calculate(dict(transform='fourier_angular',expression='exp(-(t-30)^2)',grid=['-2','2','5']))
        w=np.arange(-2,3)
        np.testing.assert_allclose(self.complex(output['samples']),math.sqrt(math.pi)*np.exp(-w*w/4-30j*w),
                                   atol=1e-8)
        output=calculate(dict(transform='inverse_dtft_expression',
            expression='Piecewise((1, abs(w)<pi/500),(0,True))',grid=['-2','5']))
        np.testing.assert_allclose(self.complex(output['samples']),np.sinc(w/500)/500,atol=1e-12)

    def test_convolution_uses_bilateral_exponents_and_correlation_conjugates(self):
        from signallab_pc.convolution_numerical import calculate
        values=calculate(dict(integral='continuous_convolution',left='exp(-t)*Step(t)',
                              right='exp(-2*t)*Step(t)',plot_window=[0,2]))
        x=np.linspace(0,2,301)
        np.testing.assert_allclose(self.complex(values['samples']),np.exp(-x)-np.exp(-2*x),atol=1e-9)
        value=calculate(dict(integral='continuous_correlation',left='exp(i*t)',right='2*i*exp(i*t)',
                             period='2*pi',plot_window=[-math.pi,math.pi]))
        tau=np.linspace(-math.pi,math.pi,301)
        np.testing.assert_allclose(self.complex(value['samples']),-4j*math.pi*np.exp(1j*tau),atol=1e-8)

    def test_numeric_equations_and_finite_energy(self):
        from signallab_pc.difference_equations import numerical as difference
        from signallab_pc.ode_equations import numerical as ode
        from signallab_pc.measures_numerical import calculate as measure
        request=dict(expression='0',coefficients=['1','-1/2'],initial=['2'],start=3,count=4,rest=False)
        np.testing.assert_allclose(self.complex(difference(request)['numeric_samples']),[1,.5,.25,.125])
        data=ode(dict(expression='0',coefficients=['1','1'],initial=['2'],final_time='1',points='21'))
        np.testing.assert_allclose(self.complex(data['samples']),2*np.exp(-np.linspace(0,1,21)),rtol=1e-6)
        data=measure(dict(expression='cos(t)',mode='periodic',domain='continuous',period='2*pi'))
        self.assertAlmostEqual(data['energy'],math.pi,places=10)
        self.assertAlmostEqual(data['mean_square'],.5,places=10)
        with self.assertRaisesRegex(ValueError,'período'):
            measure(dict(expression='cos(t)',mode='periodic',domain='continuous',period='1'))

    def test_inverse_respects_right_and_left_roc(self):
        from signallab_pc.inverse_methods import inverse
        request=dict(operation='z_inverse_expression',expression='-18/(z+1)',roc='right',
                     include_samples=True,complete_finite=False,start='-2',count='6')
        right,_,_=inverse(request)
        left,_,_=inverse({**request,'roc':'left'})
        np.testing.assert_allclose(right.values,[0,0,0,-18,18,-18],atol=1e-10)
        np.testing.assert_allclose(left.values,[-18,18,-18,0,0,0],atol=1e-10)
        left,_,_=inverse(dict(operation='inverse_laplace',expression='1/(s+1)',laplace_roc='left'),
                         ('-1','-0.1','3'))
        np.testing.assert_allclose(left.values,-np.exp(-np.linspace(-1,-.1,3)),rtol=1e-6)

    @staticmethod
    def complex(pairs):
        values=np.asarray(pairs)
        return values[:,0]+1j*values[:,1]
