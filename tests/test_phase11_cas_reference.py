"""Independent analytic contracts for CAS primitives not covered by the main matrix."""
import unittest
import sympy as sp
from signallab_pc.cas_engine import calculate,restore,empty_state
from signallab_pc.symbolic import N,T,W,S

x,y=sp.symbols('x y'); M=sp.Matrix; R=sp.Rational; I=sp.I

SCALARS=(
 ('sin','sin(pi/6)',R(1,2)),('cos','cos(pi/3)',R(1,2)),('tan','tan(pi/4)',1),
 ('asin','asin(1/2)',sp.pi/6),('acos','acos(1/2)',sp.pi/3),('atan','atan(1)',sp.pi/4),
 ('atan2','atan2(1,-1)',3*sp.pi/4),
 ('sinh','sinh(log(2))',R(3,4)),('cosh','cosh(log(2))',R(5,4)),('tanh','tanh(log(2))',R(3,5)),
 ('coth','coth(log(2))',R(5,3)),('csch','csch(log(2))',R(4,3)),('sech','sech(log(2))',R(4,5)),
 ('asinh','asinh(3/4)',sp.log(2)),('acosh','acosh(5/4)',sp.log(2)),('atanh','atanh(3/5)',sp.log(2)),
 ('acoth','acoth(5/3)',sp.log(2)),('acsch','acsch(4/3)',sp.log(2)),('asech','asech(4/5)',sp.log(2)),
 ('exp','exp(log(5))',5),('log','log(4,2)',2),('sqrt','sqrt(-4)',2*I),
 ('factorial','factorial(5)',120),('binomial','binomial(5,2)',10),('gamma','gamma(5)',24),
 ('erf','erf(0)',0),('erfc','erfc(0)',1),('erfi','erfi(0)',0),
 ('ei','diff(ei(x),x)',sp.exp(x)/x),('si','diff(si(x),x)',sp.sin(x)/x),('ci','diff(ci(x),x)',sp.cos(x)/x),
 ('expint','diff(expint(1,x),x)',-sp.exp(-x)/x),('polylog','polylog(0,1/2)',1),
 ('lerchphi','lerchphi(0,2,3)',R(1,9)),('chebyshevt','chebyshevt(3,x)',4*x**3-3*x),
 ('floor','floor(-5/2)',-3),('ceiling','ceiling(-5/2)',-2),('mod','mod(-7,3)',2),
 ('sign','sign(-7)',-1),('min','min(-2,1,3)',-2),('max','max(-2,1,3)',3),
 ('gcd','gcd(18,24)',6),('lcm','lcm(18,24)',72),
 ('heaviside','heaviside(0)',R(1,2)),('step','step(0)',1),
 ('sinc','sinc(1/2)',2/sp.pi),('kroneckerdelta','kroneckerdelta(3,3)',1),
 ('trigsimp','trigsimp(sin(x)^2+cos(x)^2)',1),('expand_trig','expand_trig(sin(2*x))',2*sp.sin(x)*sp.cos(x)),
 ('powsimp','powsimp(exp(x)*exp(2*x))',sp.exp(3*x)),
 ('subst','subst(x^2+1,x,3)',10),
 ('det','det(matrix([[1,2],[3,4]]))',-2),('rank','rank(matrix([[1,2],[2,4]]))',1),
 ('trace','trace(matrix([[1,2],[3,4]]))',5),('charpoly','charpoly(diag(2,3),x)',x*x-5*x+6),
 ('compare','compare((x+1)^2,x^2+2*x+1)',sp.true),
)

MATRICES=(
 ('matrix','matrix([[1,2],[3,4]])',M([[1,2],[3,4]])),('vector','vector([1,2])',M([1,2])),
 ('diag','diag(2,3)',M([[2,0],[0,3]])),('eye','eye(2)',M([[1,0],[0,1]])),
 ('zeros','zeros(2,3)',M([[0,0,0],[0,0,0]])),('ones','ones(1,3)',M([[1,1,1]])),
 ('transpose','transpose(matrix([[1,2],[3,4]]))',M([[1,3],[2,4]])),
 ('inv','inv(matrix([[2,0],[0,3]]))',M([[R(1,2),0],[0,R(1,3)]])),
 ('gradient','gradient(x^2+3*y,[x,y])',M([2*x,3])),
 ('jacobian','jacobian([x*y,x^2+y],[x,y])',M([[y,x],[2*x,1]])),
 ('hessian','hessian(x^2+3*x*y+2*y^2,[x,y])',M([[2,3],[3,4]])),
 ('linear_solve','linear_solve(matrix([[2,0],[0,3]]),vector([4,9]))',M([2,3])),
)

