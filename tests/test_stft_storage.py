import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from signallab_pc import project_archive, stft_storage, stft_tools
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class LocalSynthesisScale(unittest.TestCase):
    def test_complex_windows_after_batch_boundary_keep_independent_levels(self):
        levels = np.r_[np.ones(512), 1e250, 1e-250j, 1e-100, 1+2j, -1e250j]
        x = Signal(np.repeat(levels, 16), -3)
        result = stft_tools.analyze(x, 16, 0, 16, 'boxcar')
        np.testing.assert_array_equal(result['values'][8], levels)
        np.testing.assert_allclose(stft_tools.synthesize(result).values, x.values, atol=0, rtol=1e-14)

    def test_overlap_normalizes_before_restoring_large_amplitudes(self):
        x = Signal(np.full(128, 1e308))
        result = stft_tools.analyze(x, 16, 12, 16, 'boxcar')
        with np.errstate(over='raise'):
            inverse = stft_tools.synthesize(result)
        np.testing.assert_allclose(inverse.values/1e308, 1., atol=1e-14)


class MatrixPersistence(unittest.TestCase):
    def test_binary_stft_rejects_wrong_geometry_and_short_reads(self):
        from io import BytesIO
        import struct

        path = self.path/'samples.slproj'
        self.project.save(path)
        content = path.read_bytes()
        prefix = len(project_archive.MAGIC)+4
        length = struct.unpack('<I', content[prefix-4:prefix])[0]
        manifest = json.loads(content[prefix:prefix+length])
        manifest['counts'][-1] -= 1
        header = json.dumps(manifest).encode()
        invalid = project_archive.MAGIC_STFT + struct.pack('<I', len(header)) + header + bytes(32)
        with self.assertRaisesRegex(ValueError, 'Referencia binaria STFT'):
            project_archive._read_manifest(BytesIO(invalid), len(invalid))
        file = BytesIO(content)
        document, _, counts, digest, _ = project_archive._read_manifest(file, len(content))
        partial = file.read(16*len(self.signal.values)+1)
        with self.assertRaisesRegex(ValueError, 'STFT incompletas'):
            project_archive._read_samples(BytesIO(partial), document, counts, digest, lambda: None)

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.project = Project()
        self.signal = Signal(np.exp(.1j*np.arange(8500)), -7, metadata={'sample_rate_hz':48000})
        self.source = self.project.add(self.signal)
        self.result = stft_tools.analyze(self.signal, 32, 16, 128, 'hann', boundary='centered')
        data = stft_storage.attach(stft_storage.pack(self.result), self.source, 'Informe')
        self.key = self.project.add(data, parents=[self.source])

    def test_json_binary_and_rekey_preserve_exact_coefficients_and_synthesis(self):
        for suffix in ('.json', '.slproj'):
            path = self.path / ('test'+suffix)
            self.project.save(path)
            if suffix == '.slproj':
                project, _ = project_archive.load(path)
            else:
                project = Project.from_document(json.loads(path.read_text(encoding='utf-8')))
            copied = Project()
            ids = copied.incorporate(project, root=self.key)
            self.assertEqual(copied.dependencies()[ids[self.key]], (ids[self.source],))
            recovered = stft_storage.restore(copied, ids[self.key])
            for name in ('values', 'frequency', 'weights', 'centers'):
                np.testing.assert_array_equal(recovered[name], self.result[name])
                self.assertEqual(recovered[name].dtype, self.result[name].dtype)
            inverse = stft_tools.synthesize(recovered)
            np.testing.assert_allclose(inverse.values, self.signal.values, atol=1e-14)
            self.assertEqual(inverse.metadata['sample_rate_hz'], 48000)
            recovered['values'][:] = 0
            np.testing.assert_array_equal(stft_storage.restore(copied, ids[self.key])['values'], self.result['values'])

    def test_resealed_calibration_must_still_match_the_source_and_window(self):
        for key, value in (('input_clock', {'sample_rate_hz':96000}),
                           ('window_gain', 32.), ('window_energy', 1.),
                           ('phase_reference', 'global'), ('normalization', 'raw'),
                           ('frequency_units', 'Hz'), ('last_frame_zeros', -1),
                           ('weights', None), ('frequency', None), ('centers', None)):
            with self.subTest(key=key):
                changed = deepcopy(self.result)
                if value is None:
                    changed[key][-1] += .125
                else:
                    changed['metadata'][key] = value
                data = stft_storage.attach(stft_storage.pack(changed), self.source, 'Informe')
                with self.assertRaisesRegex(ValueError, 'STFT'):
                    self.project.add(data, parents=[self.source])
                document = self.project.document()
                self.assertEqual(len(document['records']), 2)
                document['records'][-1]['data'] = stft_storage.json_data(data)
                with self.assertRaisesRegex(ValueError, 'STFT'):
                    Project.from_document(document)

    def test_odd_continuous_fft_keeps_clock_and_kaiser_calibration(self):
        x = Signal(np.ones(100), -.003, 1/44100, 's', 'x', 'continuous')
        source = self.project.add(x)
        result = stft_tools.analyze(x, 15, 8, 17, 'kaiser', beta=7)
        data = stft_storage.attach(stft_storage.pack(result), source, 'Informe')
        key = self.project.add(data, parents=[source])
        recovered = stft_storage.restore(Project.from_document(self.project.document()), key)
        np.testing.assert_allclose(recovered['frequency'], np.arange(-8,9)*2*np.pi*44100/17)
        np.testing.assert_allclose(stft_tools.synthesize(recovered).values, 1., atol=1e-12)

    def test_corruption_and_cancellation_preserve_the_previous_file(self):
        changed = self.project.document()
        changed['records'][0]['data']['values'][0][0] += 1
        with self.assertRaisesRegex(ValueError, 'señal original'):
            Project.from_document(changed)
        document = self.project.document()
        blocks = document['records'][-1]['data']['blocks']
        self.assertGreater(len(blocks), 4)
        blocks[0] = 'AAAA'+blocks[0][4:]
        with self.assertRaisesRegex(ValueError, 'integridad'):
            Project.from_document(document)
        path = self.path/'saved.slproj'
        path.write_bytes(b'previous')
        def cancel():
            raise OperationCancelled()
        with self.assertRaises(OperationCancelled):
            project_archive.save(path, self.project, before_commit=cancel)
        self.assertEqual(path.read_bytes(), b'previous')

    def test_session_and_snapshot_survive_source_edits_and_reopening(self):
        from signallab_pc import session
        frozen = self.project.snapshot()
        self.result['values'][:] = 0
        self.signal.values[:] = 0
        for suffix in ('.slproj', '.json'):
            path = self.path / ('session'+suffix)
            session.save(path, frozen, session.empty_workspace())
            reopened, _ = session.load(path)
            data = stft_storage.restore(reopened, self.key)
            np.testing.assert_allclose(stft_tools.synthesize(data).values, np.exp(.1j*np.arange(8500)), atol=1e-14)


