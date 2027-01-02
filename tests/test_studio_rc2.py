"""Regression checks for the workspace and RF instruments without physical equipment."""
import struct
import unittest
from unittest.mock import MagicMock, Mock, patch

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from signallab_pc.antenna import design
from signallab_pc.assets import native_rf
from signallab_pc.cas_reference import CAS_ROUTE
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.rf_storage import load_network
from signallab_pc.rf_usb import parse_sweep
from signallab_pc.sdr_soapy import discover_soapy
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class RadioTests(unittest.TestCase):
    def test_bundled_serial_discovery_ignores_external_python(self):
        from signallab_pc.rf_usb import discover
        from signallab_pc.assets.driver_host import RfHost
        from signallab_pc.assets.driver_wire import DriverError

        with patch.dict('os.environ', {'SIGNALLAB_DRIVER_PYTHON': 'missing-interpreter'}):
            self.assertIsInstance(discover(), list)
        host = RfHost()
        self.addCleanup(host.close)
        with self.assertRaises(DriverError):
            host.dispatch('soapy_discover', {'driver': None}, b'')

    def test_dimensions_and_geometry(self):
        for kind, expected in [('dipole', 2), ('vee', 2), ('vertical', 5), ('triangle', 4), ('square', 4)]:
            plan = design(kind, 299792458 / 4, factor=1)
            self.assertAlmostEqual(plan.total, expected)
            self.assertAlmostEqual(sum(np.linalg.norm(np.subtract(a, b)) for a, b in
                                       zip(plan.segments, plan.segments[1:])), 4 if kind == 'vertical' else expected)
        for args in ({'angle': 80}, {'radials': 1}, {'factor': 0}):
            with self.assertRaises(ValueError):
                design('vertical', 1e6, **args)

    def test_usb_text_protocol_and_identity(self):
        for model, identity, rows, mask in (
                ('tinysa', 'tinySA', '10 -60 0\r\n20 -40 0', 3),
                ('nanovna', 'NanoVNA-H', '10 .1 .2 .3 .4\r\n20 .2 .1 .4 .3', 7)):
            link = Mock(in_waiting=512)
            responses = ['', identity, '', rows] if model == 'tinysa' else ['', identity, rows]
            link.read.side_effect = [(r + '\r\nch> ').encode() for r in responses]
            result = native_rf.ascii_scan(link, model, 10, 20, 2)
            link.write.assert_called_with(f'scan 10 20 2 {mask}\r'.encode())
            sweep = parse_sweep(model, 10, 20, 2, *result)
            project = Project()
            keys = sweep.save(project)
            if model == 'tinysa':
                np.testing.assert_array_equal(project.get(keys[0]).values, [-60, -40])
            else:
                np.testing.assert_array_equal(load_network(project, keys[0]).values[:, 0, 0], [.1+.2j, .2+.1j])
                np.testing.assert_array_equal(project.get(keys[1]).values, [.3+.4j, .4+.3j])
        link.read.side_effect = [b'ch> ', b'tinySA\r\nch> ']
        with self.assertRaises(ValueError):
            native_rf.ascii_scan(link, 'nanovna', 10, 20, 2)
        for invalid in (b'10 -1', b'10 -2\n20 nan', b'10 -2\n30 -1'):
            with self.assertRaises(ValueError):
                parse_sweep('tinysa', 10, 20, 2, 'tinySA', invalid)

    def test_v2_relative_phase_indices_and_unusable_samples(self):
        link = Mock(in_waiting=128)
        frame = struct.pack('<6iH6x', 0, 2, 1, 0, 0, 1, 1)
        other = struct.pack('<6iH6x', 1, 0, 1, 0, 0, 1, 0)
        link.read.side_effect = [b'2', bytes([2, 1, 4, 1, 0]), frame + other]
        identity, data = native_rf.binary_scan(link, 10, 20, 2)
        sweep = parse_sweep('v2', 10, 20, 2, identity, data)
        self.assertEqual(sweep.metadata['calibration'], 'raw')
        np.testing.assert_array_equal(sweep.primary, [1, -.5j])
        np.testing.assert_array_equal(sweep.transmission, [1j, .5])
        for invalid in (frame, frame + frame, bytes(32) + frame):
            with self.assertRaises(ValueError):
                parse_sweep('v2', 10, 20, 2, identity, invalid)

    def test_usb_driver_host_closes_port_on_success_and_error(self):
        from signallab_pc.assets.driver_host import NativeHost
        from signallab_pc.assets.driver_wire import DriverError

        host = NativeHost()
        self.addCleanup(host.close)
        serial, ports = MagicMock(), Mock()
        ports.comports.return_value = [Mock(vid=123, device='USB1', description='tinySA'),
                                       Mock(vid=None, device='COM3', description='UART')]
        link = serial.Serial.return_value.__enter__.return_value
        link.in_waiting = 1
        link.read.side_effect = [b'ch>', b'info\r\ntinySA\r\nch>', b'ch>', b'10 -9\r\n20 -5\r\nch>']
        with patch.object(native_rf, 'serial_api', return_value=(serial, ports)):
            self.assertEqual(host.dispatch('rf_ports', {}, b''), ([['COM3', 'UART'], ['USB1', 'tinySA']], b''))
            serial.Serial.assert_not_called()
            args = dict(port='USB1', model='tinysa', start=10, stop=20, points=2)
            identity, payload = host.dispatch('rf_scan', args, b'')
            self.assertEqual(identity, 'tinySA')
            self.assertEqual(payload, b'10 -9\n20 -5')
            serial.Serial.assert_called_once_with('USB1', 115200, timeout=.15, write_timeout=1)
            with self.assertRaises(ValueError):
                host.dispatch('rf_scan', dict(args, baud=0), b'')
            with self.assertRaises(ValueError):
                host.dispatch('rf_scan', dict(args, port='unknown'), b'')
            link.read.side_effect = [b'ch>', b'NanoVNA\r\nch>']
            with self.assertRaises(ValueError):
                host.dispatch('rf_scan', args, b'')
            self.assertEqual(serial.Serial.return_value.__exit__.call_count, 2)
        with patch.object(native_rf, 'monotonic', side_effect=[0, 21]):
            with self.assertRaises(DriverError):
                native_rf.read(link, 32)

    def test_uhd_discovery_excludes_other_drivers(self):
        binding = Mock(spec=['Device', 'getLibVersion'])
        binding.Device.enumerate.return_value = [{'driver': 'plutosdr'}, {'driver': 'uhd', 'serial': 'A'}]
        devices = discover_soapy('uhd', binding=binding)
        self.assertEqual([device.driver for device in devices], ['uhd'])
        binding.Device.enumerate.assert_called_once_with({'driver': 'uhd'})


