"""Signal import, recording transport and canvas repaint regression coverage."""
import json
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QMessageBox, QInputDialog

from signallab_pc.data_import import load_signal
from signallab_pc.model import Signal
from signallab_pc.sdr_device import SdrConfiguration
from signallab_pc.sdr_virtual import PlaybackClock, VirtualSdr
from signallab_pc.sigmf_import_dialog import SigmfImportDialog
from signallab_pc.sigmf_storage import open_sigmf
from signallab_pc.theme_tokens import COLORS
from signallab_pc.workflow_canvas import Block, WorkflowCanvas
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class SigmfStudioTests(DesktopSessionFixture):
    def recording(self, count=8192, *, rate=True):
        path = self.path / 'capture.sigmf-meta'
        values = np.exp(2j * np.pi * np.arange(count) / 8).astype('<c8')
        path.with_suffix('.sigmf-data').write_bytes(values.tobytes())
        fields = {'core:version': '1.2.6', 'core:datatype': 'cf32_le'}
        if rate:
            fields['core:sample_rate'] = 16000
        path.write_text(json.dumps({'global': fields, 'annotations': [], 'captures': [
            {'core:sample_start': 0, 'core:frequency': 1000000},
            {'core:sample_start': count // 2, 'core:frequency': 2000000}]}))
        return path, values

    def test_import_from_data_file_preserves_clock_provenance_and_reuse(self):
        window = self.window()
        path, samples = self.recording()
        def select(dialog):
            dialog.capture.setCurrentIndex(1)
            dialog.count.setText('4097')
            self.assertFalse(dialog.run.isEnabled())
            dialog.count.setText('64')
            dialog.start.setText('8')
            dialog.accept()
            return dialog.result()

        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(path.with_suffix('.sigmf-data')), '')), \
                patch.object(SigmfImportDialog, 'exec', select):
            window.import_signal_file()
        ref, record = window.project.headers()
        self.assertEqual(record['parents'], [ref['id']])
        signal = window.project.get(record['id'])
        self.assertEqual(signal.origin, 4104)
        self.assertEqual(signal.metadata['sample_rate_hz'], 16000)
        self.assertEqual(signal.metadata['sigmf_interval'], [4104, 4168])
        np.testing.assert_array_equal(signal.values, samples[4104:4168])
        route = ROUTES['basic', 'dft']
        window.send_signal(signal, record['id'], route)
        self.assertEqual(window.pages[route].first.loaded_reference_id, record['id'])
        self.assertEqual(window.project.channel_headers()[0]['id'], record['id'])

    def test_missing_rate_and_cancellation(self):
        path, _ = self.recording(rate=False)
        with patch.object(QInputDialog, 'getDouble', return_value=(0, False)):
            self.assertIsNone(load_signal(None, 'discrete', path))
        with patch.object(QInputDialog, 'getDouble', return_value=(16000, True)), \
                patch.object(SigmfImportDialog, 'exec', return_value=0):
            self.assertIsNone(load_signal(None, 'discrete', path))
        with self.assertRaises(ValueError):
            load_signal(None, 'frequency', path)

    def test_channel_removal_and_fallback_for_dependencies(self):
        window = self.window()
        key = window.project.add(Signal([1, 2]))
        manager = window.open_channels()
        self.question.return_value = QMessageBox.StandardButton.Cancel
        manager.remove_button.click()
        self.assertEqual(window.project.active_count(), 1)
        self.question.return_value = QMessageBox.StandardButton.Yes
        manager.remove_button.click()
        self.assertFalse(window.project.headers())
        key = window.project.add(Signal([3, 4]))
        child = window.project.add(Signal([5]), parents=[key])
        manager.refresh()
        manager.remove_button.click()
        self.assertEqual(list(manager.rows), [child])
        self.assertEqual(window.project.dependencies()[child], (key,))
        self.assertEqual(window.project.active_count(), 1)

    def test_interval_clock_and_pause(self):
        path, values = self.recording()
        recording = open_sigmf(path)
        clock = PlaybackClock()
        receiver = VirtualSdr(recording, playback='nominal', interval=(4100, 4900), clock=clock)
        receiver.open()
        receiver.configure(SdrConfiguration(2000000, 16000, buffer_samples=8192))
        now = [50.]
        def wait(dt):
            now[0] += dt
        with patch('signallab_pc.sdr_virtual.monotonic', side_effect=lambda: now[0]), \
                patch('signallab_pc.sdr_virtual.sleep', side_effect=wait):
            receiver.start_rx()
            block = receiver.read()
            self.assertEqual(block.first_index, 4100)
            self.assertLessEqual(len(block.values), 534)
            clock.pause()
            with self.assertRaises(TimeoutError):
                receiver.read(timeout_ms=100)
            now[0] += 5
            clock.resume()
            last = receiver.read()
            self.assertIsNone(receiver.read())
            self.assertAlmostEqual(clock.now(), 50.05)
            np.testing.assert_array_equal(np.concatenate([block.values, last.values]), values[4100:4900])
        receiver.close()

    def test_replay_controls_seek_and_stop_at_end(self):
        window = self.window()
        window.show()
        route = ROUTES['sdr_capture', 0]
        window.open_tool(route)
        panel = window.pages[route].panel
        path, _ = self.recording(32000)
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(path), '')):
            panel.choose_replay()
        player = panel.player
        self.assertEqual(player.rate, 16000)
        self.assertEqual(player.position, 0)
        player.first.setText('1')
        player.last.setText('1.4')
        player.apply_range.click()
        self.assertEqual((player.start, player.end), (16000, 22400))
        player.slider.setValue(17600)
        self.assertEqual(player.position, 17600)
        player.toggle.click()
        player.toggle.click()
        self.assertTrue(player.paused)
        player.toggle.click()
        self.wait_for_calculation(window)
        QTest.qWait(60)
        self.assertFalse(player.active)
        self.assertEqual(player.position, 22400)
        self.assertEqual(panel._mailbox.status[0].samples, 4800)
        player.restart.click()
        self.assertEqual(player.position, 16000)
        self.assertIsNone(panel.sdr_view.frame)

    def test_disconnected_constellation_block_repaints_its_old_position(self):
        canvas = WorkflowCanvas()
        self.addCleanup(canvas.close)
        canvas.resize(760, 460)
        canvas.scene().setSceneRect(0, 0, 740, 440)
        canvas.show()
        canvas.scale(.83, .83)
        node = Block(canvas, 'visor', 'Visor de constelación I/Q', 'I/Q', ('Secuencia I/Q',), terminal=True)
        canvas.scene().addItem(node)
        canvas.nodes[node.key] = node
        canvas.set_issues({'visor': 'Conectá la entrada.'})
        for i in range(36):
            node.setPos(10 + 6 * i, 12 + 2 * i)
            self.app.processEvents()
        node.setPos(400, 300)
        self.app.processEvents()
        self.assertTrue(node.warning.isVisible())
        self.assertTrue(node.warning_background.isVisible())
        image = canvas.screen().grabWindow(canvas.winId()).toImage()
        color = QColor(COLORS['amber'])
        pixels = np.asarray(image.constBits(), dtype=np.uint8).reshape(image.height(), image.width(), 4)
        amber = np.all(pixels[:, :, :3] == [color.blue(), color.green(), color.red()], axis=2)
        self.assertFalse(amber[:image.height() // 2].any())
        self.assertTrue(amber[image.height() // 2:].any())
