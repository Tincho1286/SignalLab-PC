import unittest
import numpy as np
import sympy as sp
from signallab_pc.symbolic import execute,parse,T,W
from signallab_pc.fourier import energy_density
from signallab_pc.model import Signal

class SymbolicFourierTests(unittest.TestCase):
    def test_inverse_uses_verified_periodic_and_windowed_sources_only(self):
        from signallab_pc.symbolic import T, parse

        for expression, method, instant, expected in (
                ('Mod(t,1)', 'periodic_fourier_pair', 1, sp.S.Half),
                ('cos(t)*Heaviside(t)*Heaviside(1-t)', 'periodic_source_inverse', 0, sp.S.Half)):
            with self.subTest(expression=expression):
                spectrum = self.transform(expression)
                result = execute(dict(operation='inverse_fourier_angular', expression=spectrum['result'],
                                      periodic_fourier_source=expression))
                self.assertEqual(result['method'], method)
                self.assertEqual(sp.simplify(parse(result['result']).subs(T, instant) - expected), 0)
        unrelated = execute(dict(operation='inverse_fourier_angular', expression='2*pi*Dirac(w)',
                                 periodic_fourier_source='Mod(t,1)'))
        self.assertEqual(parse(unrelated['result']), 1)

    def transform(self,expression,inverse=False):return execute(dict(operation='inverse_fourier_angular' if inverse else 'fourier_angular',expression=expression))
    def test_shifted_harmonic_windows_and_impulses_include_resonant_values(self):
        from scipy.integrate import quad
        from signallab_pc.cas_engine import restore

        expression = ('Piecewise((cos(3*t+1), (t>=-2) and (t<0)),'
                      '(2*sin(5*t), (t>=0) and (t<=1)),(0,True))'
                      '+3*DiracDelta(t+2)-DiracDelta(t-1)')
        result = self.transform(expression)
        self.assertTrue(result['evaluated'])
        exact = restore(result['cas_encoded'])
        for frequency in (-5, -3, 0, 3, 5, 1.25):
            with self.subTest(frequency=frequency):
                def kernel(t):
                    return np.exp(-1j*frequency*t)

                first = quad(lambda t: np.cos(3*t+1)*kernel(t), -2, 0, complex_func=True)[0]
                second = quad(lambda t: 2*np.sin(5*t)*kernel(t), 0, 1, complex_func=True)[0]
                expected = first + second + 3*kernel(-2) - kernel(1)
                self.assertAlmostEqual(complex(exact.subs(W, frequency)), expected, places=11)

    def test_gaussian_angular_and_inverse(self):
        direct=self.transform('exp(-t^2)');self.assertTrue(direct['evaluated']);self.assertEqual(direct['condition'],'True')
        self.assertEqual(sp.simplify(parse(direct['result'])-sp.sqrt(sp.pi)*sp.exp(-W**2/4)),0)
        inverse=self.transform(direct['result'],True)
        self.assertEqual(sp.simplify(parse(inverse['result'])-sp.exp(-T**2)),0)
    def test_two_sided_exponential(self):
        result=self.transform('exp(-abs(t))')
        self.assertEqual(sp.simplify(parse(result['result'])-2/(1+W**2)),0)
    def test_time_shift_phase(self):
        result=self.transform('exp(-(t-2)^2)')
        self.assertEqual(sp.simplify(parse(result['result'])-sp.sqrt(sp.pi)*sp.exp(-W**2/4)*sp.exp(-2*sp.I*W)),0)

    def test_narrow_trigonometric_bands_keep_area_and_phase_in_both_inverse_methods(self):
        from signallab_pc.cas_engine import restore
        from signallab_pc.symbolic import N

        indices = np.arange(-3,10)
        half_width = np.arccos(.99999999)
        tangent_start = np.arctan(20)
        tangent_mid = (tangent_start+np.pi/2)/2
        cases = (
            ('where(sin(w)>0.99999999,1,0)', '0', indices, [np.pi/2], half_width),
            ('where(cos(2*w)>0.99999999,exp(-4*i*w),0)', '-pi', indices-4, [0,np.pi], half_width/2),
            ('where(cos(-4*w+pi/3)^2>0.99999999,exp(-4*i*w),0)', '-pi', indices-4,
             np.pi/12+np.arange(8)*np.pi/4, np.arccos(np.sqrt(.99999999))/4),
            ('where(tan(w)>20,exp(-2*i*w),0)', '0', indices-2,
             [tangent_mid,tangent_mid+np.pi], (np.pi/2-tangent_start)/2),
        )
        for expression, origin, offsets, centers, width in cases:
            with self.subTest(expression=expression):
                request = dict(expression=expression,period_origin=origin)
                exact = execute(dict(request,operation='inverse_dtft_expression'))
                self.assertTrue(exact['evaluated'], exact['result'])
                formula = restore(exact['cas_encoded'])
                algebraic = np.array([complex(formula.subs(N,int(n)).evalf(25)) for n in indices])
                computed = execute(dict(request,operation='fourier_numerical',
                                        transform='inverse_dtft_expression',grid=['-3',str(len(indices))]))
                samples = np.array([complex(*pair) for pair in computed['samples']])
                expected = (width/np.pi)*np.sinc(width*offsets/np.pi)
                expected = expected*np.exp(1j*np.outer(offsets,centers)).sum(axis=1)
                np.testing.assert_allclose(algebraic,expected,rtol=1e-8,atol=1e-13)
                np.testing.assert_allclose(samples,algebraic,rtol=0,atol=2e-12)
                self.assertEqual((computed['origin'],computed['step']),(-3,1))
                self.assertEqual(exact['frequency_units'],'rad/muestra')

    def test_trigonometric_cuts_respect_the_quadrature_subdivision_budget(self):
        from signallab_pc.resources import ResourceLimitError

        with self.assertRaisesRegex(ResourceLimitError,'cruces trigonométricos'):
            execute(dict(operation='fourier_numerical', transform='inverse_dtft_expression',
                         grid=['0','2'], expression='where(sin(10000*w)>0.99999999,1,0)'))

    def test_band_interior_remains_visible_when_threshold_rounds_to_the_carrier_peak(self):
        import mpmath

        threshold = '0.999999999999999999'
        self.assertEqual(float(threshold), 1.)
        context = mpmath.mp.clone()
        context.dps = 50
        width = float(context.acos(context.mpf(threshold)))
        expected = width/np.pi
        discrete = execute(dict(operation='fourier_numerical',transform='inverse_dtft_expression',
                                grid=['0','2'],expression=f'where(cos(w)>{threshold},1,0)'))
        continuous = execute(dict(operation='continuous_series_numerical',start='-1/2',period='1',
                                  harmonics='1',expression=f'where(cos(2*pi*t)>{threshold},1,0)'))
        measurements = execute(dict(operation='signal_measures_numerical',domain='continuous',mode='interval',
                                    lower='-pi',upper='pi',expression=f'where(cos(t)>{threshold},1,0)'))
        np.testing.assert_allclose([complex(*pair) for pair in discrete['samples']], expected, rtol=1e-12, atol=0.)
        np.testing.assert_allclose([complex(*pair) for pair in continuous['samples']], expected, rtol=1e-12, atol=0.)
        np.testing.assert_allclose(measurements['energy'],2*width,rtol=1e-12,atol=0.)
        np.testing.assert_allclose(measurements['mean_square'],expected,rtol=1e-12,atol=0.)

    def test_unilateral_laplace_of_shifted_pulse_uses_a_complete_cycle(self):
        from signallab_pc.symbolic import S
        result=execute(dict(operation='laplace',interpretation='unilateral',expression='PulseTrain(t+1/4,1,1/2)'))
        self.assertTrue(result['evaluated']);self.assertEqual(result['convergence_abscissa'],'0')
        expected=(1-sp.exp(-S/4)+sp.exp(-3*S/4)-sp.exp(-S))/(S*(1-sp.exp(-S)))
        self.assertEqual(sp.simplify(parse(result['result'])-expected),0)
    def test_gated_periodic_transforms_respect_the_actual_support(self):
        from signallab_pc.symbolic import S,Z
        clipped='(Step(t-1)-Step(t-6))*PulseTrain(t,3,2)'
        for mode in ('unilateral','bilateral'):
            with self.subTest(mode=mode):
                r=execute(dict(operation='laplace',interpretation=mode,expression=clipped))
                self.assertTrue(r['evaluated'])
                self.assertEqual(r.get('roc_lower',r.get('convergence_abscissa')),'-oo')
                self.assertEqual(parse(r['result']).subs(S,0),3)
        sequence='Step(n-3)*PulseTrain(n,5,2)'
        r=execute(dict(operation='z_expression',expression=sequence,lower='-oo',upper='oo'))
        self.assertTrue(r['evaluated'])
        self.assertEqual(sp.cancel(parse(r['branches'][0]['expression'])-(Z**-5+Z**-6)/(1-Z**-5)),0)

    def test_mixed_periodic_components_add_coincident_lines_and_preserve_jump_limits(self):
        from signallab_pc.impulse_pairs import distribution_parts
        from signallab_pc.symbolic import S

        expression = 'PulseTrain(t,2,1)+cos(pi*t)'
        result = self.transform(expression)
        self.assertTrue(result['evaluated'])
        ordinary, lines = distribution_parts(parse(result['result']), W, -2*sp.pi, 2*sp.pi)
        self.assertEqual(ordinary, 0)
        # The pulse contributes (1 - exp(-i*k*pi))/(i*k), and the
        # cosine contributes pi at each of the two fundamental lines.
        self.assertEqual(dict(lines), {-sp.pi: sp.pi+2*sp.I, 0: sp.pi, sp.pi: sp.pi-2*sp.I})
        inverse = execute(dict(operation='inverse_fourier_angular', expression=result['result'],
                               periodic_fourier_source=expression))
        waveform = parse(inverse['result'])
        self.assertEqual([sp.simplify(waveform.subs(T, t)) for t in (0, sp.S.Half, 1, 2)],
                         [sp.Rational(3, 2), 1, -sp.S.Half, sp.Rational(3, 2)])
        laplace = execute(dict(operation='laplace', interpretation='unilateral', expression=expression))
        self.assertEqual(laplace['convergence_abscissa'], '0')
        expected = 1/(S*(1+sp.exp(-S))) + S/(S**2+sp.pi**2)
        self.assertEqual(sp.simplify(parse(laplace['result'])-expected), 0)

    def test_causal_ramp_is_not_a_zero_tail_and_shifted_cycle_preserves_phase(self):
        from signallab_pc.periodic_fourier import has_nonzero_periodic_tail
        from signallab_pc.symbolic import S

        expression = 'Step(t-3)*Repeat(t-1,t,2)'
        self.assertTrue(has_nonzero_periodic_tail(parse(expression), T))
        self.assertFalse(has_nonzero_periodic_tail(parse('(Step(t)-Step(t-4))*Repeat(t-1,t,2)'), T))
        result = execute(dict(operation='laplace', interpretation='unilateral', expression=expression))
        self.assertEqual(result['convergence_abscissa'], '0')
        # From t=3 the first two half cycles are u and u-2, u=t-3.
        weight = (1-sp.exp(-2*S))/S**2 - 2*sp.exp(-S)/S
        expected = sp.exp(-3*S)*weight/(1-sp.exp(-2*S))
        self.assertEqual(sp.simplify(parse(result['result'])-expected), 0)

    def test_periodic_poles_are_rejected_before_the_generic_transform(self):
        for expression in ('Repeat(1/t,t,2)', 'Repeat(1/(t-1),t,2)', 'Repeat(1/(t-2),t,2)'):
            with self.subTest(expression=expression), self.assertRaisesRegex(ValueError, 'polo no integrable'):
                self.transform(expression)
        # The pole outside the repeated interval has no effect on the cycle.
        from signallab_pc.periodic_fourier import periodic_integral
        regular = periodic_integral(parse('Repeat(1/t,t,2,1)'), T, sp.S.One, sp.Integer(3))
        self.assertEqual(sp.simplify(regular), sp.log(3))

    def test_bilateral_laplace_of_multiple_continuous_cycles(self):
        from signallab_pc.impulse_pairs import distribution_parts
        from signallab_pc.symbolic import S

        trains = 'PulseTrain(t,1,1/4)+PulseTrain(t,sqrt(2),1/2)'
        req = dict(operation='laplace', interpretation='bilateral')
        full = execute(dict(req, expression=trains))
        self.assertTrue(full['convergence_empty'])
        spectrum = parse(full['boundary_fourier'])
        ordinary, lines = distribution_parts(spectrum, W, -2*sp.pi, 2*sp.pi)
        self.assertEqual(ordinary, 0)
        self.assertEqual(sp.simplify(dict(lines)[0] - sp.pi*(1 + sp.sqrt(2))/2), 0)

        causal = execute(dict(req, expression=f'Step(t)*({trains})'))
        self.assertTrue(causal['evaluated'])
        self.assertEqual((causal['roc_lower'], causal['roc_upper']), ('0', 'oo'))
        expected = (1-sp.exp(-S/4))/(S*(1-sp.exp(-S))) + (1-sp.exp(-S/2))/(S*(1-sp.exp(-S*sp.sqrt(2))))
        self.assertEqual(sp.simplify(parse(causal['result']) - expected), 0)

    def test_gated_impulse_trains_use_impulse_positions_and_their_actual_roc(self):
        from signallab_pc.continuous_expression import sample_continuous
        from signallab_pc.distributions import dirac_terms
        from signallab_pc.periodic_signals import PVCot
        from signallab_pc.symbolic import S

        right='Step(t-1/2)*ImpulseTrain(t,1)'
        left='Step(1/2-t)*ImpulseTrain(t,1)'
        finite='(Step(t-1/2)-Step(t-5/2))*ImpulseTrain(t,1)'
        canceled='Step(t-1/2)*ImpulseTrain(t,1)-Step(t-5/2)*(ImpulseTrain(t,2)+ImpulseTrain(t-1,2))'
        cases=((right,'0','oo',1/(sp.exp(S)-1)), (left,'-oo','0',1/(1-sp.exp(S))),
               (finite,'-oo','oo',sp.exp(-S)+sp.exp(-2*S)), (canceled,'-oo','oo',sp.exp(-S)+sp.exp(-2*S)))
        for source,lower,upper,expected in cases:
            with self.subTest(source=source):
                result=execute(dict(operation='laplace',interpretation='bilateral',expression=source))
                self.assertTrue(result['evaluated'])
                self.assertEqual((result['roc_lower'],result['roc_upper']),(lower,upper))
                actual=parse(result['result'])
                for point in (sp.Rational(1,2),sp.S(2)) if lower=='0' else (-sp.S.Half,-sp.S(2)) if upper=='0' else (sp.S.Zero,sp.S.Half):
                    self.assertEqual(sp.simplify((actual-expected).subs(S,point)),0)

        for source in ('ImpulseTrain(t-1/3,2)',right,left):
            with self.subTest(inverse=source):
                direct=self.transform(source)
                self.assertTrue(direct['evaluated'])
                if source in (right,left):
                    self.assertTrue(parse(direct['result']).has(PVCot))
                inverse=self.transform(direct['result'],True)
                self.assertTrue(inverse['evaluated'])
                actual=dirac_terms(sample_continuous(inverse['result'],-3,.25,25))
                expected=dirac_terms(sample_continuous(source,-3,.25,25))
                np.testing.assert_allclose(actual,expected,atol=2e-14)

        combined='ImpulseTrain(t,1)+ImpulseTrain(t-1/3,2)'
        result=execute(dict(operation='laplace',interpretation='bilateral',expression=combined))
        self.assertTrue(result['convergence_empty'])
        self.assertEqual(parse(result['boundary_fourier']),parse(self.transform(combined)['result']))

        with self.assertRaisesRegex(ValueError,'coincide con un impulso'):
            self.transform('Step(t)*ImpulseTrain(t,1)')

    def test_laplace_impulse_trains_round_trip_on_the_selected_roc(self):
        from signallab_pc.continuous_expression import sample_continuous
        from signallab_pc.distributions import dirac_terms

        finite = '(Step(t-1/2)-Step(t-5/2))*ImpulseTrain(t,1)'
        direct = execute(dict(operation='laplace',interpretation='bilateral',expression=finite))
        cases = (
            ('1/(exp(s)-1)','unilateral','right','0',[(1,1),(2,1),(3,1),(4,1)]),
            ('1/(exp(s)-1)','bilateral','line','-1/2',[(-2,-1),(-1,-1),(0,-1)]),
            (direct['result'],'bilateral','line','0',[(1,1),(2,1)]),
            ('(1-exp(-1000000*s))/(1-exp(-s))','bilateral','left','0',[(0,1),(1,1),(2,1),(3,1),(4,1)]),
        )
        for expression,interpretation,roc,sigma,expected in cases:
            with self.subTest(expression=expression,roc=roc):
                inverse = execute(dict(operation='inverse_laplace',expression=expression,
                                       interpretation=interpretation,laplace_roc=roc,sigma=sigma))
                self.assertTrue(inverse['evaluated'])
                self.assertEqual(list(dirac_terms(sample_continuous(inverse['result'],-2,.25,25))),expected)

        req = dict(operation='inverse_laplace',interpretation='bilateral',laplace_roc='line',sigma='0')
        with self.assertRaisesRegex(ValueError,r'Re\(s\) = 0'):
            execute(dict(req,expression='1/(exp(s)-1)'))
        with self.assertRaisesRegex(ValueError,'inversa bilateral admite'):
            execute(dict(req,expression='Piecewise((999,Eq(exp(-s),1)),((1-exp(-2*s))/(1-exp(-s)),True))'))

    def test_exponentially_weighted_impulse_trains_follow_their_actual_convergence(self):
        from signallab_pc.continuous_expression import sample_continuous
        from signallab_pc.distributions import dirac_terms
        from signallab_pc.symbolic import S

        right = 'exp(-t)*Step(t-1/2)*ImpulseTrain(t,1)'
        left = 'exp(2*t)*Step(1/2-t)*ImpulseTrain(t,1)'
        combination = right+'+'+left
        direct = dict(operation='laplace',interpretation='bilateral')
        result = execute(dict(direct,expression=combination))
        self.assertTrue(result['evaluated'])
        self.assertEqual((result['roc_lower'],result['roc_upper']),('-1','2'))
        answer = 1/(sp.exp(S+1)-1)+1/(1-sp.exp(S-2))
        self.assertEqual(sp.simplify(parse(result['result'])-answer),0)
        spectrum = self.transform(combination)
        self.assertTrue(spectrum['evaluated'])
        self.assertFalse(spectrum.get('distribution',False))
        self.assertEqual(sp.simplify(parse(spectrum['result'])-answer.subs(S,sp.I*W)),0)

        inverse = dict(operation='inverse_laplace',interpretation='bilateral',laplace_roc='line')
        expected = [(k,float(np.exp(2*k if k<=0 else -k))) for k in range(-2,5)]
        for result in (execute(dict(inverse,expression=result['result'],sigma='0')),
                       self.transform(spectrum['result'],True)):
            self.assertTrue(result['evaluated'])
            actual = dirac_terms(sample_continuous(result['result'],-2,.25,25))
            np.testing.assert_allclose(actual,expected,atol=2e-14)
        for bound in ('-1','2'):
            with self.assertRaisesRegex(ValueError,'pasa por los polos'):
                execute(dict(inverse,expression=str(answer),sigma=bound))
        with self.assertRaisesRegex(ValueError,'crece exponencialmente'):
            self.transform(right.replace('exp(-t)','exp(t)'))

        edge = 'Step(t-1/2)*ImpulseTrain(t,1)-Step(t-5/2)*(ImpulseTrain(t,2)+ImpulseTrain(t-1,2))'
        for canceled in (f'exp(t)*({edge})+{right}',
                         f'(1-exp(2*pi*i*t))*Step(t-1/2)*ImpulseTrain(t,1)+{right}'):
            with self.subTest(canceled=canceled):
                transformed = execute(dict(direct,expression=canceled))
                self.assertTrue(transformed['evaluated'])
                self.assertEqual(transformed['roc_lower'],'-1')
                numerical = dirac_terms(sample_continuous(canceled,-2,.25,25))
                restored = execute(dict(inverse,expression=transformed['result'],sigma='0'))
                np.testing.assert_allclose(dirac_terms(sample_continuous(restored['result'],-2,.25,25)),
                                           numerical,atol=2e-14)

    def test_inverse_of_a_copied_periodic_spectrum_has_no_provenance(self):
        forward=self.transform('PulseTrain(t-1/4,1,1/4)')
        inverse=self.transform(forward['result'],True)
        self.assertTrue(inverse['evaluated'])
        waveform=parse(inverse['result'])
        grid=[-sp.Rational(3,4),0,sp.Rational(1,4),sp.Rational(3,8),sp.Rational(1,2),sp.Rational(11,8)]
        self.assertEqual([sp.simplify(waveform.subs(T,point)) for point in grid],
                         [sp.S.Half,0,sp.S.Half,1,sp.S.Half,1])
    def test_a_finite_periodic_edit_preserves_lines_and_the_ordinary_correction(self):
        from signallab_pc.impulse_pairs import distribution_parts
        from signallab_pc.symbolic import N
        waveform='(1-(Step(t)-Step(t-4)))*PulseTrain(t,4,2)'
        spectrum=self.transform(waveform)
        self.assertTrue(spectrum['evaluated'] and spectrum['distribution'])
        ordinary,lines=distribution_parts(parse(spectrum['result']),W,-sp.pi,sp.pi,right_open=True)
        self.assertEqual(sp.simplify(ordinary.subs(W,0)),-2)
        self.assertEqual(sp.simplify(dict(lines)[0]),sp.pi)
        sequence='(1-(Step(n)-Step(n-5)))*ImpulseTrain(n,5)'
        req=dict(expression=sequence,lower='-oo',upper='oo')
        d=execute(dict(operation='dtft_expression',**req));z=execute(dict(operation='z_expression',**req))
        self.assertTrue(d['distribution'] and z['boundary_distribution'])
        self.assertEqual(d['result'],z['boundary_dtft'])
        inverse=execute(dict(operation='inverse_dtft_expression',expression=d['result']))
        x=parse(inverse['result'])
        self.assertTrue(inverse['evaluated'])
        for k in range(-6,7):self.assertEqual(sp.simplify(x.subs(N,k)),int(k%5==0 and k!=0))
    def test_fourier_of_a_window_and_a_periodic_tail(self):
        from signallab_pc.periodic_signals import PVCot
        clipped=self.transform('(Step(t-1)-Step(t-6))*PulseTrain(t,3,2)')
        self.assertTrue(clipped['evaluated']);self.assertEqual(sp.simplify(parse(clipped['result']).subs(W,0)),3)
        tail=self.transform('Step(t-1)*PulseTrain(t-1,4,2)')
        self.assertTrue(tail['evaluated'] and tail['distribution']);self.assertTrue(parse(tail['result']).has(PVCot))
        restored=self.transform(tail['result'],True)
        x=parse(restored['result'])
        self.assertTrue(restored['evaluated'])
        self.assertEqual([sp.simplify(x.subs(T,k)) for k in (0,1,2,3,4,5,6)], [0,sp.S.Half,1,sp.S.Half,0,sp.S.Half,1])

    def test_generalized_dtft_roundtrip_for_both_half_axes(self):
        from signallab_pc.periodic_signals import PVCot
        from signallab_pc.symbolic import N
        source='PulseTrain(n-1,4,2)'
        waveform=parse(source)
        for lo,hi,present in [('2','oo',lambda n:n>=2),('-oo','-1',lambda n:n<0)]:
            with self.subTest(lo=lo,hi=hi):
                response=execute(dict(operation='dtft_expression',expression=source,lower=lo,upper=hi))
                self.assertTrue(response['evaluated'] and response['distribution'])
                self.assertTrue(parse(response['result']).has(PVCot))
                inverse=execute(dict(operation='inverse_dtft_expression',expression=response['result']))
                self.assertTrue(inverse['evaluated'])
                recovered=parse(inverse['result'])
                for n in range(-7,9):
                    self.assertEqual(sp.simplify(recovered.subs(N,n)),sp.simplify(waveform.subs(N,n)) if present(n) else 0)
    def test_an_excluded_frequency_cannot_drop_an_impulse_train_line(self):
        request=dict(operation='inverse_fourier_angular',expression='2*pi*ImpulseTrain(w,2*pi)',input_frequency_condition='Ne(w,0)')
        with self.assertRaisesRegex(ValueError,'no está definida'):
            execute(request)
        request['input_frequency_condition']='Ne(w,pi)'
        result=execute(request)
        self.assertTrue(result['evaluated']);self.assertEqual(parse(result['result']),parse('ImpulseTrain(t,1)'))
    def test_complex_grid_and_constant(self):
        result=execute(dict(operation='expression_grid',variable='w',expression='exp(-i*w)',start=0,stop=1,count=5))
        values=np.array([complex(*v) for v in result['samples']]);np.testing.assert_allclose(values,np.exp(-1j*np.linspace(0,1,5)))
        result=execute(dict(operation='expression_grid',variable='t',expression='2',start=0,stop=1,count=3));self.assertEqual(result['samples'],[[2.,0.]]*3)
    def test_no_distribution_or_singular_grid(self):
        for expression in ['dirac(t)','a*t']:
            with self.assertRaises(ValueError):execute(dict(operation='expression_grid',variable='t',expression=expression,start=0,stop=1,count=5))
        with self.assertRaisesRegex(ValueError,'polo'):execute(dict(operation='expression_grid',variable='t',expression='1/t',start=0,stop=1,count=5))
    def test_output_variable_collision(self):
        with self.assertRaises(ValueError):self.transform('cos(w*t)')
        with self.assertRaises(ValueError):self.transform('exp(-t*w^2)',True)
    def test_dtft_finite_matches_definition(self):
        result=execute(dict(operation='dtft_expression',expression='1+i*n',lower='-2',upper='3'))
        self.assertTrue(result['evaluated'])
        expression=parse(result['result'])
        for omega in [0,.3,np.pi]:
            expected=sum((1+1j*n)*np.exp(-1j*omega*n) for n in range(-2,4))
            self.assertAlmostEqual(abs(complex(expression.subs(W,omega).evalf())-expected),0,places=11)
    def test_dtft_geometric_infinite(self):
        result=execute(dict(operation='dtft_expression',expression='(1/2)^n',lower='0',upper='oo'))
        self.assertTrue(result['evaluated'])
        self.assertEqual(sp.simplify(parse(result['result'])-1/(1-sp.exp(-sp.I*W)/2)),0)
        self.assertEqual(result['frequency_units'],'rad/muestra')
    def test_dtft_left_sided_and_divergent(self):
        result=execute(dict(operation='dtft_expression',expression='2^n',lower='-oo',upper='0'))
        self.assertTrue(result['evaluated'])
        self.assertEqual(sp.simplify(parse(result['result'])-1/(1-sp.exp(sp.I*W)/2)),0)
        divergent=execute(dict(operation='dtft_expression',expression='2^n',lower='0',upper='oo'))
        self.assertFalse(divergent['evaluated'])
    def test_dtft_invalid_limits(self):
        with self.assertRaises(ValueError):execute(dict(operation='dtft_expression',expression='n',lower='1/2',upper='5'))
    def test_spectral_density_rejects_temporal_samples(self):
        with self.assertRaises(ValueError):energy_density(Signal([1,2],0,.1,'s','x','continuous',metadata={'operation':'fourier_expression_samples'}))
        result=energy_density(Signal([1,2],0,.1,'rad/s','X','frequency',metadata={'operation':'fourier_expression_samples'}))
        np.testing.assert_array_equal(result.values,[1,4])

if __name__=='__main__':unittest.main()
