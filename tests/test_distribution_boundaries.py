"""Independent checks for impulse lattices, principal values and transform support."""
import unittest

import sympy as sp

from signallab_pc import gated_impulse_trains as gated, impulse_pairs as pairs
from signallab_pc.periodic_generalized import principal_projection
from signallab_pc.periodic_signals import ImpulseTrain, PVCot
from signallab_pc.symbolic import N, S, T, W, execute, parse


class DistributionBoundaries(unittest.TestCase):
    def test_polynomial_tails_diverge_but_finite_and_decaying_records_remain_valid(self):
        for source, lower, upper in (
                ('n^2', '0', 'oo'), ('n', '-oo', '0'), ('(n-3)^3', '-oo', 'oo'),
                ('where(n>=2,n^2,0)', '0', 'oo'), ('n^2+1', '0', 'oo'),
                ('n+Mod(n,3)', '0', 'oo'), ('n^2+Mod(n,5)', '-oo', '0'),
                ('n*Mod(n,3)', '0', 'oo'), ('n*Mod(n-1,5)', '-oo', '0'),
                ('exp(n/4)*Mod(n,3)', '0', 'oo'), ('2^(-n)*Mod(n,4)', '-oo', '0'),
                ('n*Mod(n,3)*Mod(n,4)', '0', 'oo')):
            with self.subTest(source=source):
                result = execute(dict(operation='dtft_expression', expression=source, lower=lower, upper=upper))
                self.assertFalse(result['evaluated'])
                self.assertEqual(result['condition'], 'False')
                self.assertEqual(result['calculation_status']['code'], 'no_convergence')
                self.assertNotIn('cas_encoded', result)
        for source, lower, upper, expected in (
                ('n^2', '-2', '2', 10), ('n^2*(1/2)^n', '0', 'oo', 6),
                ('where(n<3,n^2,0)', '0', 'oo', 5), ('n^2-n^2', '0', 'oo', 0),
                ('n+Mod(n,3)', '0', '3', 9)):
            with self.subTest(source=source):
                result = execute(dict(operation='dtft_expression', expression=source, lower=lower, upper=upper))
                self.assertTrue(result['evaluated'])
                self.assertEqual(sp.simplify(parse(result['result']).subs(W, 0)), expected)

    def test_polynomial_tones_merge_aliases_before_testing_decay(self):
        from signallab_pc.z_direct_pairs import growing_tail

        for source, lower, upper in (
                ('n*cos(n)', '0', 'oo'), ('n*sin(2*pi*n/3)', '0', 'oo'),
                ('(n+1)*cos(pi*n/2)', '-oo', '0'), ('n*exp(i*n/2)', '0', 'oo'),
                ('n*(1+(-1)^n)', '-oo', 'oo'), ('n*exp(i*pi*n/3)*Mod(n,3)', '0', 'oo')):
            with self.subTest(source=source):
                result = execute(dict(operation='dtft_expression', expression=source, lower=lower, upper=upper))
                self.assertFalse(result['evaluated'])
                self.assertEqual(result['condition'], 'False')
                self.assertEqual(result['calculation_status']['code'], 'no_convergence')
        for source in ('n*sin(pi*n)', 'n*(cos(3*pi*n)-cos(pi*n))',
                       'n*exp(-n/4)*sin(n)', 'n*exp(-n/4)*cos(n)*Mod(n,3)'):
            with self.subTest(source=source):
                self.assertFalse(growing_tail(parse(source), sp.S.Zero, sp.oo))
        self.assertTrue(growing_tail(parse('n*exp(-n/4)*sin(n)'), -sp.oo, sp.S.Zero))

    def test_residue_growth_excludes_canceled_and_decaying_subsequences(self):
        from signallab_pc.z_direct_pairs import growing_tail

        for expression in ('(1/2)^n*Mod(n,3)', 'n*Mod(n,3)-n*Mod(n,3)',
                           'Mod(n,3)', 'Mod(n,3)/(n+1)', 'n*Mod(2*n,2)'):
            with self.subTest(expression=expression):
                self.assertFalse(growing_tail(parse(expression), sp.S.Zero, sp.oo))
        self.assertFalse(growing_tail(parse('n*Mod(n,3)'), sp.S.Zero, sp.Integer(9)))
        self.assertFalse(growing_tail(parse('exp(n/4)*Mod(n,3)'), -sp.oo, sp.S.Zero))

    def test_periodized_sinc_and_triangular_pulses_preserve_dc_and_edges(self):
        from signallab_pc.periodic_comb_inverse import inverse_weighted_comb
        comb = ImpulseTrain(W,sp.pi/2)
        for weight,expected in ((sp.sin(W)/W,(1,sp.Rational(1,2),0,sp.Rational(1,2),1)),
                                (sp.sin(W)**2/W**2,(1,sp.Rational(1,2),0,sp.Rational(1,2),1))):
            pulse = inverse_weighted_comb(weight*comb,W,T)
            for point,value in enumerate(expected):
                self.assertEqual(sp.simplify(pulse.subs(T,point)*sp.pi),value)
        for value in (0,1):
            weight = sp.Piecewise((value,sp.Eq(W,0)),(sp.sin(W)/W,True))
            if value:
                self.assertEqual(inverse_weighted_comb(weight*comb,W,T).subs(T,0),1/sp.pi)
            else:
                with self.assertRaisesRegex(ValueError,'valor puntual'):
                    inverse_weighted_comb(weight*comb,W,T)
        for weight in (sp.exp(-W**2),sp.Piecewise((1,W<0),(0,True)),sp.Symbol('a')*W):
            self.assertIsNone(inverse_weighted_comb(weight*comb,W,T))

    def test_local_weights_at_nonpolynomial_gates(self):
        from signallab_pc.local_limits import local_weight
        for expr,expected in ((sp.Abs(T-1),(1,-1)),(sp.Heaviside(sp.sin(T)+2),(1,0)),
                              (sp.Piecewise((T,sp.cos(T)>0),(-T,True)),(0,1))):
            self.assertEqual(local_weight(expr,T,sp.S.Zero,1),expected)
        for expr in (sp.floor(T),sp.sign(T),sp.Abs(T)):
            with self.assertRaises(ValueError):
                local_weight(expr,T,sp.S.Zero,1)
        self.assertEqual(local_weight(sp.sin(T)/T,T,sp.S.Zero,1,removable=True),(1,0))

    def test_mixed_periodic_and_impulsive_terms_preserve_their_areas(self):
        cycle = sp.Mod(T,2)
        known,rest = pairs.fourier_pairs(cycle+sp.DiracDelta(T),T,W)
        self.assertEqual(rest,0)
        self.assertEqual(known.subs(W,0),1+2*sp.pi*ImpulseTrain(0,sp.pi))
        self.assertEqual(pairs.fourier_pairs(sp.DiracDelta(T**2-1),T,W),(0,sp.DiracDelta(T**2-1)))
        gated_cycle = sp.Heaviside(T-1)*cycle
        result,plane,condition = pairs.unilateral_laplace(gated_cycle,T,S)
        self.assertEqual((plane,condition),(0,sp.true))
        # Integral from 1 to 2, followed by the geometric sum of full periods.
        expected = sp.integrate(T*sp.exp(-T),(T,1,2)) + sp.integrate(T*sp.exp(-T),(T,0,2))/(sp.exp(2)-1)
        self.assertEqual(sp.simplify(result.subs(S,1)-expected),0)

    def test_support_intervals_do_not_round_uncertain_or_noninteger_edges(self):
        from signallab_pc.z_direct_pairs import intervals, growing_tail
        self.assertEqual(intervals(sp.Interval.open(-2,2)),[(-1,1)])
        self.assertEqual(intervals(sp.FiniteSet(0,sp.Rational(1,2),3)),[(0,0),(3,3)])
        self.assertIsNone(intervals(sp.FiniteSet(sp.Symbol('a',real=True))))
        self.assertIsNone(intervals(sp.S.Integers))
        self.assertIsNone(intervals(sp.Interval(0,sp.Symbol('a',positive=True))))
        self.assertTrue(growing_tail(N,sp.S.Zero,sp.oo))
        self.assertFalse(growing_tail(1/N**2,sp.S.One,sp.oo))
        self.assertFalse(growing_tail(N,sp.S.Zero,sp.Integer(4)))
        self.assertFalse(growing_tail(sp.sin(N**2),sp.S.Zero,sp.oo))
        self.assertTrue(growing_tail(2**N,sp.S.Zero,sp.oo))
        self.assertTrue(growing_tail(2**(-N),-sp.oo,sp.S.Zero))

    def test_dtft_of_truncated_harmonic_retains_its_exact_complex_phase(self):
        source = 'cos(pi*n/3)+i*sin(pi*n/3)'
        result = execute(dict(operation='dtft_expression',expression=source,lower='-3',upper='3'))
        self.assertTrue(result['evaluated'])
        spectrum = parse(result['result'])
        for point in (0,sp.pi/3,sp.pi/2):
            expected = sum(sp.exp(sp.I*(sp.pi/3-point)*n) for n in range(-3,4))
            self.assertAlmostEqual(abs(complex((spectrum.subs(W,point)-expected).evalf())),0,places=12)

    def test_periodic_definition_rejects_noninteger_samples_and_invalid_domains(self):
        from signallab_pc.periodic_signals import waveform_definition_key
        for source in ('Repeat(n,n,3,1/2)','Repeat(t,t,2,a)','Repeat(n,t,3)',
                       'Repeat(t,w,2)','Repeat(Dirac(t),t,2)','RepeatSamples(k,0,(1,2))',
                       'RepeatSamples(n,0,(1,2),2)','RepeatSamples(n,0,(a,2))',
                       'ImpulseTrain(1,2)','PulseTrain(n,4,1/2)'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                parse(source)
        for source,domain,expected in (
                ('Repeat(n,n,3)+a','discrete',None),
                ('ImpulseTrain(t,2)+Dirac(t-1)','continuous','full_axis_definition'),
                ('ImpulseTrain(t^2,2)','continuous','full_axis_definition'),
                ('Repeat(t,t,2)+sin(t)','continuous','full_axis_definition'),
                ('PulseTrain(t,2,1)+ImpulseTrain(t,2)','continuous','periodic_definition')):
            self.assertEqual(waveform_definition_key(source,domain),expected)

    def test_affine_cycles_with_rational_and_irrational_steps(self):
        from signallab_pc.periodic_signals import discrete_cycle, wrapped_interval, wrapped_period, weighted_lines
        signal = sp.Mod(N,sp.Rational(3,2))
        origin,samples = discrete_cycle(signal,N)
        self.assertEqual(origin,0)
        self.assertEqual(samples,[0,1,sp.Rational(1,2)])
        self.assertIsNone(wrapped_period(sp.Mod(N,sp.sqrt(2)),N))
        self.assertIsNone(wrapped_period(sp.Mod(N,sp.Symbol('a')),N))
        self.assertIsNone(wrapped_interval(signal,N,sp.S.Zero,sp.S.One))
        with self.assertRaisesRegex(ValueError,'no finita'):
            discrete_cycle(1/sp.Mod(N,3),N)
        train = ImpulseTrain(T,2)
        self.assertIsNone(weighted_lines(train, T, -sp.oo,sp.oo))
        self.assertIsNone(weighted_lines(train*ImpulseTrain(T,3),T,-1,1))
        with self.assertRaisesRegex(ValueError,'producto'):
            weighted_lines(train*sp.DiracDelta(T),T,-1,1)

    def test_unilateral_periodic_z_terms_match_their_direct_geometric_sums(self):
        from signallab_pc.symbolic import Z
        from signallab_pc.z_direct_pairs import interval, pieces
        signal = sp.Mod(N,3)
        for lo,hi,point in ((sp.S.Zero,sp.oo,2),(-sp.oo,sp.S.NegativeOne,sp.Rational(1,2))):
            result,condition,_ = interval(signal,lo,hi)
            self.assertIs(condition.subs(Z,point),sp.true)
            grid = range(60) if lo==0 else range(-60,0)
            expected = sum((n%3)*float(point)**-n for n in grid)
            self.assertAlmostEqual(float(result.subs(Z,point)),expected)
        self.assertEqual(interval(signal,-sp.oo,sp.oo),(0,sp.false,sp.false))
        self.assertIsNone(interval(sp.Mod(N,3)*sp.Symbol('a'),sp.S.Zero,sp.oo))
        self.assertIsNone(interval(1/sp.Mod(N,3),sp.S.Zero,sp.Integer(5)))
        self.assertIsNone(pieces(sp.Piecewise((1,N>1)),sp.S.Zero,sp.oo))
        self.assertEqual(interval(sp.sin(sp.pi*N),sp.S.Zero,sp.oo)[0],0)

    def test_nonconstant_comb_weights_preserve_known_and_unknown_components(self):
        from signallab_pc.periodic_comb_inverse import inverse_weighted_comb
        comb = ImpulseTrain(W,sp.pi)
        self.assertIsNone(inverse_weighted_comb(comb*ImpulseTrain(W,2),W,T))
        self.assertIsNone(inverse_weighted_comb(ImpulseTrain(W**2,2),W,T))
        self.assertIsNone(inverse_weighted_comb(W*ImpulseTrain(W,sp.Symbol('a')),W,T))
        filtered = comb*sp.Piecewise((1,abs(W)<=3*sp.pi/2),(0,True))
        result = inverse_weighted_comb(filtered,W,T)
        for point in (0,sp.Rational(1,2),1):
            self.assertEqual(sp.simplify(result.subs(T,point)-(1+2*sp.cos(sp.pi*point))/(2*sp.pi)),0)
        recovered = inverse_weighted_comb(2*sp.exp(-sp.I*W)*comb,W,T)
        self.assertEqual(recovered,2*ImpulseTrain(T-1,2)/sp.pi)

    def test_periodic_support_uses_singletons_and_skips_empty_integer_spans(self):
        from signallab_pc.periodic_support import split_periodic_support
        signal = sp.Piecewise((1,sp.Eq(N,0)),(2,N<1),(sp.Mod(N,3),True))
        parts = split_periodic_support(signal,N)
        for n in range(-6,7):
            matches = [branch.subs(N,n) for branch,lo,hi in parts if lo<=n<=hi]
            self.assertEqual(matches,[signal.subs(N,n)])

    def test_periodic_and_nonperiodic_tails_are_classified_independently(self):
        from signallab_pc.periodic_generalized import continuous_spectrum, discrete_spectrum
        from signallab_pc.symbolic import Z
        for expr in (sp.Mod(T,2), sp.Mod(T,2)*sp.exp(-T),sp.sin(T**2)*ImpulseTrain(T,2)):
            self.assertIsNone(continuous_spectrum(expr,T,W))
        piece = sp.Piecewise((sp.Mod(T,2),T<0),(sp.sin(T),T<2),(1,True))
        spectrum = continuous_spectrum(piece,T,W)
        self.assertTrue(spectrum.has(PVCot))
        self.assertTrue(spectrum.has(ImpulseTrain))
        self.assertIsNone(discrete_spectrum(sp.Mod(N,3),N,W,Z,-sp.oo,sp.oo))
        self.assertIsNone(discrete_spectrum(sp.Piecewise((1,N>0)),N,W,Z,-sp.oo,sp.oo))
        signal = sp.Piecewise((1,N<1),(sp.Mod(N,3),True))
        spectrum = discrete_spectrum(signal,N,W,Z,sp.S.Zero,sp.oo)
        self.assertTrue(spectrum.has(PVCot))
        self.assertTrue(spectrum.has(ImpulseTrain))

    def test_mixed_periodic_and_decaying_dtft_preserves_lines_and_regular_terms(self):
        for source, expected in (
                ('where(n>=0,Mod(n,3),2^n)', sp.Rational(1, 2)-sp.Rational(1, 3)),
                ('Mod(n,3)+Step(n)*2^(-n)', sp.Rational(2, 3)),
                ('Mod(n,3)+Step(-n)*2^n', sp.Rational(2, 3)),
                ('Step(n)*Mod(n,3)+Step(-n-1)*2^n', sp.Rational(1, 2)-sp.Rational(1, 3))):
            with self.subTest(source=source):
                result = execute(dict(operation='dtft_expression', expression=source, lower='-oo', upper='oo'))
                self.assertEqual(result['method'], 'periodic_abel_limit')
                spectrum = parse(result['result'])
                self.assertTrue(spectrum.has(ImpulseTrain))
                # At pi the period-three comb has no line and cot(3*pi/2)=0.
                regular = spectrum.replace(ImpulseTrain, lambda *args: sp.S.Zero)
                regular = regular.replace(PVCot, lambda arg, period: sp.cot(arg*period/2))
                self.assertEqual(sp.simplify(regular.subs(W, sp.pi)), expected)
        for source in ('where(n>=0,Mod(n,3),2^(-n))', 'where(n>=0,Mod(n,3),1/(1-n))',
                       'where(n>=0,Mod(n,3),n*2^(-n))'):
            with self.subTest(source=source):
                result = execute(dict(operation='dtft_expression', expression=source, lower='-oo', upper='oo'))
                self.assertFalse(result['evaluated'])
                self.assertEqual(result['condition'], 'False')

    def test_scalar_parser_keeps_decimal_values_and_conditions_exact(self):
        self.assertEqual(parse('sin(0.125*pi*n)').args[0],sp.pi*N/8)
        mask = parse('(n==0)|(n==2)')
        self.assertEqual([bool(mask.subs(N,k)) for k in range(4)],[True,False,True,False])
        for source in ('sin(n>0)','cos((1,2))','tan(n==0)','sin(n in (1,2))','foo(t)'):
            with self.assertRaises(ValueError):
                parse(source)
        with self.assertRaisesRegex(ValueError,'constante'):
            execute(dict(operation='system_analysis',domain='digital',a=['1','n'],b=['1']))

    def test_sifting_uses_only_real_affine_support_and_regular_weights(self):
        delta = sp.DiracDelta
        self.assertIsNone(pairs.impulse_integral(T,T,sp.S.One))
        for arg in (T**2-1,sp.I*T-1,T-sp.I):
            self.assertIsNone(pairs.affine_impulse(delta(arg,evaluate=False),T))
        for order in range(3):
            expr = (T+1)*delta(2-2*T,order)
            expected = sp.diff((T+1)*sp.exp(-S*T),T,order).subs(T,1)/2**(order+1)
            result = pairs.impulse_integral(expr,T,sp.exp(-S*T))
            self.assertEqual(sp.simplify(result-expected),0)
        _,lines = pairs.distribution_parts(delta(T)*sp.Function('g')(T),T,-1,1)
        self.assertEqual(lines,[(0,sp.Function('g')(0))])
        with self.assertRaises(ValueError):
            pairs.impulse_integral(sp.Heaviside(T)*delta(T,1),T,sp.S.One)
        with self.assertRaises(ValueError):
            pairs.impulse_integral(delta(T)/T,T,sp.S.One)
        pending = sp.Derivative(sp.Function('g')(T),T)
        self.assertIsNone(pairs.impulse_integral(delta(T)*pending,T,sp.S.One))
        with self.assertRaisesRegex(ValueError,'área finita'):
            pairs.distribution_parts(delta(T)*pending,T,-1,1)

    def test_comb_inverse_uses_delay_and_the_half_open_seam(self):
        comb = ImpulseTrain(W,sp.pi)
        kernel = sp.exp(-3*sp.I*W)
        recovered,rest = pairs.inverse_periodic_impulses(2*kernel*comb,W,N,-sp.pi,sp.pi)
        self.assertEqual(rest,0)
        for n in range(-4,6):
            self.assertEqual(sp.simplify(recovered.subs(N,n)),int((n-3)%2==0)*2/sp.pi)
        for weight in (sp.cos(W),sp.exp(-sp.I*W/2),W):
            recovered,rest = pairs.inverse_periodic_impulses(weight*comb,W,N,-sp.pi,sp.pi)
            self.assertEqual(rest,0)
            for n in (-1,0,1):
                expected = sum(weight.subs(W,w)*sp.exp(sp.I*w*n) for w in (-sp.pi,0))/(2*sp.pi)
                self.assertEqual(sp.simplify(recovered.subs(N,n)-expected),0)
        for expr in (ImpulseTrain(W**2,sp.pi),sp.DiracDelta(W**2-1),PVCot(W,sp.Rational(1,2)),
                     sp.exp(-sp.I*W/2)*PVCot(W,2)):
            self.assertEqual(pairs.inverse_periodic_impulses(expr,W,N,-sp.pi,sp.pi),(0,expr))

    def test_principal_value_excludes_only_uncancelled_poles(self):
        cot = PVCot(W,2)
        regular,poles = principal_projection(cot+2*PVCot(W-sp.pi/2,4),W,-sp.pi,sp.pi)
        self.assertEqual(poles,[-sp.pi,-sp.pi/2,0,sp.pi/2,sp.pi])
        self.assertEqual(sp.simplify(regular.subs(W,sp.pi/4)-1),0)
        _,poles = principal_projection(sp.sin(W)*cot,W,-sp.pi,sp.pi)
        self.assertFalse(poles)
        for source in (cot*PVCot(W,3),PVCot(W**2,2),cot**2,cot/W):
            with self.assertRaises(ValueError):
                principal_projection(source,W,-sp.pi,sp.pi)
        with self.assertRaisesRegex(ValueError,'ubicar'):
            principal_projection(cot,W,-sp.pi,sp.Symbol('b',real=True))
        grid = execute(dict(operation='expression_grid',variable='w',expression='PVCot(w,2)',
                            start=0,stop=float(sp.pi),start_exact='0',stop_exact='pi',count=5,
                            allow_distribution=True,allow_undefined=True))
        self.assertEqual(grid['valid'],[False,True,True,True,False])
        self.assertAlmostEqual(grid['samples'][1][0],1)

    def test_finite_and_growing_impulse_trains_have_different_convergence(self):
        train = ImpulseTrain(T,2)
        signal = train*(sp.Heaviside(T+3)-sp.Heaviside(T-3))
        spans,remainder = gated.partition_trains(signal,T)
        self.assertEqual(remainder,0)
        self.assertEqual([(span.first,span.last) for span in spans],[(-1,1)])
        value = sum(gated.spectrum(span,W) for span in spans)
        for w in (0,sp.pi/3,sp.pi):
            self.assertEqual(sp.simplify(value.subs(W,w)-1-2*sp.cos(2*w)),0)
        past = train*(sp.Heaviside(T+5)-sp.Heaviside(T+1))
        past_spans,_ = gated.partition_trains(past,T)
        self.assertEqual(gated.laplace_spans(past_spans,S,unilateral=True)[0],0)
        with self.assertRaisesRegex(ValueError,'crece exponencialmente'):
            pairs.fourier_pairs(sp.exp(T)*train,T,W)
        with self.assertRaisesRegex(ValueError,'borde temporal'):
            gated.train_spans(sp.Heaviside(T)*train,T)
        for expr in (train*ImpulseTrain(T,3),train*sp.DiracDelta(T),ImpulseTrain(T**2,2),
                     sp.sin(T**2)*train):
            self.assertIsNone(gated.train_spans(expr,T))
            self.assertEqual(gated.partition_trains(expr,T),([],expr))
        self.assertEqual(gated.partition_trains(sp.sin(T),T),([],sp.sin(T)))
        self.assertEqual(gated.partition_trains(train-ImpulseTrain(T-2,2),T),([],0))

    def test_noncommensurate_lattices_keep_their_separate_modes(self):
        train = ImpulseTrain(T,2)
        for other in (ImpulseTrain(T,sp.sqrt(2)),ImpulseTrain(T-sp.sqrt(2),2),
                      ImpulseTrain(T-1,2),ImpulseTrain(T,3)):
            spans,rest = gated.partition_trains(train-other,T)
            self.assertEqual(rest,0)
            self.assertEqual(len(spans),2)
            self.assertEqual({span.weight for span in spans},{-1,1})
        spans,rest = gated.partition_trains((1-sp.exp(sp.I*sp.pi*T))*train,T,require_roc=True)
        self.assertEqual((spans,rest),([],0))

    def test_ordinary_laplace_respects_finite_gates_and_poles(self):
        for expr,expected in ((sp.Heaviside(T-2),sp.exp(-2*S)/S),
                              (sp.Heaviside(T+2)-sp.Heaviside(T-1),(1-sp.exp(-S))/S)):
            value,plane,condition = pairs.ordinary_laplace(expr,T,S)
            for point in (1,2):
                self.assertEqual(sp.simplify((value-expected).subs(S,point)),0)
            if plane == -sp.oo:
                self.assertEqual(value.subs(S,0),1)
            self.assertEqual(condition,sp.true)
            self.assertEqual(plane,0 if expr==sp.Heaviside(T-2) else -sp.oo)
        value,_,condition = pairs.ordinary_laplace(1/(T-1),T,S)
        self.assertEqual(condition,sp.false)
        self.assertTrue(value.has(sp.LaplaceTransform))

    def test_divergent_tails_and_nonrational_sums_stay_unresolved(self):
        for source,lower,upper in (('2^n','0','oo'),('2^(-n)','-oo','0'),('sin(n^2)','0','oo'),
                                   ('sin(n^2)','-oo','0'),('sin(n^2)','-oo','oo')):
            result = execute(dict(operation='dtft_expression',expression=source,lower=lower,upper=upper))
            self.assertFalse(result['evaluated'])
            self.assertIn('Sum(',result['result'])
            if source.startswith('2'):
                self.assertEqual(result['method'],'divergent_tail')
                self.assertEqual(result['condition'],'False')

    def test_spectral_line_condition_requires_a_decidable_weight(self):
        options = dict(operation='expression_grid',variable='w',expression='Dirac(w-1)',
                       start=0,stop=2,count=5,allow_distribution=True,allow_undefined=True)
        result = execute(dict(options,condition='w>=1'))
        self.assertTrue(result['lines_only'])
        self.assertEqual(result['dirac_terms'],[[1.0,[1.0,0.0]]])
        result = execute(dict(options,condition='w>1'))
        self.assertFalse(result.get('dirac_terms'))
        with self.assertRaisesRegex(ValueError,'parámetros'):
            execute(dict(options,condition='w>a'))

