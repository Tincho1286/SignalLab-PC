"""SDR workbench contracts without access to physical equipment."""
from copy import deepcopy
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from test_desktop_session import DesktopSessionFixture
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox, QWidget
from signallab_pc.iq_encoding import IQEncoding
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.sdr_burst_dialog import SdrBurstDialog
from signallab_pc.sdr_device import DeviceDescriptor, SdrError
from signallab_pc.sdr_panel import SdrPanel
from signallab_pc.sigmf_storage import open_sigmf, save_sigmf


def select(combo, key):
    index=combo.findData(key)
    if index<0:
        raise AssertionError(key)
    combo.setCurrentIndex(index)


def source():
    return Signal(.5*np.exp(2j*np.pi*np.arange(64)/8),origin=-8,name='Tono',
                  metadata={'sample_rate_hz':8000.,'center_frequency_hz':102700000.})


class PanelPaths(DesktopSessionFixture):
    def test_monitor_report_preserves_measurements_and_clears_stale_fit(self):
        from dataclasses import replace
        from signallab_pc.experimental_measurements import measure_record

        panel = self.p
        panel.samples.setText('64')
        panel.fft.setText('16')
        self.host._run_operation = Mock()
        panel.calculate()
        panel.timer.stop()
        result = self.host._run_operation.call_args.args[1]()
        panel.pull_frame(success=True)
        frame = panel.sdr_view.frame
        self.host._result_journal = Mock()
        receiver = replace(frame.context, configuration_json='{"driver_runtime":{"rx_ipc":"shared-ring"}}')
        window = measure_record(Signal([-1, 2, 0, -1, 3, 1], -2), zero_component='real')
        fit = {'estimated_distribution': {'family': 'normal', 'parameters': {'mu': 2}}, 'sample_counts': [6]}
        panel.sdr_view.frame = replace(frame, receiver_context=receiver,
                                       measurements={'window_measurements': window, 'window_fit': fit})
        refill = {'reading_ns': 1000000, 'waiting_ns': 2000000, 'bytes': 32000}
        panel.accept(replace(result, rx_refill=refill), None, monitoring=True)
        text = panel.report.toPlainText()
        for label in ('Anillo de memoria compartida', '32.00', 'Cruces por cero', 'Picos locales',
                      'normal', 'Potencia media', 'Sin guardar'):
            self.assertIn(label, text)
        self.host._result_journal.reported.assert_called_once()
        panel.sdr_view.frame = replace(frame, measurements={
            'window_measurements': measure_record(Signal([1, 1, 1]), maximum_peaks=0),
            'window_fit_issue': 'Varianza nula'})
        panel.accept(replace(result, rx_refill=dict(refill, reading_ns=0)), None, monitoring=True)
        text = panel.report.toPlainText()
        self.assertIn('Varianza nula', text)
        for label in ('normal', 'Cruces por cero', 'Picos locales', 'Lectura de libiio'):
            self.assertNotIn(label, text)
        panel.sdr_view.clear_frame()
        panel.accept(result, None, monitoring=True)
        self.assertNotIn('última ventana', panel.report.toPlainText())
        self.assertFalse(self.host.project.headers())

    def test_raw_import_requires_a_confirmed_draft(self):
        from signallab_pc.raw_iq_dialog import RawIqDialog

        self.p.stop()
        self.p.show_record()
        self.assertFalse(self.p.export_record.isEnabled())
        draft = object()
        def accept(dialog):
            dialog.draft = draft
            return 1
        with patch.object(self.p, 'import_raw') as load:
            with patch.object(RawIqDialog, 'exec', return_value=0):
                self.p.choose_raw()
            load.assert_not_called()
            with patch.object(RawIqDialog, 'exec', accept):
                self.p.choose_raw()
            load.assert_called_once_with(draft)

    def setUp(self):
        super().setUp()
        host=self.host=QWidget()
        host._workers=[]
        host.project=Project()
        host.choose_record=Mock(return_value=None)
        host._run_operation=host._run_view_operation=lambda title,work,accept,**kwargs:accept(work())
        host.publish=host.project.add
        self.addCleanup(host.deleteLater)
        self.p=SdrPanel(host)
        self.addCleanup(self.p.deleteLater)
        self.a=DeviceDescriptor('soapy','a','USB','rtlsdr')
        self.b=DeviceDescriptor('soapy','b','USB','hackrf')

    def issue(self):
        return self.p.workspace.input_issue.message.text()

    def test_scan_tracks_receiver_across_reordering_errors_and_removal(self):
        p=self.p
        select(p.source_mode,'hardware')
        with patch('signallab_pc.sdr_panel.discover_isolated_soapy',side_effect=[
                [self.a,self.b],[deepcopy(self.b),self.a],[self.a],[],SdrError('usb','USB ocupado'),[self.b]]):
            p.detect_devices()
            self.assertIsNone(p.devices.currentData())
            p.devices.setCurrentIndex(1)
            self.assertEqual(p.default_hardware_rate(p.devices.currentData()),8e6)
            p.detect_devices()
            self.assertEqual(p.devices.currentData(),self.b)
            self.assertEqual(p.devices.currentIndex(),0)
            p.detect_devices()
            self.assertIsNone(p.devices.currentData())
            self.assertIn('anterior',p.config_note.text())
            p.calculate()
            self.assertIn('elegí un equipo',self.issue())
            p.detect_devices()
            self.assertIn('No se encontraron',p.config_note.text())
            p.detect_devices()
            self.assertIn('USB ocupado',self.issue())
            p.detect_devices()
            self.assertEqual(p.devices.currentData(),self.b)
            self.assertTrue(p.workspace.input_issue.isHidden())

    def test_delayed_discovery_cannot_restore_a_previous_runtime_or_source(self):
        p=self.p
        select(p.source_mode,'hardware')
        self.host._run_view_operation=Mock()
        def pending():
            p.detect_devices()
            return self.host._run_view_operation.call_args.args[-1]
        old=pending()
        new=pending()
        new(([self.a],''))
        old(([self.b],''))
        self.assertEqual(p.devices.currentData(),self.a)
        old=pending()
        select(p.source_mode,'virtual')
        old(([self.b],''))
        self.assertEqual(p.devices.currentData(),self.a)
        select(p.source_mode,'hardware')
        with patch('signallab_pc.sdr_panel.choose_driver_python',side_effect=[False,True]):
            p.select_driver()
            self.assertEqual(p.devices.currentData(),self.a)
            old=pending()
            p.select_driver()
            old(([self.b],''))
            self.assertEqual(p.devices.count(),0)
        with patch('signallab_pc.sdr_panel.reset_sdr_driver_python') as reset:
            old=pending()
            p.use_managed_driver()
            reset.assert_called_once()
            old(([self.a],''))
            self.assertEqual(p.devices.count(),0)

    def test_invalid_replay_archive_and_network_requests_do_not_launch(self):
        p=self.p
        self.host._run_operation=Mock()
        select(p.source_mode,'replay')
        for action in (p.select_replay_interval,p.copy_replay_archive,p.calculate):
            action()
            self.assertIn('SigMF',self.issue())
        select(p.source_mode,'virtual')
        select(p.capture_mode,'continuous')
        p.calculate()
        self.assertIn('archivo',self.issue())
        select(p.source_mode,'network')
        select(p.network_device,'remote')
        p.remote_port.setText('65536')
        for action in (p.calculate,p.open_burst):
            action()
            self.assertTrue(self.issue())
        self.host._run_operation.assert_not_called()
        self.assertTrue(p.calculate_button.isEnabled())
        self.assertFalse(p.timer.isActive())

    def test_driver_settings_are_frozen_before_launch_and_never_connect(self):
        p=self.p
        select(p.source_mode,'network')
        select(p.network_device,'remote')
        p.remote_host.setText('remote.invalid')
        p.remote_port.setText('5555')
        p.remote_driver.setText('rtlsdr')
        p.rf_rate.setText('2400000')
        p.rf_center.setText('102700000')
        p.antenna.setText('A')
        p.bandwidth.setText('1200000')
        p.gain.setText('10')
        p.samples.setText('32')
        self.host._run_operation=Mock()
        p.calculate()
        p.timer.stop()
        run=self.host._run_operation.call_args.args[1]
        p.rf_rate.setText('1200000')
        p.remote_host.setText('changed.invalid')
        with patch('signallab_pc.sdr_panel.IsolatedSoapySdr') as adapter, \
             patch('signallab_pc.sdr_panel.acquire',side_effect=SdrError('usb','dispositivo ocupado')) as acquire:
            with self.assertRaisesRegex(ValueError,'dispositivo ocupado'):
                run()
        address=dict(adapter.call_args.args[0].address)
        self.assertEqual(address['remote'],'remote.invalid:5555')
        self.assertEqual(address['remote:driver'],'rtlsdr')
        request=acquire.call_args.args[1]
        self.assertEqual((request.sample_rate_hz,request.center_hz,request.antenna),(2.4e6,102.7e6,'A'))
        self.assertEqual((request.bandwidth_hz,request.gain_db),(1.2e6,10))

    def test_filter_and_downconversion_preview_have_expected_frequency_and_gain(self):
        from signallab_pc.experimental_signal import SampleBlock
        p=self.p
        select(p.processing,'filter')
        p.numerator.setText('1, -1')
        p.denominator.setText('1')
        x=source()
        block=SampleBlock.from_signal(x)
        out,_=p.processor().process(block)
        np.testing.assert_allclose(out.values,np.diff(x.values,prepend=0),atol=1e-14)
        select(p.processing,'ddc')
        p.offset.setText('1000')
        p.decimate.setText('4')
        plan=p.processor()
        self.assertEqual(plan.offset_hz,1000)
        self.assertEqual(plan.rate_plan.down,4)
        p.decimate.setText('0')
        with self.assertRaises(ValueError):
            p.processor()

    def test_busy_controls_and_late_completion_do_not_start_or_stop_another_job(self):
        p=self.p
        self.host._workers.append(object())
        with patch.object(QFileDialog,'getOpenFileName') as choose,patch.object(QFileDialog,'getSaveFileName') as save:
            for action in (p.detect_devices,p.choose_replay,p.choose_raw,p.choose_reference,p.select_replay_interval,
                           p.copy_replay_archive,p.choose_archive,p.open_burst,p.export_interval,
                           p.select_archived_interval,p.calculate,p.cancel_reception):
                action()
            p.start_burst(None)
            choose.assert_not_called()
            save.assert_not_called()
        self.assertIsNone(p._job)
        self.assertFalse(self.host.project.headers())
        self.host._workers.clear()
        p._job=SimpleNamespace(cancel_event=Event())
        p._stop=Event()
        self.host._workers.append(p._job)
        p.finish_transfer(object(),None)
        self.assertIsNotNone(p._job)
        p.stop()
        self.assertTrue(p._stop.is_set())
        self.assertIn('Guardando',p.status.text())
        self.host._workers.clear()
        p.pull_frame()
        self.assertIn('interrumpida',p.status.text())
        self.assertTrue(p.calculate_button.isEnabled())
        self.assertFalse(p.cancel_rx_button.isEnabled())

    def test_missing_segments_do_not_leave_a_stale_curve_or_export_target(self):
        p=self.p
        key=self.host.project.add(source())
        p.segments.addItem('Tono',key)
        self.assertTrue(p.export_record.isEnabled())
        p.segments.addItem('Eliminado','lost')
        p.segments.setCurrentIndex(1)
        self.assertIn('segmento',self.issue())
        self.assertEqual(p.record.result_ids,[])
        self.assertFalse(p.export_record.isEnabled())
        p.export_interval()
        p.segments.setCurrentIndex(0)
        self.assertEqual(p.record.result_ids,[key])
        p.choose_reference('lost')
        self.assertIn('referencia',self.issue())

    def test_cancelled_selection_and_suffix_confirmation_preserve_existing_file(self):
        p=self.p
        original=self.path/'captura.sigmf'
        original.write_bytes(b'previous')
        with patch.object(QFileDialog,'getSaveFileName',side_effect=[('',''),(str(original.with_suffix('')),''),
                                                                  (str(original.with_suffix('')),'')]):
            p.choose_archive()
            self.assertIsNone(p._archive_path)
            self.question.return_value=QMessageBox.StandardButton.No
            p.choose_archive()
            self.assertIsNone(p._archive_path)
            self.question.return_value=QMessageBox.StandardButton.Yes
            p.choose_archive()
            self.assertEqual(p._archive_path,original)
        self.assertEqual(original.read_bytes(),b'previous')

    def test_verified_copy_reuses_the_same_parent_after_relocation_and_keeps_sample_clock(self):
        p=self.p
        path=self.path/'source.sigmf'
        x=source()
        ref=save_sigmf(x,path,IQEncoding('cf64_le'))
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')):
            p.choose_replay()
        self.assertEqual(p.replay_settings(),(path,None,None))
        for text,ok in [('0:4',False),('0:1:4',True),('A:B',True)]:
            with patch.object(QInputDialog,'getText',return_value=(text,ok)):
                p.select_replay_interval()
            self.assertFalse(self.host.project.headers())
        self.assertIn('enteros',self.issue())
        with patch.object(QInputDialog,'getText',return_value=('1:6',True)):
            p.select_replay_interval()
        parent=p._replay_reference_id
        self.assertEqual(self.host.project.get(parent),ref)
        self.assertFalse(p.replay_rate.isEnabled())
        np.testing.assert_array_equal(self.host.project.get(p.segments.currentData()).values,x.values[1:6])
        relocated=self.path/'relocated.sigmf'
        path.rename(relocated)
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(relocated),'')), \
             patch.object(self.host,'choose_record',return_value=parent):
            p.choose_reference()
        copy=self.path/'copy.sigmf'
        with patch.object(p,'output_sigmf',side_effect=[None,copy]):
            p.copy_replay_archive()
            self.assertFalse(copy.exists())
            p.copy_replay_archive()
        self.assertEqual(self.host.project.headers()[-1]['parents'],[parent])
        self.assertEqual(p._replay_reference_id,parent)
        np.testing.assert_array_equal(open_sigmf(copy).read_signal().values,x.values)
        self.assertEqual(open_sigmf(copy).reference()['sample_rate_hz'],8000.)

    def test_replay_capture_preserves_provenance_and_protects_the_source(self):
        p=self.p
        path=self.path/'input.sigmf'
        x=source()
        ref=save_sigmf(x,path,IQEncoding('cf64_le'))
        original=path.read_bytes()
        p.set_replay_path(path)
        select(p.replay_speed,'accelerated')
        select(p.destination,'archive')
        p._archive_path=path
        p.samples.setText('32')
        self.host._run_operation=Mock()
        p.calculate()
        p.timer.stop()
        with self.assertRaisesRegex(ValueError,'conservar'):
            self.host._run_operation.call_args.args[1]()
        self.assertEqual(original,path.read_bytes())
        select(p.destination,'memory')
        p.fft.setText('16')
        p.calculate()
        p.timer.stop()
        result=self.host._run_operation.call_args.args[1]()
        p.accept(result,None)
        self.assertEqual(p.tabs.currentIndex(),p.report_index)
        self.assertIn('32 muestras guardadas',p.status.text())
        self.assertAlmostEqual(p.sdr_view.frame.measurements['peak_offset_hz'],1000.)
        self.assertAlmostEqual(p.sdr_view.frame.measurements['peak_rf_hz'],102701000.)
        self.assertEqual(p._replay_reference,ref)
        self.assertEqual(self.host.project.headers()[-1]['parents'],[p._replay_reference_id])
        np.testing.assert_allclose(self.host.project.get(p.segments.currentData()).values,x.values[:32],atol=1e-12)
        self.assertEqual(path.read_bytes(),original)

    def dialog(self):
        dialog=SdrBurstDialog(self.host)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_tx_refresh_keeps_device_and_channel_identity_without_arming(self):
        d=self.dialog()
        select(d.mode,'usb')
        d.probe_channels()
        self.assertIn('USB',d.issue.text())
        with patch('signallab_pc.sdr_isolation.discover_isolated_soapy',
                   side_effect=[[self.a,self.b],[self.b,self.a],[self.a],[],SdrError('usb','no disponible')]):
            d.discover()
            self.assertIsNone(d.hardware.currentData())
            d.hardware.setCurrentIndex(1)
            d.discover()
            self.assertEqual(d.destination(),self.b)
            d.discover()
            self.assertIsNone(d.hardware.currentData())
            d.discover()
            self.assertIn('No se detectaron',d.issue.text())
            d.discover()
            self.assertEqual(d.issue.text(),'no disponible')
        select(d.mode,'network')
        self.assertEqual(dict(d.destination().address)['uri'],'ip:192.168.2.1')
        select(d.network_type,'remote')
        d.network_host.setText('radio.invalid')
        d.network_driver.setText('plutosdr')
        self.assertEqual(dict(d.destination().address)['remote'],'radio.invalid:55132')
        record=source()
        key=self.host.project.add(record)
        d.set_source(key,record)
        d.channel.setText('1')
        with patch('signallab_pc.sdr_isolation.IsolatedSoapySdr') as adapter:
            device=adapter.return_value
            device.capabilities.tx=[SimpleNamespace(index=i) for i in (0,1)]
            d.probe_channels()
            self.assertEqual(d.channel_choices.currentData(),1)
            self.assertEqual(d.channel.text(),'1')
            d.set_source(key,record)
            self.assertEqual(d.channel_choices.currentData(),1)
            device.capabilities.tx=[SimpleNamespace(index=0)]
            d.probe_channels()
            self.assertIsNone(d.channel_choices.currentData())
            d.confirm()
            self.assertIn('anunciados',d.issue.text())
            self.question.assert_not_called()
            d.channel_choices.setCurrentIndex(0)
            self.assertEqual(d.channel.text(),'0')
            device.capabilities.tx=[]
            d.probe_channels()
            self.assertIn('no anuncia',d.issue.text())
            d.gain.setText('0')
            d.confirm()
            self.question.assert_not_called()
            device.open.side_effect=SdrError('usb','ocupado')
            d.probe_channels()
            self.assertEqual(d.issue.text(),'ocupado')
            self.assertEqual(device.close.call_count,4)
            device.start_tx.assert_not_called()
        self.assertIsNone(d.draft)

    def test_switched_destination_ignores_obsolete_probe_results(self):
        d=self.dialog()
        d.probe_channels()
        self.host._run_view_operation=Mock()
        select(d.mode,'usb')
        d.discover()
        accept=self.host._run_view_operation.call_args.args[-1]
        select(d.mode,'network')
        accept(([self.a],''))
        self.assertEqual(d.hardware.count(),0)
        d.probe_channels()
        accept=self.host._run_view_operation.call_args.args[-1]
        d.network_host.setText('other.invalid')
        accept(((0,1),''))
        self.assertEqual(d.channel_choices.count(),0)
        d.network_host.clear()
        accept(((0,1),''))
        self.assertEqual(d.channel_choices.count(),0)

    def test_cancelled_deleted_and_unclocked_sources_never_create_a_burst(self):
        d=self.dialog()
        d.confirm()
        d.choose_source()
        self.assertIsNone(d.source_id)
        self.host.choose_record.return_value='lost'
        d.choose_source()
        self.assertIn('proyecto',d.issue.text())
        self.host.choose_record.return_value=self.host.project.add(Signal([1,2]))
        d.choose_source()
        self.assertTrue(d.issue.text())
        self.assertIsNone(d.draft)
        self.host.choose_record.return_value=self.host.project.add(source())
        d.choose_source()
        self.assertEqual(d.source_id,self.host.choose_record.return_value)
        d.confirm()
        self.assertIsNone(d.draft.descriptor)
        self.assertEqual(d.draft.request.sample_rate_hz,8000.)

    def test_digital_loopback_from_record_produces_receipt_and_exact_samples(self):
        p=self.p
        key=self.host.project.add(source())
        def confirm(dialog):
            dialog.confirm()
            return dialog.result()
        with patch.object(SdrBurstDialog,'exec',confirm):
            p.open_burst(key)
        p.timer.stop()
        self.assertIn('Loopback digital',p.report.toPlainText())
        np.testing.assert_allclose(self.host.project.get(p.segments.currentData()).values,source().values)
        receipt,loopback=self.host.project.headers()[-2:]
        self.assertEqual(receipt['parents'],[key])
        self.assertEqual(loopback['parents'],[key,receipt['id']])
        with patch.object(SdrBurstDialog,'exec',return_value=0):
            p.open_burst('missing')
        self.assertEqual(len(self.host.project.headers()),3)

    def test_transaction_failure_and_stop_while_virtual_loopback_is_active(self):
        p=self.p
        d=self.dialog()
        x=source()
        d.set_source(self.host.project.add(x),x)
        d.confirm()
        self.host._run_operation=Mock()
        with patch('signallab_pc.sdr_transmission.transmit_record',side_effect=SdrError('bad','interrumpido')):
            p.start_burst(d.draft)
            p.timer.stop()
            task=self.host._run_operation.call_args.args[1]
            with self.assertRaisesRegex(ValueError,'interrumpido'):
                task()
        p._tx_device=SimpleNamespace(telemetry=SimpleNamespace(state='transmitting',transmitted_samples=3),
                                     descriptor=SimpleNamespace(virtual=True))
        p._job=SimpleNamespace(cancel_event=Event())
        self.host._workers.append(p._job)
        p.pull_frame()
        self.assertIn('Loopback digital activo',p.status.text())
        p.cancel_reception()
        self.assertFalse(p._job.cancel_event.is_set())
        p.stop()
        self.assertIn('Deteniendo la ráfaga',p.status.text())
        self.host._workers.clear()
        p.pull_frame()
        self.assertIsNone(p._tx_device)
        self.assertIn('interrumpida',p.status.text())
        self.assertEqual(len(self.host.project.headers()),1)

    def test_invalid_export_and_overwrite_do_not_replace_the_recording(self):
        p=self.p
        p.export_interval()
        p.segments.addItem('Sin Fs',self.host.project.add(Signal([1,2])))
        p.export_interval()
        self.assertTrue(self.issue())
        path=self.path/'input.sigmf'
        save_sigmf(source(),path,IQEncoding('cf64_le'))
        saved=path.read_bytes()
        p.set_replay_path(path)
        p.segments.addItem('Tono',self.host.project.add(source()))
        p.segments.setCurrentIndex(1)
        with patch.object(QInputDialog,'getItem',side_effect=[('',False),('f32',True),('f32',True)]), \
             patch.object(p,'output_sigmf',side_effect=[None,path]) as picker:
            for _ in range(3):
                p.export_interval()
        self.assertEqual(picker.call_count,2)
        self.assertIn('conservar',self.issue())
        self.assertEqual(saved,path.read_bytes())

    def test_cancelled_and_invalid_archived_intervals_preserve_previous_results(self):
        p=self.p
        p.select_archived_interval()
        path=self.path/'archivo.sigmf'
        ref=save_sigmf(source(),path,IQEncoding('cf64_le'))
        p._last_path=path
        p._result=SimpleNamespace(reference=ref)
        with patch.object(QInputDialog,'getText',side_effect=[('0:1',False),('1:2:3',True)]):
            p.select_archived_interval()
            p.select_archived_interval()
        self.warning.assert_called_once()
        self.assertFalse(self.host.project.headers())
        p._replay_reference_id='missing'
        new=p.replay_parent(ref)
        self.assertEqual(self.host.project.get(new),ref)
        p._replay_reference_id=self.host.project.add(source())
        self.assertEqual(self.host.project.get(p.replay_parent(ref)),ref)
        p.choose_reference()
        self.host.choose_record.assert_called_once()
        with patch.object(QFileDialog,'getOpenFileName',return_value=('','')):
            p.choose_reference(new)
            p.choose_replay()
        self.assertIsNone(p._replay_path)
