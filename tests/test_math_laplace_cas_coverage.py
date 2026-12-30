"""Independent Laplace integrals and worksheet domain contracts."""
import cmath
import math
import sys
import unittest

from scipy.integrate import quad
from scipy.linalg import expm
import sympy as sp

from signallab_pc.cas_engine import calculate, empty_state, restore
from signallab_pc.symbolic import S, T, W, execute, parse


def integrate_oracle(function, frequency, lower=0, upper=math.inf):
    def weighted(t):
        return function(t)*cmath.exp(-frequency*t)

    real = quad(lambda t: weighted(t).real, lower, upper, epsabs=1e-11)[0]
    imag = quad(lambda t: weighted(t).imag, lower, upper, epsabs=1e-11)[0]
    return complex(real, imag)


class RationalTimeLaplaceContracts(unittest.TestCase):
    def test_exponential_translation_of_wrapped_waveform_preserves_both_tails(self):
        for expression, lower, upper, offset in (
                ('Mod(t,2)*exp(-abs(t))', '-1', '1', 0),
                ('(1+Mod(t,2))*exp(-abs(t))', '-1', '1', 1),
                ('Step(t)*Mod(t,2)*exp(-t)', '-1', 'oo', 0)):
            with self.subTest(expression=expression):
                result = execute(dict(operation='laplace', interpretation='bilateral', expression=expression))
                self.assertTrue(result['evaluated'])
                self.assertEqual((result['roc_lower'], result['roc_upper']), (lower, upper))
                transform = restore(result['cas_encoded'])
                for frequency in (0, .25+.5j, -.25-.3j):
                    # Independent quadrature over a single period on each half-axis.
                    right = integrate_oracle(lambda t: t+offset, 1+frequency, upper=2)
                    expected = right/(1-cmath.exp(-2*(1+frequency)))
                    if upper == '1':
                        left = integrate_oracle(lambda t: 2-t+offset, 1-frequency, upper=2)
                        expected += left/(1-cmath.exp(-2*(1-frequency)))
                    self.assertAlmostEqual(complex(transform.subs(S, frequency)), expected, places=11)
        unilateral = execute(dict(operation='laplace', expression='Mod(t,2)*exp(-t)'))
        self.assertEqual(unilateral['convergence_abscissa'], '-1')
        self.assertTrue(unilateral['evaluated'])
        for expression in ('Mod(t,2)+exp(-abs(t))', 'Mod(t,2)*exp(-t)'):
            result = execute(dict(operation='laplace', interpretation='bilateral', expression=expression))
            self.assertTrue(result['convergence_empty'])
            self.assertFalse(result['evaluated'])

    def test_pending_laplace_integral_does_not_claim_an_entire_plane(self):
        request = dict(operation='laplace', expression='Mod(t,2)*cos(t)')
        result = execute(dict(request, interpretation='bilateral'))
        self.assertFalse(result['evaluated'])
        self.assertEqual(result['roc'], 'No determinada')
        self.assertIsNone(result['inverse_laplace_hint'])
        self.assertEqual(execute(request)['convergence_abscissa'], 'No determinada')

    def test_bilateral_train_and_regular_tail_intersect_their_convergence_strips(self):
        source = 'ImpulseTrain(t,1)*exp(-abs(t)) + exp(-t/2)*Step(t)'
        result = execute(dict(operation='laplace', interpretation='bilateral', expression=source))
        self.assertEqual((result['roc_lower'], result['roc_upper']), ('-1/2', '1'))
        transform = restore(result['cas_encoded'])
        for frequency in (0, .25+.5j, -.25-.3j):
            expected = sum(cmath.exp(-abs(k)-frequency*k) for k in range(-160, 161))
            expected += 1/(frequency+.5)
            self.assertAlmostEqual(complex(transform.subs(S, frequency)), expected, places=11)

    def test_bilateral_support_and_shifted_components_retain_parameter_conditions(self):
        direct = dict(operation='laplace', interpretation='bilateral')
        with self.assertRaisesRegex(ValueError, 'parámetros'):
            execute(dict(direct, expression='Piecewise((1,t<a),(0,True))'))
        empty = execute(dict(direct, expression='Step(t)*exp(2*t)+Step(-t)*exp(-2*t)'))
        self.assertTrue(empty['convergence_empty'])
        self.assertNotIn('boundary_fourier', empty)
        inverse = execute(dict(operation='inverse_laplace', interpretation='bilateral',
                               expression='exp(-s)/(s+a)+1/(s+1)', laplace_roc='right'))
        self.assertEqual(inverse['method'], 'shifted_rational_sum')
        self.assertEqual(restore(inverse['cas_domain_condition']), sp.true)
        value = restore(inverse['cas_encoded'])
        a = next(symbol for symbol in value.free_symbols if symbol.name == 'a')
        for time in (-1, .5, 2):
            expected = (math.exp(-time) if time > 0 else 0) + (math.exp(-2*(time-1)) if time > 1 else 0)
            self.assertAlmostEqual(float(value.subs({a: 2, T: time})), expected)

    def test_bilateral_strips_keep_the_inversion_line_and_reject_undetermined_support(self):
        from signallab_pc.symbolic import execute

        result = execute(dict(operation='laplace', interpretation='bilateral',
                              expression='exp(2*t)*Heaviside(-t)+exp(-t)*Heaviside(t)'))
        self.assertEqual(result['inverse_laplace_hint'],
                         dict(interpretation='bilateral', laplace_roc='line', sigma='1/2'))
        with self.assertRaisesRegex(ValueError, 'soporte real'):
            execute(dict(operation='laplace', interpretation='bilateral',
                         expression='Piecewise((1,sin(t)>0),(0,True))'))
        with self.assertRaisesRegex(ValueError, 'parámetros'):
            execute(dict(operation='inverse_laplace', interpretation='bilateral',
                         expression='1/(s+a)+exp(-s)/(s+1)', laplace_roc='line', sigma='0'))
        train = execute(dict(operation='laplace', interpretation='bilateral', expression='ImpulseTrain(t,1)'))
        self.assertTrue(train['boundary_distribution'])
        self.assertIn('ImpulseTrain(w, 2*pi)', train['boundary_fourier'])

    def assert_matches_integral(self, expression, function, *, options=None, lower=0,
                                upper=math.inf, frequencies=(1, .7+.9j)):
        result = execute(dict(operation='laplace', expression=expression, **(options or {})))
        self.assertTrue(result['evaluated'], result['result'])
        transform = parse(result['result'])
        for frequency in frequencies:
            with self.subTest(frequency=frequency):
                actual = complex(transform.subs(S, frequency).evalf())
                self.assertAlmostEqual(actual, integrate_oracle(function,frequency,lower,upper), places=9)
        return result

    def test_repeated_and_distinct_linear_denominators_with_polynomial_quotient(self):
        for expression, function in (
            ('1/(t+1)', lambda t: 1/(t+1)),
            ('(t+3)/(2*t+3)', lambda t: (t+3)/(2*t+3)),
            ('1/(t+2)^3', lambda t: 1/(t+2)**3),
            ('(t+2)/((t+1)^2*(t+3))', lambda t: (t+2)/((t+1)**2*(t+3))),
            ('1/(t^2+1)', lambda t: 1/(t*t+1)),
            ('1/(t+2+i)', lambda t: 1/(t+2+1j)),
        ):
            with self.subTest(expression=expression):
                result = self.assert_matches_integral(expression,function)
                self.assertEqual(result['convergence_abscissa'],'0')

    def test_exponential_shift_and_cutoff_keep_the_correct_roc(self):
        result = self.assert_matches_integral('exp(-2*t)/(t+1)',lambda t:math.exp(-2*t)/(t+1))
        self.assertEqual(result['convergence_abscissa'],'-2')
        result = self.assert_matches_integral('Step(t-2)/(t+1)',lambda t:1/(t+1),lower=2)
        self.assertEqual(result['convergence_abscissa'],'0')
        result = self.assert_matches_integral('Step(-t)/(1-t)',lambda t:1/(1-t),
                    options={'interpretation':'bilateral'},lower=-math.inf,upper=0,
                    frequencies=(-1,-.7+.9j))
        self.assertEqual((result['roc_lower'],result['roc_upper']),('-oo','0'))

    def test_real_poles_on_the_interval_do_not_produce_a_laplace_transform(self):
        for expression in ('1/t', '1/(t-1)^2', '(t+3)/((t+2)*(t-1))'):
            with self.subTest(expression=expression):
                result = execute(dict(operation='laplace',expression=expression))
                self.assertFalse(result['evaluated'])
                self.assertEqual(result['condition'],'False')

    def test_compact_signal_with_an_interior_or_endpoint_pole_has_empty_roc(self):
        for expression, pole in (('where(abs(t)<1,1/t,0)',0),
                                 ('where(abs(t-1)<1,t/(t-1),0)',1),
                                 ('where(0<t and t<2,1/t^2,0)',0)):
            for interpretation in ('unilateral','bilateral'):
                with self.subTest(expression=expression,interpretation=interpretation):
                    result = execute(dict(operation='laplace',expression=expression,interpretation=interpretation))
                    self.assertEqual(result['calculation_status']['code'],'no_convergence')
                    self.assertIn(f't = {pole}',result['scope'])
                    self.assertNotIn('cas_encoded',result)
            with self.assertRaisesRegex(ValueError,'polo no integrable'):
                execute(dict(operation='fourier_angular',expression=expression))

    def test_compact_integrable_singularity_is_exact_in_laplace_and_fourier(self):
        for center in (0,1):
            expression = f'where(abs(t-{center})<1,1/sqrt(abs(t-{center})),0)'
            laplace = execute(dict(operation='laplace',expression=expression,interpretation='bilateral'))
            fourier = execute(dict(operation='fourier_angular',expression=expression))
            for response in (laplace,fourier):
                self.assertTrue(response['evaluated'],response['result'])
            self.assertEqual((laplace['roc_lower'],laplace['roc_upper']),('-oo','oo'))
            window = restore(laplace['cas_encoded'])
            spectrum = restore(fourier['cas_encoded'])
            self.assertEqual(window.subs(S,0),4)
            self.assertEqual(spectrum.subs(W,0),4)
            for point in (1,-1,.7+.9j,1j,-.7j):
                # On each side, t = center ± u² removes the improper endpoint.
                reference = quad(lambda u: 2*(cmath.exp(-point*(center-u*u))+
                                               cmath.exp(-point*(center+u*u))),0,1,complex_func=True)[0]
                self.assertAlmostEqual(complex(window.subs(S,point)),reference,places=10)
                if point.real==0:
                    self.assertAlmostEqual(complex(spectrum.subs(W,point.imag)),reference,places=10)

    def test_canceled_poles_are_checked_after_grouping_the_same_exponential_shift(self):
        response = self.assert_matches_integral(
            'exp(-2*t)*(t+1)/(t-1)-2*exp(-2*t)/(t-1)',
            lambda t: math.exp(-2*t),
        )
        self.assertEqual(response['convergence_abscissa'],'-2')

    def test_symbolic_offsets_export_the_valid_branch_condition(self):
        symbolic = execute(dict(operation='laplace',expression='1/(t+a)'))
        a = sp.Symbol('a')
        condition = parse(symbolic['condition'])
        self.assertTrue(symbolic['evaluated'])
        self.assertIs(sp.simplify(condition.subs(a,2)),sp.true)
        self.assertIs(sp.simplify(condition.subs(a,-2)),sp.false)
        unresolved = execute(dict(operation='laplace',expression='1/(t-2+i)'))
        self.assertFalse(unresolved['evaluated'])

    def test_delayed_rational_terms_use_one_bilateral_strip(self):
        for expression in ('1/s+exp(-s)/(s-2)', '1/s+1/((s-2)*exp(s))',
                           '(s-2+s*exp(-s))/(s*(s-2))'):
            with self.subTest(expression=expression):
                result = execute(dict(operation='inverse_laplace', interpretation='bilateral',
                                      expression=expression, laplace_roc='line', sigma='1'))
                self.assertEqual(restore(result['roc_bounds_encoded']), (0,2))
                exact = restore(result['cas_encoded'])
                for t in (-2., -.125, .25, .8, 1.25, 3.):
                    expected = float(t > 0) - (math.exp(2*(t-1)) if t < 1 else 0.)
                    self.assertAlmostEqual(float(exact.subs(T,t)), expected, places=13)
        for pole in ('0','2'):
            with self.subTest(pole=pole), self.assertRaisesRegex(ValueError,'línea coincide'):
                execute(dict(operation='inverse_laplace', interpretation='bilateral',
                             expression='1/s+exp(-s)/(s-2)', laplace_roc='line', sigma=pole))

    def test_finite_shifted_windows_invert_through_removed_poles(self):
        cases = (
            ('(1-exp(-s))/s', '0', lambda t:1.),
            ('(1-(1+s)*exp(-s))/s^2', '0', lambda t:t),
            ('(1-2*exp(-s))/(s-log(2))', 'log(2)', lambda t:2.**t),
        )
        for expression, line, waveform in cases:
            for mode in ('right','left','line'):
                with self.subTest(expression=expression, mode=mode):
                    result = execute(dict(operation='inverse_laplace', interpretation='bilateral',
                                          expression=expression, laplace_roc=mode, sigma=line))
                    exact = restore(result['cas_encoded'])
                    self.assertEqual(restore(result['roc_bounds_encoded']), (-sp.oo,sp.oo))
                    for t in (-1., .125, .5, .875, 1.125, 2.):
                        self.assertAlmostEqual(float(exact.subs(T,t)),waveform(t) if 0<t<1 else 0.)

    def test_vertical_line_separates_algebraic_poles_with_close_real_parts(self):
        import numpy as np

        # Independently separate the three roots of the monic cubic. The
        # residues of 1/P(s) are 1/P'(p), with the opposite sign on the left.
        roots = np.roots([1,0,1,1])
        for sigma in ('1/3', '7/20', '-7/10'):
            with self.subTest(sigma=sigma):
                result = execute(dict(operation='inverse_laplace', interpretation='bilateral',
                                      expression='1/(s^3+s+1)', laplace_roc='line', sigma=sigma))
                exact = restore(result['cas_encoded'])
                line = float(sp.Rational(sigma))
                lower, upper = restore(result['roc_bounds_encoded'])
                self.assertAlmostEqual(float(lower),max((p.real for p in roots if p.real<line),
                                                        default=-math.inf),places=13)
                self.assertAlmostEqual(float(upper),min((p.real for p in roots if p.real>line),
                                                        default=math.inf),places=13)
                for t in (-1., -.25, .5, 2.):
                    expected = sum((1 if t>0 else -1)*cmath.exp(p*t)/(3*p*p+1)
                                   for p in roots if (p.real<line)==(t>0))
                    self.assertAlmostEqual(complex(exact.subs(T,t).evalf(30)),expected,places=12)

    def test_bilateral_rejects_invalid_axes_roc_and_nonrational_phase(self):
        direct = dict(operation='laplace', interpretation='bilateral')
        inverse = dict(operation='inverse_laplace', interpretation='bilateral',expression='1/(s+1)')
        for request, message in (
                (dict(direct, expression='w+1'),'x\\(t\\)'),
                (dict(inverse, expression='1/(t+1)'),'X\\(s\\)'),
                (dict(inverse, laplace_roc='center'),'ROC'),
                (dict(inverse, laplace_roc='line',sigma='i'),'constante real'),
                (dict(inverse, laplace_roc='line',sigma='oo'),'constante real'),
                (dict(inverse, laplace_roc='line',sigma='0',expression='1/(s+a)'),'parámetros'),
                (dict(inverse, expression='exp(-s^2)/(s+1)'),'racionales'),
                (dict(inverse, expression='exp(i*s)/(s+1)'),'racionales'),
                (dict(inverse, expression='sin(s)'),'racionales')):
            with self.subTest(request=request), self.assertRaisesRegex(ValueError,message):
                execute(request)

    def test_exact_cubic_with_pi_matches_state_space_and_z_power_series(self):
        result = execute(dict(operation='inverse_laplace', interpretation='bilateral',
                              expression='1/(s^3+pi*s+1)', laplace_roc='right'))
        self.assertTrue(result['evaluated'])
        self.assertTrue(result['display_numeric'])
        waveform = restore(result['cas_encoded'])
        matrix = [[0,1,0], [0,0,1], [-1,-math.pi,0]]
        self.assertEqual(waveform.subs(T,-1), 0)
        for t in (.125, .5, 1., 2.):
            expected = expm([[t*coefficient for coefficient in row] for row in matrix])[0,2]
            self.assertAlmostEqual(complex(waveform.subs(T,t).evalf(30)), expected, places=13)

        z_result = execute(dict(operation='z_inverse_expression', expression='1/(z^3+pi*z+1)',
                                roc='right', start='0', count='9'))
        reference = [0.,0.,0.,1.,0.,-math.pi,-1.,math.pi**2,2*math.pi]
        for values, expected in zip(z_result['numeric_samples'], reference, strict=True):
            self.assertAlmostEqual(complex(*values), expected, places=13)
        with self.assertRaisesRegex(ValueError, 'polos por métodos exactos'):
            execute(dict(operation='inverse_laplace', interpretation='bilateral',
                         expression='1/(s^5+pi*s+1)', laplace_roc='right'))


