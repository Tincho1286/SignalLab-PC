"""Successful and rejected captures through the ordinary desktop entry point."""

from unittest.mock import patch

import numpy as np

from test_desktop_session import DesktopSessionFixture


class SdrDesktopTests(DesktopSessionFixture):
    def setUp(self):
        from signallab_pc.workspaces import ROUTES

        super().setUp()
        self.errors = []
        self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error',
                                side_effect=lambda parent, title, error, **kwargs: self.errors.append(str(error)+' | '+str(kwargs.get('details','')))))
        self.host = self.window()
        self.host.show()
        self.route = ROUTES['sdr_capture', 0]
        self.host.open_tool(self.route)
        self.page = self.host.pages[self.route]
        self.panel = self.page.panel

    def wait_for_completion(self):
        from PySide6.QtTest import QTest

        self.wait_for_calculation(self.host, timeout_ms=10000)
        if self.panel._job is not None:
            QTest.qWait(self.panel.timer.interval()+20)
        self.assertIsNone(self.panel._job)
        self.assertEqual(self.errors, [])

    def test_sdr_guide_documents_every_acquisition_input_and_antenna(self):
        from signallab_pc.operation_guides import operation_guides
        from signallab_pc.raw_iq_dialog import RawIqDialog
        from signallab_pc.sdr_burst_dialog import SdrBurstDialog

        guide, = operation_guides()['sdr_capture',0]
        raw, burst = RawIqDialog(self.host), SdrBurstDialog(self.host)
        fields = {**self.panel.fields, **self.panel.help_fields, **raw.help_fields, **burst.help_fields}
        self.assertEqual(guide.fields.keys(), fields.keys())
        for name, widget in fields.items():
            self.assertEqual(widget.toolTip(), guide.fields[name], name)
        raw.close()
        burst.close()
        self.assertIn('Nombre exacto del puerto RF', self.panel.antenna.toolTip())
        self.panel.sdr_view.trace.setFocus()
        self.host.open_help()
        library = self.host.pages['menu','Biblioteca']
        text = library.text.toPlainText()
        for required in ('Antena / puerto RF', 'Promedio reciente', 'Longitud FFT', 'Modo AGC del Pluto'):
            self.assertIn(required, text)
        visible = library.text.document().toPlainText()
        self.assertLess(visible.index('Cadena de recepción I/Q'), visible.index('Del puerto RF a la FFT y al archivo'))
        self.assertLess(visible.index('Importar un binario I/Q'), visible.index('Código por componente'))
        self.assertIn('field:traza del espectro', library.guide_anchors)

    def test_pluto_network_reception_opens_the_entered_uri_with_rf_defaults(self):
        from signallab_pc.sdr_virtual import VirtualSdr

        panel=self.panel
        panel.source_mode.setCurrentIndex(panel.source_mode.findData('network'))
        panel.samples.setText('64')
        panel.pluto_transport.setCurrentIndex(panel.pluto_transport.findData('CS8'))
        device = VirtualSdr()
        device.input_encoding = 'CS8 por libiio (Tezuka)'
        device.current_rx_rate=lambda channel:1.25e6
        with (patch('signallab_pc.sdr_panel.IsolatedSoapySdr',return_value=device) as open_device,
              patch('signallab_pc.sdr_panel.discover_isolated_soapy') as discover):
            panel.calculate()
            self.wait_for_completion()
        descriptor=open_device.call_args.args[0]
        self.assertEqual(dict(descriptor.address),{'driver':'plutosdr','uri':'ip:192.168.2.1','signallab_rx_format':'CS8'})
        self.assertEqual(panel._result.configuration.effective.sample_rate_hz,1.25e6)
        self.assertEqual(panel._result.configuration.effective.center_hz,433.92e6)
        self.assertIn('CS8 por libiio (Tezuka)',panel.report.toPlainText())
        discover.assert_not_called()

    def test_historical_physical_settings_restore_without_reusing_a_discovery_index(self):
        from signallab_pc.session_fields import restore_page

        restore_page(self.page,{'fields':{'source_mode':2,'center':'433e6','rate':'2e6','devices':0}},self.host.project)
        self.assertEqual((self.panel.rf_center.text(),self.panel.rf_rate.text()),('433e6','2e6'))
        self.assertIsNone(self.panel.devices.currentData())

    def test_cancel_reception_discards_an_open_sigmf_transaction(self):
        from PySide6.QtCore import QDeadlineTimer
        from PySide6.QtTest import QTest

        panel = self.panel
        panel.source_mode.setCurrentIndex(panel.source_mode.findData('virtual'))
        panel.capture_mode.setCurrentIndex(panel.capture_mode.findData('continuous'))
        panel.replay_speed.setCurrentIndex(panel.replay_speed.findData('nominal'))
        panel._archive_path = self.path/'cancelled.sigmf'
        before = self.host.project.headers()
        panel.calculate()
        ready = QDeadlineTimer(10000)
        while panel.sdr_view.frame is None and panel._job is not None and not ready.hasExpired():
            QTest.qWait(20)
        self.assertIsNotNone(panel.sdr_view.frame)
        self.assertTrue(panel.cancel_rx_button.isEnabled())
        panel.cancel_rx_button.click()
        self.wait_for_completion()
        self.assertIn('Recepción cancelada',panel.status.text())
        self.assertFalse(panel._archive_path.exists())
        self.assertEqual(self.host.project.headers(),before)

    def test_loopback_dialog_defaults_to_virtual_and_rejects_physical_confirmation(self):
        from PySide6.QtWidgets import QMessageBox
        from signallab_pc.experimental_generation import GeneratorPlan,generate_signal
        from signallab_pc.sdr_burst_dialog import SdrBurstDialog
        from signallab_pc.sdr_device import DeviceDescriptor
        source=generate_signal(GeneratorPlan('tone',48000.,16,center_hz=433e6,frequency_hz=6000.,amplitude=.5))
        key=self.host.project.add(source,operation='Test')
        dialog=SdrBurstDialog(self.host,DeviceDescriptor('soapy','stand-in','Stand-in','plutosdr'))
        try:
            dialog.set_source(key,source)
            self.assertIsNone(dialog.mode.currentData())
            dialog.mode.setCurrentIndex(1);dialog.gain.setText('0')
            with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.No) as confirm:
                dialog.confirm()
            confirm.assert_called_once()
            self.assertIsNone(dialog.draft)
            dialog.mode.setCurrentIndex(0)
            dialog.confirm()
            self.assertIsNotNone(dialog.draft)
            self.panel.start_burst(dialog.draft)
            self.wait_for_completion()
            self.assertEqual(self.panel.segments.count(),1)
            record=self.host.project.get(self.panel.segments.currentData())
            np.testing.assert_array_equal(record.values,source.values)
            self.assertIn('Comprobante',self.panel.report.toPlainText())
            self.assertTrue(self.panel.tx_button.isEnabled())
        finally:
            dialog.deleteLater()

    def test_raw_binary_form_import_reference_relocation_interval_and_export(self):
        import struct
        from signallab_pc.raw_iq_dialog import RawIqDialog
        from signallab_pc.sigmf_storage import open_sigmf
        panel=self.panel
        raw=self.path/'capture.iq';archive=self.path/'capture.sigmf'
        raw.write_bytes(struct.pack('>8h',1,2,-3,4,5,-6,7,8))
        dialog=RawIqDialog(self.host)
        try:
            dialog.source=raw;dialog.destination=archive
            dialog.confirm()
            self.assertIsNone(dialog.draft)
            self.assertIn('tipo de código',dialog.issue.text())
            dialog.code.setCurrentIndex(dialog.code.findData('i16'))
            dialog.rate.setText('48000')
            dialog.confirm()
            self.assertIsNone(dialog.draft)
            self.assertIn('orden de bytes',dialog.issue.text())
            dialog.endian.setCurrentIndex(dialog.endian.findData('be'))
            dialog.scale.setText('0.5');dialog.first.setText('-9')
            dialog.confirm()
            self.assertIsNotNone(dialog.draft)
            panel.import_raw(dialog.draft)
        finally:
            dialog.deleteLater()
        self.wait_for_completion()
        self.assertEqual(panel.source_mode.currentData(),'replay')
        reference_id=panel._replay_reference_id
        self.assertEqual(self.host.project.describe(reference_id)['data_kind'],'sigmf_recording')
        self.assertEqual(panel._replay_reference['samples'],4)
        self.assertTrue(panel.read_replay.isEnabled())
        relocated=self.path/'relocated.sigmf'
        archive.rename(relocated)
        with patch('PySide6.QtWidgets.QFileDialog.getOpenFileName',return_value=(str(relocated),'')):
            self.assertIs(self.host.send_sigmf_reference(reference_id),panel)
        self.wait_for_completion()
        self.assertEqual(panel._replay_path,relocated)
        self.assertEqual(panel._replay_reference_id,reference_id)
        with patch('PySide6.QtWidgets.QInputDialog.getText',return_value=('1:3',True)):
            panel.read_replay.click()
            self.wait_for_completion()
        record_id=panel.segments.currentData()
        selected=self.host.project.get(record_id)
        np.testing.assert_array_equal(selected.values,[-1.5+2j,2.5-3j])
        self.assertEqual(selected.origin,-8)
        self.assertNotIn('center_frequency_hz',selected.metadata)
        self.assertEqual(panel.record.result_ids,[record_id])
        self.assertEqual(self.host.project.headers()[-1]['parents'],[reference_id])
        copied=self.path/'copy.sigmf'
        with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName',return_value=(str(copied),'')):
            panel.copy_replay.click()
        self.wait_for_completion()
        self.assertEqual(open_sigmf(relocated).index.document,open_sigmf(copied).index.document)
        exported=self.path/'interval.sigmf'
        with patch('PySide6.QtWidgets.QInputDialog.getItem',return_value=('Flotante de 64 bits (preservar precisión)',True)),patch(
                'PySide6.QtWidgets.QFileDialog.getSaveFileName',return_value=(str(exported),'')):
            panel.export_record.click()
        self.wait_for_completion()
        np.testing.assert_array_equal(open_sigmf(exported).read_signal().values,selected.values)

    def test_virtual_record_and_figure_from_the_standard_results_header(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtWidgets import QMessageBox
        from signallab_pc.grid_probe import grid_trace
        from signallab_pc.plot_actions import PlotLauncher

        panel = self.panel
        self.host.show_menu('Biblioteca')
        library = self.host.pages['menu', 'Biblioteca']
        library.follow_reference(QUrl('library:example/sdr-virtual-rejilla-rf'))
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            library.open_button.click()
        self.assertEqual(self.host.current_operation, self.route)
        panel.calculate()
        self.wait_for_completion()
        self.assertEqual(panel.segments.count(), 1)
        record_id = panel.segments.currentData()
        record = self.host.project.get(record_id)
        self.assertEqual(len(record.values), 8192)
        self.assertLess(abs(np.mean(record.values)), .025)
        self.assertAlmostEqual(np.mean(abs(record.values)**2), .25**2, delta=.008)
        center = 100e6
        self.assertEqual(record.metadata['center_frequency_hz'], center)
        self.assertEqual(record.metadata['sample_rate_hz'], 48000)
        self.assertIn('Potencia digital media', panel.report.toPlainText())
        self.assertEqual(panel.record.result_ids, [record_id])

        view = panel.sdr_view
        nfft = 1024
        expected_frequencies = -24000 + 48000/nfft*np.arange(nfft)
        np.testing.assert_array_equal(view.frame.frequencies_hz, expected_frequencies)
        canvas = view.canvas
        launcher = self.page.findChild(PlotLauncher)
        self.assertIsNotNone(launcher)
        self.assertTrue(launcher.isEnabled())
        launcher.open_default()
        self.app.processEvents()
        self.assertTrue(canvas._signallab_window.isVisible())

        for mode in range(view.mode.count()):
            view.mode.setCurrentIndex(mode)
            canvas.draw()
            self.assertTrue(view.axes.has_data(), view.mode.currentText())
        view.mode.setCurrentIndex(view.mode.findData('waterfall'))
        view.frequency.setCurrentIndex(view.frequency.findData('absolute'))
        view.range_db.setText('5')
        view.reset_layout()
        trace = grid_trace(view.axes, view.axes.images[0])
        top = float(np.max(view.frame.waterfall))
        self.assertTrue(np.isfinite(top) and top > 0)
        row, column = np.unravel_index(np.argmin(view.frame.waterfall), view.frame.waterfall.shape)
        frequency = center + view.frame.frequencies_hz[column]
        point = trace.point(frequency, trace.centers[1][row])
        self.assertEqual(point[:2], (frequency, trace.centers[1][row]))
        self.assertLess(point[2], 10*np.log10(top)-5)
        canvas._signallab_window.close()

    def test_live_monitor_updates_while_running_and_preserves_previous_capture(self):
        from PySide6.QtTest import QTest

        panel = self.panel
        panel.samples.setText('512')
        panel.calculate()
        self.wait_for_completion()
        self.assertTrue(self.host.calculation_status.isVisible())
        previous = panel.segments.currentData()
        headers = self.host.project.headers()
        panel.capture_mode.setCurrentIndex(panel.capture_mode.findData('monitor'))
        panel.wall.setText('campo no aplicable')
        panel.rate.setText('8192')
        panel.buffer.setText('128')
        panel.calculate()
        try:
            for _ in range(30):
                if panel.sdr_view.frame is not None:
                    break
                QTest.qWait(50)
            self.assertIsNotNone(panel.sdr_view.frame)
            self.assertIsNotNone(panel._job)
            self.assertTrue(self.host.calculation_status.isHidden())
            self.assertEqual(panel.stop_button.text(), 'Detener recepción')
            self.assertEqual(self.host.project.headers(), headers)
            frame = panel.sdr_view.frame
            panel.pause_view.click()
            self.assertTrue(panel.pause_view.isChecked())
            self.assertFalse(panel._stop.is_set())
            for _ in range(30):
                if panel._mailbox.status and panel._mailbox.replaced:
                    break
                QTest.qWait(50)
            self.assertIs(panel.sdr_view.frame, frame)
            self.assertIn('Visor en pausa', panel.status.text())
            panel.pause_view.click()
            self.assertFalse(panel.pause_view.isChecked())
            self.assertTrue(panel.stop_button.isEnabled())
            self.assertIsNotNone(panel._job)
        finally:
            panel.stop()
            self.wait_for_completion()
        self.assertFalse(panel.pause_view.isEnabled())
        self.assertEqual(panel.segments.currentData(), previous)
        self.assertEqual(self.host.project.headers(), headers)
        self.assertTrue(self.host.calculation_status.isHidden())
        self.assertIn('Muestras procesadas', panel.report.toPlainText())
        self.assertIn('Sin guardar', panel.report.toPlainText())
        report = panel.report.toPlainText()
        for text in ('Pérdidas conocidas informadas por la fuente RX', 'Lecturas vencidas del controlador',
                     'Muestras descartadas por la cola de análisis', 'Cuadros sustituidos antes de dibujarse'):
            self.assertIn(text, report)

    def test_workflow_builder_receives_a_converted_signal_in_its_live_dialog(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from signallab_pc.workflow_builder import WorkflowBuilder

        builder = WorkflowBuilder(self.host)
        builder.open_live_example()
        frames = []
        headers = self.host.project.headers()
        timer = QTimer(builder)
        dialog = []

        def advance():
            active = QApplication.activeModalWidget()
            if active is None or not hasattr(active,'panel'):
                return
            if not dialog:
                dialog.append(active)
                active.panel.calculate()
            frame = active.panel.sdr_view.frame
            if frame is not None and frame.fft.size:
                frames.append(frame)
                active.reject()
                timer.stop()

        watchdog = QTimer(builder)
        watchdog.setSingleShot(True)
        watchdog.timeout.connect(lambda: dialog[0].reject() if dialog else None)
        timer.timeout.connect(advance)
        from signallab_pc.experimental_generation import GeneratorPlan
        from signallab_pc.sdr_virtual import VirtualSdr

        def reference_tone(request, *, playback):
            plan = GeneratorPlan('tone', request.sample_rate_hz, 32768, frequency_hz=6000.,
                                 center_hz=request.center_hz, amplitude=.5)
            return VirtualSdr(plan, playback=playback)

        try:
            timer.start(40)
            watchdog.start(10000)
            with patch('signallab_pc.sdr_panel.virtual_noise_source', side_effect=reference_tone):
                builder.run_live()
        finally:
            timer.stop()
            watchdog.stop()
            builder.discard()
        self.assertTrue(frames, self.errors)
        self.assertEqual(frames[0].context.clock.sample_rate_hz,24000)
        self.assertAlmostEqual(frames[0].measurements['peak_offset_hz'],0)
        self.assertEqual(self.host.project.headers(),headers)

    def test_clocked_project_signal_starts_live_dft_without_second_configuration(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from signallab_pc.model import Signal
        from signallab_pc.workflow_builder import WorkflowBuilder

        x=.5*np.exp(2j*np.pi*np.arange(64)/8)
        key=self.host.project.add(Signal(x,-9,metadata={'sample_rate_hz':8192.}))
        builder=WorkflowBuilder(self.host)
        builder.add_project_record(key,replay=True)
        builder.insert_operation('dft')
        stage=builder.draft.steps[builder.stage_index]
        stage['parameters']={'length':16,'centered':False,'phase_reference':'record_offset'}
        builder.mount_stage(builder.stage_index)
        builder.connect_blocks('entrada_1',stage['id'],0)
        original=self.host.project.headers();frames=[]
        timer=QTimer(builder)
        def inspect():
            active=QApplication.activeModalWidget()
            if active is None or not hasattr(active,'panel'):return
            frame=active.panel.sdr_view.frame
            if frame is not None and frame.dft_frame is not None:
                frames.append(frame);timer.stop();active.reject()
        def stop():
            active=QApplication.activeModalWidget()
            if active is not None:active.reject()
        watchdog=QTimer(builder);watchdog.setSingleShot(True);watchdog.timeout.connect(stop)
        timer.timeout.connect(inspect)
        try:
            timer.start(20);watchdog.start(5000);builder.run_live()
        finally:
            timer.stop();watchdog.stop();builder.discard()
        self.assertTrue(frames,self.errors)
        frame=frames[0]
        self.assertEqual(frame.context.clock.sample_rate_hz,8192.)
        np.testing.assert_allclose(frame.dft_frame.coefficients,np.fft.fft(x[-16:]),atol=1e-13)
        self.assertEqual(self.host.project.headers(),original)

    def test_live_comparison_shows_both_branches_without_starting_another_receiver(self):
        from dataclasses import replace
        from PySide6.QtCore import QDeadlineTimer
        from PySide6.QtTest import QTest
        from signallab_pc.sdr_panel import SdrPanel
        from signallab_pc.workflow_builder import WorkflowBuilder
        from signallab_pc.workflow_live_source import apply_rx_settings

        builder = WorkflowBuilder(self.host)
        builder.open_live_filter_example()
        plan = builder.prepare_live_plan()
        panel = SdrPanel(self.host, live_workflow=plan, live_record=plan.generator)
        apply_rx_settings(panel, 'generator', builder.live_settings)
        try:
            panel.resize(1000, 680)
            panel.show()
            panel.show_monitor_pair()
            self.assertEqual(len(panel.pair_views), 2)
            self.assertIs(panel.tabs.currentWidget(), panel.monitor_pair)
            self.assertEqual([panel._monitor_views[view][0] for view in panel.pair_views],
                             ['espectro_entrada', 'espectro_salida'])
            self.assertIsNone(panel._job)
            panel.calculate()
            try:
                panel.show_monitor_pair()
                deadline = QDeadlineTimer(10_000)
                while not deadline.hasExpired() and self.host._workers:
                    if all(view.frame is not None for view in panel.pair_views.values()):
                        break
                    QTest.qWait(15)
                self.assertTrue(all(view.frame is not None for view in panel.pair_views.values()),
                                (panel.status.text(), self.errors))
                self.assertEqual(len({view.frame.block_index for view in panel.pair_views.values()}), 1)
                self.assertEqual(len(self.host._workers), 1)
                panel.pause_view.click()
                frames = [view.frame for view in panel.pair_views.values()]
                QTest.qWait(100)
                for view, frame in zip(panel.pair_views.values(), frames):
                    self.assertIs(view.frame, frame)
            finally:
                panel.stop()
                self.wait_for_completion()
            left, right = panel.pair_views
            panel.show_monitor_pair()
            panel.pair_pending.clear()
            panel.pair_waiting = False
            first, second = [panel._monitor_views[view][1] for view in (left, right)]
            first.publish(frames[0])
            second.publish(replace(frames[1], block_index=frames[0].block_index + 1))
            panel.update_monitor_pair()
            self.assertEqual(len(panel.pair_pending), 2)
            first.publish(replace(frames[0], block_index=frames[0].block_index + 1))
            panel.update_monitor_pair()
            self.assertFalse(panel.pair_pending)
            self.assertEqual(panel.pair_views[left].frame.block_index, panel.pair_views[right].frame.block_index)
            self.assertIn('Fs = 48000 Hz', panel.pair_coordinates[right].text())
        finally:
            panel.deleteLater()
            builder.discard()

    def test_flow_start_opens_each_connected_visualizer_and_stop_keeps_project_unchanged(self):
        from PySide6.QtCore import QDeadlineTimer, QTimer
        from PySide6.QtWidgets import QApplication
        from signallab_pc.workflow_builder import WorkflowBuilder

        builder = WorkflowBuilder(self.host)
        builder.open_live_filter_example()
        builder.insert_operation('scope_iq')
        constellation = builder.draft.steps[builder.stage_index]['id']
        builder.connect_blocks('tono',constellation,0)
        expected = {'espectro_entrada','espectro_salida','tiempo_salida',constellation}
        self.assertEqual(builder.execute.text(), 'Iniciar flujo en vivo')
        before = self.host.project.headers()
        frames = {}
        visible_tabs = {}
        temporal_controls = []
        constellation_data = []
        status = []
        deadline = QDeadlineTimer(10000)
        timer = QTimer(builder)

        def inspect():
            dialog = QApplication.activeModalWidget()
            if dialog is None or not hasattr(dialog, 'panel'):
                return
            panel = dialog.panel
            visible_tabs.update({name:panel.tabs.isTabVisible(panel.tabs.indexOf(view))
                                 for view,(name,_) in panel._monitor_views.items()})
            visible_tabs['registro'] = panel.tabs.isTabVisible(panel.record_index)
            status[:] = [panel.status.text(), panel._job is not None, panel.tabs.currentIndex()]
            view = panel.tabs.currentWidget()
            if view in panel._monitor_views and view.frame is not None:
                name, _ = panel._monitor_views[view]
                frames[name] = view.frame
                if name == 'tiempo_salida' and not temporal_controls:
                    view.representation.rebuild()
                    sections = {action.text():action.menu() for action in view.representation.menu().actions()}
                    for section, choice in (('Eje temporal','Índice de muestra n'),
                                            ('Escala de amplitud','dB relativos')):
                        if section in sections:
                            for action in sections[section].actions():
                                if action.text() == choice:
                                    action.trigger()
                    temporal_controls.append((view.time_axis.isEnabled(),view.scale.isEnabled(),
                        view.frequency.isEnabled(),view.axes.get_ylabel(),
                        view._artists[0].get_xdata().copy()))
                if name == constellation:
                    constellation_data.append((view.mode.currentData(),view._artists[0].get_offsets().copy()))
                next_tab = panel.tabs.currentIndex()+1
                if next_tab < len(expected):
                    panel.tabs.setCurrentIndex(next_tab)
            if len(frames) == len(expected) or deadline.hasExpired():
                panel.stop_button.click()
                dialog.reject()
                timer.stop()

        timer.timeout.connect(inspect)
        timer.start(25)
        try:
            builder.execute.click()
        finally:
            timer.stop()
            builder.discard()
        self.assertEqual(set(frames), expected, (self.errors,status,visible_tabs))
        self.assertTrue(all(visible_tabs[name] for name in expected))
        self.assertFalse(visible_tabs['registro'])
        self.assertTrue(temporal_controls)
        axes_enabled,scale_enabled,rf_visible,ylabel,indices=temporal_controls[0]
        self.assertTrue(axes_enabled and scale_enabled)
        self.assertFalse(rf_visible)
        self.assertIn('dB',ylabel)
        np.testing.assert_array_equal(indices,np.arange(len(indices)))
        self.assertTrue(constellation_data)
        self.assertEqual(constellation_data[-1][0],'iq')
        self.assertEqual(constellation_data[-1][1].shape[1],2)
        first = frames['espectro_entrada']
        filtered = frames['espectro_salida']
        index = np.argmax(np.abs(first.fft))
        self.assertEqual(first.frequencies_hz[index], 6000.)
        self.assertLess(abs(filtered.fft[index]), abs(first.fft[index])*.05)
        self.assertEqual(self.host.project.headers(), before)

    def test_recording_reference_is_reused_and_revalidated_before_loading_an_interval(self):
        from signallab_pc.sigmf_storage import open_sigmf

        path = self.path/'recepcion.sigmf'
        panel = self.panel
        panel.replay_speed.setCurrentIndex(1)
        panel.destination.setCurrentIndex(1)
        panel.samples.setText('256')
        with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName', return_value=(str(path), '')):
            panel.archive_button.click()
        panel.calculate()
        self.wait_for_completion()
        recording = open_sigmf(path)
        self.assertEqual(panel._result.reference, recording.reference())
        with patch('PySide6.QtWidgets.QInputDialog.getText', return_value=('8:12', True)):
            panel.load_archive.click()
        self.wait_for_completion()
        record_id = panel.segments.currentData()
        record = self.host.project.get(record_id)
        header = next(item for item in self.host.project.headers() if item['id'] == record_id)
        self.assertEqual(header['parents'], [panel._reference_id])
        self.assertEqual(record.origin, 8)
        np.testing.assert_array_equal(record.values, recording.read_signal().values[8:12])

        with path.open('r+b') as stream:
            stream.seek(recording.data_position)
            sample = stream.read(1)
            stream.seek(recording.data_position)
            stream.write(bytes([sample[0]^1]))
        with patch('PySide6.QtWidgets.QInputDialog.getText', return_value=('8:12', True)):
            panel.load_archive.click()
        self.wait_for_completion()
        self.assertEqual(panel.segments.count(), 1)
        self.assertIn('Revisá los datos', self.host.statusBar().currentMessage())
