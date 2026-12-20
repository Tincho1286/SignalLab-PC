import json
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


class MatrixPersistence(unittest.TestCase):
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
        with patch('signallab_pc.stft_tools.analyze', side_effect=AssertionError('unexpected FFT')):
            reopened.reopen_stft(key)
            self.wait_for_calculation(reopened)
        restored = reopened.pages[route].panel
        self.assertEqual(reopened.project.headers(), before)
        self.assertEqual(restored.fields['length'].text(), '13')
        np.testing.assert_array_equal(restored.result['values'], panel.result['values'])
        restored.explorer.inverse()
        self.wait_for_calculation(reopened)
        self.warning.assert_not_called()
        np.testing.assert_allclose(restored.explorer.inverse_view.result.values, signal.values, atol=1e-12)
