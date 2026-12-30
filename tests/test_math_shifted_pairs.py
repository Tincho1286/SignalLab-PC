"""Parameter variations must use shared algebra, not literal sinc exceptions."""
import unittest
import numpy as np
import sympy as sp
from signallab_pc.symbolic import execute,parse,N,Z,W
from signallab_pc.cas_engine import restore


class ShiftedPairContracts(unittest.TestCase):
    def test_z_support_and_coordinate_are_checked_before_summation(self):
        from signallab_pc.z_algebra import direct

        for expression, lower, upper, reason in (
                ('n', '1/2', '2', 'Inicio'), ('n', '0', 'pi', 'Final'),
                ('n', '2', '1', 'índice final'), ('z', '0', '1', 'Inversa'),
                ('t', '0', '1', 'Inversa'), ('s', '0', '1', 'Inversa')):
            with self.subTest(expression=expression, lower=lower, upper=upper), self.assertRaisesRegex(ValueError, reason):
                direct(dict(expression=expression, lower=lower, upper=upper))

    def transform(self,source,operation='z_expression',lower='0',upper='oo'):
        return execute(dict(operation=operation,expression=source,lower=lower,upper=upper))

    def test_shifted_scaled_sinc_causal_z_against_defining_sum(self):
        for width,delay,gain in [('3/10',4,'1'),('1/2',5,'2'),('2/5',-3,'-1')]:
            source=f'({gain})*sin(({width})*pi*(n-({delay})))/(pi*(n-({delay})))'
            with self.subTest(width=width,delay=delay,gain=gain):
                result=self.transform(source);self.assertTrue(result['evaluated']);self.assertEqual(result['method'],'table_pairs')
                value=parse(result['branches'][0]['expression']);x=restore(result['input_definition']['encoded_expression'])
                samples=np.array([complex(sp.N(x.subs(N,n),18)) for n in range(90)])
                for z in (2+.3j,-1.8+.4j):
                    expected=np.sum(samples*z**(-np.arange(len(samples))))
                    self.assertAlmostEqual(abs(complex(sp.N(value.subs(Z,z),18))-expected),0,places=11)
                if delay>=0:self.assertEqual(sp.simplify(x.subs(N,delay)-parse(gain)*parse(width)),0)

    def test_bilateral_sinc_keeps_shift_and_rectangle_without_false_z_roc(self):
        for width,delay,gain in [('3/10',4,1),('1/2',5,2),('2/5',-3,-1)]:
            source=f'{gain}*sin(({width})*pi*(n-({delay})))/(pi*(n-({delay})))'
            with self.subTest(width=width,delay=delay):
                z=self.transform(source,lower='-oo');self.assertEqual(z['calculation_status']['code'],'no_convergence');self.assertIn('boundary_dtft',z)
                result=self.transform(source,'dtft_expression','-oo');self.assertTrue(result['evaluated'])
                value=parse(result['result']);a=sp.Rational(width)*sp.pi
                for w,height in [(0,gain),(a/2,gain),(a,sp.Rational(gain,2)),(sp.pi,0),(2*sp.pi,gain)]:
                    self.assertEqual(sp.simplify(value.subs(W,w)-height*sp.exp(-sp.I*w*delay)),0)

    def test_modulated_sinc_preserves_both_band_edge_limits(self):
        result=self.transform('cos(pi*n/3)*sin(pi*n/4)/(pi*n)','dtft_expression','-oo')
        self.assertTrue(result['evaluated']);self.assertEqual(result['method'],'sinc_rectangle_pair')
        spectrum=parse(result['result'])
        for point,expected in [(0,0),(sp.pi/12,sp.Rational(1,4)),(sp.pi/3,sp.Rational(1,2)),(7*sp.pi/12,sp.Rational(1,4)),(sp.pi,0)]:
            self.assertEqual(sp.simplify(spectrum.subs(W,point)-expected),0)

    def test_shifted_sinc_round_trip_removes_frequency_coordinate(self):
        direct=execute(dict(operation='dtft_expression',expression='sin(0.3*pi*(n-4))/(pi*(n-4))',lower='-oo',upper='oo'))
        inverse=execute(dict(operation='inverse_dtft_expression',expression=direct['result']))
        self.assertTrue(inverse['evaluated'])
        from signallab_pc.signal_notation import read
        result=read(inverse['result'],('n',))
        self.assertEqual(result.free_symbols,{N})
        self.assertEqual(result.subs(N,4),sp.Rational(3,10))
        self.assertEqual(sp.simplify(result.subs(N,5)-sp.sin(3*sp.pi/10)/sp.pi),0)

    def test_equivalent_grouping_trig_forms_and_assigned_sample(self):
        from signallab_pc.dtft_pairs import direct
        from signallab_pc.z_direct_pairs import direct_pairs
        sources=['sin(0.3*pi*(n-4))/(pi*(n-4))','sin((3*pi*n-12*pi)/10)/(pi*n-4*pi)',
                 'cos(pi*n/2)/(pi*(n-3))','sin(pi*(n-3)/2)/(pi*(n-3))','cos(pi/3)*sinc(0.3*(n-4))']
        for source in sources:
            with self.subTest(source=source):
                x=parse(source);self.assertIsNotNone(direct(x));self.assertIsNotNone(direct_pairs(x,sp.S.Zero,sp.oo))
        source='Piecewise((7,n==4),(sin(0.3*pi*(n-4))/(pi*(n-4)),True))'
        result=self.transform(source,'dtft_expression','-oo');self.assertTrue(result['evaluated'])
        value=parse(result['result']);self.assertEqual(sp.simplify(value.subs(W,0)-(1+7-sp.Rational(3,10))),0)

    def test_noninteger_centres_use_lerch_pair_instead_of_pending_sum(self):
        for delay in (sp.Rational(1,2),sp.Rational(7,3)):
            source=f'sin(0.3*pi*(n-({delay})))/(pi*(n-({delay})))'
            with self.subTest(delay=delay):
                result=self.transform(source);self.assertTrue(result['evaluated']);self.assertEqual(result['method'],'table_pairs')
                value=parse(result['branches'][0]['expression']);x=restore(result['input_definition']['encoded_expression']);z=2+.3j
                expected=sum(complex(sp.N(x.subs(N,n),18))*z**(-n) for n in range(90))
                self.assertAlmostEqual(abs(complex(sp.N(value.subs(Z,z),18))-expected),0,places=10)
                f=self.transform(source,'dtft_expression','-oo');self.assertTrue(f['evaluated']);spectrum=parse(f['result'])
                for w,height in [(0,1),(sp.pi/10,1),(3*sp.pi/10,sp.Rational(1,2)),(sp.pi,0),(2*sp.pi,1)]:
                    folded=sp.Mod(w+sp.pi,2*sp.pi)-sp.pi
                    self.assertEqual(sp.simplify(spectrum.subs(W,w)-height*sp.exp(-sp.I*folded*delay)),0)
                bilateral=self.transform(source,lower='-oo');self.assertEqual(bilateral['calculation_status']['code'],'no_convergence');self.assertIn('boundary_dtft',bilateral)

    def test_nonrational_left_tail_excludes_origin_only_with_positive_samples(self):
        cases = [('where(n<0,1/n^2,0)+Dirac(n-1)','oo',False,
                  lambda n:1/n**2 if n<0 else int(n==1)),
                 ('where(n<0,1/n^2,0)+Dirac(n+1)','oo',True,
                  lambda n:1/n**2+int(n==-1) if n<0 else 0),
                 ('1/(n-3/2)^2','1',False,lambda n:1/(n-1.5)**2),
                 ('1/(n-3/2)^2','0',True,lambda n:1/(n-1.5)**2 if n<=0 else 0)]
        for expression,upper,includes_origin,sample in cases:
            with self.subTest(expression=expression,upper=upper):
                result = self.transform(expression,lower='-oo',upper=upper)
                self.assertTrue(result['evaluated'],result['result'])
                condition = restore(result['cas_domain_condition'])
                self.assertEqual(condition.subs(Z,0),includes_origin)
                self.assertIs(condition.subs(Z,2),sp.false)
                z = -.35+.1j
                self.assertIs(condition.subs(Z,z),sp.true)
                value = restore(result['cas_encoded'])
                reference = sum(sample(n)*z**(-n) for n in range(-90,2))
                self.assertAlmostEqual(complex(value.subs(Z,z).evalf(18)),reference,places=11)

    def test_cutoffs_above_nyquist_include_spectral_images(self):
        for delay in (sp.Integer(2),sp.Rational(1,2)):
            source=f'sin(1.5*pi*(n-({delay})))/(pi*(n-({delay})))'
            f=self.transform(source,'dtft_expression','-oo');self.assertTrue(f['evaluated']);value=parse(f['result'])
            for w in (sp.S.Zero,sp.pi/4,3*sp.pi/4,sp.pi,2*sp.pi):
                theta=sp.Mod(w+sp.pi,2*sp.pi)-sp.pi
                images=[theta+2*sp.pi*k for k in (-1,0,1) if abs(theta+2*sp.pi*k)<3*sp.pi/2]
                want=sum(sp.exp(-sp.I*v*delay) for v in images)
                self.assertEqual(sp.simplify(value.subs(W,w)-want),0)

    def test_worker_returns_expression_notes_and_conditions_for_shifted_input(self):
        from signallab_pc.symbolic_process import run_request
        request=dict(operation='z_expression',expression='sin(0.3*pi*(n-4))/(pi*(n-4))',lower='0',upper='oo')
        result=run_request(request)
        self.assertTrue(result['evaluated']);self.assertEqual(result['method'],'table_pairs');self.assertTrue(result['branches']);self.assertTrue(result['derivation'])
        self.assertTrue(any(v['point']=='4' and v['value']=='3/10' for v in result['calculation_notes']))

    def test_modulation_and_shift_properties_compose(self):
        source='exp(i*pi*n/4)*sin(0.3*pi*(n-4))/(pi*(n-4))'
        result=self.transform(source,'dtft_expression','-oo');self.assertTrue(result['evaluated'])
        value=parse(result['result']);carrier=sp.pi/4
        for w,height in [(carrier,1),(carrier+sp.pi/10,1),(carrier+sp.pi/2,0),(carrier+3*sp.pi/10,sp.Rational(1,2))]:
            self.assertEqual(sp.simplify(value.subs(W,w)-height*sp.exp(-4*sp.I*(w-carrier))),0)


    def test_impulse_aliases_have_identical_z_dtft_and_numeric_samples(self):
        from signallab_pc.engine import sequence_from_expression
        for alias in ('Dirac','dirac','DiracDelta','Impulse','impulse'):
            for delay in (-4,0,3):
                text=f'2*{alias}(n-({delay}))'
                for operation,expected in [('z_expression',2*Z**(-delay)),('dtft_expression',2*sp.exp(-sp.I*W*delay))]:
                    with self.subTest(alias=alias,delay=delay,operation=operation):
                        result=self.transform(text,operation,'-oo')
                        self.assertTrue(result['evaluated']);self.assertEqual(sp.simplify(parse(result['result'])-expected),0)
                        self.assertFalse(parse(result['result']).has(sp.Sum,sp.Integral,sp.DiracDelta))
                        if operation=='z_expression':self.assertIn('roc_finite_plane',result)
                samples=sequence_from_expression(text,-5,11)
                want=np.zeros(11);want[delay+5]=2
                np.testing.assert_array_equal(samples.values,want)

    def test_impulse_sifting_scaling_products_and_support(self):
        cases=[('(n+2)*Dirac(n-3)',-sp.oo,sp.oo,5*Z**-3),
               ('Dirac(2*n)',-sp.oo,sp.oo,1),('Dirac(-2*(n+2))',-sp.oo,sp.oo,Z**2),
               ('Dirac(n-1/2)',-sp.oo,sp.oo,0),('Dirac(2*n-1)',-sp.oo,sp.oo,0),
               ('Dirac(n-3)',0,2,0),('Dirac(n+2)',0,sp.oo,0),
               ('3*Dirac(n+2)-Dirac(n-3)',-2,3,3*Z**2-Z**-3)]
        for text,lo,hi,want in cases:
            with self.subTest(text=text,lower=lo,upper=hi):
                result=self.transform(text,lower=str(lo),upper=str(hi));self.assertTrue(result['evaluated'])
                self.assertEqual(sp.simplify(parse(result['result'])-want),0)
                self.assertIn('roc_finite_plane',result)

    def test_impulse_linearity_with_ordinary_infinite_tail(self):
        for operation in ('z_expression','dtft_expression'):
            result=self.transform('3*Dirac(n+2)+(1/2)^n*step(n)',operation,'-oo');self.assertTrue(result['evaluated'])
            if operation=='z_expression':
                value=parse(result['branches'][0]['expression']);want=3*Z**2+1/(1-1/(2*Z))
            else:value=parse(result['result']);want=3*sp.exp(2*sp.I*W)+1/(1-sp.exp(-sp.I*W)/2)
            self.assertEqual(sp.simplify(value-want),0)

    def test_fourier_distribution_pairs_and_round_trips(self):
        from signallab_pc.symbolic import T
        for original,want in [('1',2*sp.pi*sp.DiracDelta(W)),('exp(2*i*t)',2*sp.pi*sp.DiracDelta(W-2)),
                              ('t',2*sp.pi*sp.I*sp.DiracDelta(W,1)),('cos(2*t)',sp.pi*(sp.DiracDelta(W-2)+sp.DiracDelta(W+2)))]:
            with self.subTest(original=original):
                result=execute(dict(operation='fourier_angular',expression=original));self.assertTrue(result['evaluated'])
                self.assertEqual(sp.simplify(parse(result['result'])-want),0)
                inverse=execute(dict(operation='inverse_fourier_angular',expression=result['result']));self.assertTrue(inverse['evaluated'])
                self.assertEqual(sp.simplify(parse(inverse['result'])-parse(original)),0)
        for original,want in [('1',sp.DiracDelta(T)),('exp(-3*i*w)',sp.DiracDelta(T-3)),('w',-sp.I*sp.DiracDelta(T,1))]:
            result=execute(dict(operation='inverse_fourier_angular',expression=original));self.assertTrue(result['evaluated'])
            self.assertEqual(sp.simplify(parse(result['result'])-want),0)

    def test_continuous_impulse_derivatives_keep_affine_scaling(self):
        from signallab_pc.symbolic import S
        for scale in (-3,-1,2):
            for order in (0,1,2):
                for operation in ('laplace','fourier_angular'):
                    text=f'DiracDelta({scale}*(t-2),{order})'
                    result=execute(dict(operation=operation,expression=text,interpretation='bilateral'));self.assertTrue(result['evaluated'])
                    variable=S if operation=='laplace' else sp.I*W
                    want=variable**order*sp.exp(-2*variable)/(abs(scale)*sp.Integer(scale)**order)
                    self.assertEqual(sp.simplify(parse(result['result'])-want),0)
                result=execute(dict(operation='laplace',expression=text));self.assertTrue(result['evaluated'])
                self.assertEqual(sp.simplify(parse(result['result'])-S**order*sp.exp(-2*S)/(abs(scale)*sp.Integer(scale)**order)),0)
        self.assertEqual(execute(dict(operation='laplace',expression='Dirac(t)'))['result'],'1')
        self.assertEqual(execute(dict(operation='laplace',expression='Dirac(t+2)'))['result'],'0')

    def test_invalid_distribution_products_and_domain_confusions_are_explicit(self):
        for request in [dict(operation='z_expression',expression='DiracDelta(n,1)'),
                        dict(operation='z_expression',expression='Dirac(0)'),
                        dict(operation='fourier_angular',expression='Dirac(t)^2'),
                        dict(operation='laplace',expression='Dirac(t)*step(t)',interpretation='bilateral'),
                        dict(operation='fourier_angular',expression='KroneckerDelta(t,0)')]:
            with self.subTest(request=request),self.assertRaises(ValueError):execute(request)

    def test_impulse_inverse_z_and_inverse_dtft_keep_discrete_sequence(self):
        for delay in (-3,0,4):
            for operation,expression in [('z_inverse_expression',str(Z**(-delay))),('inverse_dtft_expression',str(sp.exp(-sp.I*W*delay)))]:
                result=execute(dict(operation=operation,expression=expression,roc='right',include_samples=False));self.assertTrue(result['evaluated'])
                from signallab_pc.signal_notation import read
                value=read(result['result'],('n',))
                for index in (delay-1,delay,delay+1):self.assertEqual(sp.simplify(value.subs(N,index)),int(index==delay))


    def test_elementary_aliases_work_in_numeric_symbolic_cas_and_notation(self):
        from signallab_pc.engine import evaluate_expression
        from signallab_pc.continuous_expression import sample_continuous
        from signallab_pc.distributions import dirac_terms
        from signallab_pc.signal_notation import read
        from signallab_pc.cas_engine import calculate,restore
        from signallab_pc.symbolic import T
        for alias in ('Dirac','DIRAC','diracdelta','DiracDelta','Impulse','IMPULSE'):
            with self.subTest(alias=alias):
                np.testing.assert_array_equal(evaluate_expression(alias+'(n)',np.arange(-1,2)),[0,1,0])
                self.assertEqual(parse(alias+'(t)'),sp.DiracDelta(T))
                value=read(alias+'(n)',('n',));self.assertEqual(value,sp.KroneckerDelta(N,0))
                result=calculate(dict(cell=1,source=alias+'(n)'))
                self.assertEqual(restore(result['state']['results']['1']).func,sp.KroneckerDelta)
                continuous=sample_continuous(alias+'(t)',-1,.5,5)
                self.assertEqual(dirac_terms(continuous),[(0.,1+0j)]);np.testing.assert_array_equal(continuous.values,0)
                self.assertEqual(execute(dict(operation='laplace',expression=alias+'(t)'))['result'],'1')
        k=sp.Symbol('k',integer=True)
        self.assertEqual(read('Impulse(k)',('k',)),sp.KroneckerDelta(k,0))
        np.testing.assert_array_equal(evaluate_expression('DIRACDELTA(n,0)',np.arange(-1,2)),[0,1,0])

    def test_step_and_heaviside_keep_their_border_values_in_both_domains(self):
        from signallab_pc.engine import evaluate_expression
        from signallab_pc.continuous_expression import sample_continuous
        from signallab_pc.signal_notation import read
        from signallab_pc.cas_engine import calculate,restore
        for name,border in [('Step',1),('STEP',1),('step',1),('Heaviside',sp.Rational(1,2)),('HEAVISIDE',sp.Rational(1,2))]:
            with self.subTest(name=name):
                text=name+'(n)';np.testing.assert_array_equal(evaluate_expression(text,np.arange(-1,2)),[0,float(border),1])
                self.assertEqual(read(text,('n',)).subs(N,0),border)
                c=calculate(dict(cell=1,source=name+'(0)'));self.assertEqual(restore(c['state']['results']['1']),border)
                np.testing.assert_array_equal(sample_continuous(name+'(t)',-1,1,3).values,[0,float(border),1])
                result=self.transform(text);actual=parse(result['branches'][0]['expression'])
                self.assertEqual(sp.simplify(actual-(1/(1-1/Z)+border-1)),0)
                self.assertEqual(execute(dict(operation='laplace',expression=name+'(t)'))['result'],'1/s')
        np.testing.assert_array_equal(evaluate_expression('Heaviside(n,0)',np.arange(-1,2)),[0,0,1])

    def test_gated_removable_values_are_completed_before_impulses_and_steps(self):
        from signallab_pc.engine import evaluate_expression
        from signallab_pc.symbolic import S
        for name,expected in [('Dirac',1),('Impulse',1),('Step',1),('Heaviside',sp.Rational(1,2))]:
            with self.subTest(name=name):
                text=f'sin(pi*n)/(pi*n)*{name}(n)'
                self.assertEqual(sp.simplify(parse(text).subs(N,0)),expected)
                self.assertEqual(evaluate_expression(text,np.arange(-1,2))[1],complex(expected))
                result=self.transform(text,lower='-oo');self.assertTrue(result['evaluated'])
                self.assertEqual(sp.simplify(parse(result['result'])-expected),0)
        for operation in ('laplace','fourier_angular'):
            result=execute(dict(operation=operation,expression='sin(t)/t*Dirac(t)'));self.assertTrue(result['evaluated']);self.assertEqual(parse(result['result']),1)
        result=execute(dict(operation='laplace',expression='sin(t)/t*DiracDelta(t,2)'))
        self.assertTrue(result['evaluated']);self.assertEqual(sp.simplify(parse(result['result'])-(S**2-sp.Rational(1,3))),0)

    def test_gated_true_poles_and_explicit_discontinuities_are_not_completed(self):
        from signallab_pc.engine import evaluate_expression
        for name in ('Dirac','Impulse','Step','Heaviside'):
            with self.subTest(name=name),self.assertRaises(ValueError):evaluate_expression(f'{name}(n)/n',np.arange(-1,2))
        explicit='Piecewise((7,n==0),(sin(pi*n)/(pi*n),True))*Dirac(n)'
        self.assertEqual(self.transform(explicit,lower='-oo')['result'],'7')
        with self.assertRaises(ValueError):execute(dict(operation='laplace',expression='Piecewise((7,t==0),(sin(t)/t,True))*Dirac(t)'))


if __name__=='__main__':unittest.main()
