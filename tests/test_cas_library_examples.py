"""Execute the published examples and check the values recovered from worksheet storage."""
import json
import math
from pathlib import Path
import unittest

import sympy as sp

from signallab_pc.cas_engine import calculate, empty_state, restore
from signallab_pc.cas_result_status import classify

LIBRARY = Path(__file__).resolve().parents[1] / 'signallab_pc/assets/library/cas.json'
x, y, a, b, s, z = sp.symbols('x y a b s z')
t, w, tau = sp.symbols('t w tau',real=True)
n = sp.Symbol('n',integer=True)
legacy_t = sp.Symbol('t')
I, pi, half = sp.I, sp.pi, sp.S.Half
M, F, H = sp.Matrix, sp.FiniteSet, sp.Heaviside


def samples(first, *values):
    return M([[first + i, value] for i, value in enumerate(values)])


# Hand-derived references, independent of the Spanish prose and command parser.
REFERENCES = {
    'factor(x^2-4)': x**2-4,
    'expand((x+2)*(x-3))': x**2-x-6,
    'cancel((x^2-1)/(x-1))': x+1,
    'apart(1/(x*(x+1)),x)': 1/x-1/(x+1),
    'trigsimp(sin(x)^2+cos(x)^2)': 1,
    'exp2trig(exp(i*x))': sp.cos(x)+I*sp.sin(x),
    'exact(0.125)': half**3,
    'series(exp(x),x,0,5)': 1+x+x**2/2+x**3/6+x**4/24+sp.Order(x**5),
    'sum(n,n,1,10)': 55,
    'summation((1/2)^n,n,0,oo)': 2,
    'prod(n+1,n,0,4)': 120,
    'product(n,n,1,4)': 24,
    'integral(x^2,(x,0,1))': sp.Integral(x**2,(x,0,1)),
    'gradient(x^2*y,[x,y])': M([2*x*y,x**2]),
    'jacobian([x*y,x+y^2],[y,x])': M([[x,y],[2*y,1]]),
    'linear_solve(matrix([[1,2],[3,4]]),[5,11])': F((1,2)),
    'charpoly(matrix([[1,x],[2,3]]),s)': s**2-4*s+3-2*x,
    'subst(x^2+1,x,3)': 10,
    'diff(x^3,x,2)': 6*x,
    'integrate(x^2,x,0,1)': sp.Rational(1,3),
    'limit(abs(x)/x,x,0,left)': -1,
    'limit(where(x<0,1,3),x,0,left)': 1,
    'limit(where(x<0,1,3),x,0,right)': 3,
    'solve(x^2=4,x)': F(-2,2),
    'solve([sqrt(x)=x-2,y=x],[x,y])': F((4,4)),
    'solve([x^2=1,y=(x^2-1)/(x-1)],[x,y])': F((-1,0)),
    'solve_in(sin(x),x,0,2*pi)': F(0,pi,2*pi),
    'poly_roots((x-2)^3*(x+1)^2,x)': {-1:2,2:3},
    'collect((x+1)*(a*x+b),x)': a*x**2+(a+b)*x+b,
    'coeff((x-1)^4,x,2)': 6,
    'coeffs(s^3+2*s-3,s)': [1,0,2,-3],
    'poly_div(x^2+1,x-1,x)': [x+1,2],
    'div(x^2+1,x-1,x)': (x+1,2),
    'rem(x^2+1,x-1,x)': 2,
    're(3-4*i)': 3, 'im(3-4*i)': -4,
    'conj(3-4*i)': 3+4*I, 'conjugate(2+3*i)': 2-3*I,
    'abs(3-4*i)': 5, 'arg(-1-i)': -3*pi/4,
    'rectangular(exp(i*pi/4))': sp.sqrt(2)/2+I*sp.sqrt(2)/2,
    'polar(-1-i)': [sp.sqrt(2),-3*pi/4],
    'exponential(1+i)': 1+I,
    'from_polar(2,pi/6)': sp.sqrt(3)+I,
    'fourier_transform(3*exp(-2*t)*Step(t),t,w)': 3/(2+I*w),
    'inverse_fourier_transform(3/(2+i*w),w,t)': 3*sp.exp(-2*t)*H(t),
    'dtft(1,n,w,-1,1)': 1+2*sp.cos(w),
    'inverse_dtft(exp(-3*i*w),w,n)': sp.KroneckerDelta(3,n),
    'dft([1,0,0],4,1)': samples(-2,-1,I,1,-I),
    'idft([1,1,1,1])': samples(0,1,0,0,0),
    'fourier_coefficient(ImpulseTrain(t,2),t,k)': half,
    'fourier_coefficient(PulseTrain(t,2,1)+1,t,0)': 3*half,
    'fourier_coefficient(PulseTrain(t,2,1)+1,t,1)': -I/pi,
    'fourier_series(PulseTrain(t,2,1)+1,t,1)': 3*half+2*sp.sin(pi*t)/pi,
    'dfs([1,-1])': samples(0,0,1),
    'idfs([0,1])': samples(0,1,-1),
    'ss([[-2]],[[1]],[[3]],[[0]])': tuple(M([v]) for v in (-2,1,3,0)),
    'ss2tf(ss([[-2]],[[1]],[[3]],[[0]]))': 3/(s+2),
    'tf2ss(z/(z-1/2),z,1/8)': tuple(M([v]) for v in (half,1,half,1)),
    'eigenvectors(matrix([[2,1],[0,2]]))': [(2,2,[M([1,0])])],
    'ode_solve([1,1],3*Dirac(t),[2])': 5*H(t)*sp.exp(-t),
    'ode_solve([0,1],exp(t^2),[2])': 2*H(t)+sp.Piecewise((sp.sqrt(pi)*sp.erfi(t)/2,t>0),(0,True)),
    'recurrence([1,-1/2],1,4,[4])': 2+16/2**n,
    'tf([2],[1,3],s)': 2/(s+3),
    'tf([1],[1,-1/2],z)': 2*z/(2*z-1),
    'poles(1/(s^2+1)^2,s)': {-I:2,I:2},
    'bibo(z/(z-2),z,left)': sp.true,
    'impulse_response(1/(s+2),s,right)': H(t)*sp.exp(-2*t),
    'step_response(z/(z-1/2),z,right)': (2-1/2**n)*H(n,1),
    'convolve(exp(-t),exp(-2*t),t)': sp.Piecewise(((sp.exp(t)-1)*sp.exp(-2*t),t>0),(0,True)),
    'correlate(sin(t),i*sin(t),t,2*pi)': -I*pi*sp.cos(tau),
    'convolve_samples([1,2],[1,1])': samples(0,1,3,2),
    'correlate_samples([i,2],[1,i])': samples(-1,1,-I,2),
    'laplace(Dirac(t),t,s)': 1,
    'laplace(exp(-2*t)*Step(t),t,s,bilateral)': 1/(s+2),
    'inverse_laplace(1/(s+1),s,t,left)': -H(-t)*sp.exp(-t),
    'inverse_laplace(1/(s+1)+1/(2-s),s,t,0)': H(t)*sp.exp(-t)+H(-t)*sp.exp(2*t),
    'z_transform((1/2)^n,n,z,0,oo)': 2*z/(2*z-1),
    'inverse_z_transform(1-18/z,z,n)': sp.KroneckerDelta(0,n)-18*sp.KroneckerDelta(1,n),
    'inverse_z_transform(z/(z-1/2),z,n,right)': H(n,1)/2**n,
    'assume(n,integer)': sp.true, 'atan2(1,-1)': 3*pi/4,
    'factorial(5)': 120, 'binomial(5,2)': 10, 'gamma(5)': 24,
    'diff(ei(x),x)': sp.exp(x)/x, 'diff(si(x),x)': sp.sin(x)/x,
    'diff(ci(x),x)': sp.cos(x)/x, 'erfi(0)': 0,
    'diff(fresnelc(x),x)': sp.cos(pi*x**2/2),
    'chebyshevt(3,x)': 4*x**3-3*x,
    'gcd(18,24)': 6, 'lcm(18,24)': 72, 'factorint(360)': {2:3,3:2,5:1},
    'matrix([[1,2],[3,4]])': M([[1,2],[3,4]]),
    'vector([2,3])': M([2,3]), 'diag(2,3)': M([[2,0],[0,3]]),
    'det(matrix([[1,2],[3,4]]))': -2,
    'inv(diag(2,3))': M([[half,0],[0,sp.Rational(1,3)]]),
    'trace(diag(2,3))': 5, 'rank(matrix([[1,2],[2,4]]))': 1,
    'eigenvalues(diag(2,2,3))': {2:2,3:1},
    'linsolve([x+y=3,x-y=1],[x,y])': F((2,1)),
    'linsolve(matrix([[1,1,3],[1,-1,1]]),[x,y])': F((2,1)),
    'linsolve(x+y=1,[x,y])': F((1-y,y)),
    'where(x>=0 and x<2,1,0)': sp.Piecewise((1,(x>=0)&(x<2)),(0,True)),
    'compare((x+1)^2,x^2+2*x+1)': sp.true,
    'min(-2,1,3)': -2, 'max(-2,1,3)': 3,
    'a:=3': 3, 'ans+2': 5, 'purge(a)': sp.true,
    'solve_real(x^2-2,x)': F(-sp.sqrt(2),sp.sqrt(2)),
    'solve_real([cos(x)>cos(2*x),-pi<=x<=pi],x)': sp.Interval.open(-2*sp.pi/3,2*sp.pi/3)-F(0),
    'solve_real([sin(x)>=0,-pi<=x<pi],x)': sp.Union(F(-sp.pi),sp.Interval.Ropen(0,sp.pi)),
    'solve_real(where(x<0,1/x,0)>=0,x)': sp.Interval(0,sp.oo),
    'solve_real(0<=x<2,x)': sp.Interval.Ropen(0,2),
    'solve_real([-3<x<2,x^2=4],x)': F(-2),
    'solve_real((x<0) or (x>=2),x)': sp.Union(sp.Interval.open(-sp.oo,0),sp.Interval(2,sp.oo)),
    'dsolve(eq(diff(y(x),x),y(x)),y(x))': sp.Eq(sp.Function('y')(x),sp.Symbol('C1')*sp.exp(x)),
    'laplace_transform(exp(-t),t,s)': (1/(s+1),-1,sp.true),
    'inverse_laplace_transform(1/(s+1),s,t)': H(legacy_t)*sp.exp(-legacy_t),
}

