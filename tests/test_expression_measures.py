import unittest
import numpy as np
from signallab_pc.symbolic import execute

class ExpressionMeasureTests(unittest.TestCase):
    def measure(self,expression,**options):return execute(dict(operation='signal_measures_expression',expression=expression,**options))
    def test_bilateral_rational_tails_distinguish_poles_between_samples_from_on_grid_poles(self):
        import sympy as sp
        from signallab_pc.harmonic_measures import rational_tail_measures
        n=sp.Symbol('n',integer=True)
        t=sp.Symbol('t',real=True)
        for variable in (n,t):
            self.assertEqual(rational_tail_measures((variable+2)**2/(1+variable**2),variable),(sp.oo,1))
            self.assertIsNone(rational_tail_measures(1/(1+variable**2),variable))
            self.assertEqual(rational_tail_measures(sp.Piecewise((1,variable<0),(9,True)),variable),(sp.oo,5))
        self.assertEqual(rational_tail_measures(1/(t-1)**2,t),(sp.oo,sp.oo))
        self.assertIsNone(rational_tail_measures(1/(n-1)**2,n))
        self.assertIsNone(rational_tail_measures(1/(2*n-1)**2,n))
        self.assertEqual(rational_tail_measures((2*n+1)**2/(2*n-1)**2,n),(sp.oo,1))
        self.assertEqual(rational_tail_measures(sp.Piecewise((1/(t-2)**2,t<0),(4,True)),t),(sp.oo,2))
        self.assertIsNone(rational_tail_measures(sp.Piecewise((1,t<0)),t))
        self.assertIsNone(rational_tail_measures(sp.Piecewise((1,sp.Mod(n,2)>0),(0,True)),n))

    def test_oscillatory_energy_certificates_distinguish_asymptotic_growth_from_exact_energy(self):
        import sympy as sp
        from signallab_pc.oscillatory_measures import oscillatory_measures
        t=sp.Symbol('t',real=True)
        n=sp.Symbol('n',integer=True)
        # The Fourier integral of (1+t²)⁻² at frequency 1 is π/e.
        density=(1+sp.cos(t))/(1+t**2)**2
        mean,energy,converges=oscillatory_measures(density,t)
        self.assertTrue(converges)
        self.assertEqual(mean,0)
        self.assertEqual(sp.simplify(energy-sp.pi/2-sp.pi/sp.E),0)
        for variable in (t,n):
            self.assertEqual(oscillatory_measures(variable**2*(1+sp.cos(variable)),variable),(sp.oo,sp.oo,False))
            self.assertIsNone(oscillatory_measures(variable*sp.cos(variable),variable))
            self.assertIsNone(oscillatory_measures(sp.cos(variable)/variable**2,variable))
            self.assertIsNone(oscillatory_measures(1+sp.cos(variable**2),variable))
            self.assertEqual(oscillatory_measures((1+sp.cos(variable))/(2+variable**4),variable),(0,None,True))
            self.assertEqual(oscillatory_measures((1+sp.cos(variable))/(1+variable**2)**3,variable)[0],0)
        self.assertEqual(oscillatory_measures((1+sp.cos(n))/(1+(n-sp.Rational(1,2))**2),n),(0,None,True))
        self.assertEqual(oscillatory_measures((1+sp.cos(t))*(1+t**2)/(1+t**4),t),(0,None,True))
        self.assertEqual(oscillatory_measures(sp.Piecewise((1+sp.cos(t),t<0),(0,t<1),(4,True)),t),
                         (sp.Rational(5,2),sp.oo,False))

    def test_exponential_tail_integrals_and_finite_interior_do_not_confuse_power_with_energy(self):
        import sympy as sp
        from signallab_pc.harmonic_measures import exponential_energy,piecewise_harmonic_power
        t=sp.Symbol('t',real=True)
        def integral(low,high,density):
            return sp.integrate(density,(t,low,high))
        density=sp.Piecewise((sp.exp(2*t),t<0),(4,t<1),(sp.exp(1-t),True))
        self.assertEqual(exponential_energy(density,t,integral),sp.Rational(11,2))
        growing=sp.Piecewise((sp.exp(-2*t),t<0),(4,t<1),(sp.exp(1-t),True))
        self.assertIsNone(exponential_energy(growing,t,integral))
        pole=sp.Piecewise((0,t<0),(1/(t-1)**2,t<2),(0,True))
        self.assertIsNone(exponential_energy(pole,t,integral))
        self.assertIsNone(piecewise_harmonic_power(pole,t,integral))
        incomplete=sp.Piecewise((sp.exp(t),t<0))
        self.assertIsNone(exponential_energy(incomplete,t,integral))
        self.assertIsNone(piecewise_harmonic_power(incomplete,t,integral))
        self.assertIsNone(exponential_energy(sp.exp(t),t,integral))
        # A constant has no unique period. Its power does not depend on the selected duration.
        with self.assertRaisesRegex(ValueError,'período'):
            self.measure('7',mode='periodic')
        result=self.measure('7',mode='periodic',period='2')
        self.assertEqual(result['mean_square']['exact'],'49')
        self.assertEqual(result['period_energy']['exact'],'98')

    def test_literal_train_period_matches_symbolic_geometry(self):
        from signallab_pc.signal_period import formula_period, literal_train_period

        for expression,domain,expected in (
            ('ImpulseTrain(t,2)','continuous',2), (' ImpulseTrain( n, 12 ) ','discrete',12),
            ('ImpulseTrain(n,2)','continuous',None), ('ImpulseTrain(2*t,2)','continuous',None),
            ('ImpulseTrain(t,0)','continuous',None), ('ImpulseTrain(t,2*pi)','continuous',None),
            ('ImpulseTrain(t,2)+t','continuous',None),
        ):
            with self.subTest(expression=expression,domain=domain):
                self.assertEqual(literal_train_period(expression,domain),expected)
                if expected is not None:
                    self.assertEqual(formula_period(expression,domain),expected)

    def test_detected_period_respects_domains_and_commensurability(self):
        import sympy as sp
        from signallab_pc.signal_period import formula_period

        cases=(
            ('ImpulseTrain(3*t-1,2)','continuous',sp.Rational(2,3)),
            ('RepeatSamples(n,0,(2,))','discrete',1),
            ('cos(pi*n/4)+sin(pi*n/6)','discrete',24),
            ('(-1)^n','discrete',2),
            ('cos(n)','discrete',None),
            ('sin(t)*Step(t)','continuous',None),
            ('cos(where(t<0,t,t+1))','continuous',None),
            ('sin(t)+cos(sqrt(2)*t)','continuous',None),
            ('a*cos(pi*n/2+phi)','discrete',4),
            ('a*cos(2*pi*t)+b*sin(4*pi*t)','continuous',1),
            ('a*cos(omega*t)','continuous',None),
        )
        for expression,domain,expected in cases:
            with self.subTest(expression=expression):
                self.assertEqual(formula_period(expression,domain),expected)
        self.assertEqual(formula_period('sin(t)','continuous','cos(3*t/2)'),4*sp.pi)
        result=self.measure('PulseTrain(t,2,1)+1',domain='continuous',mode='periodic')
        self.assertEqual(result['period'],'2')
        self.assertEqual(result['mean_square']['exact'],'5/2')
        with self.assertRaisesRegex(ValueError,'No se pudo detectar'):
            self.measure('cos(n)',domain='discrete',mode='periodic')

    def test_elementary_tones_get_exact_periods_without_a_timer(self):
        import sympy as sp
        from signallab_pc.signal_period import immediate_formula_period

        cases=(('cos(3*π*(n-4)/10)','discrete',20),('tan(pi*n/3)','discrete',3),
               ('sin(2*t+0.5)','continuous',sp.pi),('cos(n)','discrete',None),
               ('sin(t)*Step(t)','continuous',None),('cos(pi*n^2)','discrete',None))
        for source,domain,expected in cases:
            with self.subTest(source=source,domain=domain):
                self.assertEqual(immediate_formula_period(source,domain),expected)
    def test_continuous_interval_complex(self):
        r=self.measure('1+i*t',domain='continuous',mode='interval',lower='-1',upper='2')
        self.assertEqual(r['energy']['exact'],'6');self.assertEqual(r['mean_square']['exact'],'2');self.assertEqual(r['rms']['exact'],'sqrt(2)')
    def test_discrete_interval_includes_both_ends(self):
        r=self.measure('1+i*n',domain='discrete',mode='interval',lower='-1',upper='2')
        self.assertEqual(r['energy']['exact'],'10');self.assertEqual(r['mean_square']['exact'],'5/2')
        r=self.measure('3',domain='discrete',mode='interval',lower='-4',upper='-4');self.assertEqual(r['energy']['exact'],'9')
    def test_total_energy_does_not_use_window_mean(self):
        r=self.measure('exp(-abs(t))',mode='global')
        self.assertEqual(r['energy']['exact'],'1');self.assertEqual(r['mean_square']['exact'],'0');self.assertEqual(r['classification'],'Señal de energía')
    def test_discrete_bilateral_geometric_energy(self):
        r=self.measure('(1/2)^abs(n)',domain='discrete',mode='global')
        self.assertEqual(r['energy']['exact'],'5/3');self.assertEqual(r['mean_square']['exact'],'0')
    def test_constant_complex_power(self):
        for domain in ('continuous','discrete'):
            r=self.measure('1+2*i',domain=domain,mode='global')
            self.assertEqual(r['energy']['status'],'divergent');self.assertEqual(r['mean_square']['exact'],'5');self.assertEqual(r['classification'],'Señal de potencia')
    def test_half_axis_step_symmetric_power(self):
        r=self.measure('heaviside(t)',mode='global')
        self.assertEqual(r['mean_square']['exact'],'1/2')
    def test_global_energy_and_power_with_mixed_tails(self):
        for variable,domain in (('n','discrete'),('t','continuous')):
            with self.subTest(domain=domain):
                gated=self.measure(f'Step({variable})*cos({variable})',domain=domain,mode='global')
                self.assertEqual(gated['mean_square']['exact'],'1/4')
                decaying=self.measure(f'exp(-abs({variable}))*cos({variable})',domain=domain,mode='global')
                self.assertEqual(decaying['energy']['status'],'finite')
                self.assertEqual(decaying['mean_square']['exact'],'0')
                mixed=self.measure(f'1+exp(-abs({variable}))*cos({variable})',domain=domain,mode='global')
                self.assertEqual(mixed['energy']['exact'],'oo')
                self.assertEqual(mixed['mean_square']['exact'],'1')
    def test_oscillatory_envelopes_have_exact_zero_power(self):
        cases=(('n','discrete',1.8113713486543286),('t','continuous',np.pi*(1+np.exp(-2))/2))
        for variable,domain,energy in cases:
            with self.subTest(domain=domain):
                result=self.measure(f'cos({variable})/sqrt(1+{variable}^2)',domain=domain,mode='global')
                self.assertEqual(result['mean_square']['exact'],'0')
                self.assertAlmostEqual(result['energy']['approximation'],energy,places=12)
        result=self.measure('cos(n)/sqrt(1+abs(n))',domain='discrete',mode='global')
        self.assertEqual(result['energy']['exact'],'oo')
        self.assertEqual(result['mean_square']['exact'],'0')
    def test_temporal_gates_apply_to_complete_periodic_measures(self):
        cases=(('continuous','Step(t)*PulseTrain(t,1,1/4)','oo','1/8'),
               ('continuous','(Step(t)-Step(t-2))*PulseTrain(t,1,1/4)','1/2','0'),
               ('discrete','Step(n-3)*PulseTrain(n,5,2)','oo','1/5'),
               ('discrete','(Step(n)-Step(n-5))*PulseTrain(n,5,2)','2','0'))
        for domain,expression,energy,power in cases:
            with self.subTest(expression=expression):
                result=self.measure(expression,domain=domain,mode='global')
                self.assertEqual((result['energy']['exact'],result['mean_square']['exact']),(energy,power))
    def test_harmonic_power_without_requiring_a_period(self):
        cases=(('discrete','Cos(n)','1/2'),('discrete','cos(pi*n)','1'),
               ('discrete','cos(n)+cos((2*pi+1)*n)','2'),('discrete','cos(pi*n)/sqrt(2)','1/2'),
               ('discrete','exp(i*n)+2*exp(3*i*n)','5'),('continuous','cos(pi*t)','1/2'))
        for domain, expression, power in cases:
            with self.subTest(expression=expression):
                result=self.measure(expression,domain=domain,mode='global')
                self.assertEqual(result['mean_square']['exact'],power)
                self.assertEqual(result['energy']['status'],'divergent')

    def test_cosine_power_preserves_phase_at_exact_discrete_aliases(self):
        cases = (('cos(pi*n+pi/3)','1/4','oo'), ('cos(2*pi*n+pi/3)','1/4','oo'),
                 ('cos(pi*n+pi/2)','0','0'), ('cos((pi-1e-12)*n+pi/3)','1/2','oo'))
        for expression,power,energy in cases:
            with self.subTest(expression=expression):
                result=self.measure(expression,domain='discrete',mode='global')
                self.assertEqual((result['mean_square']['exact'],result['energy']['exact']),(power,energy))
                self.assertEqual(result['mean_square']['status'],'finite')
    def test_global_energy_and_power_diverge_at_nonintegrable_periodic_poles(self):
        for expression in ('1/sin(t)', '1/cos(2*t+pi/3)', 'tan(t)', '1/sqrt(abs(sin(t)))'):
            with self.subTest(expression=expression):
                result = self.measure(expression, mode='global')
                for field in ('energy', 'mean_square', 'rms'):
                    self.assertEqual(result[field], {'exact': 'oo', 'status': 'divergent'})
                self.assertIn('polo no integrable', result['scope'])

    def test_periodic_pole_check_distinguishes_integrable_and_regular_densities(self):
        from signallab_pc.measures_symbolic import _periodic_density_pole
        from signallab_pc.symbolic import T, parse

        for density in ('1/sqrt(abs(sin(t)))', '1/(1+sin(t)^2)', '1/(1+t^2)', '1/(sin(t)+t^2+2)'):
            with self.subTest(density=density):
                self.assertIsNone(_periodic_density_pole(parse(density), T))

    def test_period_proof_continuous_and_discrete(self):
        r=self.measure('sin(t)',mode='periodic',period='2*pi')
        self.assertTrue(r['period_verified']);self.assertEqual(r['mean_square']['exact'],'1/2');self.assertEqual(r['period_energy']['exact'],'pi')
        r=self.measure('exp(i*pi*n/2)',domain='discrete',mode='periodic',period='4')
        self.assertEqual(r['mean_square']['exact'],'1');self.assertEqual(r['period_energy']['exact'],'4')
        with self.assertRaises(ValueError):self.measure('sin(t)',mode='periodic',period='1')
    def test_partial_cycles_and_gated_intervals_include_only_active_samples(self):
        import sympy as sp

        for first, last in ((-6, -5), (-1, 0), (1, 1), (-11, 17)):
            for expression, include in (('Repeat(n,n,4,1)', lambda n: True),
                                        ('Repeat(n,n,4,1)*Step(n)', lambda n: n >= 0)):
                with self.subTest(first=first, last=last, expression=expression):
                    result = self.measure(expression, domain='discrete', mode='interval',
                                          lower=str(first), upper=str(last))
                    energy = sum((1 + (n-1) % 4)**2 for n in range(first, last+1) if include(n))
                    self.assertEqual(sp.Rational(result['energy']['exact']), energy)
                    self.assertEqual(sp.Rational(result['mean_square']['exact']),
                                     sp.Rational(energy, last-first+1))
        for first, last, expected in (('-1', '0', 0), ('-1', '1/2', sp.Rational(1, 24)),
                                       ('1/2', '3/2', sp.Rational(1, 3))):
            result = self.measure('Repeat(t,t,1)*Step(t)', mode='interval', lower=first, upper=last)
            self.assertEqual(sp.Rational(result['energy']['exact']), expected)

    def test_bilateral_energy_of_ideal_bands_and_colliding_harmonics(self):
        import sympy as sp

        for cutoff, shift in (('1/2', 0), ('3/10', 4), ('1', -7)):
            result = self.measure(f'sin({cutoff}*pi*(n-({shift})))/(pi*(n-({shift})))',
                                  domain='discrete', mode='global')
            self.assertEqual(sp.Rational(result['energy']['exact']), sp.Rational(cutoff))
            self.assertEqual(result['mean_square']['exact'], '0')
        for variable, domain in (('t', 'continuous'), ('n', 'discrete')):
            result = self.measure(f'{variable}*cos({variable})', domain=domain, mode='global')
            self.assertEqual(result['energy']['exact'], 'oo')
            self.assertEqual(result['mean_square']['exact'], 'oo')
        result = self.measure('n*cos(n) - n*cos((1+2*pi)*n) + 2*cos(n)',
                              domain='discrete', mode='global')
        self.assertEqual(result['mean_square']['exact'], '2')

    def test_periodic_energy_keeps_nonzero_origins_and_zero_signals(self):
        for domain, expression, period, energy in (
            ('continuous', '0', '2', '0'), ('discrete', '0', '5', '0'),
            ('continuous', 'Repeat(t,t,1)', '3', '1'),
            ('discrete', 'Repeat(n,n,4,1)', '8', '60'),
        ):
            result = self.measure(expression, domain=domain, mode='periodic', period=period)
            self.assertTrue(result['period_verified'])
            self.assertEqual(result['period_energy']['exact'], energy)
            self.assertEqual(result['energy']['exact'], '0' if energy == '0' else 'oo')
        for expression, domain in (('0', 'continuous'), ('1', 'discrete')):
            with self.assertRaisesRegex(ValueError, 'período'):
                self.measure(expression, domain=domain, mode='periodic', period='')

    def test_periodic_waveforms_use_one_complete_cycle(self):
        cases=(('discrete','Repeat(n,n,4,1)','15/2'),('discrete','ImpulseTrain(n-1,5)','1/5'),
               ('discrete','PulseTrain(n-1,5,2)','2/5'),('continuous','Repeat(t,t,1)','1/3'),
               ('continuous','PulseTrain(t-1/4,1,1/4)','1/4'),
               ('discrete','PulseTrain(n,2,1)+PulseTrain(n-1,3,1)','7/6'),
               ('continuous','RepeatSamples(t,0,(0,1),1)','1/3'))
        for domain, expression, power in cases:
            with self.subTest(expression=expression):
                result=self.measure(expression,domain=domain,mode='global')
                self.assertEqual(result['mean_square']['exact'],power)
                self.assertEqual(result['energy']['exact'],'oo')
        with self.assertRaisesRegex(ValueError,'función ordinaria'):
            self.measure('ImpulseTrain(t,1)',mode='global')
        with self.assertRaisesRegex(ValueError,'periodo indicado|período indicado'):
            self.measure('(-1)^n*Repeat(n,n,3)',domain='discrete',mode='periodic',period='3')

    def test_mixed_continuous_cycles_keep_dc_and_coherent_cross_terms(self):
        import sympy as sp

        trains = 'PulseTrain(t,1,1/4)+PulseTrain(t,sqrt(2),1/2)'
        power = sp.Rational(1,4) + 3 * sp.sqrt(2) / 8
        cases = ((trains, sp.oo, power), (f'Step(t)*({trains})', sp.oo, power/2),
                 (f'(Step(t)-Step(t-2))*({trains})', 2, 0),
                 ('PulseTrain(t,1,1/4)+exp(-abs(t))', sp.oo, sp.Rational(1,4)),
                 ('PulseTrain(t,1,1/4)+cos(t)', sp.oo, sp.Rational(3,4)),
                 ('Repeat(t,t,2)+cos(t)+sin(2*t)', sp.oo, sp.Rational(7,3)),
                 ('Repeat(t,t,2)+3*sin(2*pi*t)+2*cos(pi*t)', sp.oo, sp.Rational(47,6)-3/sp.pi),
                 ('2*cos(pi*t)+(Repeat(t,t,2)+3*sin(2*pi*t))', sp.oo, sp.Rational(47,6)-3/sp.pi),
                 ('PulseTrain(t,1,1/4)+cos(2*pi*t)', sp.oo, sp.Rational(3,4)+1/sp.pi))
        for expression, energy, mean_square in cases:
            with self.subTest(expression=expression):
                result = self.measure(expression, mode='global')
                self.assertEqual(sp.sympify(result['energy']['exact']), energy)
                self.assertEqual(sp.simplify(sp.sympify(result['mean_square']['exact']) - mean_square), 0)

    def test_product_of_continuous_trains_with_independent_periods(self):
        import sympy as sp

        first, second = 'PulseTrain(t,1,1/4)', 'PulseTrain(t,sqrt(2),1/2)'
        product = first + '*' + second
        power = sp.sqrt(2)/16
        for expression, expected in ((product,power), (f'Step(t)*({product})',power/2),
                                     (f'(2+{first})*(1+i*{second})',sp.Rational(21,4)*(1+sp.sqrt(2)/4))):
            with self.subTest(expression=expression):
                result=self.measure(expression,mode='global')
                self.assertEqual(result['mean_square']['status'],'finite')
                self.assertEqual(sp.simplify(sp.sympify(result['mean_square']['exact'])-expected),0)
                self.assertEqual(result['energy']['exact'],'oo')

    def test_wrapped_discrete_cycle_with_tones_keeps_aliases_and_transients(self):
        cases = (('ImpulseTrain(n,4)+cos(n)', '3/4'),
                 ('PulseTrain(n,4,1)+cos(pi*n/2)', '5/4'),
                 ('PulseTrain(n,4,1)+cos(pi*n)', '7/4'),
                 ('Step(n-3)*(PulseTrain(n,4,1)+cos(n))', '3/8'),
                 ('PulseTrain(n,4,1)+exp(-abs(n))', '1/4'))
        for expression, power in cases:
            with self.subTest(expression=expression):
                result = self.measure(expression, mode='global', domain='discrete')
                self.assertEqual((result['energy']['exact'],result['mean_square']['exact']), ('oo',power))

    def test_continuous_polynomial_trends_on_periodic_cycles(self):
        for expression in ('t*Mod(t,3)', '(2*t+1)*Mod(t-1,3)', 't^2*PulseTrain(t,4,1)',
                           'Step(t)*t*Mod(t,3)', 't*Mod(t,2)+Mod(t,3)'):
            with self.subTest(expression=expression):
                result = self.measure(expression, domain='continuous', mode='global')
                for key in ('energy', 'mean_square', 'rms'):
                    self.assertEqual(result[key], {'exact': 'oo', 'status': 'divergent'})
                self.assertEqual(result['classification'], 'Ni señal de energía ni de potencia finita')
        for expression, power in (('Mod(t,3)', '3'), ('(t+1)*Mod(t,3)-t*Mod(t,3)', '3'),
                                  ('t*Mod(t,3)-t*Mod(t,3)', '0')):
            with self.subTest(expression=expression):
                result = self.measure(expression, domain='continuous', mode='global')
                self.assertEqual(result['mean_square']['exact'], power)
        result = self.measure('t*Mod(t,3)', mode='interval', lower='0', upper='3')
        self.assertEqual(result['energy']['exact'], '243/5')
        self.assertEqual(result['mean_square']['exact'], '81/5')

    def test_modulated_cycles_average_each_residue_and_preserve_alias_cancellation(self):
        for expression, power in (
                ('Mod(n,3)*cos(n)', '5/6'), ('Mod(n,3)*sin(n)', '5/6'),
                ('Mod(n,3)*exp(i*n)', '5/3'), ('Step(n)*Mod(n,3)*cos(n)', '5/12'),
                ('Mod(n,3)*cos(n)+2^(-abs(n))', '5/6'), ('Mod(n,3)*cos(n)+Mod(n,4)*sin(n)', '31/12'),
                ('Mod(n,3)*n', 'oo'), ('n*Mod(n,3)+2^(-abs(n))', 'oo'),
                ('Step(n)*n*Mod(n,3)', 'oo'), ('Mod(n,3)*n*sin(pi*n)', '0'),
                ('Mod(n,3)*n*(cos(3*pi*n)-cos(pi*n))', '0')):
            with self.subTest(expression=expression):
                result = self.measure(expression, domain='discrete', mode='global')
                self.assertEqual(result['mean_square']['exact'], power)
                self.assertEqual(result['energy']['exact'], '0' if power == '0' else 'oo')

    def test_exponentially_weighted_trains_sum_all_cycles(self):
        import sympy as sp

        area = (1-sp.exp(-sp.S.Half)+sp.exp(-sp.Rational(3,2))-sp.exp(-2))/(2*(1-sp.exp(-2)))
        cases = (('continuous', 'exp(-abs(t))*PulseTrain(t,1,1/4)', area),
                 ('discrete', '(1/2)^abs(n)*ImpulseTrain(n,4)', sp.Rational(257,255)),
                 ('discrete', 'Mod(n,3)*2^(-abs(n))+2^(-abs(n))', sp.Rational(325,63)),
                 ('discrete', '(Mod(n,3)+1)*2^(-abs(n))', sp.Rational(325,63)),
                 ('discrete', '(1/2)^n*Step(n)*ImpulseTrain(n,4)', sp.Rational(256,255)))
        for domain,expression,energy in cases:
            with self.subTest(expression=expression):
                result=self.measure(expression,domain=domain,mode='global')
                self.assertEqual(result['energy']['status'],'finite')
                self.assertEqual(sp.simplify(sp.sympify(result['energy']['exact'])-energy),0)
                self.assertEqual(result['mean_square']['exact'],'0')

    def test_parameters_preserve_conditions(self):
        r=self.measure('a*exp(-abs(t))',mode='global')
        self.assertEqual(r['parameters'],['a']);self.assertEqual(r['energy']['status'],'conditional')
    def test_zero_and_unbounded_power(self):
        r=self.measure('0',mode='global');self.assertEqual(r['energy']['exact'],'0');self.assertEqual(r['classification'],'Energía nula')
        r=self.measure('t',mode='global');self.assertEqual(r['mean_square']['status'],'divergent')
    def test_reject_distribution_and_invalid_domains_or_bounds(self):
        for args in [dict(expression='dirac(t)'),dict(expression='1',lower='1',upper='0'),dict(expression='n',domain='continuous'),dict(expression='1',domain='discrete',lower='.2',upper='3'),dict(expression='1',mode='periodic',period='0')]:
            with self.assertRaises(ValueError):execute(dict(operation='signal_measures_expression',**args))
    def test_numeric_window_keeps_clock_and_approximates_integral(self):
        r=execute(dict(operation='signal_measures_window',expression='1+i*t',domain='continuous',start=-1,stop=2,count=1001))
        self.assertAlmostEqual(r['energy'],6,delta=1e-5);self.assertEqual(r['origin'],-1);self.assertEqual(r['step'],.003)
        self.assertAlmostEqual(r['mean_square'],2,delta=1e-5)
    def test_discrete_negative_powers_and_complex_square_root(self):
        r=execute(dict(operation='signal_measures_window',expression='(1/2)^abs(n)',domain='discrete',start='-2',stop='2'))
        np.testing.assert_allclose(np.array(r['samples'])[:,0],[.25,.5,1,.5,.25])
        r=execute(dict(operation='signal_measures_window',expression='sqrt(n)',domain='discrete',start='-1',stop='1'))
        self.assertEqual(r['samples'],[[0.,1.],[0.,0.],[1.,0.]])
    def test_numeric_discrete_window_and_singular_rejection(self):
        r=execute(dict(operation='signal_measures_window',expression='1+i*n',domain='discrete',start='-1',stop='2'))
        self.assertEqual(r['energy'],10);self.assertEqual(len(r['samples']),4);self.assertEqual(r['origin'],-1)
        with self.assertRaises(ValueError):execute(dict(operation='signal_measures_window',expression='1/t',domain='continuous',start=-1,stop=1,count=3))
        with self.assertRaises(ValueError):execute(dict(operation='signal_measures_window',expression='a*t',domain='continuous',start=0,stop=1,count=3))

if __name__=='__main__':unittest.main()
