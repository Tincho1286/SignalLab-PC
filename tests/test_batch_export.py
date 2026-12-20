from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from signallab_pc import batch_export


class BatchExport(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'resultado.csv'
        self.old = {'resultado_1.csv': b'uno', 'resultado_2.csv': b'dos'}
        for name, data in self.old.items():
            (self.root / name).write_bytes(data)

    def files(self):
        return {p.name: p.read_bytes() for p in self.root.iterdir()}

    def export(self, choice, writer=lambda value, path: path.write_bytes(value)):
        def resolve(paths):
            self.assertEqual([p.name for p in paths], list(self.old))
            return choice
        return batch_export.export_batch(self.path, ('1', '2', '3'), (b'a', b'b', b'c'), writer, resolve)

    def test_cancel_and_rename_keep_originals_and_group_all_names(self):
        self.assertEqual(self.export('cancel', lambda *_: self.fail()), ())
        self.assertEqual(self.files(), self.old)
        (self.root / 'resultado (1)_3.csv').write_bytes(b'x')
        targets = self.export('rename')
        self.assertEqual([p.name for p in targets], [f'resultado (2)_{i}.csv' for i in range(1, 4)])
        self.assertEqual(self.files(), {**self.old, 'resultado (1)_3.csv': b'x',
                                        **dict(zip([p.name for p in targets], (b'a', b'b', b'c')))})

    def test_full_disk_during_second_write_never_publishes_first(self):
        def write(value, path):
            path.write_bytes(value)
            self.assertEqual((self.root / 'resultado_1.csv').read_bytes(), b'uno')
            if value == b'b':
                raise OSError('disk full')
        with self.assertRaisesRegex(OSError, 'disk full'):
            self.export('replace', write)
        self.assertEqual(self.files(), self.old)

    def test_failure_during_publication_restores_originals_and_allows_retry(self):
        publish = batch_export._publish_new
        for error in (PermissionError, KeyboardInterrupt):
            def fail_second(source, target):
                if source.parent.name != 'originales' and target.name == 'resultado_2.csv':
                    raise error()
                publish(source, target)
            with patch.object(batch_export, '_publish_new', fail_second), self.assertRaises(error):
                self.export('replace')
            self.assertEqual(self.files(), self.old)
        self.export('replace')
        self.assertEqual(self.files(), {'resultado_1.csv': b'a', 'resultado_2.csv': b'b', 'resultado_3.csv': b'c'})

    def test_unconfirmed_new_file_aborts_and_reverts_prior_replacements(self):
        def write(value, path):
            path.write_bytes(value)
            if value == b'c':
                (self.root / path.name).write_bytes(b'externo')
        with self.assertRaises(FileExistsError):
            self.export('replace', write)
        self.assertEqual(self.files(), {**self.old, 'resultado_3.csv': b'externo'})