class DesktopSTFT(DesktopSessionFixture):
    def test_stft_recalculation_from_auxiliary_views_returns_to_the_main_report(self):
        window = self.window()
        window.show()
        route = ROUTES['dsp_extensions', 'stft']
        window.open_tool(route)
        panel = window.pages[route].panel
        panel.receive(Signal(np.arange(128.), metadata={'sample_rate_hz': 48000.}))
        window.calculate_active()
        self.wait_for_calculation(window)
        view = panel.explorer
        for index in range(view.tabs.count()):
            with self.subTest(tab=view.tabs.tabText(index)):
                view.tabs.setCurrentIndex(index)
                self.app.processEvents()
                selected = view.tabs.currentWidget() is view.frame_view
                self.assertEqual(view.frame_controls.isVisible(), selected)
                self.assertEqual(view.frame.isVisible(), selected)
                self.assertEqual(view.part.isVisible(), selected)
        for title in ('Reconstrucción', 'Potencia por banda', 'Ventana seleccionada'):
            with self.subTest(tab=title):
                index = next(i for i in range(view.tabs.count()) if view.tabs.tabText(i) == title)
                view.tabs.setCurrentIndex(index)
                panel.profile.setCurrentIndex((panel.profile.currentIndex()+1) % panel.profile.count())
                window.calculate_active()
                self.wait_for_calculation(window)
                self.assertEqual(panel.result['metadata']['analysis_profile'], panel.profile.currentData())
                self.assertFalse(view.reconstruct.isHidden())
                self.assertFalse(view.band_power.button.isHidden())
                self.assertEqual(view.tabs.tabText(view.tabs.currentIndex()), 'Informe')
                self.assertIn('Ventanas calculadas', view.report.toPlainText())
                self.assertFalse(view.frame_controls.isVisible())
        self.warning.assert_not_called()

    def test_calculate_reopen_and_synthesize_without_repeating_forward_transform(self):
        window = self.window()
        route = ROUTES['dsp_extensions', 'stft']
        window.open_tool(route)
        panel = window.pages[route].panel
        signal = Signal(np.arange(61.), -8)
        parent = window.publish(signal, operation='Registro')
        panel.receive(signal, parent)
        panel.fields['length'].setText('13')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        reports = [r for r in window.project.headers() if r['operation']=='STFT']
        self.assertEqual(len(reports), 1)
        key = reports[0]['id']
        self.assertEqual(window.project.get(key)['calculated_data']['source'], {'result_id':parent})
        path = self.path/'saved.slproj'
        window.project.save(path)
        reopened = self.window()
        reopened.project, _ = project_archive.load(path)
        before = reopened.project.headers()
        reopened.focus_result(key)
        reopened.prepare_selected_reuse()
        action, = reopened.reuse_actions
        self.assertIn('STFT', action.text())
        pending = []
        with patch.object(reopened, '_run_view_operation',
                          side_effect=lambda label, work, accept: pending.append((work, accept))):
            action.trigger()
        work, accept = pending.pop()
        result = work()
        with patch.object(reopened, 'project', type(reopened.project)()):
            accept(result)
            self.assertNotIn(route, reopened.pages)
        with patch('signallab_pc.stft_tools.analyze', side_effect=AssertionError('unexpected FFT')):
            action.trigger()
            self.wait_for_calculation(reopened)
        restored = reopened.pages[route].panel
        self.assertEqual(reopened.project.headers(), before)
        self.assertEqual(restored.fields['length'].text(), '13')
        np.testing.assert_array_equal(restored.result['values'], panel.result['values'])
        restored.explorer.inverse()
        self.wait_for_calculation(reopened)
        self.warning.assert_not_called()
        np.testing.assert_allclose(restored.explorer.inverse_view.result.values, signal.values, atol=1e-12)
