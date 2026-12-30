"""Validate exact reconstructed patterns without reading them back as floats."""

from fractions import Fraction
import json
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from signallab_pc import session
from signallab_pc.embedded_exchange import (CodeVector,EmbeddedBundle,bundle_from_calculation,bundle_from_project,
                                           bundle_from_transfer,export_embedded,import_embedded)
from signallab_pc.execution import ExecutionContext
from signallab_pc.filters import Transfer
from signallab_pc.fixed_filter import FilterFormats, FixedFilterRequest, execute_filter
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.precision import Encoding
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError


class EmbeddedExchangeTests(unittest.TestCase):
    def test_binary_exchange_rejects_truncated_growing_and_overbudget_files(self):
        from io import BytesIO
        from unittest.mock import patch
        from signallab_pc import embedded_exchange as exchange

        encoding = Encoding('fixed', 6, 5)
        vector = CodeVector('x', encoding, (1, 2, 3, 4), 'n')
        bundle = EmbeddedBundle((vector,))
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'words.bin'
            export_embedded(path, bundle)
            data = path.read_bytes()
            for corrupted, error in ((data[:-1], 'truncó'), (data + b'0', 'cambió')):
                with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                    exchange._read_binary(BytesIO(corrupted), len(data), ExecutionContext())
            second = CodeVector('y', encoding, (5, 6, 7), 'n')
            export_embedded(path, EmbeddedBundle((vector, second)))
            with patch.object(exchange, 'MAX_WORDS', 4):
                with self.assertRaises(ResourceLimitError):
                    EmbeddedBundle((vector, second))
                with self.assertRaises(ResourceLimitError):
                    import_embedded(path)
                with self.assertRaises(ResourceLimitError):
                    bundle_from_transfer(Transfer([1, 2, 3, 4, 5], [1]), encoding)
            export_embedded(path, bundle)
            with patch.object(exchange, 'MAX_FILE', len(data) - 1):
                with self.assertRaises(ResourceLimitError):
                    import_embedded(path)
                with self.assertRaises(ResourceLimitError):
                    export_embedded(path, bundle)
                self.assertEqual(path.read_bytes(), data)
            other = path.with_suffix('.txt')
            other.write_text('1', encoding='utf8')
            with self.assertRaisesRegex(ValueError, 'importar códigos'):
                import_embedded(other)
            with patch.object(exchange, 'MAX_FILE', len(data) - 1):
                with self.assertRaisesRegex(ResourceLimitError, 'archivo binario'):
                    exchange._write_binary(path, bundle, exchange._format_header(bundle), ExecutionContext())
            self.assertEqual(path.read_bytes(), data)

    def test_legacy_project_exports_exact_words_and_rejects_non_word_records(self):
        from signallab_pc.fixed_quantization import QuantizationSpec, quantify

        encoding = Encoding('fixed', 3, 3, rounding='nearest_even')
        source = Signal([.125, .3125, -.25], origin=-3, metadata={'sample_rate_hz': 12000})
        quantized, = quantify(source, [QuantizationSpec(encoding)])
        project = Project()
        source_key = project.add(source)
        legacy = project.add(quantized.document(), operation='Cuantización guardada', parents=[source_key])
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'legacy.json'
            session.save(path, project, session.empty_workspace())
            reopened, _ = session.load(path)
            bundle = bundle_from_project(reopened, legacy, byte_order='big')
            output = Path(folder) / 'words.bin'
            export_embedded(output, bundle)
            self.assertEqual(import_embedded(output).vectors[0].codes, (1, 2, -2))
            self.assertEqual(bundle.metadata['origin'], -3)
            self.assertEqual(bundle.metadata['clock']['sample_rate_hz'], 12000)
            for key in (source_key, 'missing'):
                with self.subTest(record=key), self.assertRaisesRegex(ValueError, 'palabras de punto fijo'):
                    bundle_from_project(reopened, key)

    def test_binary_rejects_invalid_magic_and_out_of_file_header(self):
        header = b'{"schema":1}'
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'words.bin'
            for magic, length, error in ((b'SLQ2', len(header), 'encabezado binario'),
                                         (b'SLQ1', len(header) + 1, 'tamaño de encabezado')):
                data = magic + struct.pack('<I', length) + header
                path.write_bytes(data)
                with self.subTest(magic=magic), self.assertRaisesRegex(ValueError, error):
                    import_embedded(path)
                self.assertEqual(path.read_bytes(), data)

    def test_binary_endianness_padding_and_header_are_independently_readable(self):
        vector=CodeVector('x',Encoding('fixed',6,5),(-1024,-1,0,257,1023),'ascending n')
        codes=[0x400,0x7ff,0,0x101,0x3ff]
        for byte_order,word_order in [('little','<'),('big','>')]:
            bundle=EmbeddedBundle((vector,),{'source':'external oracle'},byte_order=byte_order)
            with TemporaryDirectory() as folder:
                path=Path(folder,'fixture.bin')
                export_embedded(path,bundle)
                data=path.read_bytes()
                self.assertEqual(data[:4],b'SLQ1')
                header_size=struct.unpack('<I',data[4:8])[0]
                header=json.loads(data[8:8+header_size])
                self.assertEqual(header['vectors'][0]['word_bits'],11)
                self.assertEqual(list(struct.unpack(word_order+'5H',data[8+header_size:])),codes)
                self.assertEqual(import_embedded(path).vectors[0].codes,vector.codes)
                corrupt=bytearray(data)
                corrupt[8+header_size+(1 if byte_order=='little' else 0)]|=0x80
                path.write_bytes(corrupt)
                with self.assertRaisesRegex(ValueError,'relleno'):
                    import_embedded(path)

    def test_json_csv_hex_and_c_roundtrip_exact_codes_beyond_binary64(self):
        width=79
        vector=CodeVector('state',Encoding('fixed',75,4),(-2**78,2**60+1),'section order')
        bundle=EmbeddedBundle((vector,),{'note':'No interpolar este comentario */ C'},byte_order='big')
        with TemporaryDirectory() as folder:
            for suffix in ('.json','.csv','.hex'):
                path=Path(folder,'fixture'+suffix)
                export_embedded(path,bundle)
                self.assertEqual(import_embedded(path).document(),bundle.document())
            path=Path(folder,'fixture.h')
            export_embedded(path,bundle)
            body=path.read_text(encoding='utf-8')
            self.assertIn('sl_0_state_WORD_BITS 79u',body)
            self.assertIn('sl_0_state_LITTLE_ENDIAN 0u',body)
            self.assertNotIn('*/ C',body)
            words=re.findall(r'0x([0-9A-F]{2})',body)
            size=(width+7)//8
            self.assertEqual([int(''.join(words[i:i+size]),16) for i in range(0,len(words),size)],
                             [2**78,2**60+1])

    def test_filter_export_keeps_section_order_coefficient_signs_and_state_codes(self):
        q=Encoding('fixed',3,4)
        system=Transfer.from_sos([[1,.5,0,1,.25,0],[.5,-.25,0,1,-.5,0]],sample_period_s=.001)
        spec=FixedFilterRequest(FilterFormats(q,q,q,q),initial=(Fraction(1,4),))
        result=execute_filter(system,Signal([0,0],metadata={'sample_rate_hz':1000}),spec)
        bundle=bundle_from_calculation(result.document())
        vectors={row.name:row for row in bundle.vectors}
        self.assertEqual(vectors['a1'].codes,(4,0))
        self.assertEqual(vectors['a2'].codes,(-8,0))
        self.assertEqual(vectors['initial_state_codes'].codes,(4,4,4,4))
        self.assertEqual(bundle.metadata['a0_implicit'],1)
        self.assertEqual(bundle.metadata['clock']['sample_rate_hz'],1000)
        direct=bundle_from_transfer(system,q)
        self.assertEqual(direct.select('b2').vectors[0].codes,(8,-4,0))
        self.assertEqual(direct.metadata['structure'],'sos')

    def test_canceled_export_preserves_destination_and_leaves_no_temporary_file(self):
        vector=CodeVector('x',Encoding('fixed',2,5),(3,-2),'ascending n')
        bundle=EmbeddedBundle((vector,))
        stop=Event()
        stop.set()
        with TemporaryDirectory() as folder:
            path=Path(folder,'existing.bin')
            path.write_bytes(b'previous')
            with self.assertRaises(OperationCancelled):
                export_embedded(path,bundle,context=ExecutionContext(cancel=stop))
            self.assertEqual(path.read_bytes(),b'previous')
            self.assertEqual(list(Path(folder).iterdir()),[path])

    def test_external_metadata_cannot_contradict_payload_or_reorder_words(self):
        unsigned = Encoding('fixed', 3, 5, signed=False)
        empty = CodeVector('state', unsigned, (), 'section order')
        words = CodeVector('samples', unsigned, (15, 240), 'ascending n')
        single = EmbeddedBundle((words,))
        multi = EmbeddedBundle((empty, words))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            native = root / 'header.h'
            export_embedded(native, multi)
            text = native.read_text(encoding='utf-8')
            self.assertIn('sl_0_state_COUNT 0u', text)
            self.assertNotIn('sl_0_state[]', text)
            self.assertIn('0x0F, 0xF0', text)
            with self.assertRaisesRegex(ValueError, 'un solo vector'):
                export_embedded(root/'ram.hex', multi)
            with self.assertRaisesRegex(ValueError, 'vector elegido'):
                multi.select('missing')
            unknown = root/'words.dat'
            unknown.write_bytes(b'0f')
            with self.assertRaisesRegex(ValueError, 'importar'):
                import_embedded(unknown)
            with self.assertRaisesRegex(ValueError, 'Elegí'):
                export_embedded(unknown, single)
            self.assertEqual(unknown.read_bytes(), b'0f')

            binary = root/'words.bin'
            export_embedded(binary, single)
            original = binary.read_bytes()
            for recorded, problem in [(original[:-1], 'tamaño del binario'), (b'SLQ1'+bytes(4), 'tamaño de encabezado'),
                                      (b'RIFF'+original[4:], 'no es SLQ1')]:
                binary.write_bytes(recorded)
                with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, problem):
                    import_embedded(binary)

            csv_path = root/'words.csv'
            export_embedded(csv_path, single)
            original_csv = csv_path.read_bytes()
            for data, problem in [(b'index,code\n1,15\n', 'campos'), (original_csv.replace(b'samples,1,',b'samples,9,'), 'orden'),
                                  (original_csv+b'samples,2,0,00000000,00\n', 'fuera')]:
                csv_path.write_bytes(data)
                with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, problem):
                    import_embedded(csv_path)

            hex_path = root/'words.hex'
            for data, problem in [('0F\n', 'encabezado'), ('// SignalLab Embedded '+json.dumps(multi.header())+'\n', 'un solo vector')]:
                hex_path.write_text(data, encoding='utf-8')
                with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, problem):
                    import_embedded(hex_path)
            json_path = root/'words.json'
            for field, wrong, problem in [('word_bits', 7, 'longitud de palabra'), ('count', 3, 'cantidad de palabras'),
                                           ('count', -1, 'encabezado del vector'),
                                           ('format', {'width':8}, 'formato requiere')]:
                tampered = single.document()
                tampered['vectors'][0][field] = wrong
                json_path.write_text(json.dumps(tampered), encoding='utf-8')
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, problem):
                    import_embedded(json_path)

    def test_exchange_rejects_ambiguous_batches_and_nonreal_transfer(self):
        fmt = Encoding('fixed', 1, 7)
        with self.assertRaisesRegex(ValueError, 'orden'):
            CodeVector('x', fmt, (1,), '')
        vector = CodeVector('x', fmt, (1,), 'ascending n')
        with self.assertRaisesRegex(ValueError, 'distinto'):
            EmbeddedBundle((vector, vector))
        with self.assertRaisesRegex(ValueError, 'orden de bytes'):
            EmbeddedBundle((vector,), byte_order='native')
        with self.assertRaisesRegex(ResourceLimitError, 'encabezado'):
            EmbeddedBundle((vector,), {'source':'x'*65536})
        with self.assertRaisesRegex(ValueError, 'registro de cálculo'):
            bundle_from_calculation(vector)
        with self.assertRaisesRegex(ValueError, 'digital causal'):
            bundle_from_transfer(Transfer([1], [1, 2], domain='analog'), fmt)
        with self.assertRaisesRegex(ValueError, 'rechazo'):
            bundle_from_transfer(Transfer([1], [1]), fmt, overflow='native')
        with self.assertRaisesRegex(ValueError, 'reales'):
            bundle_from_transfer(Transfer([.25+.5j], [1]), fmt)
        direct = bundle_from_transfer(Transfer([2, .5], [1]), fmt)
        self.assertEqual(direct.vectors[0].codes, (127, 64))
        self.assertEqual(direct.metadata['overflows'], 1)

    def test_file_chunks_and_end_of_stream_are_exact(self):
        codes=tuple(range(-1025,1025))
        vector=CodeVector('capture', Encoding('fixed', 13, 0), codes, 'ascending n')
        bundle=EmbeddedBundle((vector,))
        with TemporaryDirectory() as folder:
            root=Path(folder)
            for suffix in ('.bin','.hex','.csv'):
                output=root/('capture'+suffix)
                export_embedded(output,bundle)
                self.assertEqual(import_embedded(output).vectors[0].codes,codes)
            hex_path=root/'capture.hex'
            with hex_path.open('a',encoding='utf-8') as stream:
                stream.write('0000\n')
            with self.assertRaisesRegex(ValueError,'fuera del vector'):
                import_embedded(hex_path)
            csv_path=root/'capture.csv'
            with csv_path.open('a',encoding='utf-8') as stream:
                stream.write('"unclosed record')
            with self.assertRaisesRegex(ValueError,'estructura válida'):
                import_embedded(csv_path)
            native=root/'capture.h'
            export_embedded(native,bundle)
            data=re.findall(r'0x([0-9A-F]{2})',native.read_text(encoding='utf-8'))
            patterns=struct.unpack('<'+str(len(codes))+'H',bytes.fromhex(''.join(data)))
            self.assertEqual(patterns,tuple(code%8192 for code in codes))

    def test_exports_quantized_trace_and_independent_mac_words(self):
        from signallab_pc.fixed_application import FixedRequest, run_fixed
        from signallab_pc.fixed_point import FixedWord
        from signallab_pc.fixed_quantization import QuantizationSpec, quantify

        fmt=Encoding('fixed', 3, 3, rounding='nearest_even')
        signal=Signal([.125,.3125,-.25],origin=-3,metadata={'sample_rate_hz':12000,'time_start_s':.125})
        result,=quantify(signal,[QuantizationSpec(fmt)])
        bundle=bundle_from_calculation(result.document())
        self.assertEqual(bundle.vectors[0].codes,(1,2,-2))
        self.assertEqual(bundle.metadata['origin'],-3)
        self.assertEqual(bundle.metadata['clock']['time_start_s'],.125)
        operands=tuple(FixedWord(fmt,code) for code in (5,4,-1))
        evaluated=run_fixed(FixedRequest('mac',fmt,operands,product=fmt))
        mac=bundle_from_calculation(evaluated.document())
        self.assertEqual({v.name:v.codes for v in mac.vectors},
                         {'output':(1,),'product':(2,),'accumulator':(1,)})

    def test_rejects_overlong_headers_and_non_object_payloads(self):
        fmt=Encoding('fixed',2,6)
        vector=CodeVector('sample',fmt,(1,),'ascending n')
        oversized_header=EmbeddedBundle((vector,),{'note':'x'*65460})
        with TemporaryDirectory() as folder:
            root=Path(folder)
            with self.assertRaisesRegex(ResourceLimitError,'metadatos'):
                export_embedded(root/'out.bin',oversized_header)
            self.assertEqual(list(root.iterdir()),[])
            invalid=root/'words.json'
            invalid.write_text('[]',encoding='ascii')
            with self.assertRaisesRegex(ValueError,'encabezado SignalLab'):
                import_embedded(invalid)
            tampered=EmbeddedBundle((vector,)).document()
            tampered['vectors'][0]['count']=524289
            invalid.write_text(json.dumps(tampered),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'cantidad admitida'):
                import_embedded(invalid)
        with self.assertRaisesRegex(ValueError,'uno a'):
            EmbeddedBundle(())
        with self.assertRaisesRegex(ValueError,'códigos exactos'):
            bundle_from_calculation({'kind':'adc'})
