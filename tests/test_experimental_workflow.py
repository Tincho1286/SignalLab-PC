"""Finite experimental workflow lineage, scientific oracles and admission."""

from threading import Event
from unittest import TestCase

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.workflow_application import WorkflowDefinition, prepare_workflow, run_workflow, validate_workflow
from signallab_pc.workflow_fields import FIELDS, initial


def stage(name, operation, inputs, **parameters):
    return dict(id=name, operation=operation, inputs=inputs, parameters=parameters)


def definition(steps, outputs, inputs=()):
    return WorkflowDefinition(dict(schema=1, title='Tono y conversión comparados',
                                   inputs=list(inputs), steps=steps, outputs=list(outputs)))


class ExperimentalWorkflowTests(TestCase):
    def model(self):
        return definition([
            stage('tone', 'exp_generate', [], kind='tone', sample_rate_hz=8192., samples=128,
                  first_index=-8, start_s=-1/1024, center_hz=433e6, frequency_hz=1024., amplitude=.5),
            stage('part', 'exp_interval', ['tone'], first_sample=8, stop_sample=120),
            stage('baseband', 'exp_convert', ['part'], mode='ddc', offset_hz=1024., down=2),
            stage('scaled', 'exp_normalize', ['baseband'], mode='power', target=1.),
            stage('measure', 'exp_measure', ['scaled'], maximum_peaks=0),
        ], ['part','baseband','scaled','measure'])

    def test_workflow_uses_the_original_clock_and_matches_a_dense_ddc_oracle(self):
        project = Project()
        request = self.model()
        receipt = validate_workflow(project, request, {})
        self.assertEqual(receipt['outputs'], ['part','baseband','scaled','measure'])
        self.assertEqual(project.headers(), [])
        saved = run_workflow(project, request, {})
        left, reduced, normalized = (project.get(saved.outputs[key]) for key in ('part','baseband','scaled'))

        n = np.arange(112)
        np.testing.assert_allclose(left.values, .5*np.exp(1j*np.pi*n/4), atol=4e-14)
        self.assertEqual(left.origin, 0)
        self.assertEqual(left.metadata['time_start_s'], 0)
        bins = np.arange(-20, 21)
        fir = np.sinc(.5*bins)*np.kaiser(41, 5)
        fir /= fir.sum()
        oracle = np.convolve(np.full(112,.5), fir)[:112:2]
        np.testing.assert_allclose(reduced.values, oracle, atol=4e-14)
        self.assertEqual(reduced.metadata['sample_rate_hz'], 4096.)
        self.assertEqual(reduced.metadata['center_frequency_hz'], 433e6+1024)
        np.testing.assert_allclose(normalized.values, oracle/np.sqrt(np.mean(oracle**2)), atol=6e-14)
        self.assertEqual(normalized.metadata['amplitude_units'], '1')
        metrics = project.get(saved.outputs['measure'])
        self.assertAlmostEqual(metrics['average_power']['value'], 1.)
        self.assertEqual(metrics['sample_count'], len(oracle))
        parents = {row['id']: row['parents'] for row in project.headers()}
        self.assertEqual(parents[saved.outputs['baseband']], [saved.outputs['part']])
        self.assertEqual(parents[saved.outputs['measure']], [saved.outputs['scaled']])

    def test_generation_editor_defaults_are_executable_and_multitone_is_typed(self):
        from signallab_pc.experimental_workflow import generation_plan

        spec = FIELDS['exp_generate']
        for kind, branch in spec.branches.items():
            self.assertEqual(generation_plan({'kind':kind, **initial(branch)}).kind, kind)
        self.assertEqual(generation_plan({'kind':'multitone', **initial(spec.branches['multitone'])}).tones,
                         ((1.,1000.,0.),))

    def test_workflow_rejects_mismatched_clock_and_never_publishes_partial_outputs(self):
        project = Project()
        invalid = project.add(Signal([1,2,3]))
        request = definition([stage('output','exp_convert',['input'], offset_hz=10.)], ['output'], ['input'])
        with self.assertRaisesRegex(ValueError, 'requieren Fs'):
            validate_workflow(project, request, {'input':invalid})
        valid = project.add(Signal([1,2,3], metadata={'sample_rate_hz':10.}))
        with self.assertRaisesRegex(ValueError, 'Nyquist'):
            run_workflow(project, request, {'input':valid})
        original = project.headers()
        with self.assertRaises(ResourceLimitError):
            run_workflow(project, self.model(), {}, context=ExecutionContext(max_work_bytes=128))
        self.assertEqual(project.headers(), original)
        cancel = Event()
        computed = prepare_workflow(project, self.model(), {}, context=ExecutionContext(cancel=cancel))
        cancel.set()
        with self.assertRaises(OperationCancelled):
            computed.publish(project)
        self.assertEqual(project.headers(), original)

    def test_path_based_capture_and_transmission_are_absent_from_workflow_contract(self):
        for operation in ('instrument-capture', 'sdr_capture', 'transmit_burst'):
            with self.assertRaises(ValueError):
                definition([stage('out', operation, [])], ['out'])
        with self.assertRaises(ValueError):
            definition([stage('out', 'exp_generate', [], kind='tone', sample_rate_hz=32., samples=8,
                              path='unsafe.sigmf')], ['out'])

    def test_wavelet_workflow_retains_reference_and_commits_the_haar_result(self):
        project = Project()
        grid = dict(origin=-2, metadata={'sample_rate_hz':8., 'time_start_s':-.25, 'amplitude_units':'V'})
        clean = np.repeat([2., -.5, 1., -4.], 2)
        signal_id = project.add(Signal(clean+np.tile([.5, -.5], 4), **grid))
        clean_id = project.add(Signal(clean, **grid))
        selection = {'signal':signal_id, 'reference':clean_id}
        spec = definition([stage('out', 'exp_wavelet', ['signal','reference'], mode='denoise', wavelet='haar',
                                 level=1, threshold=1.)], ['out'], ['signal','reference'])
        original = project.headers()
        cancel = Event()
        computed = prepare_workflow(project, spec, selection, context=ExecutionContext(cancel=cancel))
        cancel.set()
        with self.assertRaises(OperationCancelled):
            computed.publish(project)
        self.assertEqual(project.headers(), original)
        receipt = run_workflow(project, spec, selection)
        output = project.get(receipt.outputs['out'])
        np.testing.assert_allclose(output.values, clean, atol=1e-14)
        self.assertEqual(output.metadata['wavelet_metrics']['reference_errors']['input']['rms'], .5)
        self.assertEqual(output.metadata['sample_rate_hz'], 8.)
        self.assertEqual(project.headers('signal')[-1]['parents'], [signal_id, clean_id])
