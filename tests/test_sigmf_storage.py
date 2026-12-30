"""Known binary layouts and independent SigMF fixtures, integrity and recovery."""

from dataclasses import replace
from hashlib import sha512
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import tarfile
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.experimental_stream import StreamContinuity
from signallab_pc.iq_encoding import IQEncoding
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.resources import ResourceLimitError
from signallab_pc.sigmf_metadata import MAX_METADATA
from signallab_pc.sigmf_storage import SigmfWriter, copy_sigmf, open_sigmf, read_raw_iq, save_sigmf, verify_sigmf_reference


class IQEncodingTests(unittest.TestCase):
    def test_iq_scale_overflow_is_rejected_before_converting_to_integer_codes(self):
        for datatype in ('cf64_le', 'ci16_le'):
            with self.subTest(datatype=datatype), self.assertRaisesRegex(ValueError, 'códigos no finitos'):
                IQEncoding(datatype, scale=1e-200).encode([1e200+1j])

    def test_interleaved_endianness_and_unsigned_offset(self):
        expected = struct.pack('>hhhh', 10, -20, -30, 40)
        encoding = IQEncoding('ci16_be', .1)
        values = [1-2j, -3+4j]
        self.assertEqual(encoding.encode(values), expected)
        np.testing.assert_array_equal(encoding.decode(expected), values)
        unsigned = IQEncoding('cu8', .5, 128)
        np.testing.assert_array_equal(unsigned.decode(bytes([130, 124, 128, 129])), [1-2j, .5j])
        self.assertEqual(unsigned.encode([1-2j, .5j]), bytes([130, 124, 128, 129]))
        self.assertEqual(IQEncoding('cu8').default_units, 'count')

    def test_real_and_complex_floating_layouts(self):
        floats = IQEncoding('cf32_le')
        self.assertEqual(floats.encode([1.5-3j, 2j]), struct.pack('<4f', 1.5, -3, 0, 2))
        real = IQEncoding('rf64_be')
        np.testing.assert_array_equal(real.decode(struct.pack('>3d', 1, -3, 7)), [1, -3, 7])
        for operation, payload in ((real.encode, [1j]), (floats.encode, [[1]]), (floats.encode, [1e100]),
                                  (floats.decode, struct.pack('<2f', float('nan'), 3)), (floats.decode, b'x'),
                                  (IQEncoding('ci8').encode, [128])):
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                operation(payload)
        for encoding in ('ci16', 'cu8_le', 'cf8', 'ci64_be', 'cf16_be', 'raw'):
            with self.assertRaises(ValueError):
                IQEncoding(encoding)