NUMERIC = {
    'approx(pi,10)': (math.pi,5e-10), 'N(sqrt(2),8)': (math.sqrt(2),5e-8),
    'evalf(1/7,6)': (1/7,5e-7), 'nsolve(cos(x)=x,x,pi/4)': (0.7390851332151607,1e-14),
    'csch(log(2))': (4/3,1e-14), 'coth(log(2))': (5/3,1e-14),
    'sech(log(2))': (4/5,1e-14), 'senh(log(2))': (3/4,1e-14),
    **{cmd: (math.log(2),1e-14) for cmd in (
        'asinh(3/4)', 'acosh(5/4)', 'atanh(3/5)', 'arcsenh(3/4)', 'arccoth(5/3)')},
}
CUBIC = 'solve_real(x^3-3*x+1,x)'
LOCAL_SYSTEM = 'nsolve([x^2+y^2=5,x-y=1],[x,y],[1,1])'


class LibraryExamples(unittest.TestCase):
    def test_published_cells(self):
        seen = set()
        for form in json.loads(LIBRARY.read_text(encoding='utf8'))['forms']:
            state = empty_state()
            for cell, (cmd, _) in enumerate(form['examples'], 1):
                with self.subTest(command=cmd):
                    seen.add(cmd)
                    answer = calculate(dict(source=cmd, cell=cell, state=state))
                    state = answer['state']
                    value = restore(state['results'][str(cell)])
                    status = answer['result_status']
                    self.assertNotIn(status, ('pending','undefined','extended'))
                    if cmd == CUBIC:
                        # x=2cos(theta) gives 2cos(3theta)=-1.
                        self.assertEqual(len(value),3)
                        for root, k in zip(sorted(map(float,value)), (8,4,2)):
                            self.assertAlmostEqual(root,2*math.cos(k*math.pi/9),places=13)
                    elif cmd == LOCAL_SYSTEM:
                        self.assertEqual(status,'approximate')
                        self.assertEqual(value.shape,(2,1))
                        self.assertEqual(list(map(float,value)),[2,1])
                    elif cmd in NUMERIC:
                        expected, tol = NUMERIC[cmd]
                        self.assertAlmostEqual(float(value),expected,delta=tol)
                    else:
                        expected = REFERENCES[cmd]
                        if isinstance(expected,sp.MatrixBase):
                            self.assertEqual(value.shape,expected.shape)
                            for actual, reference in zip(value,expected):
                                self.assertEqual(actual-reference,0)
                        elif cmd == 'factor(x^2-4)':
                            self.assertTrue(value.is_Mul)
                            self.assertEqual(value.expand(),expected)
                        else:
                            self.assertEqual(value,expected)
                    if cmd == 'purge(a)':
                        self.assertNotIn('a',state['variables'])
                    if cmd == 'exponential(1+i)':
                        self.assertIn('exp(',answer['text'])
                    if cmd.startswith('dsolve('):
                        self.assertEqual(status,'exact')
                        self.assertFalse(any('sin definición' in v for v in answer['notices']))
                    if cmd.startswith(('cancel(', 'apart(', 'z_transform(')):
                        self.assertEqual(status,'conditioned')
        self.assertEqual(seen,set(REFERENCES) | set(NUMERIC) | {CUBIC,LOCAL_SYSTEM})

    def test_explicit_equation_and_unresolved_dependencies(self):
        f, g = sp.Function('f'), sp.Function('g')
        for term in (f(x),sp.Eq(f(x),f(2*x)),sp.Eq(f(x),g(x)),sp.Eq(f(1),3),
                     sp.Eq(f(x),sp.Integral(sp.exp(x**2),x))):
            with self.subTest(term=term):
                self.assertEqual(classify(term)[0],'pending')
        answer = calculate(dict(source='dsolve(eq(diff(y(x),x),y(x)),y(x))',cell=1))
        recalled = calculate(dict(source='ans',cell=2,state=answer['state']))
        self.assertEqual(recalled['result_status'],'exact')

    def test_unbounded_intervals_and_infinite_values(self):
        interval = sp.Interval(-sp.oo,1)
        self.assertEqual(classify(interval)[0],'exact')
        for value in (sp.oo,-sp.oo,[interval,sp.oo],sp.Union(interval,F(sp.oo))):
            self.assertEqual(classify(value)[0],'extended')
