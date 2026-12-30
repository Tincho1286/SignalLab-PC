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
from signallab_pc.link_workflow import compare_communications
from signallab_pc.project import Project
from signallab_pc.project_reporting import build_report
from signallab_pc.rf_network import RFNetwork
from signallab_pc.rf_storage import load_network, store_network
from signallab_pc.touchstone import read_touchstone
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, validate_workflow, workflow_definition
from signallab_pc.workflow_examples import ROOT as EXAMPLES


def rf_input(project):
    return store_network(project, read_touchstone(EXAMPLES / 'rf-attenuator.s2p'))


def example(name):
    return json.loads((EXAMPLES / name).read_text(encoding='utf-8'))


class ProjectLinkWorkflowTests(unittest.TestCase):
    def test_preflight_rejects_ambiguous_rf_options_and_unavailable_measurements(self):
        from signallab_pc.link_workflow import parameters, _measurements

        for operation, options, message in (
                ('rf_match', {'design': [], 'solution': 0}, 'diseño'),
                ('rf_cascade', {'renormalize_internal': 1}, 'booleano'),
                ('communications_compare', {'window': 1}, 'mediciones guardadas'),
                ('communications_signal', {'role': 'unknown'}, 'señal I/Q'),
                ('communications_link', {}, 'especificación')):
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, message):
                parameters(operation, options)
        report = dict(metrics=dict(ber={'value': 0}, ser={'value': 0}, evm={'percent': None}))
        with self.assertRaisesRegex(ValueError, 'medibles'):
            _measurements(report)

    def test_cascade_preflight_rejects_reference_mismatch_in_an_intermediate_output(self):
        project = Project()
        frequencies = [1e6, 2e6]
        specs = (
            (4+2j, [[50, 80], [55, 90]]),
            (6-1j, [[80, 100], [90, 110]]),
            (10-3j, [[100, 125], [111, 130]]),
        )
        inputs = {}
        for label, (impedance, references) in zip(('a','b','c'), specs, strict=True):
            chain = np.broadcast_to([[1, impedance], [0, 1]], (2, 2, 2))
            inputs[label] = store_network(project, RFNetwork(
                frequencies, chain, representation='ABCD', reference_ohm=references))
        definition = dict(schema=1, title='Tres tramos', inputs=list(inputs), steps=[
            dict(id='pair', operation='rf_cascade', inputs=['a','b'], parameters={}),
            dict(id='series', operation='rf_cascade', inputs=['pair','c'], parameters={}),
        ], outputs=['series'])
        original = project.document()
        for operation in (validate_workflow, run_workflow):
            with self.assertRaisesRegex(ValueError, 'Etapa series.*referencias en la conexión'):
                operation(project, WorkflowDefinition(definition), inputs)
            self.assertEqual(project.document(), original)

        definition['steps'][1]['parameters']['renormalize_internal'] = True
        workflow = WorkflowDefinition(definition)
        self.assertEqual(validate_workflow(project, workflow, inputs)['status'], 'preflight_validated')
        result = load_network(project, run_workflow(project, workflow, inputs).outputs['series'])
        np.testing.assert_array_equal(result.reference_ohm, [[50, 125], [55, 130]])
        for row, (r1, r2) in enumerate(((50,125),(55,130))):
            z = 20-2j
            through = 2*np.sqrt(r1*r2)
            expected = np.array([[r2+z-r1, through], [through, r1+z-r2]])/(r1+r2+z)
            np.testing.assert_allclose(result.values[row], expected, atol=2e-14)

    def test_rf_cascade_preflight_compares_the_full_grid_and_keeps_zero_hz(self):
        project=Project()
        definition=WorkflowDefinition({'schema':1,'title':'Tres atenuadores','inputs':['first','second','third'],
            'steps': [
                {'id':'pair','operation':'rf_cascade','inputs':['first','second'],'parameters':{}},
                {'id':'series','operation':'rf_cascade','inputs':['pair','third'],'parameters':{}},
            ],'outputs':['series']})
        values=np.array([[[0,.5],[.5,0]],[[0,.5],[.5,0]]])
        first=store_network(project,RFNetwork([0.,2e6],values))
        second=store_network(project,RFNetwork([-0.,2e6],values))
        shifted=store_network(project,RFNetwork([0.,3e6],values))
        one_point=store_network(project,RFNetwork([2e6],values[1:]))
        bindings={'first':first,'second':second,'third':first}
        before=project.headers()
        self.assertEqual(validate_workflow(project,definition,bindings)['outputs'],['series'])
        for other in (shifted,one_point):
            wrong={**bindings,'third':other}
            with self.subTest(record=other), self.assertRaisesRegex(ValueError,'Etapa series.*rejillas en Hz'):
                validate_workflow(project,definition,wrong)
            self.assertEqual(project.headers(),before)
        output=run_workflow(project,definition,bindings).outputs['series']
        network=load_network(project,output)
        np.testing.assert_array_equal(network.frequencies_hz,[0.,2e6])
        np.testing.assert_array_equal(network.values,np.array([[[0,.125],[.125,0]]]*2))

    def test_matching_preflight_rejects_invalid_and_incompatible_grids(self):
        project=Project()
        identifier=rf_input(project)
        original=example('rf-digital-link.json')
        definition={'schema':1,'title':'Adaptar red guardada','inputs':['network'],
                    'steps':original['steps'][1:3],'outputs':['combined']}
        before=project.headers()
        for grid,message in ((None,'requiere la rejilla'),([2e6,1e6],'crecientes'),
                             ([99_998_100,99_999_100,100_000_100,100_001_100,100_002_100],'Etapa combined.*rejillas')):
            definition['steps'][0]['parameters']['design']['frequencies_hz']=grid
            with self.subTest(grid=grid),self.assertRaisesRegex(ValueError,message):
                validate_workflow(project,WorkflowDefinition(definition),{'network':identifier})
        self.assertEqual(project.headers(),before)

    def test_incomplete_receivers_are_selectable_only_for_available_waveforms(self):
        project=Project()
        config=example('communications-comparison.json')['steps'][0]['parameters']['specification']
        config['synchronization']={'mode':'assisted','sample_offset':1000}
        step={'id':'failed','operation':'communications_link','inputs':[],'parameters':{'specification':config}}
        definition={'schema':1,'title':'Ventana de recepción fuera de rango','inputs':[],
                    'steps':[step],'outputs':['failed']}
        left=run_workflow(project,WorkflowDefinition(definition),{}).outputs['failed']
        right=run_workflow(project,WorkflowDefinition(definition),{}).outputs['failed']
        self.assertEqual(project.describe(left)['status'],'incomplete')
        before=project.headers()
        comparison={'schema':1,'title':'Comparar dos recepciones','inputs':['left','right'],
                    'steps':[{'id':'quality','operation':'communications_compare','inputs':['left','right'],
                              'parameters':{}}], 'outputs':['quality']}
        comparison=WorkflowDefinition(comparison)
        self.assertFalse(comparison.accepts_input('left',project.describe(left)))
        with self.assertRaisesRegex(ValueError,'Etapa quality.*recepción válida'):
            validate_workflow(project,comparison,{'left':left,'right':right})
        with self.assertRaisesRegex(ValueError,'recepción válida'):
            compare_communications(project,left,right)
        extractor={'id':'copy','operation':'communications_signal','inputs':['failed'],'parameters':{'role':'observed'}}
        incomplete={**definition,'steps':[step,extractor],'outputs':['copy']}
        with self.assertRaisesRegex(ValueError,'Etapa copy.*no produjo'):
            run_workflow(project,WorkflowDefinition(incomplete),{})
        self.assertEqual(project.headers(),before)

        extractor['parameters']['role']='tx'
        captured=run_workflow(project,WorkflowDefinition(incomplete),{}).outputs['copy']
        self.assertEqual(project.describe(captured)['count'],128)
        self.assertEqual(project.get(captured).metadata['sample_rate_hz'],8000)

    def test_quality_rejects_different_receiver_clocks_and_estimated_pilots(self):
        project=Project()
        config=example('communications-comparison.json')['steps'][0]['parameters']['specification']
        config['synchronization']={'mode':'estimated','search_first':3,'search_last':3,'minimum_margin':0}
        config['pilot_symbols']=24
        document={'schema':1,'title':'Receptor con piloto','inputs':[],
            'steps':[{'id':'digital','operation':'communications_link','inputs':[],
                      'parameters':{'specification':config}}],'outputs':['digital']}
        reference=run_workflow(project,WorkflowDefinition(document),{}).outputs['digital']
        config['pilot_symbols']+=1
        other_pilot=run_workflow(project,WorkflowDefinition(document),{}).outputs['digital']
        config['symbol_rate_hz']*=2
        other_clock=run_workflow(project,WorkflowDefinition(document),{}).outputs['digital']
        before=project.headers()
        self.assertEqual(project.describe(reference)['status'],'measured')
        record = project.describe(reference)
        self.assertEqual(record['signals']['tx']['data_kind'], 'temporal')
        self.assertIn('observed', record['signals'])
        for other,message in ((reference,'distintos'),(other_pilot,'mismos pilotos'),(other_clock,'pulso, reloj')):
            with self.subTest(other=other),self.assertRaisesRegex(ValueError,message):
                compare_communications(project,reference,other)
        self.assertEqual(project.headers(),before)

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

    def test_link_signals_keep_their_clock_in_comparison_psd_and_session_replay(self):
        project = Project()
        document = example('communications-comparison.json')
        psd_settings = {'method': 'periodogram', 'window': 'boxcar', 'rate': 2000}
        document['steps'].extend([
            dict(id='tx', operation='communications_signal', inputs=['reference'], parameters={'role':'tx'}),
            dict(id='rx', operation='communications_signal', inputs=['inverted'],
                 parameters={'role':'channel_output'}),
            dict(id='aligned', operation='compare', inputs=['tx','rx'],
                 parameters={'alignment':'experimental', 'experiment':{'phase_rad':math.pi}}),
            dict(id='density', operation='psd', inputs=['rx'], parameters=psd_settings),
        ])
        document['outputs'].extend(['tx','rx','aligned','density'])
        before = project.document()
        with self.assertRaisesRegex(ValueError, 'Etapa density.*Fs no coincide'):
            validate_workflow(project, WorkflowDefinition(document), {})
        self.assertEqual(project.document(), before)
        del psd_settings['rate']
        definition = WorkflowDefinition(document)
        self.assertEqual(validate_workflow(project, definition, {})['status'], 'preflight_validated')
        run = run_workflow(project, definition, {})
        comparison = project.get(run.outputs['aligned'])
        experiment = project.describe(run.outputs['reference'])
        self.assertTrue(experiment['verified'])
        self.assertEqual(experiment['signals']['tx']['count'], len(project.get(run.outputs['tx']).values))
        copied = project.add(project.get(run.outputs['reference']))
        self.assertEqual(project.describe(copied)['signals'], {})
        self.assertEqual(comparison['experimental_basis']['rate_a_hz'], 8000.)
        self.assertEqual(comparison['experimental_basis']['first_b_s'], 0.)
        self.assertLess(comparison['metrics']['absolute_max'], 2e-14)
        power = project.get(run.outputs['density'])
        self.assertEqual(power.units, 'Hz')
        self.assertEqual(power.metadata['density_units'], '1²/Hz')
        self.assertAlmostEqual(np.sum(power.values.real)*power.step, .25)
        self.assertEqual(project.dependencies()[run.outputs['density']], (run.outputs['rx'],))
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'comparison.slproj'
            session.save(source, project, session.empty_workspace())
            reopened, _ = session.load(source)
            saved, bindings = workflow_definition(reopened, run.result_id)
            replay = run_workflow(reopened, saved, bindings)
            repeated = reopened.get(replay.outputs['density'])
            np.testing.assert_array_equal(repeated.values, power.values)
            self.assertEqual(repeated.metadata['sample_rate_hz'], 8000.)

    def test_link_preflight_distinguishes_delay_from_a_changed_receiver_clock(self):
        project = Project()
        spec = example('communications-comparison.json')['steps'][0]['parameters']['specification']
        timing = {'delay_samples': 1}
        spec['channel_pipeline'] = {'schema':1, 'stages': [{'kind':'timing', 'parameters':timing}]}
        extract = {'role':'observed'}
        document = dict(schema=1, title='Reloj y arribo del receptor', inputs=[], steps=[
            dict(id='link', operation='communications_link', inputs=[], parameters={'specification':spec}),
            dict(id='receive', operation='communications_signal', inputs=['link'], parameters=extract),
        ], outputs=['receive'])
        definition = WorkflowDefinition(document)
        validate_workflow(project, definition, {})
        observed = project.get(run_workflow(project, definition, {}).outputs['receive'])
        self.assertEqual(observed.metadata['sample_rate_hz'], 2000.)
        self.assertEqual(observed.metadata['time_start_s'], 4/8000)
        self.assertEqual(len(observed.values), 32)
        before = project.document()
        timing['sfo_ppm'] = 10_000
        with self.assertRaisesRegex(ValueError, 'Etapa receive.*no produjo'):
            validate_workflow(project, WorkflowDefinition(document), {})
        self.assertEqual(project.document(), before)
        extract['role'] = 'matched'
        document['steps'].append(dict(id='density', operation='psd', inputs=['receive'],
                                     parameters={'method':'periodogram', 'window':'boxcar'}))
        document['outputs'].append('density')
        definition = WorkflowDefinition(document)
        validate_workflow(project, definition, {})
        outputs = run_workflow(project, definition, {}).outputs
        self.assertEqual(project.get(outputs['receive']).metadata['sample_rate_hz'], 8080.)
        self.assertEqual(project.get(outputs['density']).metadata['sample_rate_hz'], 8080.)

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
        document['steps'][1]['parameters']['specification']['bit_count']+=1
        before=project.headers()
        with self.assertRaisesRegex(ValueError,'Etapa inverted.*cantidad de bits'):
            validate_workflow(project,WorkflowDefinition(document),{'bits':bits})
        self.assertEqual(project.headers(),before)
