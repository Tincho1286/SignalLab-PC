import unittest

import numpy as np
import sympy as sp

from signallab_pc.cas_engine import restore
from signallab_pc.symbolic import W,execute,parse
from signallab_pc.series_algebra import K
from signallab_pc.model import Signal


TONES='sin(pi*n/16+pi/6)+cos(16*pi*n/3+pi/3)+cos(32*pi*n/3+pi/4)'


class FourierAndSpectralFilter(unittest.TestCase):
    def test_piecewise_constant_fourier_coefficients_match_integration_and_keep_phase(self):
        period = 2.
        request = dict(operation='fourier_series', expression='2*PulseTrain(t-0.3,2,0.45)+1',
                       harmonics='20',start='-7/6',period='2')
        result = execute(request)
        coefficient = restore(result['coefficient_encoded'])
        self.assertEqual(coefficient.subs(K,0), sp.Rational(29,20))
        self.assertFalse(coefficient.has(sp.Integral,sp.Sum))
        nodes, weights = np.polynomial.legendre.leggauss(96)
        harmonics = np.arange(-20,21)
        times = .3+.45*(nodes+1)/2
        expected = .45/period * (np.exp(-2j*np.pi*harmonics[:,None]*times/period)@weights)
        expected[20] += 1
        actual = [complex(*value) for value in result['numeric_coefficients']]
        np.testing.assert_allclose(actual, expected, atol=2e-13)

    def test_series_infers_period_and_reference_without_user_coordinates(self):
        continuous=execute(dict(operation='fourier_series',expression='sin(2*t)+cos(3*t)',harmonics='3',start='',period=''))
        self.assertTrue(continuous['period_inferred'])
        self.assertEqual(parse(continuous['period_exact']),2*sp.pi)
        self.assertEqual(continuous['period_start'],'0')
        coefficient=restore(continuous['coefficient_encoded'])
        self.assertEqual(coefficient.subs(K,2),-sp.I/2)
        self.assertEqual(coefficient.subs(K,3),sp.S.Half)
        discrete=execute(dict(operation='discrete_fourier_series',expression='cos(pi*n/4)+sin(pi*n/6)'))
        self.assertTrue(discrete['period_inferred'])
        self.assertEqual(discrete['period_exact'],'24')
        self.assertEqual(discrete['period_start'],'0')
        coefficient=restore(discrete['cas_encoded'])
        self.assertEqual(coefficient.subs(K,3),sp.S.Half)
        self.assertEqual(coefficient.subs(K,2),-sp.I/2)
        self.assertEqual(coefficient.subs(K,1),0)
        for domain,operation in [('continuous','fourier_series'),('discrete','discrete_fourier_series')]:
            with self.subTest(domain=domain):
                result=execute(dict(operation=operation,expression='7',harmonics='1',period='',start=''))
                self.assertEqual(parse(result['period_exact']),1)
                coefficient=restore(result['coefficient_encoded'] if domain=='continuous' else result['cas_encoded'])
                self.assertEqual(coefficient.subs(K,0),7)
        samples=execute(dict(operation='discrete_fourier_series',samples=['1','-1']))
        self.assertEqual(samples['period_exact'],'2')
        self.assertEqual(restore(samples['cas_encoded']).subs(K,1),1)
        with self.assertRaisesRegex(ValueError,'período'):
            execute(dict(operation='discrete_fourier_series',expression='cos(n)'))
        with self.assertRaisesRegex(ValueError,'período'):
            execute(dict(operation='fourier_series',expression='exp(-t)',harmonics='1'))

    def test_bilateral_cosine_has_exact_periodic_impulse_spectrum(self):
        from signallab_pc.impulse_pairs import distribution_parts
        for source in ('Cos(pi*n/4)', 'cos(pi*n/4)'):
            with self.subTest(source=source):
                result=execute(dict(operation='dtft_expression',expression=source,lower='-oo',upper='oo'))
                self.assertTrue(result['evaluated'])
                self.assertTrue(result['distribution'])
                self.assertEqual(result['method'],'periodic_spectrum')
                ordinary,lines=distribution_parts(parse(result['result']),W,-sp.pi,sp.pi,right_open=True)
                self.assertEqual(ordinary,0)
                self.assertEqual(dict(lines),{-sp.pi/4:sp.pi,sp.pi/4:sp.pi})

    def test_continuous_series_exact_result_survives_a_nonnumeric_parameter_or_scale(self):
        from signallab_pc.series_algebra import analyze
        from signallab_pc.symbolic import T
        request=dict(operation='fourier_series',expression='a*t',start='0',period='1',harmonics='1')
        result=execute(request);self.assertTrue(result['evaluated']);self.assertIsNone(result['numeric_coefficients'])
        coefficient=restore(result['coefficient_encoded']);self.assertEqual(coefficient.subs(K,0),parse('a')/2)
        huge=execute(dict(request,expression='10^400*cos(2*pi*t)'))
        self.assertTrue(huge['evaluated']);self.assertIsNone(huge['numeric_coefficients'])
        self.assertEqual(restore(huge['coefficient_encoded']).subs(K,1),sp.Integer(10)**400/2)
        asymmetric=analyze('exp(2*pi*i*t)',period=sp.S.One)
        self.assertEqual(asymmetric.at(1),1);self.assertEqual(asymmetric.at(-1),0)
        self.assertEqual(sp.simplify(asymmetric.partial(sp.S.One)-sp.exp(2*sp.pi*sp.I*T)),0)

    def test_series_inference_numeric_provenance_and_parameter_domain(self):
        from signallab_pc.cas_engine import encode
        request=dict(operation='fourier_series',expression='cos(2*pi*t)',start='0',period='',harmonics='1')
        inferred=execute(request)
        self.assertTrue(inferred['period_inferred']);self.assertEqual(inferred['numeric_period'],1.)
        self.assertEqual(inferred['numeric_coefficients'],[[.5,0.],[0.,0.],[.5,0.]])
        condition=sp.Gt(parse('a'),0)
        guarded=execute(dict(request,expression='a*cos(2*pi*t)',input_domain=encode(condition)))
        self.assertEqual(restore(guarded['cas_domain_condition']),condition);self.assertIsNone(guarded['numeric_coefficients'])
        with self.assertRaisesRegex(ValueError,'condiciones de origen'):
            execute(dict(request,input_domain=encode(sp.false)))
        discrete=restore(execute(dict(operation='discrete_fourier_series',expression='a*cos(pi*n/2)',start='0',period='4'))['cas_encoded'])
        self.assertEqual(discrete.subs(K,1),parse('a')/2)
        enormous=execute(dict(request,expression='1',period='10^400',harmonics='0'))
        self.assertEqual(restore(enormous['coefficient_encoded']).subs(K,0),1);self.assertIsNone(enormous['numeric_period'])

    def test_continuous_series_respects_declared_period_bounds_and_missing_domain(self):
        from signallab_pc.series_algebra import analyze
        from signallab_pc.symbolic import T
        series=analyze('exp(t)',period=sp.S.One,start=sp.S.Zero)
        self.assertEqual(sp.simplify(series.at(1)-(sp.E-1)/(1-2*sp.pi*sp.I)),0)
        with self.assertRaisesRegex(ValueError,'polo no integrable'):analyze('1/t',period=sp.Integer(2),start=-sp.S.One)
        with self.assertRaisesRegex(ValueError,'en t'):analyze('cos(n)',period=sp.S.One)
        with self.assertRaisesRegex(ValueError,'período completo'):
            analyze('cos(2*pi*t)',period=sp.S.One,condition=sp.Lt(T,sp.S.Half))
        ordinary=analyze('cos(2*pi*t)',period=sp.S.One,condition=sp.Ne(T,0))
        self.assertEqual(ordinary.at(1),sp.Rational(1,2))
        with self.assertRaisesRegex(ValueError,'peso de un impulso'):
            analyze('Dirac(t)',period=sp.S.One,condition=sp.Ne(T,0))

    def test_unresolved_continuous_coefficient_is_not_misreported_as_exact(self):
        from signallab_pc.series_algebra import ContinuousSeries,analyze
        from signallab_pc.symbolic import T
        coefficient=sp.Integral(sp.Function('f')(T)*sp.exp(-2*sp.pi*sp.I*K*T),(T,0,1))
        series=ContinuousSeries(coefficient,sp.S.One,sp.S.Zero,False)
        self.assertFalse(series.evaluated)
        self.assertTrue(series.partial(sp.S.One).has(sp.Sum,sp.Integral))
        for harmonic in (-sp.S.One,sp.S.Half):
            with self.assertRaisesRegex(ValueError,'no negativo'):series.partial(harmonic)
            with self.assertRaisesRegex(ValueError,'no negativo'):series.coefficients(harmonic)
        unresolved=analyze(sp.Function('f')(T),period=sp.S.One)
        self.assertFalse(unresolved.evaluated);self.assertTrue(unresolved.coefficient.has(sp.Integral))

    def test_aliased_tones_have_only_four_lines_and_exact_series_coefficients(self):
        from signallab_pc.impulse_pairs import distribution_parts
        n=np.arange(-9,87)
        values=np.sin(np.pi*n/16+np.pi/6)+np.cos(16*np.pi*n/3+np.pi/3)+np.cos(32*np.pi*n/3+np.pi/4)
        expected=np.exp(-2j*np.pi*np.outer(np.arange(96),n)/96)@values/96
        series=execute(dict(operation='discrete_fourier_series',expression=TONES,start='-9',period='96'))
        expression=restore(series['cas_encoded'])
        np.testing.assert_allclose([complex(expression.subs(K,k)) for k in range(96)],expected,atol=5e-13)
        self.assertEqual(expression.subs(K,-3),expression.subs(K,93))
        result=execute(dict(operation='dtft_expression',expression=TONES,lower='-oo',upper='oo'))
        self.assertTrue(result['evaluated'] and result['distribution'])
        ordinary,lines=distribution_parts(parse(result['result']),W,-sp.pi,sp.pi,right_open=True)
        self.assertEqual(ordinary,0);self.assertEqual(len(lines),4)
        for frequency,weight in lines:
            k=int(frequency/(2*sp.pi)*96)%96
            self.assertAlmostEqual(complex(weight)/(2*np.pi),expected[k],places=10)

    def test_general_period_uses_actual_global_indices_and_exact_samples(self):
        request=dict(operation='discrete_fourier_series',samples=['1/3','sqrt(2)','i'],start='-2',period='3')
        coefficient=restore(execute(request)['cas_encoded'])
        expected=np.exp(-2j*np.pi*np.outer(np.arange(3),[-2,-1,0])/3)@np.array([1/3,np.sqrt(2),1j])/3
        np.testing.assert_allclose([complex(coefficient.subs(K,k)) for k in range(3)],expected,atol=1e-14)

    def test_declared_period_can_differ_from_a_tones_natural_period(self):
        from signallab_pc.symbolic import N
        for source in ('cos(pi*n/2)','Step(n)'):
            r=execute(dict(operation='discrete_fourier_series',expression=source,start='-1',period='3'))
            indices=np.arange(-1,2);values=np.array([complex(parse(source).subs(N,int(n))) for n in indices])
            expected=np.exp(-2j*np.pi*np.outer(np.arange(3),indices)/3)@values/3
            np.testing.assert_allclose([complex(restore(r['cas_encoded']).subs(K,k)) for k in range(3)],expected,atol=1e-14)
        for changes in ({'period':'0'},{'start':'1/2'},{'expression':'cos(t)'},{'samples':['1'],'period':'3'}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                execute(dict(operation='discrete_fourier_series',expression='cos(pi*n/2)',start='0',period='4')|changes)

    def test_one_sided_tones_keep_the_selected_support(self):
        from signallab_pc.symbolic import N
        from signallab_pc.periodic_signals import PVCot
        source='cos(pi*n/2)'
        for low,high,active in (('2','oo',lambda n:n>=2),('-oo','-1',lambda n:n<=-1)):
            result=execute(dict(operation='dtft_expression',expression=source,lower=low,upper=high))
            self.assertTrue(result['evaluated']);self.assertTrue(parse(result['result']).has(PVCot))
            recovered=execute(dict(operation='inverse_dtft_expression',expression=result['result']))
            self.assertTrue(recovered['evaluated'])
            for n in range(-5,7):
                self.assertEqual(sp.simplify(parse(recovered['result']).subs(N,n)),sp.cos(sp.pi*n/2) if active(n) else 0)

    def test_formula_presentation_does_not_confuse_an_additive_delta_with_a_product(self):
        from signallab_pc.signal_notation import source
        from signallab_pc.symbolic import N
        original=parse('exp(i*pi*n/2)*(Step(n-1)+2*Impulse(n))')
        displayed=parse(source(original))
        for n in range(-4,7):self.assertEqual(sp.simplify(displayed.subs(N,n)-original.subs(N,n)),0)

    def test_spectral_workflow_matches_circular_convolution_finite_and_live(self):
        from signallab_pc.experimental_signal import ExperimentalClock,ExperimentalContext,SampleBlock
        from signallab_pc.live_workflow import compile_live_workflow
        from signallab_pc.project import Project
        from signallab_pc.workflow_application import WorkflowDefinition,run_workflow
        n=16;indices=np.arange(n);weights=np.exp(-2j*np.pi*indices/n) # delay by one bin-phase ramp
        response=Signal(np.fft.fftshift(weights),-np.pi,2*np.pi/n,'rad/muestra','H','frequency',metadata={'operation':'frequency_filter'})
        rng=np.random.default_rng(15);values=rng.normal(size=3*n)+1j*rng.normal(size=3*n)
        expected=np.roll(values.reshape(-1,n),1,axis=1).ravel()
        project=Project();h=project.add(response);x=project.add(Signal(values,7,metadata={'sample_rate_hz':64.}))
        flow=WorkflowDefinition(dict(schema=1,title='Máscara compleja',inputs=['sdr','h'],outputs=['y'],steps=[dict(id='y',operation='spectral_filter',inputs=['sdr','h'],parameters={'window_length':n})]))
        receipt=run_workflow(project,flow,{'sdr':x,'h':h})
        finite=project.get(receipt.outputs['y']);np.testing.assert_allclose(finite.values,expected,atol=2e-14)
        self.assertEqual(finite.origin,7);self.assertEqual(finite.metadata['sample_rate_hz'],64.)
        live=compile_live_workflow(project,flow,{'h':h},'sdr','y');state=None;actual=[]
        context=ExperimentalContext(ExperimentalClock(64.))
        for start,stop in ((0,5),(5,27),(27,48)):
            block,state=live.process(SampleBlock(values[start:stop],7+start,context),state)
            if block is not None:actual.extend(block.values)
        np.testing.assert_allclose(actual,expected,atol=2e-14)

    def test_filter_formula_cutoff_and_grid_validation(self):
        from signallab_pc.spectral_filter_workflow import finite,mask
        response=Signal([0,0,1,0,0],-np.pi,np.pi/2,'rad/muestra','H','frequency',
                        'where(abs(w)<=pi/4,1,0)',{'operation':'frequency_filter'})
        n=16;t=np.arange(n);signal=Signal(np.exp(2j*np.pi*t/n)+np.exp(8j*np.pi*t/n))
        np.testing.assert_allclose(finite(signal,response,n).values,np.exp(2j*np.pi*t/n),atol=1e-13)
        with self.assertRaisesRegex(ValueError,'ciclo'):
            mask(response.copy_with(step=.1),n)

    def test_spectral_filter_checks_clock_and_flushes_finite_tail(self):
        from signallab_pc.spectral_filter_workflow import finite,StreamingSpectralFilter
        from signallab_pc.experimental_signal import ExperimentalClock,ExperimentalContext,SampleBlock
        h=Signal(np.ones(8),0,np.pi/4,'rad/muestra','H','frequency',metadata={'period_s':1/8,'operation':'frequency_filter'})
        source=Signal([1,-1,2j],-2)
        result=finite(source,h,8)
        np.testing.assert_allclose(result.values,source.values,atol=1e-14)
        self.assertEqual(result.metadata['sample_rate_hz'],8)
        with self.assertRaisesRegex(ValueError,'no coincide'):
            finite(source.copy_with(metadata={'sample_rate_hz':4}),h,8)
        processor=StreamingSpectralFilter.prepare(h,8)
        with self.assertRaisesRegex(ValueError,'no coincide'):
            processor.process(SampleBlock(source.values,0,ExperimentalContext(ExperimentalClock(4))))
        output,state=processor.process(SampleBlock(source.values,0,ExperimentalContext(ExperimentalClock(8))))
        self.assertIsNone(output);np.testing.assert_array_equal(state.pending,source.values)

    def test_frequency_grid_and_live_resource_failures_are_actionable(self):
        from signallab_pc.spectral_filter_workflow import finite,mask,StreamingSpectralFilter
        from signallab_pc.experimental_signal import ExperimentalClock,ExperimentalContext,SampleBlock,MAX_BLOCK_SAMPLES
        from signallab_pc.execution import ExecutionContext
        from signallab_pc.jobs import OperationCancelled
        from threading import Event
        h=Signal([0,1,1,1,2],-np.pi,np.pi/2,'rad/muestra','H','frequency')
        # The repeated endpoint represents a single bin with average weight.
        self.assertAlmostEqual(mask(h,4)[2],1.)
        extreme=Signal([1e308,-1e308,1e308,-1e308],0,np.pi/2,'rad/muestra','H','frequency')
        weights=mask(extreme,8)
        self.assertTrue(np.isfinite(weights).all());self.assertEqual(weights[1],0.)
        with self.assertRaisesRegex(ValueError,'rad/muestra'):mask(Signal(h.values,h.origin,h.step,'rad/s','H','frequency'),4)
        with self.assertRaisesRegex(ValueError,'crecientes'):mask(h.copy_with(step=-np.pi/2),4)
        with self.assertRaisesRegex(ValueError,'discreta'):finite(Signal([1,2],0,1,'s','x','continuous'),h,4)
        context=ExperimentalContext(ExperimentalClock(8.));processor=StreamingSpectralFilter.prepare(h,4)
        cancel=Event();cancel.set()
        with self.assertRaises(OperationCancelled):processor.process(SampleBlock(np.ones(4),0,context),execution=ExecutionContext(cancel=cancel))
        # A direct caller must not combine a valid maximal block and a
        # pending window into an output beyond the public block contract.
        n=MAX_BLOCK_SAMPLES//4+1;large=StreamingSpectralFilter.prepare(h,n)
        _,state=large.process(SampleBlock(np.ones(n-1),0,context))
        with self.assertRaisesRegex(ValueError,'límite'):
            large.process(SampleBlock(np.ones(MAX_BLOCK_SAMPLES),n-1,context),state)