class StudioTests(DesktopSessionFixture):
    def test_project_cas_and_workspace_return(self):
        window = self.window()
        window.show()
        window.navigation.buttons['project'][0].click()
        self.assertEqual(window.category, 'Inicio')
        self.assertIn(window.command_actions['open'], window.project_menu.actions())
        window.project_menu.close()
        browser = window.pages['browser',]
        browser.home_search.setText('CAS')
        browser.open_search_match()
        self.assertEqual(window.current_operation, CAS_ROUTE)
        window.workspace_dock.show()
        window.workspace_dock.setFloating(True)
        self.app.processEvents()
        self.assertTrue(window.attach_workspace.isVisible())
        window.attach_workspace.click()
        self.assertFalse(window.workspace_dock.isFloating())
        self.assertEqual(window.dockWidgetArea(window.workspace_dock), Qt.DockWidgetArea.BottomDockWidgetArea)

    def test_inspector_copies_input_and_loads_the_example_without_calculating(self):
        window = self.window()
        window.show()
        route = ROUTES['basic', 'generate']
        window.open_tool(route)
        page = window.pages[route]
        page.first.expression.setFocus()
        window.inspector.show()
        self.app.processEvents()
        inspector = window.inspector
        sample = inspector.examples.currentData()['form']['first']['expression']
        self.assertEqual(inspector.example, sample)
        page.first.expression.setText('n')
        self.question.return_value = QMessageBox.StandardButton.Yes
        inspector.load_example.click()
        self.assertEqual(page.first.expression.text(), sample)
        self.assertFalse(window._workers)

    def test_new_tools_and_standalone_loopback(self):
        window = self.window()
        for key in ('antenna', 'rf-usb', 'sdr-tx'):
            window.command_actions[key].trigger()
            self.assertTrue(window.labs[key].isVisible())
        antenna = window.labs['antenna']
        antenna.frequency.clear()
        self.assertFalse(antenna.copy.isEnabled())
        antenna.frequency.setText('144')
        self.assertTrue(antenna.copy.isEnabled())
        usb = window.labs['rf-usb']
        with patch('signallab_pc.rf_usb_dialog.discover', return_value=[['COM1', 'tinySA']]) as discover:
            usb.search.click()
            self.wait_for_calculation(window)
            discover.assert_called_once_with()
        self.assertFalse(usb.run.isEnabled())
        usb.ports.setCurrentIndex(0)
        usb.points.setValue(2)
        sweep = parse_sweep('tinysa', 1000000, 10000000, 2, 'tinySA', b'1000000 -90\n10000000 -60')
        usb.baud.setCurrentIndex(usb.baud.findData(57600))
        with patch('signallab_pc.rf_usb_dialog.measure', return_value=sweep) as measure:
            usb.run.click()
            self.wait_for_calculation(window)
            measure.assert_called_once_with('COM1', 'tinysa', 1000000, 10000000, 2, baud=57600)
        self.assertTrue(usb.view.isVisible())
        self.assertEqual(window.project.get(usb.results.currentData()).units, 'Hz')
        tx = window.labs['sdr-tx']
        signal = Signal(np.ones(64) * .5, metadata={'sample_rate_hz': 8000., 'center_frequency_hz': 102700000.})
        key = window.project.add(signal)
        tx.set_source(key, signal)
        self.assertIsNone(tx.mode.currentData())
        tx.run.click()
        self.wait_for_calculation(window)
        self.assertTrue(tx.receipt.isVisible())
        self.assertIsNone(tx.draft)
        self.assertEqual(window.project.headers()[-1]['parents'], [key, tx.receipt_id])
        for dialog in window.labs.values():
            dialog.close()
