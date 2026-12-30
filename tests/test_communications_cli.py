from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from signallab_pc import session
from signallab_pc.__main__ import main
from signallab_pc.communications_experiment import ExperimentSpec, run_experiment
from signallab_pc.communications_pipeline import decode_pipeline_spec, load_channel_pipeline
from signallab_pc.communications_storage import decode_bits, decode_symbols, load_experiment
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.scientific_storage import save_binary_signal


class CommunicationsCLITests(unittest.TestCase):
    def invoke(self, command, *args, expected=0):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = main(['communications', command, *map(str, args)])
        self.assertEqual(status, expected, stderr.getvalue())
        if status:
            return stderr.getvalue()
        return json.loads(stdout.getvalue())

    def test_link_preserves_explicit_constellation_rotation(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'link.slproj'
            report = self.invoke('link', '--bits', 80, '--rotation', .25, '--no-noise', '--output', path)
            self.assertEqual(report['specification']['constellation']['rotation_rad'], .25)
            project, _ = session.load(path)
            restored = load_experiment(project, report['record'], verify_sources=True)
            self.assertEqual(restored.specification.constellation.rotation_rad, .25)

    def test_link_uses_same_python_service_without_qt(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'link.slproj'
            script = '''import builtins, sys
original = builtins.__import__
def guard(name, *args, **kwargs):
    if name.partition(".")[0] in {"PySide6", "shiboken6", "PyQt6"}:
        raise AssertionError(name)
    return original(name, *args, **kwargs)
builtins.__import__ = guard
from signallab_pc.__main__ import main
raise SystemExit(main())
'''
            args = ['communications', 'link', '--bits', '83', '--seed', '15', '--no-noise', '--output', str(path)]
            run = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', script, *args],
                                 capture_output=True, text=True, encoding='utf-8', timeout=20)
            self.assertEqual(run.returncode, 0, run.stderr)
            receipt = json.loads(run.stdout)
            project, _ = session.load(path)
            restored = load_experiment(project, receipt['record'])
            python = run_experiment(ExperimentSpec(bit_count=83, seed=15, eb_n0_db=None))
            self.assertEqual(restored.specification, python.specification)
            self.assertEqual(restored.report['metrics'], python.report()['metrics'])
            for name, value in python.signals().items():
                np.testing.assert_array_equal(project.get(restored.records[name]).values, value.values)
            fail = self.invoke('link', '--order', 3, '--output', Path(folder)/'invalid.slproj', expected=1)
            self.assertIn('potencia de dos', fail)
            self.assertFalse((Path(folder)/'invalid.slproj').exists())

    def test_independent_operations_exchange_records(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'flow.slproj'
            source = self.invoke('modulate', '--family', 'qam', '--order', 16, '--manual-bits', '0111 0010 1101',
                                 '--output', path)
            self.assertEqual(source['symbols'], 3)
            self.assertEqual(source['padding_bits'], 0)
            labels_id = source['labels_record']
            project, _ = session.load(path)
            np.testing.assert_array_equal(decode_bits(project.get(source['bits_record'])).values,
                                          [0, 1, 1, 1, 0, 0, 1, 0, 1, 1, 0, 1])
            tx = self.invoke('shape', '--session', path, '--record', source['record'], '--interpolate', '--pulse',
                             'rectangular', '--sps', 4, '--output', path)
            rx = self.invoke('shape', '--session', path, '--record', tx['record'], '--pulse', 'rectangular',
                             '--sps', 4, '--matched', '--output', path)
            observed = self.invoke('receive', '--session', path, '--record', rx['record'], '--symbols', 3,
                                   '--sps', 4, '--offset', 3, '--output', path)
            received = self.invoke('decide', '--session', path, '--record', observed['record'], '--family', 'qam',
                                   '--order', 16, '--output', path)
            report = self.invoke('measure', '--session', path, '--transmitted', labels_id, '--received',
                                 received['record'], '--reference-record', source['record'], '--observation-record',
                                 observed['record'], '--output', path)
            self.assertEqual(report['metrics']['ber']['errors'], 0)
            self.assertEqual(report['metrics']['ser']['errors'], 0)
            self.assertLess(report['metrics']['evm']['rms'] or 0, 1e-14)
            project, _ = session.load(path)
            self.assertEqual(decode_symbols(project.get(received['record'])).valid_bits, 12)
            self.assertEqual(project.get(observed['record']).metadata['sample_rate_hz'], 12_000)

    def test_pulse_awgn_and_coherent_statistics_export(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            response = self.invoke('pulse', '--pulse', 'rrc', '--sps', 4, '--span', 5, '--output', root/'pulse.json')
            self.assertEqual(response['tap_count'], 21)
            self.assertEqual(response['group_delay_samples'], 10)
            self.assertAlmostEqual(response['energy'], 1.0)
            path = root/'input.slbin'
            save_binary_signal(Signal([1, -1, 1, -1], origin=-2), path)
            output = root/'channel.slproj'
            noise = self.invoke('awgn', '--signal', path, '--db', 10, '--domain', 'real', '--output', output)
            self.assertAlmostEqual(noise['statistics']['nominal_variance_i'], 0.1)
            self.assertEqual(noise['statistics']['nominal_variance_q'], 0)
            project, _ = session.load(output)
            self.assertEqual(project.get(noise['record']).origin, -2)
            unavailable = self.invoke('receive', '--session', output, '--record', noise['record'], '--symbols', 16,
                                      '--sps', 2, '--output', output)
            self.assertIsNone(unavailable['record'])
            self.assertEqual(unavailable['synchronization']['state'], 'unavailable')
            monte = root/'monte.json'
            result = self.invoke('monte-carlo', '--symbols', 2048, '--eb-n0', 3, '--output', monte)
            self.assertEqual(result['stopping_rule'], 'fixed_symbol_count')
            self.assertEqual(result, json.loads(monte.read_text(encoding='utf-8')))

    def test_multipath_saves_the_clock_and_leaves_existing_session_on_failure(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path, output = root/'input.slbin', root/'channel.slproj'
            source = Signal([1+2j, 3-1j], origin=-1, metadata={'sample_rate_hz': 2000, 'time_start_s': 0.2})
            save_binary_signal(source, path)
            result = self.invoke('multipath', '--signal', path, '--path=0=1', '--path=2=-i/2', '--output', output)
            project, _ = session.load(output)
            restored = project.get(result['record'])
            np.testing.assert_array_equal(restored.values, [1+2j, 3-1j, 1-0.5j, -0.5-1.5j])
            self.assertEqual(result['sample_count'], 4)
            self.assertEqual(restored.origin, -1)
            self.assertEqual(restored.metadata['time_start_s'], 0.2)
            self.assertEqual(restored.metadata['communications_multipath'], result['channel'])
            original = output.read_bytes()
            failure = self.invoke('multipath', '--session', output, '--record', result['record'],
                                  '--path=0=z', '--output', output, expected=1)
            self.assertIn('constante', failure)
            self.assertEqual(output.read_bytes(), original)
            result = self.invoke('multipath', '--signal', path, '--path=0=2', '--path=2=-i',
                                 '--normalize-power', '--samples-per-symbol', 2, '--frequency-points', 16,
                                 '--output', output)
            self.assertAlmostEqual(result['analysis']['total_power'], 1)
            self.assertAlmostEqual(result['analysis']['symbol_spaced_isi']['interference_to_reference_power'], 0.25)
            project, _ = session.load(output)
            self.assertEqual(project.get(result['analysis_record']), result['analysis'])
            response = project.get(result['frequency_record'])
            self.assertEqual(response.units, 'rad/muestra')
            np.testing.assert_allclose(response.values, (2-1j*np.exp(-2j*response.axis))/np.sqrt(5))

    def test_fading_diagnostics_require_doppler_and_skip_inactive_paths(self):
        with TemporaryDirectory() as folder:
            source, output = Path(folder)/'input.slbin', Path(folder)/'fading.slproj'
            save_binary_signal(Signal(np.ones(20), metadata={'sample_rate_hz': 8000}), source)
            args = ('--signal', source, '--path=0=0', '--output', output)
            error = self.invoke('fading', *args, '--diagnostics', expected=1)
            self.assertIn('--doppler-max-hz', error)
            self.assertFalse(output.exists())
            stats = self.invoke('fading', *args, '--distributions')
            self.assertNotIn('distribution_record', stats['paths'][0])
            project, _ = session.load(output)
            np.testing.assert_array_equal(project.get(stats['record']).values, np.zeros(20))

    def test_fading_stores_its_realizations_in_the_session(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, output = root/'input.slbin', root/'fading.slproj'
            save_binary_signal(Signal(np.ones(20), origin=4, metadata={'sample_rate_hz': 8000}), source)
            stats = self.invoke('fading', '--signal', source, '--path=0=2', '--path=3=1,6,pi/4', '--k-scale',
                                'db', '--seed', 73, '--distributions', '--output', output)
            project, _ = session.load(output)
            direct, echo = [project.get(path['record']) for path in stats['paths']]
            received = project.get(stats['record'])
            np.testing.assert_array_equal(received.values, np.pad(direct.values, (0, 3)) + np.pad(echo.values, (3, 0)))
            self.assertEqual(echo.origin, 7)
            self.assertEqual(received.metadata['sample_rate_hz'], 8000)
            self.assertEqual(received.metadata['communications_fading']['specification']['seed'], 73)
            echo_path = stats['paths'][1]
            distribution = project.get(echo_path['distribution_record'])
            self.assertEqual(distribution['phase_reference_rad'], np.pi/4)
            self.assertEqual(distribution['sample_count'], 20)
            phase = distribution['phase']
            self.assertAlmostEqual(np.dot(phase['empirical'], np.diff(phase['edges'])), 1)
            headers = {record['id']: record for record in project.headers()}
            header = headers[echo_path['distribution_record']]
            self.assertEqual(header['parents'], [echo_path['record']])
            self.assertEqual(header['verified_provenance']['parents'], [distribution['source_sha256']])

    def test_doppler_cli_persists_psd_and_signed_phase_rotation(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, output = root/'input.slbin', root/'doppler.slproj'
            save_binary_signal(Signal(np.ones(512), origin=-3, metadata={'sample_rate_hz': 4096}), source)
            fading = self.invoke('fading', '--signal', source, '--path=0=1', '--doppler-max-hz', 64,
                                 '--diagnostics', '--distributions', '--seed', 43, '--output', output)
            project, _ = session.load(output)
            path, = fading['paths']
            self.assertGreater(path['coherence_seconds'], 0)
            psd = project.get(path['doppler_records']['theoretical_psd'])
            self.assertEqual(psd.units, 'Hz')
            self.assertEqual(psd.data_kind, 'density')
            self.assertAlmostEqual(float(sum(psd.values.real)*psd.step), 1)
            corr = project.get(path['doppler_records']['observed_covariance'])
            self.assertEqual(corr.metadata['sample_rate_hz'], 4096)
            self.assertEqual(corr.values[0], 1)
            self.assertIn('correlacionadas', project.get(path['distribution_record'])['notes'][0])
            shifted = self.invoke('shift-carrier', '--signal', source, '--frequency-hz', -512,
                                  '--phase-rad', 0.25, '--output', output)
            project, _ = session.load(output)
            result = project.get(shifted['record'])
            np.testing.assert_allclose(result.values, np.exp(1j*(0.25-np.pi/4*np.arange(512))), atol=1e-13)
            self.assertEqual(result.origin, -3)

    def test_impairment_commands_keep_the_clock_and_phase_records(self):
        with TemporaryDirectory() as folder:
            source, output = Path(folder)/'input.slbin', Path(folder)/'impairments.slproj'
            x = Signal([1, 2j, 3, -4j], origin=-4, metadata={'sample_rate_hz': 4000, 'time_start_s': 0.1})
            save_binary_signal(x, source)
            timing = self.invoke('timing-offset', '--signal', source, '--delay-samples=-1', '--output', output)
            project, _ = session.load(output)
            delayed = project.get(timing['record'])
            np.testing.assert_array_equal(delayed.values, [2j, 3, -4j, 0])
            self.assertEqual(delayed.metadata['time_start_s'], 0.1)
            phase = self.invoke('phase-noise', '--session', output, '--record', timing['record'],
                                '--linewidth-hz', 25, '--seed', 90, '--output', output)
            project, _ = session.load(output)
            phase_path = project.get(phase['phase_record'])
            self.assertEqual(phase_path.metadata['amplitude_units'], 'rad')
            np.testing.assert_allclose(project.get(phase['record']).values, delayed.values*np.exp(1j*phase_path.values))
            imbalance = self.invoke('iq-imbalance', '--signal', source, '--dc-q', -0.25, '--output', output)
            project, _ = session.load(output)
            self.assertIsNone(imbalance['statistics']['image_rejection_db'])
            np.testing.assert_array_equal(project.get(imbalance['record']).values, x.values - 0.25j)

    def test_interference_cli_keeps_components_and_registered_parents(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            x, interferer, output = root/'primary.slbin', root/'external.slbin', root/'mix.slproj'
            save_binary_signal(Signal([1, 1, 1, 1], origin=-1), x)
            save_binary_signal(Signal([1j, 2], origin=0), interferer)
            receipt = self.invoke('interference', '--signal', x, '--interferer', interferer, '--output', output)
            project, _ = session.load(output)
            self.assertAlmostEqual(receipt['statistics']['interference_power'], 1.25)
            np.testing.assert_array_equal(project.get(receipt['record']).values, [1, 1+1j, 3, 1])
            branch = next(row for row in project.headers() if row['id'] == receipt['record'])
            self.assertEqual(len(branch['verified_provenance']['parents']), 2)
            earlier = output.read_bytes()
            failure = self.invoke('interference', '--session', output, '--record', receipt['record'],
                                  '--bandwidth-hz', 30, '--output', output, expected=1)
            self.assertIn('muestreo', failure)
            self.assertEqual(output.read_bytes(), earlier)

    def test_propagation_cli_round_trips_log_distance_statistics(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, output = root/'signal.slbin', root/'propagation.slproj'
            x = Signal([1 + 2j, -1], origin=3, metadata={'sample_rate_hz': 1000})
            save_binary_signal(x, source)
            receipt = self.invoke('propagation', '--signal', source, '--model', 'log-distance', '--distance-m', 100,
                                  '--reference-distance-m', 10, '--reference-loss-db', 35, '--exponent', 3,
                                  '--gain-db', 5, '--output', output)
            project, _ = session.load(output)
            result = project.get(receipt['record'])
            self.assertEqual(receipt['statistics']['net_gain_db'], -60)
            self.assertEqual(result.origin, 3)
            np.testing.assert_allclose(result.values, x.values*1e-3)
            receipt = self.invoke('propagation', '--signal', source, '--model', 'free-space',
                                  '--distance-m', 100, '--carrier-hz', 1e9, '--output', output)
            project, _ = session.load(output)
            result = project.get(receipt['record'])
            self.assertEqual(result.metadata['center_frequency_hz'], 1e9)
            np.testing.assert_allclose(result.values, x.values*299792458/(4*np.pi*100*1e9))
            receipt = self.invoke('propagation', '--signal', source, '--model', 'gain',
                                  '--gain-db', 0, '--output', output)
            project, _ = session.load(output)
            np.testing.assert_array_equal(project.get(receipt['record']).values, x.values)

    def test_channel_pipeline_cli_composes_and_archives_the_stages(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            config, source, peer, output = (root/name for name in ('channel.json', 'tx.slbin', 'peer.slbin', 'chain.slproj'))
            config.write_text(json.dumps({'schema': 1, 'seed': 4, 'stages': [
                {'kind': 'timing', 'parameters': {'delay_samples': 1}},
                {'kind': 'interference', 'parameters': {'model': {'kind': 'external'}}, 'external_input': 'peer'},
            ]}), encoding='utf-8')
            save_binary_signal(Signal([1, 2, 3], origin=5), source)
            save_binary_signal(Signal([1j], origin=6), peer)
            result = self.invoke('channel-pipeline', '--signal', source, '--config', config,
                                 '--external-file', 'peer='+str(peer), '--output', output)
            project, _ = session.load(output)
            _, report = load_channel_pipeline(project, result['report_record'])
            self.assertEqual(report['report_sha256'], result['report_sha256'])
            self.assertEqual(len(report['stage_records']), 2)
            np.testing.assert_array_equal(project.get(result['record']).values, [0, 1+1j, 2])

    def test_link_cli_uses_the_saved_channel_without_fake_sfo_metrics(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            config, output = root/'channel.json', root/'link.slproj'
            config.write_text(json.dumps({'schema': 1, 'stages': [
                {'kind': 'timing', 'parameters': {'sfo_ppm': 250}},
            ]}), encoding='utf-8')
            receipt = self.invoke('link', '--bits', 80, '--channel-config', config, '--no-noise', '--output', output)
            self.assertEqual(receipt['synchronization']['method'], 'clock_mismatch')
            self.assertIsNone(receipt['metrics'])
            project, _ = session.load(output)
            restored = load_experiment(project, receipt['record'])
            self.assertEqual(len(restored.chain['stage_records']), 1)
            self.assertIsNone(restored.report['theoretical'])

    def test_channel_sweep_cli_runs_and_resumes_catalogued_replicas(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            config, destination = root/'channel.json', root/'sweep'
            config.write_text(json.dumps({'schema': 1, 'seed': 10, 'stages': [
                {'kind': 'carrier', 'parameters': {'frequency_hz': 0}},
            ]}), encoding='utf-8')
            first = self.invoke('sweep', '--bits', 80, '--channel-config', config,
                                '--axis', 'channel.1.frequency_hz=0,50', '--repetitions', 2,
                                '--no-noise', '--output', destination)
            self.assertEqual(first['completed'], 4)
            self.assertEqual(len(first['repetitions']), 2)
            self.assertEqual(self.invoke('sweep', '--resume', '--output', destination), first)

    def test_resume_cli_uses_the_saved_plan_and_keeps_completed_runs(self):
        from signallab_pc.communications_sweep import SweepAxis, SweepSpec, load_sweep, run_sweep
        from signallab_pc.execution import ExecutionContext
        from signallab_pc.jobs import OperationCancelled
        from threading import Event

        spec = SweepSpec(ExperimentSpec(bit_count=80), (SweepAxis('eb_n0_db', (4, 6)),))
        cancel = Event()

        def interrupt(percent):
            if percent >= 50:
                cancel.set()

        with TemporaryDirectory() as folder:
            with self.assertRaises(OperationCancelled):
                run_sweep(spec, folder, ExecutionContext(cancel=cancel, progress=interrupt))
            partial = load_sweep(folder)
            self.assertEqual(len(partial.runs), 1)
            error = self.invoke('sweep', '--resume', '--axis', 'eb_n0_db=8', '--output', folder, expected=1)
            self.assertIn('catálogo', error)
            self.assertEqual(load_sweep(folder).runs, partial.runs)
            resumed = self.invoke('sweep', '--resume', '--output', folder)
            self.assertTrue(resumed['complete'])
            self.assertEqual(load_sweep(folder).runs[0], partial.runs[0])

    def test_sweep_cli_runs_and_verifies_a_reproducible_grid(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            output = root/'experiment'
            result = self.invoke('sweep', '--axis', 'eb_n0_db=2,6', '--axis', 'span_symbols=4,8',
                                 '--bits', 96, '--output', output)
            self.assertEqual((result['completed'], result['planned'], result['complete']), (4, 4, True))
            csv_path = root/'results.csv'
            inspected = self.invoke('sweep', '--inspect', '--output', output, '--csv', csv_path)
            self.assertEqual(result, inspected)
            self.assertIn('span_symbols', csv_path.read_text(encoding='utf-8'))
            invalid = self.invoke('sweep', '--axis', 'sps:2,4', '--output', root/'invalid', expected=1)
            self.assertIn('parámetro=valor1,valor2', invalid)


    def test_external_session_bindings_and_archive_destinations(self):
        invoke = self.invoke
        with TemporaryDirectory() as folder:
            root = Path(folder)
            base = ExperimentSpec(bit_count=96, eb_n0_db=None, seed=58)
            transmitted = run_experiment(base).transmitted
            external = transmitted.copy_with(values=np.full(transmitted.values.size, .025j), name='Interferente')
            project = Project()
            identifier = project.add(external)
            external_path, config, output, samples = (root/name for name in ('peer.slproj', 'channel.json', 'out.slproj', 'source.slbin'))
            session.save(external_path, project, session.empty_workspace())
            save_binary_signal(transmitted, samples)
            document = {'schema': 1, 'stages': [{'kind': 'carrier', 'parameters': {'phase_rad': .125}},
                        {'kind': 'interference', 'parameters': {'model': {'kind': 'external'}}, 'external_input': 'peer'}]}
            config.write_text(json.dumps(document), encoding='utf-8')
            controls = ('--bits', 96, '--seed', 58, '--no-noise', '--channel-config', config)
            receipt = invoke('link', *controls, '--external-session', external_path,
                             '--external-record', 'peer='+identifier, '--output', output)
            reopened, _ = session.load(output)
            link = load_experiment(reopened, receipt['record'])
            spec = ExperimentSpec(bit_count=96, eb_n0_db=None, seed=58, channel_pipeline=decode_pipeline_spec(document))
            actual = reopened.get(link.records['channel_output'])
            np.testing.assert_allclose(actual.values, transmitted.values*np.exp(.125j) + .025j, rtol=0, atol=1e-15)
            python = run_experiment(spec, external={'peer': external})
            self.assertEqual(link.report['metrics'], python.report()['metrics'])
            np.testing.assert_array_equal(reopened.get(link.chain['external_records']['peer']).values, external.values)
            previous = {path: path.read_bytes() for path in (external_path, config, output, samples)}
            for args, destination, match in (
                (('--external-session', external_path), external_path, 'señales externas'),
                ((), config, 'configuración'),
                (('--external-record', 'peer='+identifier), output, 'sesión de entrada'),
                (('--external-session', external_path, '--external-record', 'peer='+identifier,
                  '--external-file', 'peer='+str(samples)), output, 'una sola vez'),
                (('--external-file', 'peer='+str(samples)), samples, 'señales externas'),
            ):
                with self.subTest(match=match):
                    diagnostic = invoke('link', *controls, *args, '--output', destination, expected=1)
                    self.assertIn(match, diagnostic)
                    self.assertEqual({path: path.read_bytes() for path in previous}, previous)


    def test_cli_tones_and_a_clocked_interferer_from_the_same_session(self):
        invoke = self.invoke
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, output = root/'s.slbin', root/'out.slproj'
            metadata = {'sample_rate_hz': 4096}
            size = 32
            original = Signal(np.ones(size), origin=4, metadata=metadata)
            save_binary_signal(original, source)
            receipt = invoke('interference', '--signal', source, '--tone', '128,0.5,0.25', '--output', output)
            project, workspace = session.load(output)
            actual = project.get(receipt['record'])
            expected = original.values + 0.5*np.exp(1j*(0.25 + (2*np.pi/size)*np.arange(size)))
            np.testing.assert_allclose(actual.values, expected, rtol=0, atol=3e-15)
            self_record = project.add(Signal([0.25j, -0.5j], 5, metadata=metadata))
            session.save(output, project, workspace)
            result = invoke('interference', '--session', output, '--record', receipt['record'],
                            '--interferer-record', self_record, '--output', output)
            restored, _ = session.load(output)
            expected[1:3] += [0.25j, -0.5j]
            np.testing.assert_allclose(restored.get(result['record']).values, expected, rtol=0, atol=3e-15)
            checkpoint = output.read_bytes()
            for args, name in ((('--tone', '128', '--center-hz', '2'), 'frecuencia individual'),
                               (('--interferer-record', self_record), 'sesión de entrada'),
                               (('--interferer', output), 'distinta de la señal interferente')):
                message = invoke('interference', '--signal', source, *args, '--output', output, expected=1)
                self.assertIn(name, message)
                self.assertEqual(output.read_bytes(), checkpoint)

if __name__ == '__main__':
    unittest.main()
