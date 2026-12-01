import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import numpy as np

from signallab_pc import session
from signallab_pc.communications_storage import decode_bits, load_experiment
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.project import Project
from signallab_pc.project_reporting import build_report
from signallab_pc.rf_network import RFNetwork
from signallab_pc.rf_storage import store_network
from signallab_pc.touchstone import read_touchstone
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, workflow_definition
from signallab_pc.workflow_examples import ROOT as EXAMPLES


def rf_input(project):
    return store_network(project, read_touchstone(EXAMPLES / 'rf-attenuator.s2p'))


def example(name):
    return json.loads((EXAMPLES / name).read_text(encoding='utf-8'))


class ProjectLinkWorkflowTests(unittest.TestCase):
    def test_bpsk_errors_and_evm_match_a_constant_phase_inversion(self):
        project = Project()
        document = example('communications-comparison.json')
        workflow = WorkflowDefinition(document)
        # Construction and export both isolate nested stage definitions.
        edited = workflow.document()
        edited['steps'][1]['parameters']['specification']['channel_pipeline']['stages'][0]['parameters']['phase_rad'] = 0
        run = run_workflow(project, workflow, {})
        baseline, inverted, comparison = (run.outputs[name] for name in ('reference', 'inverted', 'quality'))
        clean, rotated = (load_experiment(project, key) for key in (baseline, inverted))
        bits = decode_bits(project.get(clean.records['input_bits'])).values
        self.assertEqual(len(bits), 32)
        np.testing.assert_array_equal(decode_bits(project.get(rotated.records['input_bits'])).values, bits)
        np.testing.assert_array_equal(decode_bits(project.get(clean.records['output_bits'])).values, bits)
        np.testing.assert_array_equal(decode_bits(project.get(rotated.records['output_bits'])).values, 1 ^ bits)
        expected = 1 - 2 * bits.astype('int8')
        tx = project.get(clean.records['tx'])
        np.testing.assert_allclose(tx.values, np.repeat(expected / 2, 4), atol=2e-14)
        np.testing.assert_allclose(project.get(rotated.records['observed']).values, -expected, atol=2e-14)
        self.assertEqual(tx.metadata['sample_rate_hz'], 8000.)
        quality = project.get(comparison)['metrics']
        self.assertEqual((quality['baseline']['ber'], quality['baseline']['ser']), (0, 0))
        self.assertEqual((quality['variant']['ber'], quality['variant']['ser']), (1, 1))
        self.assertAlmostEqual(quality['difference']['evm'], 200, delta=5e-12)
        self.assertEqual(project.dependencies()[comparison], (baseline, inverted))
        self.assertEqual(project.describe(comparison)['status'], 'measured')

    def test_rf_loading_noise_conversion_saved_lineage_and_headless_replay(self):
        project = Project()
        network_id = rf_input(project)
        definition = WorkflowDefinition(example('rf-digital-link.json'))
        bindings = {'network': network_id}
        result = run_workflow(project, definition, bindings)
        budget_id, experiment = (result.outputs[name] for name in ('budget', 'digital'))
        budget = project.get(budget_id)
        unmatched = project.get(result.outputs['unmatched'])
        loaded_power = .5**2 * (1 - (1/3)**2)
        received = -108 - 20 + 10 * math.log10(.5**2)
        kT = 1.380649e-23 * 290
        density = 10 * math.log10(1000 * kT)
        eb_n0 = received - density - 10 * math.log10(2000)
        self.assertAlmostEqual(unmatched['adaptation']['power_gain_db'], 10 * math.log10(loaded_power), delta=2e-13)
        self.assertAlmostEqual(unmatched['adaptation']['center_input_reflection'][0], 1/12, delta=2e-14)
        self.assertAlmostEqual(budget['adaptation']['power_gain_db'], 10 * math.log10(.5**2), delta=2e-13)
        self.assertLess(abs(complex(*budget['adaptation']['center_input_reflection'])), 2e-14)
        self.assertAlmostEqual(budget['link_budget']['noise']['input_noise_dbm'], density + 10 * math.log10(4000),
                               delta=2e-12)
        self.assertAlmostEqual(budget['link_budget']['received_at_antenna_dbm'], received, delta=2e-12)
        stored = load_experiment(project, experiment)
        self.assertAlmostEqual(stored.report['channel']['eb_n0_db'], eb_n0, delta=2e-12)
        self.assertAlmostEqual(stored.report['channel']['n0'], 10**(-eb_n0/10), delta=2e-13)
        calibration = stored.records['rf_calibration']
        self.assertEqual(project.get(calibration)['occupied_bandwidth_hz'], 2500)
        self.assertEqual(project.get(calibration)['bit_rate_bps'], 2000)
        lineage = project.dependencies()
        self.assertEqual(lineage[budget_id], (result.outputs['combined'],))
        self.assertEqual(lineage[result.outputs['combined']], (network_id, result.outputs['matching']))
        self.assertEqual(lineage[calibration], (budget_id,))
        self.assertIn(calibration, lineage[stored.records['awgn']])
        self.assertIn(network_id, {row['header']['id'] for row in build_report(project, result.result_id)['records']})
        with TemporaryDirectory() as folder:
            source, output = (Path(folder) / name for name in ('source.slproj', 'replay.slproj'))
            session.save(source, project, session.empty_workspace())
            prefix = ("import sys; from signallab_pc.__main__ import main; code=main(sys.argv[1:]); "
                      "assert not any(name.startswith(('PySide6','PyQt')) for name in sys.modules); "
                      "raise SystemExit(code)")
            cli = subprocess.run([sys.executable, '-X', 'utf8', '-c', prefix, 'project', 'workflow',
                                  '--session', str(source), '--record', result.result_id, '--output', str(output)],
                                 capture_output=True, text=True, encoding='utf-8', timeout=45)
            self.assertEqual(cli.returncode, 0, cli.stderr)
            published = json.loads(cli.stdout)
            reopened, _ = session.load(output)
        recreated = load_experiment(reopened, published['outputs']['digital'])
        self.assertEqual(json.dumps(recreated.report, sort_keys=True), json.dumps(stored.report, sort_keys=True))
        np.testing.assert_array_equal(reopened.get(recreated.records['observed']).values,
                                      project.get(stored.records['observed']).values)
        _, new_bindings = workflow_definition(reopened, published['result_id'])
        self.assertEqual(new_bindings, bindings)

    def test_late_incompatible_band_and_cancellation_erase_unpublished_results(self):
        project = Project()
        bindings = {'network': rf_input(project)}
        document = example('rf-digital-link.json')
        document['steps'][-1]['parameters']['specification']['symbol_rate_hz'] = 8000
        before = project.headers()
        with self.assertRaisesRegex(ValueError, 'Etapa digital.*ancho ocupado'):
            run_workflow(project, WorkflowDefinition(document), bindings)
        self.assertEqual(project.headers(), before)
        stop = Event()

        def cancel_during_digital(percentage):
            if percentage > 90:
                stop.set()

        good = WorkflowDefinition(example('rf-digital-link.json'))
        with self.assertRaises(OperationCancelled):
            run_workflow(project, good, bindings, context=ExecutionContext(cancel=stop, progress=cancel_during_digital))
        self.assertEqual(project.headers(), before)
        self.assertTrue(run_workflow(project, good, bindings).result_id)

    def test_rejects_active_dispersive_and_uncovered_rf_networks(self):
        original = read_touchstone(EXAMPLES / 'rf-attenuator.s2p')
        document = example('rf-digital-link.json')
        document['steps'] = document['steps'][:1]
        document['outputs'] = ['unmatched']
        variants = [
            (original.frequencies_hz, original.values * 3, 'ganancia activa'),
            (original.frequencies_hz, original.values * np.exp(1j*np.arange(5) / 10)[:, None, None], 'planitud'),
            (original.frequencies_hz[1:], original.values[1:], 'cubrir ambos lados'),
            (original.frequencies_hz[[0, -1]], original.values[[0, -1]], 'demasiado espaciada'),
        ]
        for frequency, values, message in variants:
            with self.subTest(message=message):
                project = Project()
                identifier = store_network(project, RFNetwork(frequency, values))
                with self.assertRaisesRegex(ValueError, message):
                    run_workflow(project, WorkflowDefinition(document), {'network': identifier})
                self.assertEqual(len(project.headers()), 1)

    def test_existing_bits_reused_and_unpaired_experiment_rejected(self):
        project = Project()
        document = example('communications-comparison.json')
        document['steps'][1]['parameters']['specification']['seed'] += 1
        with self.assertRaisesRegex(ValueError, 'mismos bits'):
            run_workflow(project, WorkflowDefinition(document), {})
        self.assertEqual(project.headers(), [])
        baseline = run_workflow(project, WorkflowDefinition(example('communications-comparison.json')), {})
        bits = load_experiment(project, baseline.outputs['reference']).records['input_bits']
        document['inputs'] = ['bits']
        for step in document['steps'][:2]:
            step['inputs'] = ['bits']
        paired = run_workflow(project, WorkflowDefinition(document), {'bits': bits})
        for name in ('reference', 'inverted'):
            self.assertEqual(load_experiment(project, paired.outputs[name]).records['input_bits'], bits)
