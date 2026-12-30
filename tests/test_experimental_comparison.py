"""Independent oracles for model/experiment alignment and preserved measurements."""

from dataclasses import replace
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase

import numpy as np

from signallab_pc import session
from signallab_pc.comparison_application import ComparisonRequest, comparison_request, run_comparison, store_comparison
from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_comparison import ExperimentAlignment
from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.iq_encoding import IQEncoding
from signallab_pc.jobs import OperationCancelled
from signallab_pc.project import Project
from signallab_pc.sigmf_storage import open_sigmf, save_sigmf
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, validate_workflow


def records():
    index = np.arange(64)
    a = np.exp(1j*math.tau*128*index/2048)
    error = .02+.01*(-1.)**index
    b = .5*(a+error)*np.exp(-1j*(.4+math.tau*80*index/2048))
    simulated = ExperimentalContext(ExperimentalClock(2048, -8, 0., 'synthetic'), device='tone-model',
                                    center_hz=433e6, amplitude_units='V', calibrated_watts_per_unit2=4.)
    recorded = ExperimentalContext(ExperimentalClock(2000, 20, .125, 'recorded', 2e-6), device='pre-recorded-fixture',
                                   center_hz=433e6+96, bandwidth_hz=320., amplitude_units='counts',
                                   calibrated_watts_per_unit2=16., gain_db=3.)
    return SampleBlock(a, -8, simulated).to_signal('Modelo'), SampleBlock(b, 20, recorded).to_signal('Registro'), 2*error


def adjustment():
    return ExperimentAlignment(time_shift_s=-.125, clock_ppm=24000, frequency_reference='center',
                               frequency_shift_hz=-16, phase_rad=.4, amplitude_reference='calibrated')


class ExperimentalComparisonTests(TestCase):
    def test_explicit_null_amplitude_cannot_override_experimental_units(self):
        from signallab_pc.experimental_comparison import _input_description

        source, _, _ = records()
        source.metadata['amplitude_units'] = None
        with self.assertRaisesRegex(ValueError, 'unidad de amplitud'):
            _input_description(source)
        del source.metadata['amplitude_units']
        self.assertEqual(_input_description(source)['experimental_reference']['amplitude_units'], 'V')

    def test_replay_model_with_clock_rf_and_calibration_and_store_verified_report(self):
        model, recorded, expected = records()
        project = Project()
        with TemporaryDirectory() as folder:
            path = Path(folder)/'measurement.sigmf'
            save_sigmf(recorded, path, IQEncoding('cf64_le'))
            replayed = open_sigmf(path).read_signal()
            np.testing.assert_array_equal(replayed.values, recorded.values)
            a, b = project.add(model), project.add(replayed)
            request = ComparisonRequest(a, b, alignment='experimental', experiment=adjustment())
            run = run_comparison(project, request)
            coordinates = np.arange(64)/2048
            np.testing.assert_array_equal(run.data['trace']['coordinates'], coordinates)
            np.testing.assert_allclose(run.data['trace']['error'], expected, atol=8e-14)
            basis = run.document['experimental_basis']
            self.assertEqual(basis['total_frequency_shift_hz'], 80)
            self.assertEqual(basis['rate_b_aligned_hz'], 2048)
            self.assertEqual(basis['power_units'], 'W')
            self.assertAlmostEqual(basis['powers']['a']['value'], 4.)
            self.assertAlmostEqual(basis['powers']['residual_centered']['value'], .02**2)
            self.assertEqual(basis['record_b']['time_uncertainty_s'], 2e-6)
            self.assertIsNone(basis['record_b']['simulated'])
            self.assertIn('Potencia del residuo sin su media', run.document['report'])
            np.testing.assert_array_equal(project.get(b).values, recorded.values)

            saved = store_comparison(project, run)
            output = Path(folder)/'comparison.slproj'
            session.save(output,project,session.empty_workspace())
            reopened, _ = session.load(output)
            recovered = comparison_request(reopened, saved)
            self.assertEqual(recovered, request)
            replay = run_comparison(reopened, recovered)
            self.assertEqual(replay.document['experimental_basis'], basis)
            np.testing.assert_array_equal(replay.data['trace']['error'], run.data['trace']['error'])

    def test_missing_calibration_unknown_center_and_aliasing_refuse_unsupported_corrections(self):
        model, recorded, _ = records()
        project = Project()
        a, b = project.add(model), project.add(recorded)
        with self.assertRaisesRegex(ValueError, 'amplitud compatibles'):
            run_comparison(project, ComparisonRequest(a,b,alignment='experimental',experiment=ExperimentAlignment()))
        with self.assertRaisesRegex(ValueError, 'Nyquist'):
            run_comparison(project, ComparisonRequest(a,b,alignment='experimental',
                           experiment=replace(adjustment(), frequency_shift_hz=840.)))
        context = ExperimentalContext(ExperimentalClock(2048, anchor_time_s=0.), amplitude_units='V')
        c = project.add(SampleBlock([1],0,context).to_signal())
        with self.assertRaisesRegex(ValueError, 'frecuencia central'):
            run_comparison(project, ComparisonRequest(a,c,alignment='experimental',
                           experiment=ExperimentAlignment(frequency_reference='center')))
        with self.assertRaisesRegex(ValueError, 'tasa positiva'):
            ExperimentAlignment(clock_ppm=-1e6)
        with self.assertRaisesRegex(ValueError, 'ajustes explícitos'):
            ComparisonRequest(a,b,alignment='experimental')
        self.assertEqual(len(project.headers()), 3)

    def test_no_physical_overlap_and_cancellation_are_independent_of_input_amplitude(self):
        model, recorded, _ = records()
        project = Project()
        a, b = project.add(model), project.add(recorded)
        request = ComparisonRequest(a,b,alignment='experimental',experiment=replace(adjustment(),time_shift_s=1.))
        run = run_comparison(project, request)
        self.assertEqual(run.document['metrics']['count'],0)
        self.assertEqual(run.document['experimental_basis']['powers'],dict(a=None,b=None,residual_centered=None))
        cancel=Event();cancel.set()
        with self.assertRaises(OperationCancelled):
            store_comparison(project,run,context=ExecutionContext(cancel=cancel))
        self.assertEqual(len(project.headers()),2)

    def test_workflow_preflight_and_runtime_share_explicit_alignment(self):
        project=Project()
        model, recorded, expected=records()
        a,b=project.add(model),project.add(recorded)
        request=ComparisonRequest(a,b,'experimental',experiment=adjustment())
        workflow=WorkflowDefinition({'schema':1,'title':'Comparación calibrada','inputs':['model','acquired'],
            'steps':[{'id':'error','inputs':['model','acquired'],'operation':'compare','parameters':request.settings()}],
            'outputs':['error']})
        bindings={'model':a,'acquired':b}
        self.assertEqual(validate_workflow(project,workflow,bindings)['outputs'],['error'])
        result=run_workflow(project,workflow,bindings)
        self.assertAlmostEqual(project.get(result.outputs['error'])['metrics']['rms'],float(np.sqrt(np.mean(expected**2))))
