import unittest

import numpy as np
from scipy.signal import lfilter, upfirdn

from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.filters import Transfer
from signallab_pc.live_workflow import compile_live_workflow
from signallab_pc.project import Project
from signallab_pc.workflow_application import WorkflowDefinition


class LiveWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        self.system = self.project.add(Transfer([.25,.5],[1,-.3]))
        self.document = dict(schema=1,title='SDR en vivo',inputs=['sdr','h'],outputs=['conversion'],steps=[
            dict(id='filtro',operation='exp_filter',inputs=['sdr','h'],parameters={}),
            dict(id='conversion',operation='exp_convert',inputs=['filtro'],parameters={'offset_hz':64,'down':3})])

    def plan(self):
        return compile_live_workflow(self.project,WorkflowDefinition(self.document),{'h':self.system},'sdr','conversion')

    def test_blocks_match_independent_filter_mixer_and_decimation_and_restart(self):
        plan = self.plan()
        initial = self.project.headers()
        context = ExperimentalContext(ExperimentalClock(768), center_hz=433e6)
        samples = (.3+.1j)*np.exp(2j*np.pi*np.arange(257)/12)
        split = (0,11,12,82,len(samples))
        outputs = []
        state = None
        for start,stop in zip(split[:-1],split[1:]):
            block,state = plan.process(SampleBlock(samples[start:stop],start,context),state)
            if block is not None:
                outputs.append(block)
        self.assertEqual(outputs[0].context.clock.sample_rate_hz,256)
        self.assertEqual(outputs[0].context.center_hz,433e6+64)
        taps = plan.stages[-1][-1].rate_plan.taps
        mixed = lfilter([.25,.5],[1,-.3],samples)*np.exp(-2j*np.pi*np.arange(len(samples))/12)
        expected = upfirdn(taps,mixed,down=3)[:(len(samples)+2)//3]
        np.testing.assert_allclose(np.concatenate([row.values for row in outputs]),expected,atol=2e-14)
        restarted,_ = plan.process(SampleBlock(samples,512,context,'restart',0),state)
        self.assertEqual(restarted.discontinuity,'restart')
        np.testing.assert_allclose(restarted.values,expected,atol=2e-14)
        self.assertEqual(self.project.headers(),initial)

    def test_rejects_finite_tail_and_non_streaming_operations(self):
        self.document['steps'][-1]['parameters']['flush'] = True
        with self.assertRaisesRegex(ValueError,'vaciado'):
            self.plan()
        self.document['steps'][-1].update(operation='dft',parameters={})
        with self.assertRaisesRegex(ValueError,'registro completo'):
            self.plan()
