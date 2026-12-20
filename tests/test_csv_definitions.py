import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from signallab_pc.data_import import load_signal
from signallab_pc.model import Signal
from signallab_pc.operations import even_odd_parts
from signallab_pc.storage import load_csv, save_csv


class CSVDefinitions(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'señal.csv'

    def test_scope_and_parity_survive_native_csv(self):
        for expression, key, values, even in [
            ('1', 'full_axis_definition', [1, 1], [1, 1, 1]),
            ('RepeatSamples(n, 0, (1, 2*i,))', 'periodic_definition', [1, 2j], [2j, 1, 2j]),
            ('1', None, [1, 1], [.5, 1, .5]),
            ('exp(i*pi*n/2)', None, [1, 1j], [.5j, 1, .5j]),
        ]:
            with self.subTest(expression=expression, key=key):
                metadata = {key: expression} if key else {}
                source = Signal(values, expression=expression, metadata=metadata)
                save_csv(source, self.path)
                restored = load_signal(None, 'import', self.path)
                self.assertEqual(restored.expression, expression)
                self.assertEqual(restored.metadata, metadata)
                np.testing.assert_array_equal(restored.values, values)
                np.testing.assert_array_equal(even_odd_parts(restored)[0].values, even)

    def test_legacy_csv_restores_only_explicit_scope_and_rejects_foreign_syntax(self):
        for expression in ('1', '', 'n.__class__', 'open(n)', 'where(n,1,other(n))'):
            metadata = {'full_axis_definition': expression} if expression else {}
            with self.path.open('w', newline='', encoding='utf-8') as stream:
                writer = csv.writer(stream)
                writer.writerow(['# SignalLab CSV v1', 'domain=discrete', 'metadata='+json.dumps(metadata)])
                writer.writerows([['axis', 'real', 'imag'], [0, 1, 0], [1, 1, 0]])
            if expression in ('1', ''):
                self.assertEqual(load_csv(self.path).expression, expression)
            else:
                with self.assertRaisesRegex(ValueError, 'definición matemática'):
                    load_csv(self.path)

    def test_unknown_native_version_never_falls_back_to_a_column_mapping(self):
        self.path.write_text('# SignalLab CSV v20,domain=discrete\n0,1,0\n')
        with self.assertRaisesRegex(ValueError, 'Versión CSV'):
            load_signal(None, 'import', self.path)
