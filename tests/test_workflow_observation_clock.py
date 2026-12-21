"""Compare workflow planning with execution on nonuniform acquisition records."""
import unittest

import numpy as np

from signallab_pc.dsp_application import FIRRequest, apply_fir
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.operations import dft
from signallab_pc.project import Project
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, validate_workflow


def step(label, operation, *inputs, **parameters):
    return dict(id=label, operation=operation, inputs=list(inputs), parameters=parameters)


def flow(bindings, steps):
    return WorkflowDefinition(dict(schema=1, title='Medición de adquisición', inputs=list(bindings),
                                   steps=steps, outputs=[steps[-1]['id']]))


class WorkflowObservationClockTests(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        self.t = np.arange(32)/16 + .012*np.sin(np.arange(32))
        self.source = Signal(np.cos(6*np.pi*self.t), -8, metadata={
            'irregular_time_grid': True, 'observation_times_s': self.t.tolist()})
        self.x = self.project.add(self.source)
        self.fir = Transfer([.25,.5,.25], [1])
        self.h = self.project.add(self.fir)
        self.mask = self.project.add(Signal(np.ones(16), -np.pi, np.pi/8, 'rad/muestra',
            'H', 'frequency', metadata={'operation':'frequency_filter'}))

    def test_explicit_times_override_nominal_rate_in_streams_and_measurements(self):
        from signallab_pc.experimental_signal import SampleBlock, ExperimentalClock, ExperimentalContext
        from signallab_pc.experimental_measurements import measure_record
        self.source.metadata['sample_rate_hz'] = 16.
        context = ExperimentalContext(ExperimentalClock(16.,-8))
        for override in (None,context):
            with self.assertRaisesRegex(ValueError,'uniforme'):
                SampleBlock.from_signal(self.source,context=override,start=3,stop=5)
        report = measure_record(self.source)
        self.assertIsNone(report['sample_rate_hz'])
        self.assertNotIn('duration_s',report)
        self.assertNotIn('held_record_energy',report)
        self.assertAlmostEqual(report['record_energy']['value'],float(np.vdot(self.source.values,self.source.values).real))
        nominal = Signal(self.source.values,-8,metadata={'sample_rate_hz':16.,'clock_is_nominal':True,
                                                         'observation_times_s': self.t.tolist()})
        self.assertEqual(measure_record(nominal)['duration_s'],2.)
        np.testing.assert_array_equal(SampleBlock.from_signal(nominal).values,self.source.values)

    def test_experimental_steps_reject_irregular_input_before_publication(self):
        self.source.metadata['sample_rate_hz'] = 16.
        record = self.project.add(self.source)
        before = self.project.document()
        for stage in [step('y','exp_interval','x',first_sample=2,stop_sample=12),
                      step('y','exp_filter','x','h'),step('y','exp_stft','x'),
                      step('y','exp_convert','x',mode='duc',offset_hz=1.,up=1,down=1)]:
            bindings = {'x':record}
            if 'h' in stage['inputs']:
                bindings['h'] = self.h
            definition = flow(bindings,[stage])
            for action in (validate_workflow,run_workflow):
                with self.subTest(operation=stage['operation'], action=action.__name__):
                    with self.assertRaisesRegex(ValueError,'uniforme'):
                        action(self.project,definition,bindings)
                    self.assertEqual(self.project.document(),before)

    def test_preflight_rejects_assumed_hz_even_after_an_intermediate_step(self):
        cases = [
            ({'x':self.x}, [], 'x'),
            ({'x':self.x}, [step('g','signal_gain','x',factor=[3,0])], 'g'),
            ({'x':self.x}, [step('s','dft','x'),step('r','idft','s')], 'r'),
            ({'s':self.project.add(dft(self.source))}, [step('r','idft','s')], 'r'),
            ({'x':self.x,'h':self.h}, [step('y','apply_fir','x','h',mode='valid')], 'y'),
            ({'x':self.x,'h':self.mask}, [step('y','spectral_filter','x','h',window_length=16)], 'y'),
            ({'x':self.x,'w':self.project.add(Signal(np.ones(32),-8))},
             [step('y','signal_product','w','x')], 'y'),
        ]
        before = self.project.document()
        for bindings, steps, source in cases:
            definition = flow(bindings, steps + [step('density','psd',source,method='periodogram',rate=16)])
            for action in (validate_workflow,run_workflow):
                with self.subTest(action=action.__name__,steps=steps):
                    with self.assertRaisesRegex(ValueError,'Etapa density.*uniforme'):
                        action(self.project,definition,bindings)
                    self.assertEqual(self.project.document(),before)

    def test_fir_crop_and_tail_distinguish_observations_from_padding(self):
        expected = np.convolve(self.source.values,[.25,.5,.25])
        for mode,rows in [('same',slice(0,32)),('valid',slice(2,32)),('full',slice(0,34))]:
            out = apply_fir(FIRRequest(self.source,self.fir,mode))
            np.testing.assert_allclose(out.values,expected[rows],atol=1e-14)
            self.assertTrue(out.metadata['irregular_time_grid'])
            if mode == 'full':
                self.assertNotIn('observation_times_s',out.metadata)
            else:
                self.assertEqual(out.metadata['observation_times_s'],self.t[rows].tolist())
        timed = Transfer([.5,.5],[1],sample_period_s=1/16)
        with self.assertRaisesRegex(ValueError,'uniforme'):
            apply_fir(FIRRequest(self.source,timed,'same'))
        bindings = {'x':self.x, 'h':self.project.add(timed)}
        with self.assertRaisesRegex(ValueError,'Etapa y.*uniforme'):
            validate_workflow(self.project,flow(bindings,[step('y','apply_fir','x','h')]),bindings)

    def test_index_domain_pipeline_preserves_values_and_observation_order(self):
        bindings = {'x':self.x,'h':self.mask,'fir':self.h}
        steps = [step('g','signal_gain','x',factor=[2,0]),
                 step('f','spectral_filter','g','h',window_length=16),
                 step('y','apply_fir','f','fir',mode='valid')]
        receipt = run_workflow(self.project,flow(bindings,steps),bindings)
        result = self.project.get(receipt.outputs['y'])
        self.assertEqual(result.metadata['observation_times_s'], self.t[2:].tolist())
        self.assertEqual(result.origin,-6)
        np.testing.assert_allclose(result.values,np.convolve(self.source.values,[.5,1,.5],'valid'),atol=1e-14)

    def test_fixed_outputs_retain_times_without_assigning_instants_to_filter_tail(self):
        from signallab_pc.fixed_filter import FilterFormats, FixedFilterRequest, execute_filter
        from signallab_pc.fixed_quantization import QuantizationSpec, quantify
        from signallab_pc.precision import Encoding
        encoding = Encoding('fixed',4,12,'nearest_even')
        study, = quantify(self.source,[QuantizationSpec(encoding)])
        self.assertEqual(study.output.metadata['observation_times_s'],self.t.tolist())
        self.assertEqual(study.error.metadata['observation_times_s'],self.t.tolist())
        self.assertIsNot(study.error.metadata['observation_times_s'],study.output.metadata['observation_times_s'])
        expected = np.rint(self.source.values.real*4096)/4096
        np.testing.assert_array_equal(study.output.values,expected)
        formats = FilterFormats(encoding,encoding,encoding,encoding)
        for tail in (0,2):
            result = execute_filter(self.fir,self.source,FixedFilterRequest(formats,tail=tail))
            self.assertTrue(result.output.metadata['irregular_time_grid'])
            self.assertEqual(len(result.output.values),32+tail)
            if tail:
                self.assertNotIn('observation_times_s',result.output.metadata)
            else:
                self.assertEqual(result.output.metadata['observation_times_s'],self.t.tolist())

    def test_physical_comparison_does_not_construct_nominal_coordinates(self):
        from signallab_pc.comparison_core import physical_axis
        metadata = dict(self.source.metadata,sample_rate_hz=16,time_start_s=0.)
        inconsistent = self.source.copy_with(metadata=metadata)
        with self.assertRaisesRegex(ValueError,'uniforme'):
            physical_axis(inconsistent)
        key = self.project.add(inconsistent)
        bindings = {'x':self.x,'y':key}
        comparison = flow(bindings,[step('error','compare','x','y',alignment='physical')])
        with self.assertRaisesRegex(ValueError,'Etapa error.*uniforme'):
            validate_workflow(self.project,comparison,bindings)