class SigmfTests(unittest.TestCase):
    def test_capture_discontinuities_and_metadata_limits_are_checked_before_import(self):
        from signallab_pc.sigmf_metadata import validate_metadata

        header = {'core:version': '1.2.6', 'core:datatype': 'ci16_le', 'core:sample_rate': 10,
                  'core:extensions': [{'name': 'signallab', 'version': '1.0.0', 'optional': True}]}
        first = {'core:sample_start': 0, 'core:global_index': 10}
        second = {'core:sample_start': 2, 'core:global_index': 0}
        document = {'global': header, 'captures': [first, second], 'annotations': []}
        index = validate_metadata(document, 16)
        self.assertEqual(index.captures[1].context.index_basis, 'observed')
        self.assertIsNone(index.captures[1].lost_before)
        self.assertEqual(index.captures[1].discontinuity, 'restart')
        for context in (ExperimentalContext(ExperimentalClock(10)),
                        ExperimentalContext(ExperimentalClock(10, 1, .5), index_basis='observed')):
            inconsistent = dict(second, **{'signallab:context': context.document()})
            with self.assertRaisesRegex(ValueError, 'reloj coherente'):
                validate_metadata(dict(document, captures=[first, inconsistent]), 16)
        for invalid in (dict(document, extra=True), dict(document, annotations=[{'bad': 1}]),
                        dict(document, annotations=[{'core:sample_start': 0, 'core:comment': float('nan')}])):
            with self.subTest(keys=list(invalid)), self.assertRaises(ValueError):
                validate_metadata(invalid, 16)
        for kind, lost in (('invalid', 0), ('continuous', 1), ('gap', 0), ('restart', -1),
                           ('restart', True), ('gap', None), ('continuous', 0)):
            bad = dict(second, **{'signallab:discontinuity': kind, 'signallab:lost_before': lost})
            with self.subTest(kind=kind, lost=lost), self.assertRaises(ValueError):
                validate_metadata(dict(document, captures=[first, bad]), 16)
        with patch('signallab_pc.sigmf_metadata.MAX_METADATA', 32):
            with self.assertRaisesRegex(ValueError, 'tamaño'):
                validate_metadata(document, 16)

    def test_inflight_capture_changes_abort_read_import_and_copy(self):
        from signallab_pc import sigmf_storage as storage

        meta, raw = self.pair({'core:sample_rate': 4096}, [{'core:sample_start': 0}], [])
        recording = open_sigmf(meta)
        dest = self.directory/'backup.sigmf'
        save_sigmf(SampleBlock([1, 2], -20, self.context).to_signal(), dest, IQEncoding('cf64_le'))
        original = dest.read_bytes()
        encoding = IQEncoding('ci16_le')
        for operation in (
                lambda: open_sigmf(meta),
                lambda: list(read_raw_iq(raw, encoding, self.context, first_index=-20)),
                lambda: storage.import_raw_iq(raw, dest, encoding, self.context, first_index=-20),
                lambda: copy_sigmf(recording, dest)):
            with self.subTest(operation=operation), patch.object(
                    storage, '_identity', side_effect=[recording.data_identity, None]):
                with self.assertRaisesRegex(ValueError, 'cambió'):
                    operation()
                self.assertEqual(dest.read_bytes(), original)
        raw.write_bytes(raw.read_bytes()+bytes(4))
        with self.assertRaisesRegex(ValueError, 'Volvé a abrirlo'):
            copy_sigmf(recording, dest)
        self.assertEqual(dest.read_bytes(), original)

    def test_sigmf_checks_file_length_before_decoding_and_bounds_tar_reads(self):
        from signallab_pc import sigmf_storage as storage

        with self.assertRaisesRegex(ValueError, 'incompleta'):
            storage._read_exact(BytesIO(b'123'), 4)
        with self.assertRaisesRegex(ValueError, 'cabecera'):
            storage._ArchiveReader(BytesIO()).read(MAX_METADATA+tarfile.RECORDSIZE+1)
        with self.assertRaises(ResourceLimitError):
            storage._archive_layout(BytesIO(), MAX_METADATA+2*1024**2, 1, ExecutionContext())
        writer = SigmfWriter(self.directory/'empty.sigmf', IQEncoding('ci16_le'))
        with writer:
            with self.assertRaises(ValueError):
                writer.__enter__()
        self.assertFalse(writer.path.exists())

    def test_interval_keeps_only_overlapping_annotations_in_original_coordinates(self):
        labels = [{'core:sample_start': index, 'core:sample_count': 1, 'core:label': str(index)}
                  for index in (0, 1, 2, 3)]
        metadata, _ = self.pair({'core:sample_rate': 4096}, [{'core:sample_start': 0}], labels)
        selected = open_sigmf(metadata).read_signal(start=1, stop=3)
        data = selected.metadata['sigmf_source_metadata']
        self.assertEqual(data['source_sample_interval'], [1, 3])
        self.assertEqual([item['core:label'] for item in data['annotations']], ['1', '2'])

    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.directory = Path(self.folder.name)
        self.context = ExperimentalContext(ExperimentalClock(4096, -20, .25, 'synthetic', timestamp_utc='2026-12-02T18:00:00Z'),
                                           center_hz=100e6, device='virtual', amplitude_units='V')

    def pair(self, fields, captures, annotations, payload=b'\x00'*16):
        metadata = self.directory/'input.sigmf-meta'
        data = self.directory/'input.sigmf-data'
        document = {'global': {'core:version': '1.2.6', 'core:datatype': 'ci16_le', **fields},
                    'captures': captures, 'annotations': annotations}
        metadata.write_text(json.dumps(document), encoding='utf-8')
        data.write_bytes(payload)
        return metadata, data

    def test_external_pair_preserves_capture_offsets_metadata_and_partial_selection(self):
        codes = [1-3j, 2+4j, -2+2j, -1j, 9+0j, 3+1j]
        payload = struct.pack('<12h', *(int(part) for value in codes for part in (value.real, value.imag)))
        external, _ = self.pair({'core:sample_rate': 1000., 'core:offset': 100, 'core:sha512': sha512(payload).hexdigest(),
                                 'core:extensions': [{'name': 'lab', 'version': '1.2.3', 'optional': True}],
                                 'lab:notes': ['measurements', 42]},
                                [{'core:sample_start': 100, 'core:global_index': 310, 'core:frequency': 1e6,
                                  'core:datetime': '2026-12-02T20:00:00Z'},
                                 {'core:sample_start': 103, 'core:global_index': 315, 'core:frequency': 2e6}],
                                [{'core:sample_start': 101, 'core:sample_count': 2, 'lab:label': 'pulse'}], payload)
        imported = open_sigmf(external)
        self.assertTrue(imported.hash_declared)
        self.assertEqual(imported.index.count, 6)
        self.assertEqual(imported.index.document['global']['lab:notes'], ['measurements', 42])
        blocks = list(imported.iter_blocks(block_size=2))
        self.assertEqual([b.first_index for b in blocks], [310, 312, 315, 317])
        np.testing.assert_array_equal(np.concatenate([b.values for b in blocks]), codes)
        self.assertEqual(blocks[2].lost_before, 2)
        self.assertEqual(blocks[2].context.center_hz, 2e6)
        self.assertEqual(blocks[0].context.clock.timestamp_utc, '2026-12-02T20:00:00Z')
        self.assertIsNone(blocks[2].context.clock.timestamp_utc)
        selected = imported.read_signal(start=1, stop=3)
        with patch('signallab_pc.sigmf_storage.MAX_RECORD_SAMPLES', 1):
            with self.assertRaises(ResourceLimitError):
                imported.read_signal(start=1, stop=3)
        with patch('signallab_pc.sigmf_storage._identity', side_effect=[imported.data_identity, None]):
            with self.assertRaisesRegex(ValueError, 'cambió'):
                list(imported.iter_blocks(block_size=2))
        self.assertEqual(selected.origin, 311)
        self.assertEqual(selected.metadata['amplitude_units'], 'count')
        self.assertIn('sigmf_reference', selected.metadata)
        original=selected.metadata['sigmf_source_metadata']
        self.assertEqual(original['source_sample_interval'],[101,103])
        self.assertEqual(original['annotations'],[{'core:sample_start':101,'core:sample_count':2,'lab:label':'pulse'}])
        self.assertEqual(original['global']['lab:notes'],['measurements',42])
        self.assertEqual(original['captures'][0]['core:global_index'],310)
        np.testing.assert_array_equal(selected.values, codes[1:3])
        copied_path = self.directory/'copy.sigmf'
        copied_ref = copy_sigmf(imported, copied_path)
        copy = open_sigmf(copied_path)
        self.assertEqual(imported.index.document, copy.index.document)
        self.assertEqual(copied_ref['dataset_sha512'], imported.dataset_sha512)
        with self.assertRaises(ValueError):
            copy_sigmf(copy, copied_path)
        with self.assertRaises(ValueError):
            imported.read_signal(start=1, stop=4)
        with self.assertRaises(ValueError):
            list(imported.iter_blocks(start=-1))

    def test_atomic_archive_restart_and_roundtrip_reference(self):
        from shutil import copyfile
        path = self.directory/'record.sigmf'
        encoding = IQEncoding('cf64_le')
        first = SampleBlock([1, 2j], -20, self.context)
        gap = SampleBlock([3+4j, -2], -16, self.context, 'gap', 2)
        new_context = replace(self.context, clock=ExperimentalClock(4096, -10, .5), center_hz=101e6)
        restart = SampleBlock([5j], -10, new_context, 'restart')
        with SigmfWriter(path, encoding) as writer:
            writer.write(first)
            writer.write(gap)
            writer.write(restart)
            reference = writer.finish(annotations=[{'core:sample_start': 3, 'core:sample_count': 2, 'core:label': 'touch'}])
        archive = open_sigmf(path)
        self.assertEqual(archive.reference(), reference)
        from signallab_pc.result_summary import calculation_summary
        report = calculation_summary(reference).plain_text()
        self.assertIn(reference['dataset_sha512'],report)
        self.assertIn(reference['metadata_sha256'],report)
        self.assertIn('Muestras: 5',report)
        self.assertIsNone(calculation_summary({'format':'sigmf'}))
        self.assertEqual(archive.index.document['annotations'][0]['core:label'], 'touch')
        self.assertEqual(archive.index.document['captures'][0]['core:datetime'], '2026-12-02T18:00:00Z')
        self.assertEqual(archive.index.document['captures'][0]['signallab:first_index'], -20)
        guard = StreamContinuity()
        checked = list(archive.iter_blocks())
        for block in checked:
            guard.accept(block)
        self.assertEqual(guard.progress.known_lost_samples, 2)
        self.assertEqual(guard.progress.restarts, 1)
        np.testing.assert_array_equal(np.concatenate([part.values for part in checked]), [1, 2j, 3+4j, -2, 5j])
        relocated = self.directory/'renamed.sigmf'
        copyfile(path, relocated)
        self.assertEqual(verify_sigmf_reference(reference, relocated).dataset_sha512, reference['dataset_sha512'])
        with relocated.open('r+b') as stream:
            stream.seek(archive.data_position)
            stream.write(b'\x99')
        with self.assertRaisesRegex(ValueError, 'SHA-512'):
            open_sigmf(relocated)

    def test_tampering_and_missing_rate_are_reported(self):
        meta, data = self.pair({}, [], [])
        with self.assertRaisesRegex(ValueError, 'no declara Fs'):
            open_sigmf(meta)
        file = open_sigmf(meta, rate_override=10.)
        self.assertFalse(file.hash_declared)
        self.assertEqual(file.read_signal().metadata['sample_rate_hz'], 10.)
        self.assertEqual(verify_sigmf_reference(file.reference(),meta).reference(),file.reference())
        with self.assertRaisesRegex(ValueError, 'huellas y dimensiones'):
            verify_sigmf_reference(file.reference(), meta, rate_override=20.)
        with self.assertRaises(ValueError):
            verify_sigmf_reference({}, meta, rate_override=10.)
        data.write_bytes(b'\x12'*17)
        with self.assertRaisesRegex(ValueError, 'cambió'):
            list(file.iter_blocks())
        with self.assertRaisesRegex(ValueError, 'entero de muestras'):
            open_sigmf(meta, rate_override=10.)
        with self.assertRaises(ResourceLimitError):
            open_sigmf(meta, rate_override=10., max_bytes=8)
        with self.assertRaises(ValueError):
            open_sigmf(data)

    def test_malformed_metadata_and_archive_members(self):
        for fields in ({'core:dataset': '../secret.dat'}, {'core:num_channels': 2}, {'core:sha512':'short'},
                       {'core:sample_rate': -1.}, {'core:offset': -1}, {'core:extensions': [{'name': 'alien', 'version':'1', 'optional': False}]}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                meta, _ = self.pair({'core:sample_rate': 10, **fields}, [], [])
                open_sigmf(meta)
        for captures, annotations in (([{'core:sample_start': 0, 'core:header_bytes': 0}], []),
                                      ([{'core:sample_start': 4}], []),
                                      ([], [{'core:sample_start': 2, 'core:sample_count': 5}])):
            with self.assertRaises(ValueError):
                meta, _ = self.pair({'core:sample_rate': 10}, captures, annotations)
                open_sigmf(meta)
        archive_path = self.directory/'bad.sigmf'
        for name, member_type in (('../bad.sigmf-meta', tarfile.REGTYPE), ('input.sigmf-meta', tarfile.SYMTYPE)):
            with tarfile.open(archive_path, 'w:') as archive:
                info = tarfile.TarInfo(name)
                info.type = member_type
                archive.addfile(info, BytesIO())
            with self.assertRaises(ValueError):
                open_sigmf(archive_path)

    def test_metadata_size_and_names_checked_before_dataset_consumption(self):
        meta, _ = self.pair({'core:sample_rate': 10.}, [], [])
        with meta.open('r+b') as stream:
            stream.truncate(MAX_METADATA+1)
        with self.assertRaises(ResourceLimitError):
            open_sigmf(meta)
        archive_path = self.directory/'archive.sigmf'
        with tarfile.open(archive_path, 'w:') as archive:
            for name in ('one.sigmf-meta', 'two.sigmf-data'):
                entry = tarfile.TarInfo(name)
                entry.size = 3
                archive.addfile(entry, BytesIO(b'123'))
        with self.assertRaisesRegex(ValueError, 'nombres'):
            open_sigmf(archive_path)
        archive_path.write_bytes(b'ordinary file')
        with self.assertRaisesRegex(ValueError, 'TAR inválido'):
            open_sigmf(archive_path)

    def test_copy_recomputes_integrity_even_if_file_timestamp_is_restored(self):
        source, dataset = self.pair({'core:sample_rate': 10.}, [], [])
        recording = open_sigmf(source)
        target = self.directory/'protected.sigmf'
        copy_sigmf(recording, target)
        previous = target.read_bytes()
        stats = dataset.stat()
        dataset.write_bytes(b'\xff'*16)
        os.utime(dataset, ns=(stats.st_atime_ns, stats.st_mtime_ns))
        self.assertEqual(dataset.stat().st_size, stats.st_size)
        with self.assertRaisesRegex(ValueError, 'dataset cambió'):
            copy_sigmf(recording, target)
        self.assertEqual(target.read_bytes(), previous)
        with self.assertRaisesRegex(ValueError, 'dataset SigMF cambió'):
            next(recording.iter_blocks())
        with self.assertRaises(ValueError):
            list(recording.iter_blocks(block_size=0))
        with self.assertRaises(ValueError):
            recording.read_signal(start=3, stop=2)

    def test_sigmf_input_is_cancelled_between_blocks_and_respects_admission_limits(self):
        source, _ = self.pair({'core:sample_rate': 10.}, [], [])
        with self.assertRaises(ValueError):
            open_sigmf(source, max_bytes=True)
        with self.assertRaises(ResourceLimitError):
            open_sigmf(source, execution=ExecutionContext(max_work_bytes=64))
        recording = open_sigmf(source)
        cancel = Event()
        blocks = recording.iter_blocks(block_size=1, execution=ExecutionContext(cancel=cancel))
        self.assertEqual(len(next(blocks).values), 1)
        cancel.set()
        with self.assertRaises(OperationCancelled):
            next(blocks)
        path = self.directory/'standalone'; path.write_bytes(b'123')
        with self.assertRaises(ValueError):
            with SigmfWriter(path, recording.index.encoding):
                pass

    def test_partial_selection_can_cross_a_verified_chunk_boundary(self):
        count = 262_150
        codes = np.arange(count, dtype=np.int64) % 251
        components = np.column_stack((codes, -codes)).astype('<i2')
        source, _ = self.pair({'core:sample_rate': 100.}, [], [], components.tobytes())
        recording = open_sigmf(source)
        self.assertEqual(len(recording.chunk_digests), 2)
        section = recording.read_signal(start=262_141, stop=262_148)
        expected = codes[262_141:262_148]
        np.testing.assert_array_equal(section.values, expected-1j*expected)

    def test_inconsistent_clock_extension_and_unsupported_versions_are_rejected(self):
        extension = {'name': 'signallab', 'version': '1.0.0', 'optional': True}
        cases = [({'core:version': '0.0.5'}, [], []), ({'core:sample_rate': 2e12}, [], []),
                 ({'core:extensions': {}}, [], []), ({'core:extensions': [extension, extension]}, [], []),
                 ({'core:extensions': [{'name': 'invalid', 'optional': True}]}, [], []),
                 ({}, [{'core:sample_start': 0, 'core:datetime': '2026-10-10'}], []),
                 ({'core:extensions': [extension]}, [{'core:sample_start':0, 'signallab:context':self.context.document()}], []),
                 ({}, 'invalid', []), ({}, [], 'invalid')]
        for extra, captures, annotations in cases:
            with self.subTest(extra=extra, captures=captures), self.assertRaises(ValueError):
                metadata, _ = self.pair({'core:sample_rate': 10., **extra}, captures, annotations)
                open_sigmf(metadata)
        metadata, _ = self.pair({'core:sample_rate': 10.}, [], [])
        with self.assertRaises(ValueError):
            open_sigmf(metadata, rate_override=20.)

    def test_cancellation_and_disk_limits_do_not_replace_a_previous_capture(self):
        path = self.directory/'previous.sigmf'
        source = SampleBlock([4, 5j, 1], -20, self.context).to_signal()
        save_sigmf(source, path, IQEncoding('cf64_le'), block_size=2)
        prior = path.read_bytes()
        cancel = Event()
        with self.assertRaises(OperationCancelled):
            with SigmfWriter(path, IQEncoding('cf64_le'), execution=ExecutionContext(cancel=cancel)) as writer:
                writer.write(SampleBlock([90], -20, self.context))
                cancel.set()
                writer.finish()
        self.assertEqual(path.read_bytes(), prior)
        with SigmfWriter(path, IQEncoding('cf64_le'), max_bytes=16) as writer:
            with self.assertRaises(ResourceLimitError):
                writer.write(SampleBlock([2, 3], -20, self.context))
        with SigmfWriter(path, IQEncoding('cf64_le')) as writer:
            with patch('signallab_pc.sigmf_storage.disk_usage', return_value=type('Disk', (), {'free':15})()):
                with self.assertRaisesRegex(ResourceLimitError, 'Espacio insuficiente'):
                    writer.write(SampleBlock([3], -20, self.context))
        self.assertEqual(path.read_bytes(), prior)
        self.assertEqual(list(self.directory.iterdir()), [path])

    def test_writer_preserves_previous_recording_after_write_failure_and_invalid_continuation(self):
        path = self.directory/'previous.sigmf'
        first = SampleBlock([1, 2], -20, self.context)
        save_sigmf(first.to_signal(), path, IQEncoding('cf64_le'))
        prior = path.read_bytes()
        with SigmfWriter(path, IQEncoding('cf64_le')) as writer:
            with self.assertRaises(ValueError):
                writer.finish()
            writer.write(first)
            with self.assertRaises(ValueError):
                writer.write(SampleBlock([7], -18, replace(self.context, clock=ExperimentalClock(8000)), 'restart'))
            with self.assertRaises(ValueError):
                writer.write(SampleBlock([7], -18, replace(self.context, representation='real'), 'restart'))
            with patch.object(writer._file, 'write', return_value=0):
                with self.assertRaises(OSError):
                    writer.write(SampleBlock([99], -18, self.context))
            with self.assertRaises(ValueError):
                writer.finish()
            with self.assertRaises(ValueError):
                writer.write(first)
        self.assertEqual(path.read_bytes(), prior)

    def test_raw_requires_explicit_context_and_is_incremental(self):
        raw = self.directory/'signal.raw'
        raw.write_bytes(struct.pack('>6h', 2, 4, -6, 8, 10, 0))
        encoding = IQEncoding('ci16_be', .5)
        blocks = list(read_raw_iq(raw, encoding, self.context, first_index=-17, block_size=2))
        self.assertEqual([block.first_index for block in blocks], [-17, -15])
        np.testing.assert_array_equal(np.concatenate([block.values for block in blocks]), [1+2j, -3+4j, 5])
        self.assertEqual(blocks[0].context.sample_format, 'ci16_be')
        with self.assertRaises(TypeError):
            list(read_raw_iq(raw, encoding, None))
        with self.assertRaises(ValueError):
            list(read_raw_iq(raw, IQEncoding('ri16_be'), self.context))
        with self.assertRaises(ValueError):
            list(read_raw_iq(raw, encoding, self.context, max_bytes=1))
        with self.assertRaises(ValueError):
            list(read_raw_iq(raw, encoding, self.context, block_size=0))

    def test_raw_archive_requires_explicit_compatible_descriptor_before_opening_files(self):
        from signallab_pc.raw_iq_application import archive_raw_record
        from signallab_pc.sigmf_storage import import_raw_iq
        path=self.directory/'binary.iq'; dest=self.directory/'binary.sigmf'
        path.write_bytes(struct.pack('<4h',1,2,3,4))
        iq=IQEncoding('ci16_le')
        with self.assertRaises(TypeError):
            archive_raw_record(path,dest,{})
        for encoding,context,size,error in ((iq,None,2,TypeError),
                    (IQEncoding('ri16_le'),self.context,2,ValueError),
                    (iq,self.context,0,ValueError)):
            with self.subTest(encoding=encoding,size=size),self.assertRaises(error):
                import_raw_iq(path,dest,encoding,context,block_size=size)
            self.assertFalse(dest.exists())

    def test_extra_tar_members_and_oversized_archives_are_not_dataset_candidates(self):
        source=self.directory/'extra.sigmf'
        fields={'global':{'core:datatype':'ci16_le','core:sample_rate':1.,'core:version':'1.2.6'},
                'captures':[],'annotations':[]}
        raw=json.dumps(fields).encode()
        with tarfile.open(source,'w:') as output:
            for name,payload in (('rx.sigmf-meta',raw),('rx.sigmf-data',b'1234'),('unexpected.sigmf-data',b'5678')):
                entry=tarfile.TarInfo(name);entry.size=len(payload)
                output.addfile(entry,BytesIO(payload))
        with self.assertRaisesRegex(ValueError,'un solo par'):
            open_sigmf(source)
        with tarfile.open(source,'w:') as output:
            for name,payload in (('rx.sigmf-meta',raw),('rx.sigmf-data',b'1234')):
                entry=tarfile.TarInfo(name);entry.size=len(payload)
                output.addfile(entry,BytesIO(payload))
        with self.assertRaises(ResourceLimitError):
            open_sigmf(source,max_bytes=3)

    def test_writer_cannot_reenter_or_accept_invalid_or_excess_segments(self):
        path=self.directory/'limits.sigmf'
        encoding=IQEncoding('cf64_le')
        first=SampleBlock([1+2j],-20,self.context)
        with SigmfWriter(path,encoding) as writer:
            with self.assertRaises(ValueError):
                writer.__enter__()
            with self.assertRaises(TypeError):
                writer.write(first.to_signal())
            writer.write(first)
            with patch('signallab_pc.sigmf_storage.MAX_SEGMENTS',1):
                with self.assertRaises(ResourceLimitError):
                    writer.write(SampleBlock([7j],-18,self.context,'gap',1))
            writer.finish()
        self.assertEqual(open_sigmf(path).index.count,1)
        with self.assertRaises(ValueError):
            writer.__enter__()
        for options,error in (({'block_size':0},ValueError),({'encoding':'cf64_le'},TypeError)):
            arguments={'encoding':encoding,**options}
            with self.assertRaises(error):
                save_sigmf(first.to_signal(),path,**arguments)
        with self.assertRaises(TypeError):
            copy_sigmf(first.to_signal(),path)
        self.assertEqual(open_sigmf(path).index.count,1)

    def test_raw_archive_keeps_original_codes_and_missing_center_and_clock(self):
        from signallab_pc.raw_iq_application import RawIqRequest,archive_raw_record
        from signallab_pc.sigmf_storage import is_sigmf_reference
        from signallab_pc.sdr_acquisition import AcquisitionOptions,DisplayMailbox,DisplayOptions,acquire
        from signallab_pc.sdr_device import SdrConfiguration,SdrError
        from signallab_pc.sdr_virtual import VirtualSdr
        from signallab_pc.experimental_stream_analysis import StreamingSpectrumPlan
        raw=self.directory/'iq.dat';archive=self.directory/'iq.sigmf'
        payload=struct.pack('>8H',128,132,124,128,136,120,130,126)
        raw.write_bytes(payload)
        request=RawIqRequest('cu16_be',8192.,scale=.25,code_offset=128,first_index=-7,amplitude_units='V')
        reference=archive_raw_record(raw,archive,request)
        self.assertTrue(is_sigmf_reference(reference))
        self.assertEqual(reference['dataset_sha512'],sha512(payload).hexdigest())
        recording=open_sigmf(archive)
        with archive.open('rb') as file:
            file.seek(recording.data_position)
            self.assertEqual(file.read(recording.data_size),payload)
        self.assertEqual(recording.index.encoding,IQEncoding('cu16_be',.25,128.))
        signal=recording.read_signal()
        np.testing.assert_array_equal(signal.values,[1j,-1,2-2j,.5-.5j])
        self.assertEqual(signal.origin,-7)
        self.assertNotIn('center_frequency_hz',signal.metadata)
        self.assertNotIn('time_start_s',signal.metadata)
        self.assertIsNone(recording.index.captures[0].context.center_hz)
        self.assertIsNone(recording.index.captures[0].context.clock.anchor_time_s)
        self.assertEqual(reference,recording.reference())
        device=VirtualSdr(recording)
        settings=SdrConfiguration(None,8192.,buffer_samples=2)
        mailbox=DisplayMailbox();view=DisplayOptions(StreamingSpectrumPlan(2,0,2))
        captured=acquire(device,settings,AcquisitionOptions(4),display=view,mailbox=mailbox)
        self.assertIsNone(captured.configuration.effective.center_hz)
        self.assertEqual(captured.source_reference,reference)
        self.assertNotIn('center_frequency_hz',captured.records[0].metadata)
        self.assertNotIn('peak_rf_hz',mailbox.take().measurements)
        np.testing.assert_array_equal(captured.records[0].values,signal.values)
        with self.assertRaises(SdrError):
            acquire(VirtualSdr(recording),SdrConfiguration(0.,8192.),AcquisitionOptions(4))
        with self.assertRaises(SdrError):
            acquire(VirtualSdr(recording),SdrConfiguration(None,8192.,gain_db=3.),AcquisitionOptions(4))

    def test_raw_archive_rolls_back_on_invalid_content_disk_and_cancel(self):
        from signallab_pc.raw_iq_application import RawIqRequest,archive_raw_record
        from signallab_pc.jobs import OperationCancelled
        from signallab_pc.execution import ExecutionContext
        from threading import Event
        raw=self.directory/'float.dat';archive=self.directory/'float.sigmf'
        # Non-unit scaling is recorded without a decode-and-reencode pass.
        payload=struct.pack('<4d',1.2345678901234,-3.2345678901234,.0625,-.01)
        request=RawIqRequest('cf64_le',2.,scale=.1,code_offset=.3)
        raw.write_bytes(payload)
        reference=archive_raw_record(raw,archive,request)
        self.assertEqual(reference['dataset_sha512'],sha512(payload).hexdigest())
        before=archive.read_bytes()
        for malformed in (payload+b'x',struct.pack('<2d',1.,float('nan'))):
            raw.write_bytes(malformed)
            with self.assertRaises(ValueError):
                archive_raw_record(raw,archive,request)
            self.assertEqual(archive.read_bytes(),before)
        raw.write_bytes(payload)
        cancel=Event();cancel.set()
        with self.assertRaises(OperationCancelled):
            archive_raw_record(raw,archive,request,execution=ExecutionContext(cancel=cancel))
        with patch('signallab_pc.sigmf_storage.disk_usage',return_value=SimpleNamespace(free=0)):
            with self.assertRaises(ResourceLimitError):
                archive_raw_record(raw,archive,request)
        self.assertEqual(archive.read_bytes(),before)
        with self.assertRaises(ValueError):
            archive_raw_record(archive,archive,request)

    def test_raw_archive_rejects_mutation_between_verification_and_atomic_copy(self):
        from signallab_pc.raw_iq_application import RawIqRequest,archive_raw_record
        from signallab_pc import sigmf_storage
        raw=self.directory/'mutation.iq';archive=self.directory/'mutation.sigmf'
        before_codes=struct.pack('<4h',1,2,3,4)
        raw.write_bytes(before_codes)
        request=RawIqRequest('ci16_le',1000.)
        archive_raw_record(raw,archive,request)
        previous=archive.read_bytes()
        emit=sigmf_storage._emit_archive
        def mutate(*args,**kwargs):
            stamp=raw.stat()
            raw.write_bytes(struct.pack('<4h',2,2,3,4))
            os.utime(raw,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
            return emit(*args,**kwargs)
        with patch.object(sigmf_storage,'_emit_archive',side_effect=mutate):
            with self.assertRaisesRegex(ValueError,'cambió'):
                archive_raw_record(raw,archive,request)
        self.assertEqual(archive.read_bytes(),previous)

    def test_raw_cli_reference_and_finite_workflow_roundtrip(self):
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from signallab_pc.experimental_cli import main
        from signallab_pc import session
        from signallab_pc.workflow_application import WorkflowDefinition,run_workflow
        raw=self.directory/'raw.iq';archive=self.directory/'raw.sigmf';project_path=self.directory/'interval.slproj'
        raw.write_bytes(struct.pack('<8h',4,0,2,2,0,4,-2,2))
        args=['raw-import','--input',str(raw),'--datatype','ci16_le','--rate','2000','--scale','.25',
              '--output',str(archive)]
        stdout=StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(args),0)
        receipt=json.loads(stdout.getvalue())
        self.assertEqual(receipt['samples'],4)
        stdout=StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(['sigmf-import','--input',str(archive),'--start','1','--stop','4',
                                   '--output',str(project_path)]),0)
        result=json.loads(stdout.getvalue())
        project,_=session.load(project_path)
        signal=project.get(result['result_id'])
        self.assertEqual(project.describe(result['reference_id'])['data_kind'],'sigmf_recording')
        self.assertEqual(project.headers()[-1]['parents'],[result['reference_id']])
        oracle=np.array([.5+.5j,1j,-.5+.5j])
        np.testing.assert_array_equal(signal.values,oracle)
        workflow=WorkflowDefinition({'schema':1,'title':'Medida del intervalo I/Q','inputs':['input'],
            'steps':[{'id':'power','operation':'exp_measure','inputs':['input'],'parameters':{'maximum_peaks':0}}],
            'outputs':['power']})
        # The finite input is embedded; repeat the calculation even when the
        # source archive is no longer located at the original path.
        archive.rename(self.directory/'moved.sigmf')
        calculated=run_workflow(project,workflow,{'input':result['result_id']})
        power=project.get(calculated.outputs['power'])
        self.assertAlmostEqual(power['average_power']['value'],float(np.mean(abs(oracle)**2)))
        previous=project_path.read_bytes()
        with redirect_stderr(StringIO()):
            self.assertEqual(main(['sigmf-import','--input',str(archive),'--output',str(project_path)]),1)
        self.assertEqual(project_path.read_bytes(),previous)

    def test_real_legacy_signal_can_export_with_explicit_real_encoding(self):
        source = Signal([3, 2, -1], -5, metadata={'sample_rate_hz': 5})
        path = self.directory/'real.sigmf'
        save_sigmf(source, path, IQEncoding('rf64_le'))
        signal = open_sigmf(path).read_signal()
        np.testing.assert_array_equal(signal.values, source.values)
        self.assertEqual(signal.metadata['experimental']['representation'], 'real')

    def test_repacking_checks_free_space_before_replacing_output(self):
        source, _ = self.pair({'core:sample_rate': 10.}, [], [])
        output = self.directory/'small-disk.sigmf'
        recording = open_sigmf(source)
        copy_sigmf(recording, output)
        before = output.read_bytes()
        with patch('signallab_pc.sigmf_storage.disk_usage', return_value=type('Disk', (), {'free':32})()):
            with self.assertRaisesRegex(ResourceLimitError, 'Espacio insuficiente'):
                copy_sigmf(recording, output)
        self.assertEqual(output.read_bytes(), before)
