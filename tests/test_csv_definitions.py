import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from signallab_pc.data_import import load_signal
from signallab_pc.model import Signal
from signallab_pc.operations import even_odd_parts
from signallab_pc.storage import load_csv, save_csv, save_signal_file


class CSVDefinitions(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'señal.csv'

    def test_export_preserves_previous_file_when_generated_axis_overflows(self):
        source = Signal([1, 2, 3], origin=1e308, step=1e307, units='s', domain='continuous')
        # A caller can edit the mutable step after constructing the record.
        source.step = 1e308
        self.path.write_bytes(b'old')
        with self.assertRaisesRegex(ValueError, 'rango numérico'):
            save_csv(source, self.path)
        self.assertEqual(self.path.read_bytes(), b'old')
        vector = Signal([1-2j, 3j], origin=-3)
        path = self.path.with_suffix('.npy')
        save_signal_file(vector, path)
        np.testing.assert_array_equal(np.load(path, allow_pickle=False), vector.values)
        with self.assertRaisesRegex(ValueError, 'extensión'):
            save_signal_file(vector, self.path.with_suffix('.txt'))

    def test_physical_time_preview_and_channel_mapping_check_the_entire_axis(self):
        from signallab_pc.table_channels import clock_hint, numeric_header

        self.assertFalse(numeric_header([], False))
        self.assertTrue(numeric_header(['1,2', '0,2'], True))
        self.assertEqual(clock_hint(['0,1'], ',', 0, 0, 'ms', False), '')
        self.assertEqual(clock_hint(['0,1', 'inf,3'], ',', 0, 0, 's', False), '')
        lines = ['t,a,b', '0,1,2', '0.5,2,3', '1,3,4']
        self.assertIn('2000 Hz', clock_hint(lines, ',', 1, 0, 'ms', False))
        self.path.write_text('\n'.join(lines), encoding='ascii')
        for changes in ({'channels': []}, {'axis_column': -1}, {'channels': [(0, None, 'a', 'V')]},
                        {'channels': [(1, 2, 'a', 'V'), (2, None, 'b', 'V')]},
                        {'origin': '.5'}, {'origin': 'nan'}, {'rate': 1000}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                load_csv(self.path, **({'axis_units': 'ms'} | changes))
        with self.assertRaisesRegex(ValueError, 'Fs manual'):
            load_csv(self.path, domain='continuous', rate=2000)
        signal = load_csv(self.path, axis_units='ms', origin=-7)
        self.assertEqual(signal.origin, -7)
        self.assertEqual(signal.metadata['sample_rate_hz'], 2000)
        np.testing.assert_array_equal(signal.values, [1, 2, 3])
        self.path.write_text('\n'.join(lines + ['1.75,4,5']), encoding='ascii')
        with self.assertRaisesRegex(ValueError, 'uniforme'):
            load_csv(self.path, axis_units='ms')

    def test_native_header_and_axis_must_agree_before_a_signal_is_loaded(self):
        signal = Signal([1, 2j, -3], origin=.5, step=.25, units='s', domain='continuous',
                        expression='t', metadata={'full_axis_definition': 't'})
        save_csv(signal, self.path)
        with self.path.open(encoding='utf-8-sig', newline='') as stream:
            original = list(csv.reader(stream))
        for options in ({'interval': (0, 1)}, {'rate': 4}, {'amplitude_units': 'V'}):
            with self.assertRaisesRegex(ValueError, 'completo'):
                load_csv(self.path, **options)
        for row, index, value, error in (
            (0, 2, 'domain=other', 'Dominio CSV'),
            (0, 2, 'name=duplicate', 'Cabecera CSV'),
            (0, 3, None, 'Falta la expresión'),
            (0, 3, 'expression="t+1"', 'no coincide'),
            (0, 7, 'metadata=[]', 'diccionario'),
            (1, 0, 'n', 'Encabezado'),
            (2, 0, '1', 'no coincide'),
            (3, 0, '0.8', 'paso declarado'),
        ):
            rows = [line.copy() for line in original]
            if value is None:
                del rows[row][index]
            else:
                rows[row][index] = value
            if row == 2:
                for line in rows[3:]:
                    line[0] = str(float(line[0]) + .5)
            with self.path.open('w', encoding='utf-8', newline='') as stream:
                csv.writer(stream).writerows(rows)
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                load_csv(self.path)
        save_csv(signal, self.path)
        restored = load_csv(self.path)
        self.assertEqual(restored.expression, 't')
        np.testing.assert_array_equal(restored.axis, [.5, .75, 1.])
        np.testing.assert_array_equal(restored.values, signal.values)

    def test_external_axis_and_clock_reject_ambiguous_and_unrepresentable_values(self):
        self.path.write_text('time,value\n0,2\n1,3\n', encoding='ascii')
        for options in ({'delimiter': '|'}, {'decimal_comma': True}, {'skip_rows': -1},
                        {'axis_column': None, 'axis_units': 'ms'}, {'axis_units': 'Hz'},
                        {'axis_units': 'ms', 'rate': -2}, {'skip_rows': 5}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                load_csv(self.path, **options)
        for coordinates in (('0', '1.5'), ('0', '2'), ('0', str(2**63)), ('0', 'NaN')):
            self.path.write_text('n,x\n'+coordinates[0]+',1\n'+coordinates[1]+',2\n', encoding='ascii')
            with self.assertRaises(ValueError):
                load_csv(self.path)
        self.path.write_text('x\n1\n2\n3\n', encoding='ascii')
        with self.assertRaisesRegex(ValueError, 'rango numérico'):
            load_csv(self.path, domain='continuous', axis_column=None, real_column=0,
                     origin=1e308, step=1e308)
        signal = load_csv(self.path, axis_column=None, real_column=0, origin=-2, rate=48000)
        self.assertEqual(signal.metadata['sample_rate_hz'], 48000)
        np.testing.assert_array_equal(signal.axis, [-2, -1, 0])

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
