"""Filter study UI contracts with independent spectral computations."""
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QFileDialog

from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.storage import load_json
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class FilterStudyWorkbenchContracts(DesktopSessionFixture):
    def test_bandstop_forms_use_shared_iir_gain_and_independent_fir_gains(self):
        window = self.window()
        for family in ('fir', 'iir', 'analog'):
            with self.subTest(family=family):
                route = ROUTES['course_tools', family]
                window.open_tool(route)
                panel = window.pages[route].panel
                kind = panel.band_edges.kind
                kind.setCurrentIndex(kind.findData('bandstop'))
                lower, upper = (panel.fields[name] for name in ('amplitude_low', 'amplitude_high'))
                lower.setText('2')
                upper.setText('3')
                self.assertEqual(upper.isHidden(), family != 'fir')
                if family == 'fir':
                    self.assertIn('Paso inferior de 1.95 a 2.05', panel.amplitude_note.text())
                    self.assertIn('Paso superior de 2.95 a 3.05', panel.amplitude_note.text())
                    continue
                self.assertIn('Ambas bandas de paso de 1.95 a 2.05', panel.amplitude_note.text())
                window.calculate_active()
                self.wait_for_calculation(window)
                self.assertEqual(panel.specifications['amplitudes'], [2., 2.])
                self.assertTrue(any(isinstance(item, Transfer) for item in panel.items))

    def test_filter_specification_help_follows_the_selected_design(self):
        window = self.window()
        for tool, selector_key, parameter, guide_id, expected in [
            ('fir', 'comparison_mode', 'length', 'fir-length', 'L=31'),
            ('fir', 'comparison_mode', 'methods', 'fir-methods', 'I2Q14'),
            ('iir', 'method', 'bilinear', 'iir-bilinear', 'T=0.1 s'),
        ]:
            with self.subTest(guide=guide_id):
                route = ROUTES['course_tools', tool]
                window.open_tool(route)
                selector = window.pages[route].panel.fields[selector_key]
                selector.setCurrentIndex(selector.findData(parameter))
                window.open_help()
                library = window.pages['menu', 'Biblioteca']
                self.assertEqual(library.guide_context.operation.key, guide_id)
                self.assertIn(expected, library.text.toPlainText())
                self.assertTrue(library.diagram_descriptions)
                library.return_to_tool()

    def test_adc_to_dac_handoff_reuses_codes_with_the_recorded_clock(self):
        window=self.window()
        route=ROUTES['converter',0]
        signal=Signal([.7,1.7,2.7,3.7],metadata={'sample_rate_hz':16,'time_start_s':.2})
        key=window.publish(signal,operation='Entrada de convertidor')
        window.send_signal(signal,key,route)
        panel=window.pages[route].panel
        panel.fields['bits'].setText('2')
        panel.fields['low'].setText('0')
        panel.fields['high'].setText('4')
        window.calculate_active()
        self.wait_for_calculation(window)
        codes_id=panel._ids['outputs']['codes']
        window.send_signal(window.project.get(codes_id),codes_id,route)
        self.assertEqual(panel.mode.currentData(),'dac')
        panel.fields['factor'].setText('2')
        window.calculate_active()
        self.wait_for_calculation(window)
        result=window.project.get(panel._ids['outputs']['waveform'])
        np.testing.assert_array_equal(result.values.real,[.5,.5,1.5,1.5,2.5,2.5,3.5])
        self.assertEqual(result.origin,.2)
        self.assertTrue(panel.view.views.isTabVisible(panel._plot_index))

    def test_library_rate_examples_preserve_samples_clocks_and_filter_order(self):
        from unittest.mock import patch
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        def taps(up,down):
            width=max(up,down)
            centered=np.sinc(np.arange(-width,width+1)/width)
            return up*centered/centered.sum()

        def dense(values,up,down,phase,tail):
            expanded=np.zeros((len(values)-1)*up+1)
            expanded[::up]=values
            kernel=taps(up,down)
            filtered=np.convolve(expanded,kernel)
            end=len(filtered) if tail else len(values)*up
            return filtered[phase:end:down]

        cases=[item for item in guided_example_records() if item['id'].startswith('cambio-tasa-')]
        self.assertEqual(len(cases),11)
        window=self.window()
        route=ROUTES['rational_resampling',0]
        for example in cases:
            identifier=example['guide']
            with self.subTest(example=identifier):
                apply_example(window,example)
                page=window.pages[route]
                panel=page.panel
                guide=configured_guide(route,page).operation
                self.assertEqual(guide.key,identifier)
                for name,control in (('start',panel.start),('implementation',panel.implementation),
                                     ('samples',panel.source.samples)):
                    self.assertEqual(field_in_focus(page,control,guide),guide.field_labels[name])
                form=example['form']
                if form.get('stream_filter_mode')=='project':
                    model=Transfer([.5,.5] if form['mode']==0 else [1,1],[1],name='FIR del ejemplo')
                    key=window.publish(model,operation='Definir FIR para la conversión')
                    with patch.object(window,'choose_record',return_value=key):
                        panel.choose_stream_filter()
                previous=panel.result.result
                window.calculate_active()
                self.wait_for_calculation(window)
                result=panel.result.result
                self.assertIsNot(result,previous)
                rate,time,value = None,float(form['start']),None
                if identifier=='tasa-0':
                    impulse=np.zeros(10)
                    impulse[4]=1
                    rate,value=16,np.convolve(impulse,taps(2,1),mode='same')
                elif identifier=='tasa-1':
                    rate,value=4,np.ones(4)
                elif identifier.startswith('fir-bloques'):
                    phase=int(form['phase'])
                    time+=phase/24
                    rate,value=8,dense([1,2,1,0],2,3,phase,form['flush'])
                elif identifier=='fir-proyecto-razon':
                    rate,time,value=4,.625,[2,3]
                elif identifier=='fir-proyecto-frecuencia':
                    rate,value=16,np.repeat([1,2,3],2)
                elif identifier in ('cic-bloques','cic-frecuencia'):
                    rate,time,value=4,.625,[1,1] if form['cic_normalize'] else [2,2]
                elif identifier.startswith('cic-compensado'):
                    FIRs=window.project.headers('system')
                    kernel=window.project.get(FIRs[-1]['id']).b
                    self.assertEqual(len(kernel),15)
                    if form['mode']==0:
                        rate,time,value=4,.625,np.convolve([1,1],kernel)
                    else:
                        rate,value=16,np.repeat(np.rint(kernel[:4]*2**14)/2**14,2)
                else:
                    first=dense([1,0,-1,0,1,0,-1,0],2,3,0,False)
                    rate,value=24,dense(first,3,4,0,False)
                self.assertEqual(result.metadata['sample_rate_hz'],rate)
                self.assertAlmostEqual(result.metadata['time_start_s'],time)
                self.assertEqual(result.origin,0)
                np.testing.assert_allclose(result.values,value,atol=1e-12)
        self.warning.assert_not_called()

    def test_rate_selector_keeps_clock_and_report_for_causal_conversion(self):
        window = self.window()
        route = ROUTES['rational_resampling',0]
        source = Signal([1,0,0,0,0,0,0,0],origin=-2,metadata={'sample_rate_hz':12000,'time_start_s':.1})
        key = window.publish(source,operation='Registro para probar decimación por bloques')
        window.send_signal(source,key,route)
        panel = window.pages[route].panel
        panel.implementation.setCurrentIndex(panel.implementation.findData('cic'))
        # CIC has its own visible draft. The hidden polyphase fields must not
        # override the decimation factor or phase of this method.
        panel.up.setText('3')
        panel.down.setText('5')
        panel.phase.setText('0')
        self.assertTrue(panel.phase.isHidden())
        self.assertFalse(panel.cic_phase.isHidden())
        panel.cic_up.setText('1')
        panel.cic_down.setText('2')
        panel.cic_phase.setText('1')
        panel.cic_stages.setText('2')
        panel.blocks.setText('3')
        window.calculate_active()
        self.wait_for_calculation(window)
        output = window.project.get(panel.result.result_ids[0])
        np.testing.assert_array_equal(output.values.real,[.5,0,0,0])
        self.assertAlmostEqual(output.metadata['time_start_s'],.1+1/12000)
        text=panel.result.text.toPlainText()
        self.assertIn('Ganancia en continua del CIC',text)
        self.assertIn('Ganancia nominal de salida en continua',text)
        self.assertIn('Desplazamiento del primer instante de salida',text)
        self.assertIn('Muestras saturadas al cuantizar',text)
        panel.cic_up.setText('2')
        panel.cic_down.setText('1')
        window.calculate_active()
        self.wait_for_calculation(window)
        text=panel.result.text.toPlainText()
        self.assertIn('Retardo por inserción',text)
        self.assertIn('Retardo total de la señal',text)
        self.assertNotIn('Desplazamiento del primer instante de salida',text)
        output=window.project.get(panel.result.result_ids[0])
        np.testing.assert_array_equal(output.values[:5],[0,.5,1,.5,0])
        self.assertEqual(output.metadata['time_start_s'],.1)

    def test_rate_tool_uses_a_project_filter_and_revalidates_its_clock(self):
        from unittest.mock import patch

        window=self.window()
        route=ROUTES['rational_resampling',0]
        signal=Signal([2,0,0,0],metadata={'sample_rate_hz':12000,'time_start_s':.2})
        original=window.publish(signal,operation='Entrada de decimación')
        window.send_signal(signal,original,route)
        panel=window.pages[route].panel
        panel.implementation.setCurrentIndex(panel.implementation.findData('polyphase'))
        panel.stream_filter_mode.setCurrentIndex(panel.stream_filter_mode.findData('project'))
        panel.up.setText('1')
        panel.down.setText('2')
        panel.flush.setChecked(False)
        coeffs=Transfer([.25,.5,.25],[1],name='FIR de referencia',sample_period_s=1/12000)
        key=window.publish(coeffs,operation='Diseño FIR')
        with patch.object(window,'choose_record',return_value=key):
            panel.choose_stream_filter()
        self.assertEqual(panel.stream_filter_button.text(),coeffs.name)
        window.calculate_active()
        self.wait_for_calculation(window)
        output=window.project.get(panel.result.result_ids[0])
        np.testing.assert_array_equal(output.values.real,[.5,.5])
        report=panel.result.text.toPlainText()
        self.assertIn('Pico de alias relativo a continua',report)
        self.assertNotIn('Pico de imágenes relativo a continua',report)
        wrong=window.publish(Transfer(coeffs.b,[1],sample_period_s=1/8000),operation='Diseño a otra tasa')
        with patch.object(window,'choose_record',return_value=wrong):
            panel.choose_stream_filter()
        previous_result=tuple(panel.result.result_ids)
        previous_project=window.project.document()
        with self.assertRaisesRegex(ValueError,'rejilla intermedia'):
            panel.calculate_stream()
        self.assertEqual(tuple(panel.result.result_ids),previous_result)
        self.assertEqual(window.project.document(),previous_project)

    def test_fir_methods_share_the_existing_designer_and_reusable_result(self):
        window = self.window()
        route = ROUTES['systems',0]
        window.open_tool(route)
        page = window.pages[route]
        panel = page.panel
        panel.fir_method.setCurrentIndex(panel.fir_method.findData('halfband'))
        panel.fields['taps'].setText('31')
        panel.fir_halfband_edge.setText('0.4*pi')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertIsNotNone(page.context.last_system_id)
        system = window.project.get(page.context.last_system_id)
        self.assertEqual(system.b[15],.5)
        self.assertEqual(system.b[13],0)
        self.assertIn('Pico de error',panel.report.toPlainText())
        self.assertTrue(page.system_actions.reuse.isEnabled())
        self.assertEqual(panel.fir_band_editor.model.rows,2)

    def test_fft_reference_survives_recalculation_and_uses_same_frequency_and_phase(self):
        window = self.window()
        source = Signal([2-1j, 3, -1, 4], -3, metadata={'sample_rate_hz':32})
        key = window.publish(source, operation='Registro para comparar ventanas')
        route = ROUTES['course_tools','fft']
        window.send_signal(source, key, route)
        panel = window.pages[route].panel
        panel.fields['nfft'].setText('16')
        panel.fields['points'].setText('65')
        self.assertFalse(panel.overlay_enabled.isChecked())
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(panel.selector.currentIndex(), 0)
        self.assertGreaterEqual(len(panel.items), 2)
        dft, dtft = panel.items[:2]
        expected = np.exp(-1j*np.outer(dft.axis, np.arange(-3,1)))@source.values
        np.testing.assert_allclose(dft.values, expected, atol=1e-13)
        np.testing.assert_allclose(dtft.values,
                                   np.exp(-1j*np.outer(dtft.axis, np.arange(-3,1)))@source.values,
                                   atol=1e-13)
        panel.overlay_enabled.setChecked(True)
        axes = panel.view.figure.axes
        self.assertEqual(len(axes),2)
        self.assertEqual(axes[0].get_xlim(), axes[1].get_xlim())
        self.assertIn(dtft.name, axes[0].get_legend_handles_labels()[1])
        panel.pin_spectrum()
        reference = panel.reference_spectrum
        self.assertIsNotNone(reference)
        panel.fields['window'].setCurrentIndex(panel.fields['window'].findData('hann'))
        window.calculate_active()
        self.wait_for_calculation(window)
        current = panel.items[0]
        self.assertIs(panel.reference_spectrum, reference)
        np.testing.assert_array_equal(reference.values, dtft.values)
        expected = np.exp(-1j*np.outer(current.axis, np.arange(-3,1)))@(source.values*np.hanning(4))
        np.testing.assert_allclose(current.values, expected, atol=1e-13)
        panel.selector.setCurrentIndex(1)
        self.assertIn(reference.name,panel.view.figure.axes[0].get_legend_handles_labels()[1])
        panel.remove_reference()
        self.assertNotIn(reference.name,panel.view.figure.axes[0].get_legend_handles_labels()[1])
        path = self.path/'dtft.json'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),'JSON')):
            panel.view.export()
        saved = load_json(path)
        np.testing.assert_array_equal(saved.values,panel.items[1].values)
        np.testing.assert_array_equal(saved.axis,panel.items[1].axis)

    def test_fir_comparison_uses_common_length_and_reuses_the_selected_design(self):
        window = self.window()
        route = ROUTES['course_tools','fir']
        window.open_tool(route)
        panel = window.pages[route].panel
        mode = panel.fields['comparison_mode']
        mode.setCurrentIndex(mode.findData('length'))
        panel.fields['common_length'].setText('31')
        panel.fields['amplitude_low'].setText('2')
        panel.fields['dp'].setText('0.15')
        panel.fields['ds'].setText('0.12')
        selector = panel.fields['tolerance_units']
        selector.setCurrentIndex(selector.findData('db'))
        self.assertEqual(panel.fields['ds'].text(),'40')
        panel.fields['ds'].setText('26')
        selector.setCurrentIndex(selector.findData('absolute'))
        self.assertEqual(panel.fields['ds'].text(),'0.12')
        self.assertEqual(panel.fields['dp'].text(),'0.15')
        window.calculate_active()
        self.wait_for_calculation(window,timeout_ms=15000)
        systems = [item for item in panel.items if isinstance(item,Transfer)]
        self.assertGreaterEqual(len(systems),2)
        normalized = np.arange(31)-15
        base = .7*np.sinc(.35*normalized)
        hann = next(item for item in systems if 'hann' in item.name.lower())
        np.testing.assert_allclose(hann.b,base*np.hanning(31),atol=1e-15)
        panel.selector.setCurrentIndex(next(index for index, value in enumerate(panel.items) if value is hann))
        panel.show_all_systems.setChecked(True)
        panel.system_view.setCurrentIndex(3)
        axis = panel.view.figure.axes[0]
        data = next(line for line in axis.lines if line.get_label().startswith(hann.name))
        omega = data.get_xdata()
        np.testing.assert_allclose(data.get_ydata(),abs(np.exp(-1j*np.outer(omega, np.arange(31)))@hann.b),atol=1e-13)
        self.assertIn('|H|', axis.get_ylabel())
        self.assertIn('Transición especificada (entre bordes)',axis.get_legend_handles_labels()[1])
        panel.system_view.setCurrentIndex(2)
        delay = next(line for line in panel.view.figure.axes[0].lines if line.get_label().startswith(hann.name))
        active = np.isfinite(delay.get_ydata())
        self.assertTrue(active.any())
        np.testing.assert_allclose(delay.get_ydata()[active],15.,atol=1e-12)
        analyze = next(action for action in panel.system_actions.analysis.menu().actions()
                       if action.text()=='Respuesta en frecuencia')
        analyze.trigger()
        analysis = window.pages[ROUTES['system_analysis',0]].panel
        self.assertIsNotNone(analysis.input_id)
        np.testing.assert_array_equal(window.project.get(analysis.input_id).b,hann.b)
