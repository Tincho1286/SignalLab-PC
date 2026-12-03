"""Optional backend behavior via isolated VISA stand-ins, without instrument I/O."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc.instrument_scope import capture_scope
from signallab_pc.instrument_scpi import InstrumentError
from signallab_pc.instrument_virtual import VirtualInstrument
from signallab_pc.instrument_visa import discover_visa, open_visa, visa_address
from signallab_pc.resources import ResourceLimitError


USB = 'USB0::0x0699::0x0408::SERIAL123::INSTR'
SERIAL = 'ASRL/dev/ttyUSB0::INSTR'
TCP = 'TCPIP0::scope.local::5025::SOCKET'
CODES = SimpleNamespace(error_timeout=1, error_connection_lost=2, error_resource_not_found=3)


class VisaIOError(Exception):
    def __init__(self, code):
        super().__init__(f'VISA {code}')
        self.error_code = code


class InvalidSession(Exception):
    pass


class FakeDevice:
    def __init__(self):
        self.wire = VirtualInstrument(fragment_size=7)
        self.visalib = self
        self.session = 1
        self.timeout = None
        self.read_termination = None
        self.end_input = None
        self.endings = set()
        self.error = None
        self.short_write = False

    def write_raw(self, data):
        assert data.endswith(b'\n')
        self.wire.send(data[:-1].decode('ascii'), self.timeout)
        return len(data)-int(self.short_write)

    def read(self, session, size):
        if session != self.session:
            raise InvalidSession()
        if self.error:
            raise VisaIOError(self.error)
        self.endings.add(self.read_termination)
        return self.wire.read(size, self.timeout), 0

    def close(self):
        self.wire.close()


class FakeManager:
    def __init__(self):
        self.device = FakeDevice()
        self.opens = []
        self.closed = False
        self.addresses = (USB, SERIAL, TCP, 'GPIB0::1::INSTR', 'ASRLsocket://other::INSTR', USB)

    def list_resources(self, pattern):
        return self.addresses

    def open_resource(self, address, *, open_timeout):
        self.opens.append((address, open_timeout))
        return self.device

    def close(self):
        self.closed = True


def fake_api():
    manager = FakeManager()
    api = SimpleNamespace(ResourceManager=lambda backend: manager,
                          errors=SimpleNamespace(VisaIOError=VisaIOError, InvalidSession=InvalidSession),
                          constants=SimpleNamespace(StatusCode=CODES, SerialTermination=SimpleNamespace(none=0)))
    return api, manager


class VisaTests(TestCase):
    def test_explicit_discovery_filters_resources_and_does_not_open_them(self):
        api, manager = fake_api()
        self.assertEqual(discover_visa(api=api), (USB, SERIAL, TCP))
        self.assertEqual(manager.opens, [])
        self.assertTrue(manager.closed)
        for address in ('TCPIP0::scope.local::65536::SOCKET', 'USB0::0x0699::0x0408::SERIAL\n::INSTR',
                        '/tmp/libvisa.so', 'ASRLsocket://1.2.3.4::INSTR', USB+';OUTP ON'):
            with self.assertRaises(ValueError):
                visa_address(address)

    def test_via_visa_byte_blocks_use_one_bounded_read_and_preserve_the_raw_linefeed(self):
        api, manager = fake_api()
        with open_visa(SERIAL, backend='py', timeout_ms=200, api=api) as opened:
            self.assertFalse(opened.simulated)
            result = capture_scope(opened, timeout_ms=200)
        self.assertEqual(manager.opens, [(SERIAL, 200)])
        self.assertEqual(manager.device.end_input, 0)
        self.assertEqual(manager.device.endings, {'\n', None})
        self.assertTrue(manager.device.wire.closed)
        self.assertTrue(manager.closed)
        np.testing.assert_allclose(result.signal.values, [.125,.375,-.125,.15,.1575,.75])
        self.assertEqual(result.signal.metadata['experimental']['clock']['source'], 'hardware')

    def test_access_without_backend_reports_the_dependency(self):
        with patch('signallab_pc.instrument_visa.import_module', side_effect=ImportError('pyvisa')):
            with self.assertRaises(InstrumentError) as failure:
                discover_visa()
            self.assertEqual(failure.exception.code, 'missing_driver')
        api, _ = fake_api()
        with self.assertRaises(ValueError):
            discover_visa(api=api, backend='/arbitrary/lib.so')

    def test_io_errors_and_partial_writes_are_distinct_and_retire_the_connection(self):
        for status, code in ((CODES.error_timeout,'timeout'), (CODES.error_connection_lost,'disconnected'),
                             (12345,'transport'), (None,'incomplete')):
            api, manager = fake_api()
            manager.device.error = status
            manager.device.short_write = status is None
            with self.subTest(code=code), open_visa(TCP, api=api) as transport:
                with self.assertRaises(InstrumentError) as denied:
                    transport.send('OUTP ON', 10)
                self.assertEqual(denied.exception.code, 'query_denied')
                with self.assertRaises(InstrumentError) as failure:
                    capture_scope(transport)
                self.assertEqual(failure.exception.code, code)
                with self.assertRaises(InstrumentError) as disconnected:
                    transport.read(5, 10)
                self.assertEqual(disconnected.exception.code, 'disconnected')
            self.assertTrue(manager.closed)

    def test_no_resource_is_distinguished_from_lost_connection_and_repeated_addresses(self):
        api, manager = fake_api()
        with patch.object(manager, 'list_resources', side_effect=VisaIOError(CODES.error_resource_not_found)):
            self.assertEqual(discover_visa(api=api), ())
        with patch.object(manager, 'list_resources', side_effect=VisaIOError(CODES.error_connection_lost)):
            with self.assertRaises(InstrumentError) as failure:
                discover_visa(api=api)
        self.assertEqual(failure.exception.code, 'disconnected')
        manager.addresses = (USB,) * 4097
        with self.assertRaises(ResourceLimitError):
            discover_visa(api=api)
        self.assertEqual(manager.opens, [])

    def test_failed_open_closes_manager_and_makes_no_queries(self):
        api, manager = fake_api()
        with patch.object(manager, 'open_resource', side_effect=InvalidSession()):
            with self.assertRaises(InstrumentError) as failure:
                with open_visa(USB, api=api):
                    self.fail('Se abrió una sesión inválida.')
        self.assertEqual(failure.exception.code, 'disconnected')
        self.assertEqual(manager.device.wire.sent, [])
        self.assertTrue(manager.closed)

    def test_direct_open_respects_remaining_execution_deadline(self):
        from time import monotonic
        from signallab_pc.execution import ExecutionContext
        api,manager=fake_api()
        with open_visa(TCP,api=api,timeout_ms=30000,
                       execution=ExecutionContext(deadline=monotonic()+.5)):
            self.assertEqual(manager.opens[0][0],TCP)
            self.assertGreaterEqual(manager.opens[0][1],1)
            self.assertLessEqual(manager.opens[0][1],500)
        self.assertTrue(manager.closed)
