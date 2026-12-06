import unittest

import numpy as np
import sympy as sp

from signallab_pc.cas_engine import restore
from signallab_pc.symbolic import W,execute,parse
from signallab_pc.series_algebra import K
from signallab_pc.model import Signal


TONES='sin(pi*n/16+pi/6)+cos(16*pi*n/3+pi/3)+cos(32*pi*n/3+pi/4)'


class FourierAndSpectralFilter(unittest.TestCase):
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
