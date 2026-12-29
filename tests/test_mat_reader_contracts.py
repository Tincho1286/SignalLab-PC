"""File identity, resource accounting and data fidelity at the MAT worker boundary."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import h5py
import numpy as np
from scipy.io import savemat

from signallab_pc import matlab_process as mat


class MatReaderContracts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / 'samples.mat'
        self.path.write_bytes(b'abc')

    def test_only_regular_nonempty_unchanged_files_can_be_read(self):
        with self.assertRaises(ValueError):
            mat.file_identity(self.root)
        original = mat.file_identity(self.path)
        self.path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'selección'), mat._open_source(self.path, original):
            self.fail('Stale source accepted')
        with self.assertRaisesRegex(ValueError, 'durante'), mat._open_source(
                self.path, mat.file_identity(self.path)):
            self.path.write_bytes(b'abc')
        self.path.write_bytes(b'')
        with self.assertRaises(mat.ResourceLimitError):
            mat.file_identity(self.path)

    def test_reader_releases_slot_after_memory_refusal(self):
        stamp = mat.file_identity(self.path)
        with mat._READERS, self.assertRaisesRegex(mat.ResourceLimitError, 'otro archivo'):
            mat.read_mat(self.path, stamp)
        with patch.object(mat, 'available_physical_memory', return_value=512*1024**2):
            for _ in range(2):
                with self.assertRaisesRegex(mat.ResourceLimitError, '256 MiB'):
                    mat.read_mat(self.path, stamp)

    def test_worker_reports_invalid_budget_before_opening_source(self):
        for budget in (True, 0, mat.MAT_WORKER_BYTES+1):
            (self.root/'request.json').write_text(json.dumps(dict(budget=budget)), encoding='utf8')
            self.assertEqual(mat.worker(self.root), 1)
            reply = json.loads((self.root/'result.json').read_text(encoding='utf8'))
            self.assertIn('Presupuesto', reply['error'])

    def test_catalogue_and_shape_checks_for_both_mat_formats(self):
        savemat(self.path, dict(text='abc', empty=np.empty((0, 1)), cube=np.ones((2, 2, 2))))
        with self.path.open('rb') as stream, self.assertRaisesRegex(ValueError, 'No hay'):
            mat._entries(stream, False)
        samples = np.arange(6.).reshape(2, 3)
        for hdf in (False, True):
            if hdf:
                with h5py.File(self.path, 'w') as file:
                    file['x'] = samples.T
                    file['y'] = samples.T
            else:
                savemat(self.path, dict(x=samples, y=samples))
            with self.path.open('rb') as stream, patch.object(mat, 'MAT_VARIABLES', 1):
                with self.assertRaises(mat.ResourceLimitError):
                    mat._entries(stream, hdf)
            with self.path.open('rb') as stream:
                np.testing.assert_array_equal(mat._load(stream, hdf, 'x', (2, 3)), samples)
            with self.path.open('rb') as stream, self.assertRaisesRegex(ValueError, 'dimensiones'):
                mat._load(stream, hdf, 'x', (3, 2))

    def test_binary_reply_must_match_exact_numeric_shape_and_length(self):
        for shape in (None, (1, 0), (True, 1), (1, 2, 3), (1.5,)):
            with self.assertRaises(ValueError):
                mat._array_bytes(shape, 8)
        reply = dict(dtype='<f8', shape=[1, 2])
        for change in (dict(dtype='O'), dict(shape=[2, 1])):
            with self.assertRaisesRegex(ValueError, 'incompatible'):
                mat._read_array(self.path, reply | change, (1, 2))
        for size in (15, 17):
            self.path.write_bytes(bytes(size))
            with self.assertRaisesRegex(ValueError, 'incompleta'):
                mat._read_array(self.path, reply, (1, 2))