class WorksheetScopeContracts(unittest.TestCase):
    def setUp(self):
        self.addCleanup(sys.set_int_max_str_digits,sys.get_int_max_str_digits())
        self.state = empty_state()
        self.cell = 0

    def evaluate(self, source):
        self.cell += 1
        self.result = calculate(dict(source=source,state=self.state,cell=self.cell))
        self.state = self.result['state']
        return restore(self.state['results'][str(self.cell)])

    def test_pending_transforms_keep_the_integrand_and_support_after_reopening(self):
        import json
        from signallab_pc.symbolic import N,Z

        f = sp.Function('f')
        for text, expected in (
                ('fourier_transform(f(t),t,w)',sp.Integral(f(T)*sp.exp(-sp.I*T*W),(T,-sp.oo,sp.oo))),
                ('inverse_fourier_transform(f(w),w,t)',sp.Integral(f(W)*sp.exp(sp.I*T*W),(W,-sp.oo,sp.oo))/(2*sp.pi)),
                ('dtft(f(n),n,w)',sp.Sum(f(N)*sp.exp(-sp.I*N*W),(N,-sp.oo,sp.oo))),
                ('z_transform(f(n),n,z)',sp.Sum(f(N)*Z**(-N),(N,-sp.oo,sp.oo))),
                ('laplace(f(t),t,s,bilateral)',sp.Integral(f(T)*sp.exp(-S*T),(T,-sp.oo,sp.oo))),
                ('inverse_dtft(f(w),w,n)',sp.Integral(f(W)*sp.exp(sp.I*W*N),(W,-sp.pi,sp.pi))/(2*sp.pi))):
            with self.subTest(text=text):
                value = self.evaluate(text)
                self.assertEqual(self.result['result_status'],'pending')
                self.assertEqual(value,expected)
                self.state = json.loads(json.dumps(self.state))
                self.assertEqual(self.evaluate('ans'),expected)
        with self.assertRaisesRegex(ValueError,'espectro generalizado'):
            self.evaluate('laplace(cos(t),t,s,bilateral)')

    def test_sequence_domain_excludes_only_integer_poles_on_the_selected_support(self):
        from signallab_pc.symbolic import Z

        for text, expected in (
                ('dtft(1/n,n,w,1,3)',sum(sp.exp(-sp.I*k*W)/k for k in range(1,4))),
                ('z_transform(1/(2*n+1),n,z,-2,2)',sum(Z**(-k)/(2*k+1) for k in range(-2,3))),
                ('dtft((n-2)/(n-2),n,w,-1,4)',sum(sp.exp(-sp.I*k*W) for k in range(-1,5)))):
            self.assertEqual(sp.simplify(self.evaluate(text)-expected),0)
        for text, message in (('dtft(1/n,n,w,0,3)','n=0'),('dtft(1/(a*n+1),n,w,-2,2)','soporte'),
                              ('laplace(t,t,w)','laplace'),('z_transform(n,n,z,3,-1)','límites enteros')):
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,message):
                self.evaluate(text)

    def test_laplace_tuple_retains_roc_and_boolean_when_approximated(self):
        transform, abscissa, condition = self.evaluate('laplace_transform(1/(t+1),t,s)')
        self.assertEqual((abscissa,condition),(0,sp.true))
        self.assertAlmostEqual(float(transform.subs(S,1).evalf()),
                               integrate_oracle(lambda t:1/(t+1),1).real,places=13)
        result = self.evaluate('approx(laplace_transform(exp(-2*t),t,s),20)')
        self.assertEqual(float(result[1]),-2.)
        self.assertIs(result[2],sp.true)
        self.assertAlmostEqual(float(result[0].subs(S,1)),1/3)

    def test_bilateral_worksheet_pair_preserves_the_open_strip_and_support(self):
        source = 'exp(-t)*Step(t)+exp(2*t)*Step(-t)'
        transform = self.evaluate(f'laplace({source},t,s,bilateral)')
        frequency = .4+.8j
        expected = (integrate_oracle(lambda t:1,frequency-2,-math.inf,0)
                    + integrate_oracle(lambda t:1,frequency+1))
        self.assertAlmostEqual(complex(transform.subs(S,frequency)),expected,places=11)
        self.assertEqual(self.result['system_context']['roc'],{'mode':'line','sigma':0.5})
        signal = self.evaluate('inverse_laplace(r1,s,t)')
        self.assertEqual(signal,sp.exp(-T)*sp.Heaviside(T)+sp.exp(2*T)*sp.Heaviside(-T))
        for command, message in (
            ('inverse_laplace(r1,s,t,right)','no coincide'),
            ('inverse_laplace(r1,s,t,unilateral)','señal bilateral|Laplace bilateral'),
            ('inverse_laplace(r1,s,t,-1)','polo'),
            ('subst(r1,s,2)','fuera del dominio'),
        ):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError,message):
                self.evaluate(command)

    def test_unilateral_impulse_and_integrable_endpoint_use_the_same_exact_engine(self):
        self.assertEqual(self.evaluate('laplace(2*Dirac(t)+Dirac(t+1),t,s)'),2)
        self.assertNotIn('domain_condition',self.result)
        self.assertEqual(self.evaluate('inverse_laplace(r1,s,t)'),2*sp.DiracDelta(T))
        self.assertEqual(self.evaluate('laplace(1/sqrt(t),t,s)'),sp.sqrt(sp.pi)/sp.sqrt(S))
        expected = sp.Heaviside(T)/sp.sqrt(T)
        self.assertEqual(self.evaluate('inverse_laplace(r3,s,t)'),expected)
        self.assertEqual(self.evaluate('inverse_laplace(s^(-1/2),s,t)'),expected/sp.sqrt(sp.pi))
        with self.assertRaisesRegex(ValueError,'integral unilateral no converge'):
            self.evaluate('laplace(1/t,t,s)')

    def test_causal_and_anticausal_inverses_of_delay_keep_distinct_support(self):
        right = self.evaluate('inverse_laplace(exp(-2*s)/(s+1),s,t)')
        left = self.evaluate('inverse_laplace(exp(-2*s)/(s+1),s,t,left)')
        self.assertEqual(right,sp.exp(2-T)*sp.Heaviside(T-2))
        self.assertEqual(left,-sp.exp(2-T)*sp.Heaviside(2-T))
        self.assertEqual(self.evaluate('inverse_laplace(1/s,s,t,right)'),sp.Heaviside(T))

    def test_shifted_sum_domain_accepts_only_certified_denominator_exclusions(self):
        for source in ('1/s+exp(-s)/(s-2)','1/s+1/(exp(s)*(s-2))'):
            result = self.evaluate(f'inverse_laplace({source},s,t,1)')
            self.assertEqual(result, sp.Heaviside(T)-sp.exp(2*T-2)*sp.Heaviside(1-T))
        self.assertEqual(self.evaluate('inverse_laplace((1-exp(-2*s))/s,s,t,0)'),
                         sp.Heaviside(T)-sp.Heaviside(T-2))
        with self.assertRaisesRegex(ValueError, 'restricciones adicionales'):
            self.evaluate('inverse_laplace((s-3)/(s-3)*(1-exp(-2*s))/s,s,t,0)')

    def test_parametric_time_pole_is_decided_by_the_shared_laplace_engine(self):
        self.evaluate('laplace(1/(t+a),t,s)')
        self.assertEqual(self.result['result_status'],'conditioned')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(r1,{s:1,a:-2})')
        numerical = self.evaluate('subst(r1,{s:1,a:2})')
        self.assertAlmostEqual(float(numerical.evalf()),integrate_oracle(lambda t:1/(t+2),1).real,places=12)

    def test_repeated_pole_and_unresolved_formula_preserve_their_status(self):
        self.evaluate('inverse_laplace(1/((s+1)*(s+a)),s,t,right)')
        self.assertEqual(self.result['result_status'],'conditioned')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(r1,a,1)')
        self.assertEqual(self.evaluate('inverse_laplace(1/(s+1)^2,s,t,right)'),
                         T*sp.exp(-T)*sp.Heaviside(T))
        unresolved = self.evaluate('laplace(f(t),t,s)')
        self.assertIsInstance(unresolved,sp.LaplaceTransform)
        self.assertEqual(self.result['result_status'],'pending')

    def test_resolving_a_conditional_system_replaces_external_parameters_only(self):
        solutions = sp.FiniteSet(sp.Tuple(2,3))
        unresolved = self.evaluate('linsolve([(x-2)/(a-1),y-3],[x,y])')
        self.assertIsInstance(unresolved,sp.ConditionSet)
        self.assertEqual(unresolved.free_symbols,{sp.Symbol('a')})
        self.assertEqual(self.evaluate('subst(r1,a,2)'),solutions)
        self.assertEqual(self.evaluate('subst(r1,a,1)'),sp.S.EmptySet)
        self.assertEqual(self.evaluate('subst(r1,x,4)'),unresolved)
        symbolic = self.evaluate('subst(r1,a,x)')
        x = sp.Symbol('x')
        self.assertIn(x,symbolic.free_symbols)
        self.assertNotIn(x,symbolic.bound_symbols)

    def test_substitution_does_not_capture_an_integral_or_collapse_mapping_keys(self):
        capture = self.evaluate('subst(integral(x+t,(t,0,1)),x,t)')
        t = sp.Symbol('t')
        self.assertEqual(capture.doit(),t+sp.S.Half)
        result = self.evaluate('subst([[x,y],(x,y),{1:x,2:y},matrix([[x,y]])],{x:2,y:3})')
        self.assertEqual(result,[[2,3],(2,3),{1:2,2:3},sp.Matrix([[2,3]])])
        previous = self.state
        with self.assertRaisesRegex(ValueError,'claves distintas'):
            self.evaluate('subst({x:2,y:5},{x:1,y:1})')
        self.assertEqual(self.state,previous)

    def test_piecewise_roots_and_reversed_assumptions_preserve_one_sided_limits(self):
        self.assertEqual(self.evaluate('solve(piecewise((x^2,x<0),(x,True))=4,x)'),
                         sp.FiniteSet(-2,4))
        self.evaluate('assume(0 < x, x < 2)')
        self.assertEqual(self.evaluate('limit(sqrt(x^2),x,0,right)'),0)
        with self.assertRaisesRegex(ValueError,'por ese lado'):
            self.evaluate('limit(sqrt(x^2),x,0,left)')
        self.assertEqual(self.evaluate('integrate(sqrt(x^2),(x,-1,1))'),1)
        self.evaluate('purge(x)')
        self.evaluate('assume(x<0)')
        self.assertEqual(self.evaluate('solve(x^2=4,x)'),sp.FiniteSet(-2))
        for expression in ('assume(x,positive)','assume(x!=2)','assume(x=2)'):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                self.evaluate(expression)

    def test_composite_powers_exact_log_bases_and_poles_have_consistent_domains(self):
        self.assertEqual(self.evaluate('matrix([[1,1],[0,1]])^3'),sp.Matrix([[1,3],[0,1]]))
        self.assertEqual(self.evaluate('log(8,2)'),3)
        self.evaluate('x^a')
        self.assertIn('domain_condition',self.result)
        self.assertEqual(self.evaluate('subst(r3,{x:0,a:1/2})'),0)
        for expression in ('subst(r3,{x:0,a:-1/2})','tan(pi/2)','log(3,1)','atan(i)'):
            with self.subTest(expression=expression), self.assertRaisesRegex(ValueError,'fuera del dominio'):
                self.evaluate(expression)