def result(source,state=None,cell=1):
    answer=calculate({'source':source,'cell':cell,'state':state or empty_state()})
    return restore(answer['state']['results'][str(cell)]),answer

class ReferenceContracts(unittest.TestCase):
    def test_every_registered_command_has_a_documented_form_and_examples(self):
        from signallab_pc.cas_engine import FUNCTIONS, SPECIAL
        from signallab_pc.cas_reference import ARGUMENTS_ARTICLE, command_argument_locations
        from signallab_pc.library_content import read_data

        syntax = {ARGUMENTS_ARTICLE: {form['syntax']: form for form in read_data('cas.json', 'forms')}}
        syntax.update({row['id']: {form['syntax']: form for form in row.get('forms', ())}
                       for row in read_data('functions.json', 'references')})
        locations = command_argument_locations()
        for command in sorted(FUNCTIONS.keys() | SPECIAL | {'N'}):
            with self.subTest(command=command):
                article, form = locations[command]
                self.assertTrue(syntax[article][form]['arguments'])
                self.assertTrue(syntax[article][form]['examples'])

    def test_exact_scalar_identities(self):
        for name,source,expected in SCALARS:
            with self.subTest(command=name):
                value,_=result(source)
                if expected is sp.true:self.assertIs(value,sp.true)
                else:
                    # Known inverse hyperbolic principal branches have exact
                    # logarithmic forms even if the CAS preserves the named function.
                    if name in ('asinh','acosh','atanh','acoth','acsch','asech'):value=value.rewrite(sp.log)
                    if name=='lerchphi':
                        self.assertLess(abs(complex((value-expected).evalf(45))),1e-40)
                    else:self.assertEqual(sp.simplify(value-expected),0,(source,value,expected))
    def test_matrix_contracts(self):
        for name,source,expected in MATRICES:
            with self.subTest(command=name):
                value,_=result(source)
                if name=='linear_solve':self.assertEqual(value,sp.FiniteSet(sp.Tuple(*expected)))
                else:self.assertEqual(value,expected)
    def test_structured_matrix_and_integer_results(self):
        value,_=result('factorint(360)');self.assertEqual(dict(value),{2:3,3:2,5:1})
        value,_=result('eigenvalues(diag(2,2,3))');self.assertEqual(dict(value),{2:2,3:1})
        value,_=result('nullspace(matrix([[1,2],[2,4]]))');self.assertEqual(len(value),1);self.assertEqual(M([[1,2],[2,4]])*value[0],M([0,0]))
        value,_=result('rref(matrix([[1,2],[2,4]]))');self.assertEqual(value[0],M([[1,2],[0,0]]));self.assertEqual(tuple(value[1]),(0,))
        value,_=result('linsolve([x+y=3,x-y=1],[x,y])');self.assertEqual(value,sp.FiniteSet(sp.Tuple(2,1)))
    def test_logic_boundaries_and_distributions(self):
        for source,expected in (('where(x<0,-1,1)',[-1,1,1]),('piecewise((-1,x<0),(1,true))',[-1,1,1]),
                                ('where(x>=0 and x<2,1,0)',[0,1,1]),('where(x<0 or x>0,1,0)',[1,0,1]),
                                ('where(not (x>0),1,0)',[1,1,0])):
            with self.subTest(source=source):
                value,_=result(source);self.assertEqual([value.subs(x,i) for i in (-1,0,1)],expected)
        value,_=result('eq(x,1)');self.assertEqual(value,sp.Eq(x,1,evaluate=False))
        value,_=result('ne(x,1)');self.assertEqual(value,sp.Ne(x,1,evaluate=False))
        value,_=result('impulse(n-2)');axis=next(iter(value.free_symbols));self.assertEqual([value.subs(axis,i) for i in range(5)],[0,0,1,0,0])
        value,_=result('impulse(t-2)');axis=next(iter(value.free_symbols));self.assertEqual(value.xreplace({axis:T}),sp.DiracDelta(T-2))
    def test_symbolic_operators_and_laplace_legacy_entrypoints(self):
        value,_=result('integral(sin(x),(x,0,pi))');self.assertIsInstance(value,sp.Integral);self.assertEqual(value.doit(),2)
        value,_=result('derivative(x^3,x)');self.assertIsInstance(value,sp.Derivative);self.assertEqual(value.doit(),3*x*x)
        value,_=result('dsolve(eq(diff(y(x),x),y(x)),y(x))');self.assertEqual(sp.diff(value.rhs,x)-value.rhs,0)
        value,_=result('laplace_transform(exp(-t),t,s)');self.assertEqual(value[0],1/(S+1));self.assertEqual(value[1],-1)
        value,_=result('inverse_laplace_transform(1/(s+1),s,t)');axis=next(iter(value.free_symbols));self.assertEqual(value.xreplace({axis:T}),sp.exp(-T)*sp.Heaviside(T))
    def test_periodic_signal_functions(self):
        for source,expected in (('repeat(n,n,3)',[2,0,1,2,0]),('repeatsamples(n,0,(1,2,3))',[3,1,2,3,1]),
                                ('pulsetrain(n,4,2)',[0,1,1,0,0]),('impulsetrain(n,3)',[0,1,0,0,1])):
            with self.subTest(source=source):
                value,_=result(source);axis=next(iter(value.free_symbols));self.assertEqual([value.subs(axis,i) for i in (-1,0,1,2,3)],expected)
        value,_=result('inverse_dtft(pvcot(w,1),w,n)')
        axis=next(iter(value.free_symbols));self.assertEqual([value.subs(axis,i) for i in (-2,-1,0,1,2)],[-I,-I,0,I,I])

    def test_registered_aliases_keep_the_same_scientific_conventions(self):
        aliases=(('arccosh(5/4)',sp.log(2)),('arccoth(5/3)',sp.log(2)),('arccsch(4/3)',sp.log(2)),
                 ('arcsech(4/5)',sp.log(2)),('arcsenh(3/4)',sp.log(2)),('arcsinh(3/4)',sp.log(2)),('arctanh(3/5)',sp.log(2)),
                 ('ceil(-5/2)',-2),('conjugate(2+3*i)',2-3*I),('derive(x^2,x)',2*x),('int(x^2,x,0,1)',R(1,3)),
                 ('ln(e)',1),('product(n,n,1,4)',24),('senh(log(2))',R(3,4)),('summation(n,n,1,4)',10))
        for source,expected in aliases:
            with self.subTest(source=source):
                value,_=result(source);self.assertEqual(sp.simplify(value.rewrite(sp.log)-expected),0)
        for name in ('dirac','diracdelta'):
            value,_=result(f'{name}(n-2)');axis=next(iter(value.free_symbols));self.assertEqual([value.subs(axis,i) for i in (1,2,3)],[0,1,0])
        for name in ('N','evalf'):
            value,answer=result(f'{name}(1/3,20)');self.assertEqual(answer['result_status'],'approximate');self.assertAlmostEqual(float(value),1/3)
    def test_state_commands_and_numeric_exactness(self):
        _,a=result('a:=3');value,b=result('ans+2',a['state'],2);self.assertEqual(value,5)
        _,c=result('purge(a)',b['state'],3);value,_=result('a',c['state'],4);self.assertEqual(value,sp.Symbol('a'))
        _,d=result('assume(q>0)');value,_=result('sqrt(q^2)',d['state'],2);self.assertEqual(str(value),'q')
        value,a=result('approx(1/3,20)');self.assertEqual(a['result_status'],'approximate');self.assertAlmostEqual(float(value),1/3)
        exact,_=result('exact(r1)',a['state'],2);self.assertEqual(exact,R(1,3))

    def test_domains_invalid_shapes_and_undefined_values(self):
        invalid=('det(matrix([[1,2]]))','inv(matrix([[1,2],[2,4]]))',
                 'gradient(x^2,[x,x])','charpoly(matrix([[x,1],[0,1]]),x)',
                 'linear_solve(matrix([[1,2],[3,4]]),vector([1]))',
                 'factorint(3/2)','repeat(n,n,0)','pulsetrain(n,2,3)','impulsetrain(n,1/2)')
        for source in invalid:
            with self.subTest(source=source),self.assertRaises((ValueError,TypeError)):result(source)
        for source in ('gamma(0)','csch(0)','1/0'):
            with self.subTest(source=source),self.assertRaisesRegex(ValueError,'dominio'):result(source)
        value,answer=result('nan');self.assertIs(value,sp.nan);self.assertEqual(answer['result_status'],'undefined')
        _,a=result('assume(q>0)')
        with self.assertRaisesRegex(ValueError,'supuestos'):result('q:=-2',a['state'],2)

if __name__=='__main__':unittest.main(verbosity=2)
