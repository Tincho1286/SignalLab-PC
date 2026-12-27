import math
from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.numerical_application import NumericalRequest, run_numerical
from signallab_pc.numerical_calculus import differentiate, integrate_numeric
from signallab_pc.resources import ResourceLimitError


class NumericalCalculusTests(unittest.TestCase):
    def test_directional_derivative_needs_every_displaced_coordinate(self):
        def f(x,y):
            return x-1e16+2*y
        for method in ('central','richardson'):
            with self.assertRaisesRegex(ValueError,'coordenada'):
                differentiate(f,[1e16,0],kind='directional',direction=[1,1],step=1,method=method)
            estimate = differentiate(f,[1e16,0],kind='directional',direction=[1,1],step=16,method=method)
            self.assertEqual(estimate.value,3)
            self.assertEqual(estimate.indicator,0)

    def test_narrow_intervals_do_not_return_a_false_zero_error(self):
        for method in ('adaptive','gauss','trapezoid','simpson'):
            for start,stop in ((1e16,1e16+2),(1e16+2,1e16)):
                with self.subTest(method=method,start=start), self.assertRaisesRegex(ValueError,'malla'):
                    integrate_numeric(lambda x:(x-1e16)**2,[(start,stop)],method=method)
            translated = integrate_numeric(lambda u:u*u,[(0,2)],method=method)
            self.assertAlmostEqual(translated.value.real,8/3,places=4)

    def test_quadrature_limits_and_unrepresentable_results(self):
        for options in (dict(method='unknown'),dict(max_evaluations=0),dict(size=32)):
            with self.assertRaises(ValueError):
                integrate_numeric(lambda x:x,[(0,1)],**options)
        with self.assertRaises(ResourceLimitError):
            integrate_numeric(lambda x:x,[(0,1)],max_evaluations=2)
        with np.errstate(over='ignore',invalid='ignore'), self.assertRaises(FloatingPointError):
            integrate_numeric(lambda x:1e308,[(0,4)],method='gauss')
        with self.assertRaisesRegex(ValueError,'dimensiones'):
            integrate_numeric(lambda x:[x,x*x],[(0,1)])
        with self.assertRaisesRegex(FloatingPointError,'derivada'):
            differentiate(lambda x:1e308 if x>0 else -1e308,[0],step=.1)

    def test_complex_quadrature_checks_the_combined_error(self):
        function = lambda x:x+1j*(1-x)
        result = integrate_numeric(function,[(0,1)],atol=1e-20,rtol=1.5e-14)
        self.assertIsNone(result.value)
        self.assertIn('suma de los errores',result.reason)
        self.assertAlmostEqual(integrate_numeric(function,[(0,1)]).value,.5+.5j)

    def test_reversible_complex_integral_and_jacobian_round_trip(self):
        request = NumericalRequest('differentiate','richardson',('x*y','x^2+y^2'),
                                   (('kind','jacobian'),('point',[1,2])))
        execution = run_numerical(NumericalRequest.from_document(request.document()))
        assert_allclose(execution.result.value,[[2,1],[2,4]],atol=1e-10)
        request = NumericalRequest('integrate','adaptive',('exp(i*x)',),(('bounds',[[math.pi,0]]),))
        self.assertAlmostEqual(run_numerical(request).result.value,-2j)

    def test_requests_reject_invalid_settings_and_preserve_integration_units(self):
        integral = NumericalRequest('integrate','gauss',('x*y',),
                                    (('bounds',((0,2),(0,3))),('size',8)))
        report = run_numerical(NumericalRequest.from_document(integral.document()))
        self.assertAlmostEqual(report.result.value,9.)
        self.assertIn('Integral aproximada',report.document['report'])
        for option,message in ((float('inf'),'límites infinitos'),(2**64,'rango admitido'),
                               ('1'*100000,'longitud admitida')):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError,message):
                NumericalRequest('integrate','gauss',('x',),(('size',option),))
        with self.assertRaisesRegex(ValueError,'límites reales'):
            run_numerical(NumericalRequest('integrate','gauss',('x',),(('bounds',(('a',1),)),)))
        with self.assertRaisesRegex(ValueError,'par de límites'):
            run_numerical(NumericalRequest('integrate','gauss',('x',),(('bounds',(0,1)),)))
        with self.assertRaisesRegex(ValueError,'esquema 1'):
            NumericalRequest.from_document(integral.document() | {'schema':2})
        for kind,expressions,error in (('unknown',('x',),'variante'),('gradient',('x','x^2'),'escalar')):
            with self.subTest(kind=kind),self.assertRaisesRegex(ValueError,error):
                run_numerical(NumericalRequest('differentiate','central',expressions,
                                               (('point',[1]),('kind',kind))))
        with self.assertRaisesRegex(ValueError,'búsqueda escalar'):
            run_numerical(NumericalRequest('root','brent',('x','x-1'),(('interval',[-1,1]),)))

    def test_gradient_jacobian_hessian_and_direction_against_polynomials(self):
        def polynomial(x,y):
            return x*x*y+y*y+3*x
        point = [2.,3.]
        grad = [15.,10.]
        assert_allclose(differentiate(polynomial,point).value,grad,rtol=1e-6,atol=1e-8)
        hessian = differentiate(polynomial,point,kind='hessian')
        assert_allclose(hessian.value,[[6,4],[4,2]],rtol=1e-6,atol=1e-8)
        direction = differentiate(polynomial,point,kind='directional',direction=[3,4])
        assert_allclose(direction.value,85,rtol=1e-6,atol=1e-8)
        j = differentiate(lambda x,y:[x*y,np.sin(x)+1j*y],point,kind='jacobian')
        assert_allclose(j.value,[[3,2],[math.cos(2),1j]],rtol=1e-6,atol=1e-8)
        self.assertGreater(hessian.evaluations,j.evaluations)

    def test_richardson_improves_a_resolved_smooth_derivative(self):
        coarse = differentiate(np.sin,[.3],step=.2,method='central')
        refined = differentiate(np.sin,[.3],step=.2)
        exact = math.cos(.3)
        self.assertLess(abs(refined.value[0]-exact),1e-3*abs(coarse.value[0]-exact))
        with self.assertRaisesRegex(ValueError,'paso'):
            differentiate(np.sin,[1e30],step=1e-6)
        with self.assertRaisesRegex(ValueError,'reales'):
            differentiate(np.sin,np.array([1j]))

    def test_fixed_quadrature_polynomial_convergence_and_orientation(self):
        expected = 1/3
        trapezoid = [integrate_numeric(lambda x:x*x,[(0,1)],method='trapezoid',size=n)
                     for n in (4,8,16)]
        self.assertAlmostEqual((trapezoid[0].value.real-expected)/(trapezoid[1].value.real-expected),4)
        self.assertAlmostEqual(trapezoid[2].indicator,abs(trapezoid[2].value-expected))
        assert_allclose(integrate_numeric(lambda x:x**3,[(1,0)],method='simpson',size=8).value,-.25,
                        rtol=1e-8,atol=1e-10)
        integral = integrate_numeric(lambda x,y:(x**4+1j*x)*y**2,[(0,1),(0,2)],method='gauss',size=4)
        assert_allclose(integral.value,(1/5+.5j)*8/3,rtol=1e-8,atol=1e-10)

    def test_improper_endpoints_and_detected_divergence_are_distinct(self):
        semi = integrate_numeric(lambda x:np.exp(-x),[(0,math.inf)])
        assert_allclose(semi.value,1,rtol=1e-8,atol=1e-10)
        cusp = integrate_numeric(lambda x:1/np.sqrt(abs(x)),[(-1,1)],points=(0,))
        assert_allclose(cusp.value,4,rtol=1e-8,atol=1e-10)
        pole = integrate_numeric(lambda x:1/x,[(-1,1)],points=(0,))
        self.assertIsNone(pole.value)
        self.assertIn('convergencia',pole.reason)
        bad = integrate_numeric(lambda x:1/x,[(1,math.inf)])
        self.assertIsNone(bad.value)

    def test_quadrature_budget_and_cooperative_cancel(self):
        with self.assertRaises(ResourceLimitError):
            integrate_numeric(lambda x:x,[(0,1)],method='simpson',size=32,max_evaluations=8)
        event = Event()
        def function(x):
            if x>.5:
                event.set()
            return x*x
        with self.assertRaises(OperationCancelled):
            integrate_numeric(function,[(0,1)],method='trapezoid',context=ExecutionContext(cancel=event))


if __name__ == '__main__':
    unittest.main()
