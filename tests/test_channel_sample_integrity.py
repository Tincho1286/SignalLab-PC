"""Corrupt external records must never turn into plausible engineering data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc import jobs, reuse_sources
from signallab_pc.channel_exchange import stage_results
from signallab_pc.filters import Transfer
from signallab_pc.input_files import complex_pairs
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.storage import signal_from_document, save_json


def standalone(pairs):
    return dict(format='signallab-signal',schema_version=1,origin=-1,step=1,
                units='n',name='x',domain='discrete',samples=pairs)


class SampleIntegrity(TestCase):
    def test_same_validation_for_project_and_individual_signal(self):
        project = Project()
        project.add(Signal([1,2]))
        document = project.document()
        for bad in ([], [1], [True,False], ['1',0], [0,0,0], None, [2**4096,0], [0,np.inf]):
            pairs = [[1,-3],bad]
            document['records'][0]['data']['values'] = pairs
            with self.subTest(pair=str(bad)[:40]):
                with self.assertRaises(ValueError):
                    Project.from_document(document)
                with self.assertRaises(ValueError):
                    signal_from_document(standalone(pairs))
        with self.assertRaises(ValueError):
            signal_from_document(dict(standalone([[1,0]]),schema_version=True))

    def test_transfer_cannot_silently_acquire_a_zero(self):
        project = Project()
        project.add(Transfer([1],[1,-.5]))
        document = project.document()
        document['records'][0]['data']['a'][1] = []
        with self.assertRaisesRegex(ValueError,'coeficientes a, posición 2'):
            Project.from_document(document)

    def test_cancel_between_conversion_blocks_then_recover(self):
        pairs = [[.25,-.5]]*20000
        pairs[8192] = [1]
        checks = []
        def cancel():
            checks.append(1)
            if len(checks)==3:
                raise jobs.OperationCancelled()
        with self.assertRaises(jobs.OperationCancelled):
            signal_from_document(standalone(pairs),checkpoint=cancel)
        with self.assertRaisesRegex(ValueError,'8193'):
            signal_from_document(standalone(pairs))
        pairs[8192] = [-0.,-0.]
        restored = signal_from_document(standalone(pairs))
        self.assertTrue(np.signbit(restored.values[8192].real))
        self.assertTrue(np.signbit(restored.values[8192].imag))
        self.assertEqual(restored.values[-1],.25-.5j)

    def test_budget_rejected_before_decode(self):
        with patch('signallab_pc.resources.available_physical_memory',return_value=64):
            with self.assertRaises(ResourceLimitError):
                complex_pairs([[1,0]])
        np.testing.assert_array_equal(complex_pairs([[2,-1]]),[2-1j])

    def test_picker_cancels_before_publication_then_imports_once(self):
        from PySide6.QtWidgets import QApplication,QWidget
        from signallab_pc.data_import import load_results
        app = QApplication.instance() or QApplication([])
        window = QWidget()
        self.addCleanup(window.deleteLater)
        panel = QWidget(window)
        window.project = Project()
        window.project.add(Signal([99]))
        before = window.project.document()
        refreshed = []
        window.refresh_project = lambda: refreshed.append(get_ident())
        thread = get_ident()
        def interrupt(*args):
            self.assertNotEqual(get_ident(),thread)
            raise jobs.OperationCancelled()
        with TemporaryDirectory() as root:
            path = Path(root)/'sensor.json'
            save_json(Signal([1+2j,-3]),path)
            with patch('signallab_pc.data_import.QFileDialog.getOpenFileName',return_value=(str(path),'')):
                with patch.object(reuse_sources,'source_info',side_effect=interrupt):
                    self.assertIsNone(load_results(panel,'signal',{}))
                self.assertEqual(window.project.document(),before)
                self.assertFalse(refreshed)
                key = load_results(panel,'signal',{})
                np.testing.assert_array_equal(window.project.get(key).values,[1+2j,-3])
                self.assertEqual(refreshed,[thread])
            with self.assertRaisesRegex(ValueError,'compatibles'):
                stage_results(path,'system',{})
        app.processEvents()
