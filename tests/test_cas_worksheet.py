import unittest
import sympy as sp
from signallab_pc.cas_engine import calculate,empty_state,restore


class CasWorksheetTests(unittest.TestCase):
    def test_exact_complex_disjunction_and_four_argument_calculus_survive_reopening(self):
        x = sp.Symbol('x')
        for source, expected in (
                ('2j+3', 3+2*sp.I), ('(x>0)|(x<-1)', sp.Or(x>0, x<-1)),
                ('integrate(x,x,0,1)', sp.S.Half), ('sum(n,n,1,4)', 10), ('prod(n,n,1,4)', 24)):
            with self.subTest(source=source):
                result = calculate({'cell': 1, 'source': source})
                self.assertEqual(restore(result['state']['results']['1']), expected)
                restored = calculate({'cell': 2, 'source': 'r1', 'state': result['state']})
                self.assertEqual(restore(restored['state']['results']['2']), expected)

    def test_laplace_requires_explicit_support_for_an_incomplete_piecewise_cell(self):
        state = calculate({'source': 'piecewise((t,t>0))', 'cell': 1})['state']
        with self.assertRaisesRegex(ValueError, 'soporte'):
            calculate({'source': 'laplace_transform(r1,t,s)', 'cell': 2, 'state': state})
        self.assertEqual(set(state['results']), {'1'})

    def test_preview_keeps_the_last_valid_precision_when_refinement_fails(self):
        from unittest.mock import patch
        from sympy.core.evalf import PrecisionExhausted
        from signallab_pc.cas_engine import numeric_set_preview

        first = sp.Rational(10**340+1, 10**340)
        roots = sp.FiniteSet(first, first+sp.Rational(1, 10**15))
        evaluate = sp.Rational.evalf

        def limited(value, digits, **kwargs):
            if digits > 12:
                raise PrecisionExhausted
            return evaluate(value, digits, **kwargs)

        with patch.object(sp.Rational, 'evalf', limited):
            preview = numeric_set_preview(roots, str(roots))
        self.assertEqual(preview['digits'], 12)
        self.assertTrue(preview['coincident_at_display_precision'])
        self.assertEqual(len(roots), 2)

    def test_recalled_constraints_reject_nonscalar_and_circular_bindings(self):
        from signallab_pc.cas_engine import Calculator, empty_state, encode, restore

        state = empty_state()
        state['variables'] = {'x': encode(sp.Symbol('y')), 'y': encode(sp.Symbol('x'))}
        with self.assertRaisesRegex(ValueError, 'circular'):
            Calculator(state).parse('x')
        state['variables'] = {'w': encode(sp.Matrix([[1]]))}
        with self.assertRaisesRegex(ValueError, 'coordenada'):
            Calculator(state).recall_domain({'coordinate_variable': 'w'})
        calculator = Calculator(empty_state())
        with self.assertRaisesRegex(ValueError, 'escalar'):
            calculator.resolve_condition(sp.Symbol('a') > 0, {sp.Symbol('a'): sp.Matrix([[1]])})
        calculator.recall_domain({'frequency_condition': 'w>0'})
        self.assertEqual(str(calculator.domain_restrictions[-1]), 'w > 0')
        self.assertEqual(restore('Symbol("test")'), sp.Symbol('test'))
        result = calculator.parse('approx(laplace_transform(exp(-t),t,s))')
        self.assertEqual(result[1:], (sp.Float(-1), sp.true))
        approx = calculator.special('approx', [sp.Tuple(sp.S.Half, sp.S.One)], [sp.true])
        self.assertEqual(approx, sp.Tuple(sp.Float(.5), sp.Float(1)))

    def test_cas_constants_and_exact_literals_roundtrip_without_float_approximation(self):
        from signallab_pc.cas_engine import Calculator, empty_state, restore, FUNCTIONS

        calculator = Calculator(empty_state())
        x = sp.Symbol('x', real=True)
        self.assertEqual(FUNCTIONS['where'](x > 0, x, -x).subs(x, -2), 2)
        self.assertEqual(restore('EulerGamma'), sp.EulerGamma)
        self.assertEqual(restore('goldenratio'), sp.GoldenRatio)
        self.assertEqual(calculator.parse('1.25j'), sp.I * sp.Rational(5, 4))
        self.assertIs(sp.simplify(calculator.parse('(1>2) | (3>2)')), sp.true)
        self.assertEqual(calculator.parse('integrate(x,x,0,1)'), sp.S.Half)
        with self.assertRaisesRegex(ValueError, 'factorial'):
            calculator.parse('factorial(10**400)')

    def test_optional_cas_views_preserve_exact_values_when_printers_fail(self):
        from unittest.mock import patch
        import sympy as sp
        from signallab_pc.cas_engine import FUNCTIONS, present_result

        x = sp.Symbol('x', real=True)
        matrix = sp.Matrix([sp.sin(x), sp.cos(x)])
        converted = FUNCTIONS['trig2exp'](matrix)
        self.assertTrue(all(entry.has(sp.exp) for entry in converted))
        self.assertEqual((converted - matrix).applyfunc(sp.expand_complex), sp.zeros(2, 1))
        with patch('signallab_pc.signal_notation.SignalPrinter.doprint',
                   side_effect=[ValueError('Forma no disponible'), 'sin(x)']):
            plain, view, notices = present_result(sp.sin(x), converted[0])
            self.assertEqual(plain, view['text'])
            self.assertTrue(notices)
        with patch('signallab_pc.signal_notation.source', side_effect=ValueError('Texto')), \
                patch('signallab_pc.cas_engine.presentation', side_effect=ValueError('Vista')):
            plain, view, notices = present_result(sp.Rational(1, 3))
            self.assertEqual(plain, '1/3')
            self.assertEqual(view['text'], plain)
            self.assertEqual(len(notices), 2)

    def test_preview_separates_close_roots_without_rounding_the_stored_solutions(self):
        from signallab_pc.cas_engine import numeric_set_preview
        a=sp.Rational(10**340+1,10**340)
        for distance,coincident in ((sp.Rational(1,10**15),False),(sp.Rational(1,10**75),True)):
            roots=sp.FiniteSet(a,a+distance)
            preview=numeric_set_preview(roots,str(roots))
            self.assertGreater(preview['digits'],12)
            self.assertEqual(preview['coincident_at_display_precision'],coincident)
            self.assertEqual(len(set(preview['rows'])),1 if coincident else 2)
            self.assertEqual(roots,sp.FiniteSet(a,a+distance))
        for roots in (sp.FiniteSet(a,sp.Symbol('c')),sp.FiniteSet(a,sp.Float('.5')),sp.FiniteSet(a,sp.oo)):
            self.assertIsNone(numeric_set_preview(roots,str(roots)))

    def test_cas_commands_preserve_exact_complex_values_and_reject_ambiguous_bindings(self):
        x,y=sp.symbols('x y')
        self.assertEqual(self.run_cas('1.25+0.5j'),sp.Rational(5,4)+sp.I/2)
        self.assertEqual(self.run_cas('(x<0)|(x>1)'),sp.Or(x<0,x>1))
        self.assertEqual(self.run_cas('sum(k,k,1,4)'),10)
        self.assertEqual(self.run_cas('product(k,k,1,4)'),24)
        self.assertEqual(self.run_cas('div(x^2-y^2,x-y)'),(x+y,0))
        self.assertEqual(self.run_cas('rem(x^3+1,x+1)'),0)
        self.assertEqual(self.run_cas('from_polar(2,pi/2)'),2*sp.I)
        self.assertEqual(self.run_cas('exponential(x)'),x)
        for command in ('poly_div(x,x+1)','coeff(x,2)','from_polar(1)','polar(1,2)'):
            with self.subTest(command=command),self.assertRaises(ValueError):
                calculate({'source':command,'cell':1})
        state=calculate({'source':'x:=3','cell':1})['state']
        with self.assertRaisesRegex(ValueError,'símbolo libre'):
            calculate({'source':'assume(x>0)','state':state,'cell':2})
        self.assertEqual(restore(state['variables']['x']),3)
        function=calculate({'source':'f(t):=t+1','cell':1})['state']
        with self.assertRaisesRegex(ValueError,'Purgá'):
            calculate({'source':'assume(f>0)','state':function,'cell':2})

    def test_cas_numeric_root_must_satisfy_the_assumed_domain(self):
        state=calculate({'source':'assume(x>0)','cell':1})['state']
        with self.assertRaisesRegex(ValueError,'dominio|supuestos'):
            calculate({'source':'nsolve(x^2-4,x,-1)','cell':2,'state':state})
        result=calculate({'source':'nsolve(x^2-4,x,1)','cell':2,'state':state})
        self.assertAlmostEqual(float(restore(result['state']['results']['2'])),2)

    def test_equations_retain_both_sides_across_history_and_reopening(self):
        import json
        x=sp.Symbol('x')
        for source,constructor,left,right in [
            ('x=x',sp.Eq,x,x),('x+1=x+2',sp.Eq,x+1,x+2),('x!=x',sp.Ne,x,x),
            ('1<2',sp.Lt,1,2),('2<=1',sp.Le,2,1),('2>1',sp.Gt,2,1),('2>=3',sp.Ge,2,3)]:
            with self.subTest(source=source):
                answer=calculate(dict(source=source,cell=1))
                reopened=json.loads(json.dumps(answer['state']))
                for ref in ('ans','r1'):
                    recalled=calculate(dict(source=ref,cell=2,state=reopened))
                    self.assertEqual(recalled['text'],answer['text'])
                    value=restore(recalled['state']['results']['2'])
                    self.assertIs(value.func,constructor)
                    self.assertEqual(value.args,(left,right))

    def test_stored_equations_remain_solvable_and_distinct_from_truth_values(self):
        self.run_cas('identity:=x=x')
        self.assertEqual(self.run_cas('solve(identity,x)'),sp.S.Complexes)
        self.run_cas('x+1=x+2')
        self.assertEqual(self.run_cas('solve(r3,x)'),sp.EmptySet)
        equations=self.run_cas('approx([1=2,2=1],6)')
        self.assertEqual([(float(eq.lhs),float(eq.rhs)) for eq in equations],[(1.,2.),(2.,1.)])
        self.assertEqual(self.run_cas('[True,False]'),[sp.true,sp.false])

    def test_substitutions_check_evaluated_keys_and_recover_after_conflict(self):
        self.run_cas('x+y')
        for source in ('subst(ans,{x:2,x:7})','{1:2,2/2:7}','{x:2,x+0:7}'):
            with self.subTest(source=source),self.assertRaisesRegex(ValueError,'repetidas'):
                self.run_cas(source)
        with self.assertRaisesRegex(ValueError,'inmutable'):
            self.run_cas('{[1]:2}')
        self.assertEqual(self.state['ans'],1)
        self.assertEqual(self.run_cas('subst(ans,{x:2,y:7})'),9)

    def test_malformed_state_cannot_silently_replace_math_keys(self):
        with self.assertRaisesRegex(ValueError,'reemplazo'):
            restore('{**{}}')
        with self.assertRaisesRegex(ValueError,'repetidas'):
            restore('{Integer(1):Integer(3),Rational(2,2):Integer(4)}')
        for source in ('1e9999', 'Float("oops")', 'Symbol("a.b")', 'Symbol("x",real=2)',
                       'Integer(2, evaluate=False)', 'Integer(2).real', 'unavailable(Integer(1))'):
            with self.subTest(source=source),self.assertRaises(ValueError):
                restore(source)

    def setUp(self):self.state=empty_state();self.cell=0
    def run_cas(self,source):
        self.cell+=1;result=calculate({'source':source,'cell':self.cell,'state':self.state});self.state=result['state'];return restore(self.state['results'][str(self.cell)])
    def test_exact_arithmetic_implicit_multiplication_and_independent_x(self):
        self.assertEqual(self.run_cas('0.1+1/3'),sp.Rational(13,30));self.assertEqual(self.run_cas('2x+3(x+1)'),5*sp.Symbol('x')+3)
        self.assertEqual(self.run_cas('pi(x+1)'),sp.pi*(sp.Symbol('x')+1));self.assertEqual(self.run_cas('3j+2i'),5*sp.I)
        self.assertNotEqual(self.run_cas('x-t'),0)
    def test_definitions_history_and_purge(self):
        self.run_cas('a:=3');self.run_cas('f(x):=a*x^2');self.assertEqual(self.run_cas('f(2)'),12)
        self.assertEqual(self.run_cas('ans+r1'),15);self.run_cas('purge(a)');self.assertEqual(self.run_cas('a'),sp.Symbol('a'))
        self.run_cas('n:=5');self.assertEqual(self.run_cas('n+1'),6)

    def test_invalid_commands_keep_the_sheet_usable_and_the_last_result_exact(self):
        from copy import deepcopy

        with self.assertRaisesRegex(ValueError, 'resultado para ans'):
            self.run_cas('ans')
        self.assertEqual(self.run_cas('1.25j'), 5*sp.I/4)
        self.run_cas('a:=3')
        saved = deepcopy(self.state)
        for source, diagnostic in (('_a', 'comenzando con una letra'),
                                   ('assume(a>0)', 'símbolo libre'),
                                   ('matrix([[x,1]])^(-1)', 'matriz cuadrada'),
                                   ('inv(matrix([[x,1]]))', 'matriz cuadrada'),
                                   ('nsolve(x^2-2)', 'valor_inicial'),
                                   ('poly_roots(x)', 'incógnita libre')):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, diagnostic):
                self.run_cas(source)
            self.assertEqual(self.state, saved)
        self.assertEqual(self.run_cas('ans+1'), 4)
        self.assertEqual(self.run_cas('integrate(t,t,0,1)'), sp.Rational(1, 2))
        condition = self.run_cas('(x<1)|(x>2)')
        self.assertEqual([condition.subs('x', n) for n in (0, 1, 2, 3)],
                         [sp.true, sp.false, sp.false, sp.true])
        self.assertEqual(self.run_cas('r2'), 5*sp.I/4)

    def test_saved_constants_and_incompatible_sheet_versions(self):
        self.assertEqual(restore('pi'), sp.pi)
        self.assertEqual(restore('I'), sp.I)
        with self.assertRaisesRegex(ValueError, 'Estado simbólico'):
            restore("Symbol('x', _private=True)")
        with self.assertRaisesRegex(ValueError, 'Versión de hoja'):
            calculate({'cell': 1, 'source': '1', 'state': {**empty_state(), 'version': 2}})
        self.assertEqual(self.run_cas('pi/2'), sp.pi/2)

    def test_quartic_preview_keeps_exact_roots_and_shows_accurate_decimals(self):
        import numpy as np

        source='solve(x^4+444.3*x^3+2467000*x^2+526200000*x+1.403e12,x)'
        answer=calculate({'source':source,'cell':1})
        state=answer['state']
        exact=restore(state['results']['1'])
        self.assertIsInstance(exact,sp.FiniteSet)
        self.assertEqual(len(exact),4)
        self.assertFalse(exact.has(sp.Float))
        self.assertEqual(answer['result_status'],'exact')
        self.assertEqual(answer['text'],str(exact))
        preview=answer['presentation']
        self.assertEqual((preview['kind'],preview['total'],preview['digits']),('numeric-set',4,12))
        approximate=[complex(row.replace('−','-').replace(' ','').replace('i','j')) for row in preview['rows']]
        coefficients=np.array([1,444.3,2467000,526200000,1.403e12])
        np.testing.assert_allclose(sorted(approximate,key=lambda z:(z.real,z.imag)),
                                   np.sort_complex(np.roots(coefficients)),rtol=5e-12)
        for root in approximate:
            self.assertLess(abs(np.polyval(coefficients,root))/np.polyval(abs(coefficients),abs(root)),5e-12)
        followup=calculate({'source':'approx(r1, 16)','state':state,'cell':2})
        self.assertEqual(followup['state']['results']['1'],state['results']['1'])
        self.assertEqual(len(restore(followup['state']['results']['2'])),4)
        simple=calculate({'source':'solve(x^2=2,x)','cell':1})
        self.assertEqual(simple['presentation']['kind'],'scalar')
    def test_angular_fourier_round_trip_preserves_units_and_support(self):
        from signallab_pc.symbolic import T,W
        self.assertEqual(self.run_cas('fourier_transform(3*exp(-2*t)*Step(t),t,w)'), 3/(2+sp.I*W))
        self.assertEqual(self.state['result_contexts']['1']['frequency_units'], 'rad/s')
        self.assertEqual(self.run_cas('inverse_fourier_transform(r1,w,t)'), 3*sp.exp(-2*T)*sp.Heaviside(T))
        self.assertEqual(self.run_cas('inverse_fourier_transform(3/(2-i*w),w,t)'), 3*sp.exp(2*T)*sp.Heaviside(-T))
        self.assertEqual(self.state['result_contexts']['2']['coordinate_variable'], 't')
        self.assertNotIn('frequency_units', self.state['result_contexts']['2'])

    def test_fourier_periodic_reference_recovers_the_signal_and_its_edges(self):
        from signallab_pc.symbolic import T
        self.run_cas('fourier_transform(PulseTrain(t,2,1),t,w)')
        signal = self.run_cas('inverse_fourier_transform(r1,w,t)')
        self.assertEqual([signal.subs(T, t) for t in (0, sp.Rational(1,2), 1, sp.Rational(3,2), 2)],
                         [sp.Rational(1,2), 1, sp.Rational(1,2), 0, sp.Rational(1,2)])
        self.run_cas('2*r1')
        self.assertNotIn('periodic_fourier_pair', self.state['result_contexts']['3'])

    def test_fourier_periodic_provenance_survives_a_stored_result(self):
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload,saved_answer
        from signallab_pc.symbolic import T
        answer = calculate({'source':'fourier_transform(PulseTrain(t,2,1),t,w)','cell':1})
        record = {'cas_answer':saved_answer(answer,answer['state'],1)}
        self.state = import_result({'cell':1,'payload':payload(record)})['state']
        self.cell = 1
        result = self.run_cas('inverse_fourier_transform(r1,w,t)')
        self.assertEqual(result.subs(T,1),sp.Rational(1,2))
        self.assertEqual(result.subs(T,sp.Rational(5,2)),1)

    def test_dtft_preserves_removable_samples_before_integer_simplification(self):
        from signallab_pc.symbolic import W
        for support in ('', ',1,5'):
            with self.subTest(support=support):
                result = self.run_cas(f'dtft(sin(pi*(n-4))/(pi*(n-4)),n,w{support})')
                self.assertEqual(result, sp.exp(-4*sp.I*W))
        ideal = self.run_cas('dtft(sin(0.3*pi*(n-4))/(pi*(n-4)),n,w)')
        self.assertEqual(ideal.subs(W, sp.pi/2), 0)
        self.assertEqual(ideal.subs(W, 0), 1)
        edge = 3*sp.pi/10
        self.assertEqual(sp.simplify(ideal.subs(W,edge)-sp.exp(-4*sp.I*edge)/2), 0)

    def test_dtft_round_trip_keeps_the_axis_and_impulse_shift(self):
        from signallab_pc.symbolic import N,W
        self.assertEqual(self.run_cas('dtft(1,n,w,-1,1)'), 1+2*sp.cos(W))
        self.assertEqual(self.state['result_contexts']['1']['frequency_units'], 'rad/muestra')
        self.assertEqual(self.run_cas('inverse_dtft(dtft(Dirac(n-3),n,w),w,n)'), sp.KroneckerDelta(N,3))
        self.assertEqual(self.state['result_contexts']['2']['coordinate_variable'], 'n')
        with self.assertRaisesRegex(ValueError, 'rad/s'):
            self.run_cas('inverse_fourier_transform(r1,w,t)')

    def test_fourier_rejects_partial_domains_invalid_support_and_poles(self):
        for expression, error in (
            ('inverse_fourier_transform(Piecewise((1,w>0)),w,t)', 'intervalo de la inversa'),
            ('dtft(1,n,w,3,2)', 'límites enteros ordenados'),
            ('dtft(1/(n-1),n,w,-1,1)', 'polo'),
            ('dtft(Piecewise((1,n<0),(2,n>0)),n,w)', 'extensión finita'),
            ('fourier_transform(1/t,t,w)', 'polo'),
            ('inverse_fourier_transform(1/w,w,t)', 'eje imaginario'),
        ):
            with self.subTest(expression=expression), self.assertRaisesRegex(ValueError, error):
                self.run_cas(expression)
        self.assertIsNone(self.state['ans'])
        self.run_cas('assume(t>0)')
        with self.assertRaisesRegex(ValueError, 'restringe la coordenada'):
            self.run_cas('fourier_transform(exp(-t),t,w)')

    def test_fourier_special_function_result_survives_sheet_serialization(self):
        import math
        from scipy.integrate import quad
        from signallab_pc.symbolic import W
        spectrum = self.run_cas('fourier_transform(exp(-t^4),t,w)')
        self.assertTrue(spectrum.has(sp.meijerg))
        self.assertEqual(self.run_cas('r1'), spectrum)
        expected = 2*quad(lambda t: math.exp(-t**4)*math.cos(t), 0, math.inf)[0]
        self.assertAlmostEqual(complex(spectrum.subs(W,1).evalf(17)).real, expected, places=12)

    def test_continuous_fourier_series_keeps_the_exact_coefficient_and_phase(self):
        from signallab_pc.series_algebra import K
        from signallab_pc.symbolic import T
        coeff=self.run_cas('fourier_coefficient(PulseTrain(t,2,1)+1,t,k)')
        self.assertEqual([sp.simplify(coeff.subs(K,k)) for k in (-1,0,1,2)],
                         [sp.I/sp.pi,sp.Rational(3,2),-sp.I/sp.pi,0])
        self.assertEqual(self.run_cas('subst(r1,k,0)'),sp.Rational(3,2))
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.run_cas('subst(r1,k,1/2)')
        signal=self.run_cas('fourier_series(PulseTrain(t,2,1)+1,t,1)')
        self.assertEqual(signal,sp.Rational(3,2)+2*sp.sin(sp.pi*T)/sp.pi)

    def test_continuous_series_counts_the_left_boundary_impulse_once(self):
        result=self.run_cas('fourier_coefficient(ImpulseTrain(t,2),t,k)')
        self.assertEqual(result,sp.Rational(1,2))
        phase=self.run_cas('fourier_coefficient(Dirac(t-1/2)+Dirac(t-5/2),t,1,2,1/2)')
        self.assertEqual(phase,-sp.I/2)
        for expression,error in (
            ('fourier_coefficient(exp(-t),t,k)','Indicá T'),
            ('fourier_coefficient(i/t,t,k,2,-1)','polo no integrable'),
            ('fourier_coefficient(1/sin(pi*t),t,k,1)','polo no integrable'),
            ('fourier_coefficient(Piecewise((1,t<1)),t,k,2)','período completo'),
        ):
            with self.subTest(expression=expression),self.assertRaisesRegex(ValueError,error):
                self.run_cas(expression)

    def test_integrable_singularity_recovers_the_missing_dc_coefficient(self):
        import math
        from scipy.integrate import quad
        from signallab_pc.series_algebra import K
        coefficient=self.run_cas('fourier_coefficient(t^(-1/2),t,k,1)')
        self.assertEqual(coefficient.subs(K,0),2)
        numeric=complex(coefficient.subs(K,1).evalf(17))
        expected=complex(quad(lambda u:2*math.cos(math.tau*u*u),0,1)[0],
                         quad(lambda u:-2*math.sin(math.tau*u*u),0,1)[0])
        self.assertLess(abs(expected-numeric),1e-12)

    def test_discrete_series_has_distinct_normalization_and_recovers_one_period(self):
        from cmath import exp
        from math import tau
        from numpy.testing import assert_allclose
        start=-2**60+3
        values=[1+1j,2,-3]
        result=self.run_cas(f'dfs([1+i,2,-3],{start})')
        expected=[sum(v*exp(-1j*tau*((k*(start+i))%3)/3) for i,v in enumerate(values))/3
                  for k in range(3)]
        assert_allclose([complex(v) for v in result[:,1]],expected,atol=2e-14)
        self.assertEqual(list(result[:,0]),[0,1,2])
        result=self.run_cas('idfs(r1)')
        self.assertEqual(list(result[:,0]),list(range(start,start+3)))
        assert_allclose([complex(v) for v in result[:,1]],values,atol=2e-14)
        with self.assertRaisesRegex(ValueError,'bins de una DFT'):
            self.run_cas('idft(r1)')

    def test_cancelled_dtft_keeps_the_previous_result(self):
        from threading import Event
        from signallab_pc.jobs import OperationCancelled,bind,clear,observe
        self.run_cas('7')
        stop = Event()
        bind(stop,None)
        try:
            with observe(lambda _:stop.set()),self.assertRaises(OperationCancelled):
                self.run_cas('dtft(n,n,w,-80,80)')
        finally:
            clear()
        self.assertEqual(self.state['ans'],1)
        self.assertEqual(self.run_cas('ans+1'),8)

    def test_z_of_finite_support_has_the_exact_laurent_expression(self):
        from signallab_pc.symbolic import N,Z
        self.assertEqual(self.run_cas('z_transform(Dirac(n-3)+2*Dirac(n+1),n,z,-1,2)'),2*Z)
        result=self.run_cas('z_transform(sin(pi*(n-4))/(pi*(n-4)),n,z)')
        self.assertEqual(result,Z**(-4))
        self.assertEqual(self.run_cas('inverse_z_transform(r2,z,n)'),sp.KroneckerDelta(N,4))
        self.assertEqual(self.run_cas('inverse_z_transform(1-18/z,z,n)'),sp.KroneckerDelta(N,0)-18*sp.KroneckerDelta(N,1))

    def test_rational_z_inverse_requires_a_roc_and_chooses_the_correct_tail(self):
        from signallab_pc.symbolic import N
        with self.assertRaisesRegex(ValueError,'cuarto argumento'):
            self.run_cas('inverse_z_transform(-18/(z+1),z,n)')
        right=self.run_cas('inverse_z_transform(-18/(z+1),z,n,right)')
        left=self.run_cas('inverse_z_transform(-18/(z+1),z,n,left)')
        self.assertEqual([right.subs(N,k) for k in (-2,-1,0,1,2)],[0,0,0,-18,18])
        self.assertEqual([left.subs(N,k) for k in (-2,-1,0,1,2)],[-18,18,-18,0,0])
        with self.assertRaisesRegex(ValueError,'radio coincide'):
            self.run_cas('inverse_z_transform(-18/(z+1),z,n,1)')

    def test_bilateral_z_preserves_both_roc_edges_and_the_inverse_after_reimport(self):
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload,saved_answer
        from signallab_pc.result_expressions import check_cas_destination
        from signallab_pc.symbolic import N,Z
        answer=calculate({'source':'z_transform((1/2)^n*Step(n)-2^n*Step(-n-1),n,z)','cell':1})
        value=restore(answer['state']['results']['1'])
        self.assertEqual(sp.cancel(value-(Z/(Z-sp.Rational(1,2))+Z/(Z-2))),0)
        condition=restore(answer['domain_condition'])
        self.assertEqual([condition.subs(Z,k) for k in (sp.Rational(1,2),sp.I,2)], [sp.false,sp.true,sp.false])
        self.assertEqual(answer['system_context']['roc'],{'mode':'radius','radius':1.25})
        check_cas_destination(answer,'inverse')
        record={'cas_answer':saved_answer(answer,answer['state'],1)}
        self.state=import_result({'cell':1,'payload':payload(record)})['state']
        self.cell=1
        self.run_cas('factor(r1)')
        result=self.run_cas('inverse_z_transform(r2,z,n)')
        self.assertEqual([result.subs(N,k) for k in (-2,-1,0,1,2)],[-sp.Rational(1,4),-sp.Rational(1,2),1,sp.Rational(1,2),sp.Rational(1,4)])
        with self.assertRaisesRegex(ValueError,'ROC elegida'):
            self.run_cas('inverse_z_transform(r2,z,n,3)')

    def test_z_boundary_spectrum_is_available_without_an_open_roc(self):
        with self.assertRaisesRegex(ValueError,'Podés consultar el espectro con dtft'):
            self.run_cas('z_transform(sin(0.3*pi*(n-4))/(pi*(n-4)),n,z)')
        self.assertIsNone(self.state['ans'])
        conditioned=self.run_cas('z_transform((1/2)^n*Step(n),n,z)')
        self.assertTrue(conditioned.is_rational_function())
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.run_cas('subst(r2,z,1/4)')

    def test_z_inverse_respects_holes_on_either_side_of_the_annulus(self):
        from signallab_pc.symbolic import N

        for factor, side, opposite in (('z-3','left','right'),('z-1/2','right','left'),
                                       ('z^2+3','left','right')):
            expression = f'({factor})/({factor})/(z-1)'
            signal = self.run_cas(f'inverse_z_transform({expression},z,n,{side})')
            expected = [0,0,1,1] if side=='right' else [-1,-1,0,0]
            self.assertEqual([signal.subs(N,n) for n in (-1,0,1,2)], expected)
            with self.assertRaisesRegex(ValueError,'restricciones adicionales'):
                self.run_cas(f'inverse_z_transform({expression},z,n,{opposite})')
        for radius in ('0', '-1', 'i', 'oo', 'a'):
            with self.subTest(radius=radius),self.assertRaisesRegex(ValueError,'radio real'):
                self.run_cas(f'inverse_z_transform(1/(z-1),z,n,{radius})')

    def test_z_inverse_retains_parameter_assumptions_and_degenerate_coefficients(self):
        from signallab_pc.symbolic import N
        self.run_cas('assume(a>0)')
        self.run_cas('z_transform(a^n*Step(n),n,z)')
        result=self.run_cas('inverse_z_transform(r2,z,n)')
        a=sp.Symbol('a',positive=True)
        self.assertEqual(result.subs(N,2),a**2)
        self.assertEqual(result.subs(N,-2),0)
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.run_cas('subst(r3,a,-1)')
        self.run_cas('inverse_z_transform(1/(z^2+(a+1)*z+a),z,n,right)')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.run_cas('subst(r5,a,1)')
        repeated=self.run_cas('inverse_z_transform(1/(z+1)^2,z,n,right)')
        self.assertEqual([repeated.subs(N,k) for k in (1,2,3)],[0,1,-2])

    def test_finite_fourier_commands_preserve_grid_and_phase(self):
        from cmath import exp
        from math import tau
        from numpy.testing import assert_allclose
        origin=-2**60+3
        source=[1+1j,2,-3]
        for length in (2,5,6):
            with self.subTest(length=length):
                spectrum=self.run_cas(f'dft([1+i,2,-3],{length},{origin})')
                bins=list(range(-(length//2),length-length//2))
                self.assertEqual(list(spectrum[:,0]),bins)
                expected=[sum(x*exp(-1j*tau*(k*(origin+offset)%length)/length)
                              for offset,x in enumerate(source[:length])) for k in bins]
                assert_allclose([complex(x) for x in spectrum[:,1]],expected,atol=2e-14)
                recovered=self.run_cas('idft(ans)')
                self.assertEqual(list(recovered[:,0]),list(range(origin,origin+length)))
                assert_allclose([complex(x) for x in recovered[:,1]],(source+[0]*length)[:length],atol=2e-14)

    def test_sample_record_handoff_preserves_clock_through_save_and_reimport(self):
        from numpy.testing import assert_allclose
        from signallab_pc.cas_dft import export_record
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload,saved_answer
        from signallab_pc.model import Signal
        from signallab_pc.project import decode
        source=Signal([2-1j,3,-1],-4,units='índice',metadata={
            'sample_rate_hz':16.,'time_start_s':-.25,'amplitude_units':'V',
        })
        imported=import_result({'cell':1,'payload':payload(source)})
        transformed=calculate({'cell':2,'source':'dft(r1)','state':imported['state']})
        self.assertEqual(transformed['result_status'],'approximate')
        saved=saved_answer(transformed,transformed['state'],2)
        imported=import_result({'cell':1,'payload':payload({'cas_answer':saved})})
        recovered=calculate({'cell':2,'source':'idft(r1)','state':imported['state']})
        model=export_record(saved_answer(recovered,recovered['state'],2))
        result=decode(model['type'],model['data'])
        assert_allclose(result.values,source.values,atol=2e-14)
        self.assertEqual((result.origin,result.units),(source.origin,source.units))
        for name in ('sample_rate_hz','time_start_s','amplitude_units'):
            self.assertEqual(result.metadata[name],source.metadata[name])

    def test_experimental_iq_keeps_calibration_and_restart_through_cas_fourier_commands(self):
        from numpy.testing import assert_allclose
        from signallab_pc.cas_dft import export_record
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload, saved_answer
        from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
        from signallab_pc.operations import dft, idft
        from signallab_pc.project import decode

        context = ExperimentalContext(ExperimentalClock(32.,-3,1.25,'recorded'), center_hz=100e6,
                                      bandwidth_hz=8., gain_db=12., calibrated_watts_per_unit2=.25,
                                      index_basis='observed')
        source = SampleBlock([1-2j,-1j,2+.5j], -3, context, 'restart', None).to_signal()
        imported = import_result({'cell':1, 'payload':payload(source)})
        transformed = calculate({'cell':2, 'source':'dft(r1)', 'state':imported['state']})
        saved = saved_answer(transformed, transformed['state'], 2)
        imported = import_result({'cell':1, 'payload':payload({'cas_answer':saved})})
        recovered = calculate({'cell':2, 'source':'idft(r1)', 'state':imported['state']})
        model = export_record(saved_answer(recovered, recovered['state'], 2))
        result = SampleBlock.from_signal(decode(model['type'], model['data']))
        assert_allclose(result.values, source.values, atol=2e-15)
        self.assertEqual(result.context, context)
        self.assertEqual((result.discontinuity,result.lost_before), ('restart',None))

        shortened = idft(dft(source, 2))
        block = SampleBlock.from_signal(shortened)
        assert_allclose(block.values, source.values[:2], atol=2e-15)
        self.assertEqual(block.first_index, 0)
        self.assertEqual(block.context.clock.time_at(0), 1.25)
        self.assertEqual(block.context.calibrated_watts_per_unit2, .25)
        padded = idft(dft(source, 4))
        assert_allclose(padded.values, [*source.values,0], atol=2e-15)
        self.assertNotIn('experimental', padded.metadata)
        spectrum = dft(source)
        coefficients = spectrum.values.copy()
        coefficients[1] += .5j
        edited = idft(spectrum.copy_with(values=coefficients))
        self.assertNotIn('experimental', edited.metadata)
        relabeled = idft(spectrum.copy_with(origin=1))
        self.assertNotIn('experimental', relabeled.metadata)

    def test_finite_fourier_rejects_wrong_signal_roles_and_edited_axes(self):
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload
        from signallab_pc.model import Signal
        self.run_cas('dft([4])')
        with self.assertRaisesRegex(ValueError,'secuencia temporal'):
            self.run_cas('dft(r1)')
        with self.assertRaisesRegex(ValueError,'tabla cambió'):
            self.run_cas('idft(2*r1)')
        with self.assertRaisesRegex(ValueError,'entero positivo'):
            self.run_cas('dft([1],0)')
        with self.assertRaisesRegex(ValueError,'64 bits'):
            self.run_cas('dft([1],1,10^25)')
        imported=import_result({'cell':6,'state':self.state,'payload':payload(Signal([1,2,3],-2))})
        self.state,self.cell=imported['state'],6
        with self.assertRaisesRegex(ValueError,'bins de una DFT'):
            self.run_cas('idft(r6)')
        result=self.run_cas('idft([1,1,1,1])')
        self.assertEqual([complex(x) for x in result[:,1]],[1,0,0,0])

    def test_unchanged_cas_sample_record_preserves_its_periodic_definition(self):
        from signallab_pc.cas_dft import export_record
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload, saved_answer
        from signallab_pc.model import Signal
        from signallab_pc.project import decode
        from numpy.testing import assert_array_equal

        definition = 'Repeat(2*n+1,n,3,-1)'
        source = Signal([1, 3], -3, units='índice', expression=definition,
                        metadata={'periodic_definition': definition, 'sample_rate_hz': 8.,
                                  'time_start_s': .125, 'source_conditions': ['N=3 muestras']})
        imported = import_result({'cell':1, 'payload':payload(source)})
        copied = calculate({'cell':2, 'source':'r1', 'state':imported['state']})
        record = export_record(saved_answer(copied, copied['state'], 2))
        signal = decode(record['type'], record['data'])
        assert_array_equal(signal.values, source.values)
        assert_array_equal(signal.axis, source.axis)
        self.assertEqual(signal.full_definition, definition)
        self.assertEqual(signal.metadata, source.metadata)
        modified = calculate({'cell':3, 'source':'2*r1', 'state':copied['state']})
        self.assertNotIn('sample_record', modified)

    def test_temporal_export_respects_open_discrete_and_restricted_continuous_domains(self):
        from signallab_pc.result_expressions import check_cas_destination

        for coordinate, assumption, destination in (
                ('n', 'assume(n>3/2)', 'discrete'),
                ('t', 'assume(t>3/2)', 'continuous')):
            with self.subTest(coordinate=coordinate):
                context = calculate({'cell':1, 'source':assumption})['state']
                result = calculate({'cell':2, 'source':coordinate+'+2', 'state':context})
                if coordinate == 'n':
                    self.assertEqual(check_cas_destination(result,destination), 2)
                else:
                    with self.assertRaisesRegex(ValueError, 'condiciones de validez'):
                        check_cas_destination(result,destination)

    def test_calculus_and_serialized_pending_result(self):
        x=sp.Symbol('x');self.assertEqual(self.run_cas('diff(sin(x),x)'),sp.cos(x))
        self.assertEqual(self.run_cas('integrate(x^2,x,0,1)'),sp.Rational(1,3));self.assertEqual(self.run_cas('limit(sin(x)/x,x,0)'),1)
        self.assertEqual(self.run_cas('sum(n,n,1,10)'),55)
        pending=self.run_cas('integrate(f(x),x)');self.assertTrue(pending.has(sp.Integral));self.assertEqual(self.run_cas('ans'),pending)

    def test_products_and_series_distinguish_complete_values_from_truncated_expansions(self):
        from signallab_pc.cas_result_status import reusable_expression

        x=sp.Symbol('x')
        self.assertEqual(self.run_cas('prod(n+1,n,0,4)'),120)
        result=calculate({'source':'series(exp(x),x,0,5)','state':self.state,'cell':self.cell+1})
        series=restore(result['state']['results'][str(self.cell+1)])
        self.assertEqual(series.removeO(),1+x+x**2/2+x**3/6+x**4/24)
        self.assertEqual(series.getO(),sp.O(x**5))
        self.assertEqual(result['result_status'],'asymptotic')
        self.assertIsNone(reusable_expression(result))
        historical={**result,'result_status':'exact','encoded_value':result['state']['results'][str(self.cell+1)]}
        self.assertIsNone(reusable_expression(historical))
        exact=calculate({'source':'series(x^2,x,0,5)','state':self.state,'cell':self.cell+1})
        self.assertEqual(exact['result_status'],'exact')
    def test_equations_sets_and_systems(self):
        self.assertEqual(self.run_cas('solve(x^2=1,x)'),sp.FiniteSet(-1,1));self.assertEqual(self.run_cas('solve_real(x^2+1,x)'),sp.EmptySet)
        self.assertEqual(self.run_cas('solve([x+y=3,x-y=1],[x,y])'),sp.FiniteSet((2,1)))
        interval=self.run_cas('solve_real(x>1,x)');self.assertEqual(self.run_cas('ans'),interval)
        self.assertEqual(self.run_cas('solve(sin(x)=0,x)'),self.run_cas('ans'))

    def test_exact_interval_search_checks_closed_endpoints_and_the_original_domain(self):
        self.assertEqual(self.run_cas('solve_in(sin(x),x,0,2*pi)'), sp.FiniteSet(0, sp.pi, 2*sp.pi))
        self.assertEqual(self.run_cas('solve_in((x-1)^2/(x-1),x,0,2)'), sp.EmptySet)
        self.run_cas('assume(x>1)')
        self.assertEqual(self.run_cas('solve_in(x^2=1,x,0,2)'), sp.EmptySet)
        self.assertIsInstance(self.run_cas('solve_in(cos(t)=t,t,0,1)'), sp.ConditionSet)
        with self.assertRaisesRegex(ValueError, 'extremos reales finitos'):
            self.run_cas('solve_in(t,t,2,0)')

    def test_polynomial_root_multiplicities_reconstruct_the_monic_polynomial(self):
        z = sp.Symbol('z')
        roots = self.run_cas('poly_roots((z^2+1)^2*(z-sqrt(2))^3,z)')
        self.assertEqual(roots, {sp.I: 2, -sp.I: 2, sp.sqrt(2): 3})
        reconstructed = sp.expand(sp.prod((z-root)**power for root, power in roots.items()))
        self.assertEqual(reconstructed, sp.expand((z*z+1)**2*(z-sp.sqrt(2))**3))
        self.assertEqual(self.run_cas('poly_roots((pi*z-1)^2,z)'), {1/sp.pi: 2})
        self.assertEqual(self.run_cas('poly_roots((z-1)^2/(z-1),z)'), {})
        with self.assertRaisesRegex(ValueError, 'infinitas raíces'):
            self.run_cas('poly_roots(0,z)')
        with self.assertRaisesRegex(ValueError, 'debe ser un polinomio'):
            self.run_cas('poly_roots(sin(z),z)')
    def test_polynomial_coefficients_preserve_positions_and_symbolic_division_domain(self):
        x,a,b=sp.symbols('x a b')
        self.assertEqual(self.run_cas('coeffs((x-1)^4,x)'),[1,-4,6,-4,1])
        self.assertEqual(self.run_cas('coeffs(x^3+2*x-3,x)'),[1,0,2,-3])
        self.assertEqual(self.run_cas('coeffs(0,x)'),[0])
        self.assertEqual(self.run_cas('coeff(x^2,x,3)'),0)
        self.assertEqual(self.run_cas('coeff((x+1)*(a*x+b),x,1)'),a+b)
        self.assertEqual(self.run_cas('collect((x+1)*(a*x+b),x)'),a*x**2+(a+b)*x+b)
        quotient,remainder=self.run_cas('poly_div(x^2,a*x+1,x)')
        cell=self.cell
        self.assertEqual(sp.cancel((a*x+1)*quotient+remainder-x**2),0)
        self.assertEqual(restore(self.state['result_contexts'][str(cell)]['domain_condition']),sp.Ne(a,0))
        self.assertEqual(self.run_cas(f'subst(r{cell}[1],a,2)'),sp.Rational(1,4))
        for invalid in (f'subst(r{cell}[0],a,0)','coeff(sin(x),x,1)','coeff(x^2,x,-1)',
                        'poly_div(x,0,x)','coeffs(x^1000000000000,x)'):
            with self.subTest(source=invalid),self.assertRaises((ValueError,MemoryError)):
                self.run_cas(invalid)
        self.assertEqual(self.run_cas('div(x^2,a*x+1,x)'),(quotient,remainder))
        self.assertEqual(restore(self.state['result_contexts'][str(self.cell)]['domain_condition']),sp.Ne(a,0))
        self.assertEqual(self.run_cas('rem(x^2,a*x+1,x)'),remainder)
        self.assertEqual(restore(self.state['result_contexts'][str(self.cell)]['domain_condition']),sp.Ne(a,0))
        self.assertEqual(self.run_cas('div(x^2,x+1)'),(x-1,sp.S.One))
        self.assertEqual(self.run_cas('div(x^2,a*x+1)'),(0,x**2))

    def test_complex_forms_reconstruct_with_principal_phase_and_preserve_zero_definition(self):
        self.assertEqual(self.run_cas('rectangular(exp(i*pi/4))'),sp.sqrt(2)/2+sp.I*sp.sqrt(2)/2)
        for source,expected in (('-1-i',-3*sp.pi/4),('-1+i',3*sp.pi/4),('-2',sp.pi),('2*i',sp.pi/2)):
            with self.subTest(value=source):
                modulus,phase=self.run_cas('polar('+source+')')
                cell=self.cell
                self.assertEqual(phase,expected)
                self.assertEqual(self.run_cas(f'simplify(from_polar(r{cell}[0],r{cell}[1])-({source}))'),0)
                self.assertEqual(modulus,sp.Abs(self.run_cas(source)))
        self.assertEqual(self.run_cas('from_polar(2,pi/6)'),sp.sqrt(3)+sp.I)
        self.assertEqual(self.run_cas('polar(0)'),[0,sp.nan])
        cell=self.cell
        self.assertEqual(self.run_cas(f'from_polar(r{cell}[0],r{cell}[1])'),0)
        self.assertEqual(self.run_cas('exponential(0)'),0)
        for invalid in ('from_polar(-2,0)','from_polar(2,i)','polar(oo)','rectangular([1,2])'):
            with self.subTest(source=invalid),self.assertRaises(ValueError):
                self.run_cas(invalid)
        value=self.run_cas('from_polar(a,b)')
        cell=self.cell
        self.assertEqual(sp.simplify(value.subs({sp.Symbol('a'):2,sp.Symbol('b'):sp.pi/6})),sp.sqrt(3)+sp.I)
        with self.assertRaises(ValueError):self.run_cas(f'subst(r{cell},{{a:-2,b:0}})')
        result=calculate({'source':'exponential(1+i)','state':self.state,'cell':self.cell+1})
        self.assertIn('exp(',result['text'])
        self.assertIn('e^{',result['presentation']['latex'])
        self.assertEqual(restore(result['state']['results'][str(self.cell+1)]),1+sp.I)

    def test_basic_algebra_and_complex_commands_leave_the_original_domain_intact(self):
        x=sp.Symbol('x')
        self.assertEqual(self.run_cas('expand((x+2)*(x-3))'),x*x-x-6)
        self.assertEqual(self.run_cas('factor(x^2-x-6)'),(x+2)*(x-3))
        self.assertEqual(self.run_cas('together(1/x+2/x^2)'),(x+2)/x**2)
        self.assertEqual(self.run_cas('apart(1/(x*(x+1)),x)'),1/x-1/(x+1))
        for command in ('cancel','simplify'):
            self.assertEqual(self.run_cas(f'{command}((x^2-1)/(x-1))'),x+1)
            cell=self.cell
            self.assertEqual(restore(self.state['result_contexts'][str(cell)]['domain_condition']),sp.Ne(x-1,0))
            with self.assertRaises(ValueError):self.run_cas(f'subst(r{cell},x,1)')
        for source,expected in (('abs(3-4*i)',5),('re(3-4*i)',3),('im(3-4*i)',-4),
                                ('conj(3-4*i)',3+4*sp.I),('arg(-1-i)',-3*sp.pi/4)):
            self.assertEqual(self.run_cas(source),expected)
        self.assertEqual(self.run_cas('simplify(exp2trig(2*exp(i*x))-(2*cos(x)+2*i*sin(x)))'),0)
        self.assertEqual(self.run_cas('simplify(trig2exp(sin(x))-(exp(i*x)-exp(-i*x))/(2*i))'),0)

    def test_matrices_and_nested_outputs(self):
        matrix=self.run_cas('A:=matrix([[1,2],[3,4]])');self.assertEqual(matrix,sp.Matrix([[1,2],[3,4]]))
        self.assertEqual(self.run_cas('det(A)'),-2);self.assertEqual(self.run_cas('A[0,1]'),2)
        self.assertEqual(self.run_cas('inv(A)*A'),sp.eye(2));self.assertEqual(self.run_cas('rref(A)'),(sp.eye(2),(0,1)))
    def test_substitution_approximation_and_atomic_failure(self):
        self.assertEqual(self.run_cas('subst(x+y,{x:1,y:2})'),3);self.assertIsInstance(self.run_cas('N(pi,30)'),sp.Float)
        self.assertEqual(self.run_cas('subst(x^2,x=3)'),9)
        before=str(self.state)
        for source in ('a:=__import__(x)','open(x).read()','[x for x in [1]]','x:=x+1','1+2\n3+4'):
            with self.assertRaises((ValueError,TypeError)):calculate({'source':source,'cell':99,'state':self.state})
            self.assertEqual(str(self.state),before)
    def test_numerical_root_and_large_exact_integer(self):
        self.assertAlmostEqual(float(self.run_cas('nsolve(cos(x)-x,x,1)')),0.7390851332151607)
        self.assertEqual(self.run_cas('factorial(2000)'),sp.factorial(2000))
        self.assertEqual(self.run_cas('1e400'),10**400);self.assertEqual(self.run_cas('1e-400'),sp.Rational(1,10**400))
        self.assertEqual(self.run_cas('3e400j'),3*10**400*sp.I)

    def test_numeric_roots_accept_exact_seeds_and_reject_non_numeric_seeds(self):
        real_root = self.run_cas('nsolve(cos(x)=x,pi/4)')
        self.assertAlmostEqual(float(real_root), 0.7390851332151607)
        complex_root = self.run_cas('nsolve(z^2+1=0,z,i*pi/4)')
        self.assertAlmostEqual(complex(complex_root), 1j)
        system = self.run_cas('nsolve([x+y=3,x-y=1],[x,y],[sqrt(2),pi/4])')
        self.assertEqual([float(value) for value in system], [2.0, 1.0])
        prior = self.state
        for seed in ('oo', 'a', 'sin(a)'):
            with self.subTest(seed=seed), self.assertRaisesRegex(ValueError, 'número finito'):
                self.run_cas(f'nsolve(x^2=2,x,{seed})')
            self.assertIs(self.state, prior)
    def test_approximating_containers_keeps_structure_and_values(self):
        result=self.run_cas('approx({x:1/3},20)');self.assertIsInstance(result,dict);self.assertAlmostEqual(float(result[sp.Symbol('x')]),1/3)
        result=self.run_cas('approx([1/3,[2/3]],20)');self.assertIsInstance(result[1],list);self.assertAlmostEqual(float(result[1][0]),2/3)
        result=self.run_cas('approx(solve(x^2-2,x),20)');self.assertIsInstance(result,sp.FiniteSet);self.assertEqual(len(result),2)

    def test_multivariate_calculus_matrix_solve_and_characteristic_polynomial(self):
        x,y,s=sp.symbols('x y s')
        self.assertEqual(self.run_cas('gradient(x^2*y+sin(y),[x,y])'),sp.Matrix([2*x*y,x*x+sp.cos(y)]))
        self.assertEqual(self.run_cas('hessian(x^2*y+sin(y),[x,y])'),sp.Matrix([[2*y,2*x],[2*x,-sp.sin(y)]]))
        self.assertEqual(self.run_cas('jacobian([x*y,x+y^2],[y,x])'),sp.Matrix([[x,y],[2*y,1]]))
        self.assertEqual(self.run_cas('charpoly(matrix([[1,x],[2,3]]),s)'),s**2-4*s+3-2*x)
        self.assertEqual(self.run_cas('linear_solve(matrix([[1,2],[3,4]]),[5,11])'),sp.FiniteSet((1,2)))
        self.assertEqual(self.run_cas('linear_solve(matrix([[1],[2]]),[1,1])'),sp.EmptySet)
        with self.assertRaisesRegex(ValueError,'parámetros libres'):
            self.run_cas('linear_solve(matrix([[x]]),[1])')

    def test_matrix_results_keep_domains_and_compare_only_where_defined(self):
        self.assertEqual(self.run_cas('compare((x^2-1)/(x-1),x+1)'),sp.true)
        guard=restore(self.state['result_contexts']['1']['domain_condition'])
        self.assertEqual(guard.subs(sp.Symbol('x'),1),sp.false)
        self.assertEqual(guard.subs(sp.Symbol('x'),2),sp.true)
        for source in ('inv(matrix([[x]]))','matrix([[x]])^(-2)','rank(matrix([[x]]))',
                       'rref(matrix([[x]]))','nullspace(matrix([[x]]))'):
            with self.subTest(source=source):
                self.run_cas(source)
                self.assertEqual(restore(self.state['result_contexts'][str(self.cell)]['domain_condition']),sp.Ne(sp.Symbol('x'),0))
                with self.assertRaisesRegex(ValueError,'fuera del dominio'):
                    calculate({'source':f'subst(r{self.cell},x,0)','cell':99,'state':self.state})

    def test_classification_comes_from_results_and_preserves_numeric_origin(self):
        inputs=(('1/3','exact'),('approx(pi,40)','approximate'),('exact(r2)','approximate'),
                ('simplify(x/x)','conditioned'),('integral(sin(x),x)','unevaluated'),('integrate(f(x),x)','pending'),
                ('limit(1/x,x,0,right)','extended'),('[1,nan]','undefined'))
        for cell,(source,status) in enumerate(inputs,1):
            with self.subTest(source=source):
                answer=calculate({'source':source,'cell':cell,'state':self.state})
                self.assertEqual(answer['result_status'],status)
                self.state=answer['state']
        self.assertTrue(self.state['result_contexts']['3']['numeric_origin'])


if __name__=='__main__':unittest.main()
