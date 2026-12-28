import unittest
import numpy as np
import sympy as sp
from scipy.integrate import quad
from signallab_pc.model import Signal
from signallab_pc.continuous import convolution,correlation
from signallab_pc.symbolic import execute,parse,T

def signal(values,origin=0,step=1):return Signal(values,origin,step,'s','x','continuous')

class ContinuousTests(unittest.TestCase):
    def test_distribution_correlation_and_dilation_keep_the_impulse_areas(self):
        from signallab_pc.continuous import transform_time,finite_measures,periodic_correlation
        from signallab_pc.distributions import attach_terms,dirac_terms
        x=signal([0,0,0],-1).copy_with(metadata=attach_terms({},[(0,2+1j)]))
        h=signal([0,0,0],-1).copy_with(metadata=attach_terms({},[(1,1-2j)]))
        result=correlation(x,h)
        self.assertEqual(list(dirac_terms(result)),[(-1,(2+1j)*(1+2j))])
        np.testing.assert_array_equal(result.values,[0]*5)
        reflected=transform_time(h,amplitude=4,time_scale=-2,delay=3)
        self.assertEqual(list(dirac_terms(reflected)),[(2.5,2-4j)])
        np.testing.assert_array_equal(reflected.axis,[2.5,3,3.5])
        for method in (finite_measures,periodic_correlation):
            with self.assertRaises(ValueError):method(x)
        with self.assertRaises(ValueError):
            correlation(x,h,normalized=True)
        mixed=correlation(x,signal([1,2,3],-1))
        np.testing.assert_allclose(mixed.values,[0,3*(2+1j),2*(2+1j),2+1j,0])

    def test_continuous_operators_reject_unrepresentable_clocks_and_invalid_normalizations(self):
        from signallab_pc.continuous import transform_time,finite_measures,periodic_correlation
        x=signal([1,2,3],-1)
        for params in ({'time_scale':0},{'delay':np.inf},{'delay':1e20},{'time_scale':1e-320}):
            with self.subTest(params=params),self.assertRaises(ValueError):
                transform_time(x,**params)
        for invalid in (signal([1]),Signal([1,2])):
            with self.assertRaises(ValueError):finite_measures(invalid)
        with self.assertRaisesRegex(ValueError,'paso'):
            correlation(x,signal([1,2],step=.5))
        with self.assertRaisesRegex(ValueError,'Escala'):
            periodic_correlation(x,normalization='other')
        with self.assertRaisesRegex(ValueError,'cero'):
            periodic_correlation(signal([0,0]),normalization='energy')
        with self.assertRaisesRegex(ValueError,'periodo'):
            periodic_correlation(signal([1,1],step=1e308))
        with self.assertRaises(ValueError):
            convolution(signal([1,1],1e16,2),signal([1,1],1e16,2))
        result=transform_time(x,time_scale=-2,delay=2,offset=1)
        np.testing.assert_allclose(result.axis,[1.5,2,2.5])
        np.testing.assert_allclose(result.values,[4,3,2])
        self.assertEqual(result.metadata['sample_rate_hz'],2)

    def test_quadrature_resolves_wrapped_edges_and_rejects_unknown_parameters_and_singularities(self):
        from signallab_pc.numeric_integration import expression_function,breakpoints,integration_spans,integrate
        from signallab_pc.resources import ResourceLimitError
        for expr in (sp.DiracDelta(T),sp.Symbol('a')*T):
            with self.assertRaises(ValueError):expression_function(expr,T)
        with self.assertRaisesRegex(ValueError,'sin definir'):
            expression_function(1/T,T)(np.array([0,1]))
        value=sp.Piecewise((1,sp.Mod(T,2)<1),(0,True))
        points=breakpoints(value,T,0.,6.)
        self.assertEqual(points,[1,2,3,4,5])
        self.assertAlmostEqual(integrate(expression_function(value,T),0,6,points),3.)
        envelope=sp.exp(-10*sp.Abs(T-1))
        cuts=breakpoints(envelope,T,0.,2.)
        self.assertIn(1.,cuts)
        self.assertAlmostEqual(integrate(expression_function(envelope,T),0,2,cuts),(1-np.exp(-10))/5)
        start=sp.Integer(10**18)
        with self.assertRaisesRegex(ValueError,'extremos'):
            list(integration_spans(T,T,start,start+1))
        [(fn,left,right,cuts)]=integration_spans(T-start,T,start,start+1,relative_time=True)
        self.assertAlmostEqual(integrate(fn,left,right,cuts),.5)
        with self.assertRaises(ResourceLimitError):
            integrate(lambda v:v,0,1,range(2048))
        with self.assertRaisesRegex(ValueError,'precisión'):
            integrate(lambda v:np.nan,0,1)

    def test_rectangles_make_triangle(self):
        result=convolution(signal([1,1],2,.5),signal([1,1],-1,.5))
        np.testing.assert_allclose(result.values,[0,.5,0]);self.assertEqual(result.origin,1)
    def test_ramp_against_exact_integral(self):
        result=convolution(signal([0,1]),signal([0,1]))
        self.assertAlmostEqual(result.values[1].real,1/6)
    def test_independent_quadrature_complex(self):
        x=signal([1+2j,2-1j,-1,3],-.4,.2);h=signal([2j,-2,1],.7,.2)
        y=convolution(x,h)
        def interpolate(s,t):return np.interp(t,s.axis,s.values,left=0,right=0)
        for time,value in zip(y.axis,y.values):
            lo=max(x.axis[0],time-h.axis[-1]);hi=min(x.axis[-1],time-h.axis[0])
            if hi<=lo:reference=0
            else:
                points=sorted(set(v for v in [*x.axis,*(time-h.axis)] if lo<v<hi))
                f=lambda t:interpolate(x,t)*interpolate(h,time-t)
                reference=quad(lambda t:f(t).real,lo,hi,points=points,epsabs=1e-12)[0]+1j*quad(lambda t:f(t).imag,lo,hi,points=points,epsabs=1e-12)[0]
            self.assertAlmostEqual(abs(value-reference),0,places=11)
    def test_autocorrelation_energy_and_hermitian(self):
        x=signal([1+2j,-2j,3],2,.25);r=correlation(x)
        np.testing.assert_allclose(r.values,np.conj(r.values[::-1]),atol=1e-12)
        self.assertEqual(r.origin,-.5)
        energy=quad(lambda t:abs(np.interp(t,x.axis,x.values))**2,x.axis[0],x.axis[-1],points=x.axis[1:-1])[0]
        self.assertAlmostEqual(r.values[2].real,energy)
        normalized=correlation(x,normalized=True)
        self.assertAlmostEqual(normalized.values[2].real,1)
        self.assertLessEqual(np.max(abs(normalized.values)),1+1e-12)
    def test_invalid_input(self):
        with self.assertRaises(ValueError):convolution(signal([1,1]),signal([1,1],step=.1))
        with self.assertRaises(ValueError):correlation(signal([0,0]),normalized=True)
        with self.assertRaises(ValueError):convolution(Signal([1,2]),signal([1,2]))
    def test_symbolic_causal(self):
        result=execute(dict(operation='continuous_convolution',left='exp(-t)',right='exp(-2*t)',causal=True))
        value=parse(result['result'])
        self.assertTrue(result['evaluated']);self.assertEqual(value.subs(T,-1),0)
        self.assertEqual(sp.simplify(value.subs(T,1)-(sp.exp(-1)-sp.exp(-2))),0)
    def test_symbolic_bilateral_gaussians(self):
        result=execute(dict(operation='continuous_convolution',left='exp(-t^2)',right='exp(-t^2)',causal=False))
        self.assertTrue(result['evaluated'])
        self.assertEqual(sp.simplify(parse(result['result'])-sp.sqrt(sp.pi/2)*sp.exp(-T**2/2)),0)

if __name__=='__main__':unittest.main()
