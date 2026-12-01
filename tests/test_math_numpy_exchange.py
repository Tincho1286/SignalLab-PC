"""Exercise NumPy exchange through independent NumPy readers and SignalLab entry points."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np

from signallab_pc import session
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.numpy_exchange import load_numpy_signal, save_numpy_signal
from signallab_pc.resources import ResourceLimitError
from signallab_pc.storage import save_signal_file


class NumpyExchangeTests(unittest.TestCase):
    def test_numpy_v2_big_endian_vector_and_explicit_axis(self):
        samples = np.array([1 - 2j, 0, -3j, 2.5], dtype='>c8')
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'spectrum.npy'
            with path.open('wb') as stream:
                np.lib.format.write_array(stream, samples, version=(2, 0), allow_pickle=False)
            with self.assertRaisesRegex(ValueError, 'paso'):
                load_numpy_signal(path, domain='frequency')
            spectrum = load_numpy_signal(path, domain='frequency', units='rad/muestra', origin=-1, step=.5)
            np.testing.assert_array_equal(spectrum.values, samples)
            np.testing.assert_array_equal(spectrum.axis, [-1, -.5, 0, .5])
            self.assertEqual(spectrum.units, 'rad/muestra')
            with self.assertRaisesRegex(ValueError, 'unidades'):
                load_numpy_signal(path, domain='continuous', units='rad/s', step=.25)

    def test_incompatible_shapes_and_numeric_precision_are_reported(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'samples.npy'
            for samples, diagnostic in (
                (np.zeros((2, 2)), 'una dimensión'), (np.array([], dtype=float), 'no vacío'),
                (np.array([None], dtype=object), 'precisión compatible'),
                (np.array([2**53 + 1], dtype=np.uint64), 'rango exacto'),
                (np.array([1, np.inf]), 'finitas'),
            ):
                with self.subTest(dtype=samples.dtype, shape=samples.shape):
                    np.save(path, samples, allow_pickle=samples.dtype.hasobject)
                    with self.assertRaisesRegex(ValueError, diagnostic):
                        load_numpy_signal(path)
            np.save(path, np.array([2**53, -2**53], dtype=np.int64), allow_pickle=False)
            np.testing.assert_array_equal(load_numpy_signal(path).values, [2**53, -2**53])
            with self.assertRaises(ResourceLimitError):
                load_numpy_signal(path, ExecutionContext(max_work_bytes=64))
            raw = path.read_bytes()
            for blob in (raw[:-1], raw + b'\0'):
                path.write_bytes(blob)
                with self.assertRaisesRegex(ValueError, 'tamaño'):
                    load_numpy_signal(path)
            path.write_bytes(raw[:16])
            with self.assertRaisesRegex(ValueError, 'cabecera.*incompleta'):
                load_numpy_signal(path)

    def test_cancellation_preserves_previous_exports_for_all_signal_formats(self):
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            signal = Signal([3+4j, -2j], -7, metadata={'time_start_s': .125, 'sample_rate_hz': 32})
            for suffix in ('npy', 'slbin', 'json', 'csv'):
                path = directory / f'samples.{suffix}'
                save_signal_file(signal, path)
                previous = path.read_bytes()
                cancel = Event()
                with self.subTest(suffix=suffix), patch('signallab_pc.atomic_file.os.fsync', side_effect=lambda _: cancel.set()):
                    with self.assertRaises(OperationCancelled):
                        save_signal_file(Signal([0]), path, execution=ExecutionContext(cancel=cancel))
                self.assertEqual(path.read_bytes(), previous)
            self.assertEqual({file.suffix for file in directory.iterdir()}, {'.npy', '.slbin', '.json', '.csv'})
            np.testing.assert_array_equal(np.load(directory / 'samples.npy', allow_pickle=False), signal.values)
            restored = load_numpy_signal(directory / 'samples.npy')
            self.assertEqual((restored.origin, restored.units, restored.metadata), (0, 'n', {}))

            previous = (directory / 'samples.npy').read_bytes()
            signal.values[0] = np.nan
            with self.assertRaisesRegex(ValueError, 'muestras finitas'):
                save_numpy_signal(signal, directory / 'samples.npy')
            self.assertEqual((directory / 'samples.npy').read_bytes(), previous)

    def test_npy_input_and_export_cross_the_cli_boundary_without_qt(self):
        bootstrap = """import importlib.abc, sys
class RejectQt(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(('PySide6', 'PyQt', 'matplotlib.backends.backend_qt')):
            raise AssertionError(fullname)
sys.meta_path.insert(0, RejectQt())
from signallab_pc.__main__ import main
raise SystemExit(main(sys.argv[1:]))
"""
        def cli(*arguments):
            result = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', bootstrap, *map(str, arguments)],
                                    capture_output=True, text=True, encoding='utf-8', timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        with TemporaryDirectory() as directory:
            path = Path(directory)
            input_path, session_path, output_path = (path / name for name in ('input.npy', 'spectrum.slproj', 'output.npy'))
            save_numpy_signal(Signal([0, 1, 0, 0]), input_path)
            result = cli('dft', '--signal', input_path, '--order', 'bins', '--output', session_path)
            receipt = cli('project', 'export-signal', '--session', session_path, '--record', result['result_id'], '--output', output_path)
            self.assertEqual(receipt['samples'], 4)
            np.testing.assert_allclose(np.load(output_path, allow_pickle=False), [1, -1j, -1, 1j], atol=1e-14)
            project, _ = session.load(session_path)
            self.assertEqual(project.dependencies()[result['result_id']], (result['source_id'],))
