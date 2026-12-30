"""Calculation delivery retains the last accepted result across recoverable failures."""
from threading import Event
from unittest.mock import patch

import numpy as np

from signallab_pc.model import Signal
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class CalculationDeliveryContracts(DesktopSessionFixture):
    def test_cic_has_a_valid_rate_and_keeps_the_fir_draft(self):
        window=self.window()
        route=ROUTES['rational_resampling',0]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        panel.up.setText('3')
        panel.down.setText('5')
        panel.phase.setText('4')
        panel.source.set_source(Signal([1,1,1,1],metadata={'sample_rate_hz':8,'time_start_s':.25}))
        panel.implementation.setCurrentIndex(panel.implementation.findData('cic'))
        self.assertEqual((panel.cic_up.text(),panel.cic_down.text()),('1','2'))
        self.assertEqual(panel.cic_phase.text(),'0')
        window.calculate_active()
        self.wait_for_calculation(window)
        result=panel.result.result
        np.testing.assert_allclose(result.values,[1/8,7/8])
        self.assertEqual(result.metadata['sample_rate_hz'],4)
        self.assertEqual(result.metadata['time_start_s'],.25)

        panel.mode.setCurrentIndex(1)
        panel.cic_target.setText('3')
        window.calculate_active()
        self.assertIs(page.workspace.input_issue.field(),panel.cic_target)
        self.assertIn('3/8',page.workspace.input_issue.message.text())
        panel.cic_target.clear()
        window.calculate_active()
        self.wait_for_calculation(window)
        np.testing.assert_allclose(panel.result.result.values,[1/8,7/8])
        panel.mode.setCurrentIndex(0)
        panel.implementation.setCurrentIndex(panel.implementation.findData('offline'))
        self.assertEqual((panel.up.text(),panel.down.text()),('3','5'))

    def test_dac_keeps_its_input_clock_and_recovers_after_an_invalid_code(self):
        window=self.window()
        route=ROUTES['converter',0]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        panel.discrete_source.samples.setText('0.7,1.3')
        panel.mode.setCurrentIndex(panel.mode.findData('dac'))
        self.assertEqual(panel.dac_source.entry_modes.view,1)
        panel.dac_source.samples.setText('0, 1/2, 3')
        panel.dac_source.origin.setText('-2')
        panel.fields['bits'].setText('2')
        panel.fields['rate'].setText('8')
        panel.fields['low'].setText('0')
        panel.fields['high'].setText('4')
        panel.fields['factor'].setText('2')
        window.calculate_active()
        self.wait_for_calculation(window)
        issue=page.workspace.input_issue
        self.assertIn('Código DAC 2',issue.message.text())
        self.assertIn('entre 0 y 3',issue.message.text())
        self.assertEqual(window.project.headers(),[])

        panel.dac_source.samples.setText('0,1,3')
        window.calculate_active()
        self.wait_for_calculation(window)
        values=window.project.get(panel._ids['outputs']['waveform'])
        np.testing.assert_allclose(values.values,[.5,.5,1.5,1.5,3.5])
        self.assertEqual(values.origin,-.25)
        self.assertEqual(values.step,1/16)
        self.assertEqual(values.metadata['amplitude_units'],'V')
        self.assertTrue(issue.isHidden())
        panel.mode.setCurrentIndex(panel.mode.findData('adc'))
        self.assertEqual(panel.discrete_source.samples.text(),'0.7,1.3')

    def test_rational_transform_errors_point_to_the_formula_coordinates_and_roc(self):
        window=self.window()
        route=ROUTES['transform_numeric',0]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        window.calculate_active()
        issue=page.workspace.input_issue
        self.assertIs(issue.field(),panel.formula)
        panel.formula.setText('1/(s+1)')
        panel.real.setText('0, 1, 2')
        panel.imag.setText('0, 1')
        window.calculate_active()
        self.assertIs(issue.field(),panel.imag)
        self.assertIn('3 partes reales',issue.message.text())
        panel.operation.setCurrentIndex(panel.operation.findData('inverse'))
        panel.count.setText('1')
        panel.start.setText('1/2')
        panel.stop.setText('texto de un cálculo anterior')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertTrue(issue.isHidden())
        self.assertEqual(len(window.project.headers('signal')),0)
        self.assertIn('1 / 1',panel.report.toPlainText())

        panel.domain.setCurrentIndex(panel.domain.findData('digital'))
        panel.formula.setText('z/(z-1/2)')
        panel.start.setText('-2')
        panel.stop.setText('2')
        window.calculate_active()
        self.assertIs(issue.field(),panel.region)
        panel.region.setCurrentIndex(1)
        window.calculate_active()
        self.wait_for_calculation(window)
        signal=window.project.get(panel._result_key)
        np.testing.assert_allclose(signal.values,[0,0,1,.5,.25],atol=1e-10)
        self.assertFalse(panel.cas.isHidden())

    def test_cascade_local_model_and_signal_drafts_use_automatic_compatible_clocks(self):
        from signallab_pc.multirate_panel import StageModelDialog,CascadeSourceDialog
        from shiboken6 import isValid
        from signallab_pc.numeric_input import field_name
        diagnostic=self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error'))
        window=self.window();window.show();route=ROUTES['multirate_cascade',0];window.open_tool(route)
        page=window.pages[route];panel=page.panel
        button=panel.rows[0].model_button;name=button.accessibleName();button.setAccessibleName('')
        # A diagnostic without a label must not inspect unrelated Qt page
        # layouts and invalidate the figure navigation actions.
        self.assertEqual(field_name(button),'Este campo')
        self.assertTrue(all(isValid(action) for action in panel.canvas.toolbar._actions.values()))
        button.setAccessibleName(name)
        window.calculate_active();issue=page.workspace.input_issue
        self.assertIs(issue.field(),panel.rows[0].model_button)
        for index,row in enumerate(panel.rows):
            def fill_model(dialog):
                dialog.period.setText('1/10' if index==0 else '1/20')
                if index:
                    dialog.matrices['B'].setText('0');dialog.matrices['C'].setText('0');dialog.matrices['D'].setText('2')
                dialog.confirm();self.assertIsNotNone(dialog.result_model)
                return dialog.result()
            with patch.object(StageModelDialog,'exec',fill_model):row.define_button.click()
            self.assertIsNotNone(row.model)
        self.assertTrue(issue.isHidden())
        self.assertIn('L/M = 2/1',panel.rows[1].clock_hint.text())
        def fill_source(entry):
            inputs = entry.source.guide_controls()
            self.assertNotIn('recent', inputs)
            self.assertTrue(inputs['samples'].toolTip())
            self.assertTrue(inputs['origin'].toolTip())
            entry.source.samples.setText('1,2,3');entry.source.origin.setText('-2')
            entry.confirm();self.assertIsNotNone(entry.result_signal)
            return entry.result()
        with patch.object(CascadeSourceDialog,'exec',fill_source):panel.define_source_button.click()
        self.assertIn(0,panel.sources)
        self.assertEqual(window.project.headers(),[])
        panel.rows[1].up.setText('1');window.calculate_active()
        self.assertIs(issue.field(),panel.rows[1].down);self.assertEqual(window.project.headers(),[])
        panel.rows[1].down.setText('1');window.calculate_active()
        self.assertIs(issue.field(),panel.rows[1].up);self.assertIn('períodos físicos',issue.message.text())
        panel.rows[1].up.clear();panel.rows[1].down.clear();window.calculate_active();self.wait_for_calculation(window)
        self.assertTrue(issue.isHidden())
        output=next(signal for signal,key in (panel.plot_choices.itemData(i) for i in range(panel.plot_choices.count())) if signal.name=='y1 · etapa 2')
        np.testing.assert_allclose(output.values,[0,0,2,2,4]);self.assertEqual(output.metadata['sample_rate_hz'],20)
        self.assertAlmostEqual(output.metadata['time_start_s'],-.2)
        diagnostic.assert_not_called()
        launcher=page.workspace.results.graph_launcher
        self.assertTrue(launcher.isEnabled())
        launcher.open_default();self.app.processEvents()
        self.assertTrue(panel.canvas._signallab_window.isVisible())
        self.assertTrue(panel.canvas.figure.axes[0].lines)

    def test_campaign_uses_the_selected_axis_not_hidden_scalar_or_precision_drafts(self):
        from signallab_pc.library_actions import fill_example
        from signallab_pc.library_catalog import guided_example_records
        window=self.window();route=ROUTES['statistical_experiment','campaign'];window.open_tool(route)
        page=window.pages[route];panel=page.panel
        example=next(value for value in guided_example_records() if value['id']=='monte-carlo-bernoulli-extremos')
        fill_example(panel,example['form']);panel.parameters['p'].setText('2^(');panel.minimum_replicas.setText('999')
        self.assertTrue(panel.parameters['p'].isHidden());self.assertTrue(panel.minimum_replicas.isHidden())
        panel.directory.setText(str(self.path/'axis-campaign'));window.calculate_active();self.wait_for_calculation(window)
        np.testing.assert_allclose(panel.campaign.replicas,[[0,1]]*4)
        accepted=window.project.headers();panel.axis.setCurrentIndex(0);window.calculate_active()
        issue=page.workspace.input_issue;self.assertIs(issue.field(),panel.parameters['p']);self.assertIn('2^(',issue.message.text())
        self.assertEqual(window.project.headers(),accepted)

    def test_sweep_missing_destination_and_invalid_axis_are_contextual_without_writes(self):
        window=self.window();route=ROUTES['communications','sweep'];window.open_tool(route)
        page=window.pages[route];panel=page.panel;fields=panel.fields
        window.calculate_active();issue=page.workspace.input_issue;self.assertIs(issue.field(),fields['directory'])
        folder=self.path/'invalid-sweep';fields['directory'].setText(str(folder));fields['axis'].setCurrentIndex(fields['axis'].findData('symbol_count'));fields['axis_values'].setText('2^(')
        window.calculate_active();self.assertIs(issue.field(),fields['axis_values']);self.assertIn('2^(',issue.message.text())
        self.assertFalse(folder.exists());self.assertEqual(window.project.headers(),[])

    def test_quality_labels_validate_the_active_fields_and_reuse_label_records(self):
        window=self.window();route=ROUTES['communications','measure'];window.open_tool(route)
        page=window.pages[route];panel=page.panel;fields=panel.fields
        fields['order'].setText('3');fields['tx_labels'].setText('0,1,2,3');fields['rx_labels'].setText('0,1,5,3')
        window.calculate_active()
        issue=page.workspace.input_issue
        self.assertIs(issue.field(),fields['order']);self.assertIn('potencia de dos',issue.message.text())
        fields['order'].setText('4');window.calculate_active()
        self.assertIs(issue.field(),fields['rx_labels']);self.assertIn('etiqueta 3',issue.message.text())
        self.assertIn('«5»',issue.message.text());self.assertEqual(window.project.headers(),[])
        fields['rx_labels'].setText('0,1,3,3');window.calculate_active();self.wait_for_calculation(window)
        rows=window.project.headers()
        result=next(row for row in rows if isinstance(value:=window.project.get(row['id']),dict) and 'ber' in value)
        parents=result['parents'];self.assertEqual(len(parents),2)
        self.assertAlmostEqual(window.project.get(result['id'])['ber']['value'],.125)
        for side,key in zip(('tx','rx'),parents,strict=True):
            selector=fields[side+'_record'];selector.refresh();selector.setCurrentIndex(selector.findData(key))
        self.assertTrue(fields['order'].isHidden())
        fields['order'].setText('borrador inactivo')
        window.calculate_active();self.wait_for_calculation(window)
        new=[row for row in window.project.headers() if row['id'] not in {old['id'] for old in rows}]
        self.assertEqual(len(new),1);self.assertEqual(new[0]['parents'],parents)
        self.assertAlmostEqual(window.project.get(new[0]['id'])['ser']['value'],.25)

    def test_kalman_reveals_the_invalid_matrix_inside_the_correct_tabs(self):
        from signallab_pc.library_actions import fill_example
        from signallab_pc.library_catalog import guided_example_records
        window=self.window();window.show()
        route=ROUTES['estimation','kalman'];window.open_tool(route)
        page=window.pages[route];panel=page.panel
        example=next(value for value in guided_example_records() if value['id']=='kalman-estado-constante')
        fill_example(panel,example['form']);panel.matrices['R'].setText('')
        window.calculate_active();self.app.processEvents()
        issue=page.workspace.input_issue
        self.assertIs(issue.field(),panel.matrices['R'])
        self.assertIn('Medición R',issue.message.text())
        self.assertTrue(panel.matrices['R'].isVisible())
        self.assertEqual(window.project.headers(),[])
        panel.matrices['R'].setText('1');window.calculate_active();self.wait_for_calculation(window)
        self.assertTrue(issue.isHidden())
        np.testing.assert_allclose(panel.results[0][1][1].values,[1,4/3],atol=1e-13)

    def test_hilbert_does_not_register_a_failed_input_and_preserves_its_source_after_recovery(self):
        window=self.window();route=ROUTES['dsp_extensions','hilbert'];window.open_tool(route)
        page=window.pages[route];panel=page.panel
        panel.sources[0].set_source(Signal([1j,2]))
        window.calculate_active();self.wait_for_calculation(window)
        self.assertEqual(window.project.headers(),[])
        self.assertIn('real',page.workspace.input_issue.message.text().lower())
        panel.sources[0].set_source(Signal([1,0,-1,0],-2))
        window.calculate_active();self.wait_for_calculation(window)
        self.assertTrue(page.workspace.input_issue.isHidden())
        np.testing.assert_allclose(panel.outputs[1].values,[0,1,0,-1],atol=1e-13)
        parent=panel.sources[0].reference_id
        self.assertIsNotNone(parent)
        headers={row['id']:row for row in window.project.headers()}
        self.assertTrue(all(parent in headers[key]['parents'] for key in panel.output_keys))

    def test_filter_application_rejects_invalid_grid_without_substituting_a_partial_result(self):
        window=self.window();route=ROUTES['frequency_filter',0];window.open_tool(route)
        page=window.pages[route];panel=page.panel
        panel.operation.setCurrentIndex(1);panel.h.expression.setText('1');panel.h.origin.setText('-pi')
        panel.h.count.setText('5');panel.h.step.setText('pi/2');panel.step.setText('borrador no aplicable')
        values=[1,3,-2,4,5];panel.xd.set_source(Signal(values,-3))
        window.calculate_active();self.wait_for_calculation(window)
        self.assertEqual(window.project.headers(),[])
        self.assertIn('frecuencias independientes',page.workspace.input_issue.message.text())
        panel.h.count.setText('9');panel.h.step.setText('pi/4')
        window.calculate_active();self.wait_for_calculation(window)
        self.assertTrue(page.workspace.input_issue.isHidden())
        result=panel.results[-1];np.testing.assert_allclose(result.values,values,atol=2e-14)
        self.assertEqual(result.origin,-3)
        headers={row['id']:row for row in window.project.headers()}
        self.assertEqual(headers[panel.result_keys[3]]['parents'],[panel.result_keys[0],panel.result_keys[2]])
        self.assertEqual(headers[panel.result_keys[-1]]['parents'],[panel.result_keys[3],panel.xd.reference_id])
        self.assertIn('Expresión del registro calculado',panel.report.toPlainText())

    def test_detached_figure_prepares_only_when_requested_and_never_reopens_stale_samples(self):
        window=self.window();window.show()
        route=ROUTES['basic','generate'];window.open_tool(route)
        page=window.pages[route];view=page.basic_result
        graph=page.workspace.results.action_dock.graph
        page.first.set_source(Signal([1,3,-2],-1))
        window.calculate_active();self.wait_for_calculation(window)
        self.assertTrue(graph.isEnabled())
        self.assertTrue(view._plot_pending)
        self.assertEqual(len(view.figure.axes),0)
        self.assertIsNone(getattr(view.canvas,'_signallab_window',None))
        graph.click();self.app.processEvents()
        figure=view.canvas._signallab_window
        self.assertTrue(figure.isVisible());self.assertFalse(view._plot_pending)
        np.testing.assert_array_equal(view.figure.axes[0].containers[0].markerline.get_ydata(),[1,3,-2])
        figure.hide()
        page.first.set_source(Signal([7,9],5))
        window.calculate_active();self.wait_for_calculation(window)
        self.assertTrue(graph.isEnabled());self.assertTrue(view._plot_pending)
        self.assertEqual(len(view.figure.axes),0)
        graph.click();self.app.processEvents()
        self.assertIs(view.canvas._signallab_window,figure)
        markers=view.figure.axes[0].containers[0].markerline
        np.testing.assert_array_equal(markers.get_xdata(),[5,6]);np.testing.assert_array_equal(markers.get_ydata(),[7,9])
        figure.hide();view.clear_result();self.app.processEvents()
        self.assertFalse(graph.isEnabled());self.assertFalse(view._plot_pending)

    def test_interpolation_missing_and_incomplete_cells_recover_with_the_same_table(self):
        window=self.window()
        route=ROUTES['numerical_interpolation',0]
        window.open_tool(route)
        page=window.pages[route];panel=page.panel
        window.calculate_active()
        issue=panel.workspace.input_issue
        self.assertIs(issue.field(),panel.data)
        self.assertIn('Fila 1',issue.message.text())
        self.assertIn('vacío',issue.message.text())
        self.assertEqual(window.project.headers(),[])
        self.warning.assert_not_called()
        panel.data.setText('0, 1; 2, 2^(')
        self.assertTrue(issue.isHidden())
        window.calculate_active()
        self.assertIs(issue.field(),panel.data)
        self.assertIn('Fila 2',issue.message.text())
        self.assertIn('2^(',issue.message.text())
        self.assertEqual(window.project.headers(),[])
        panel.data.setText('0, 1; 2, 5')
        panel.method.setCurrentIndex(panel.method.findData('linear'))
        panel.count.setText('3')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertTrue(issue.isHidden())
        self.assertTrue(panel.cas.isEnabled())
        self.assertIsNotNone(panel.result_key)
        self.assertEqual(len(window.project.headers()),1)
        from signallab_pc.symbolic import parse
        formula=parse(panel.model.formula())
        x,=formula.free_symbols
        self.assertEqual([complex(formula.subs(x,value)) for value in (0,1,2)],[1,3,5])

    def test_scalar_drafts_do_not_mark_fields_and_the_completed_shift_exports_its_formula(self):
        from signallab_pc.engine import evaluate_expression

        window=self.window();route=ROUTES['basic','shift'];window.open_tool(route)
        page=window.pages[route];panel=page.panel
        source=Signal([2,3,-1],-2)
        panel.source.set_source(source)
        panel.delay.setText('2^(')
        self.assertFalse(panel.delay.property('inputError'))
        window.calculate_active()
        issue=page.workspace.input_issue
        self.assertIs(issue.field(),panel.delay)
        self.assertIn('Desplazamiento',issue.message.text())
        self.assertIn('2^(',issue.message.text())
        self.assertIn('paréntesis',issue.message.text())
        self.assertNotIn('sin parte decimal',issue.message.text())
        self.assertEqual(window.project.headers(),[])
        panel.delay.setText('2^2')
        window.calculate_active();self.wait_for_calculation(window)
        self.assertTrue(issue.isHidden())
        result=panel.output.result
        self.assertEqual(result.origin,2)
        np.testing.assert_array_equal(result.values,[2,3,-1])
        key=panel.output.expression_key
        self.assertIsNotNone(key)
        formula=window.project.get(key)['result']['result']
        np.testing.assert_array_equal(evaluate_expression(formula,np.arange(0,7)),[0,0,2,3,-1,0,0])

    def test_affine_form_marks_the_active_parameter_and_names_the_nested_fields(self):
        window=self.window();route=ROUTES['time_transform',0];window.open_tool(route)
        page=window.pages[route];panel=page.panel
        panel.source.set_source(Signal([1,2,3],0,.5,'s','x','continuous'))
        panel.amplitude.setText('1+(')
        self.assertFalse(panel.amplitude.property('inputError'))
        window.calculate_active()
        issue=page.workspace.input_issue
        self.assertIs(issue.field(),panel.amplitude)
        self.assertIn('Factor de amplitud A',issue.message.text())
        panel.amplitude.setText('1+i')
        panel.scale.setText('0')
        window.calculate_active()
        self.assertIs(issue.field(),panel.scale)
        self.assertIn('Escala temporal a',issue.message.text())
        panel.scale.setText('-2')
        panel.delay.setText('1/2')
        window.calculate_active();self.wait_for_calculation(window)
        result=panel.output.result
        self.assertEqual(result.origin,0)
        self.assertEqual(result.step,.25)
        np.testing.assert_array_equal(result.values,[3+3j,2+2j,1+1j])
        self.assertTrue(issue.isHidden())

    def test_periodic_transform_reuses_the_global_formula_not_a_zero_extended_record(self):
        from signallab_pc.engine import evaluate_expression
        from signallab_pc.finite_formula import stored
        from signallab_pc.result_summary import signal_summary

        window=self.window();route=ROUTES['basic','scale'];window.open_tool(route)
        panel=window.pages[route].panel
        expression='cos(pi*n/2)'
        source=Signal([1,0,-1,0],expression=expression,metadata={'periodic_definition':expression})
        panel.source.set_source(source)
        panel.amplitude.setText('2');panel.offset.setText('1/2')
        window.calculate_active();self.wait_for_calculation(window)
        result=panel.output.result
        self.assertIsNone(stored(result))
        key=panel.output.expression_key
        payload=window.project.get(key)['result']
        self.assertEqual(payload['result'],result.full_definition)
        indices=np.arange(-7,11)
        np.testing.assert_allclose(evaluate_expression(payload['result'],indices),2*np.cos(np.pi*indices/2)+.5,atol=1e-13)
        self.assertEqual(signal_summary(result).sections[0].title,'Definición de la señal transformada')

    def test_scalar_validation_does_not_reclassify_resource_exhaustion(self):
        from PySide6.QtWidgets import QLineEdit
        from signallab_pc.numeric_input import integer_field,real_field
        field=QLineEdit('3')
        for reader,field_reader in [('real_value',real_field),('integer_value',integer_field)]:
            for error in (MemoryError('presupuesto agotado'),TimeoutError('plazo agotado')):
                with patch('signallab_pc.numeric_input.'+reader,side_effect=error):
                    with self.assertRaisesRegex(type(error),'agotado'):field_reader(field)
                self.assertFalse(field.property('inputError'))
        field.deleteLater()

    def test_sampling_and_nyquist_validate_the_same_physical_rate_and_recover(self):
        window=self.window()
        for key in (('sampling',0),('sampling',1)):
            route=ROUTES[key]
            window.open_tool(route)
            page=window.pages[route]
            panel=page.panel
            accepted=window.project.headers()
            panel.rate.setText('-8')
            window.calculate_active()
            self.assertIs(page.workspace.input_issue.field(),panel.rate)
            self.assertEqual(window.project.headers(),accepted)
            panel.rate.setText('2^3')
            if key[1]==0:
                panel.expression.setText('1+2*t')
                panel.start.setText('-1/4')
                panel.count.setText('5')
            else:
                panel.frequency.setText('2*pi*6')
            window.calculate_active()
            self.wait_for_calculation(window)
            self.assertTrue(page.workspace.input_issue.isHidden())
            value=window.project.get(page.output.result_ids[0])
            if key[1]==0:
                np.testing.assert_array_equal(value.values,[.5,.75,1,1.25,1.5])
                self.assertEqual(value.metadata['sample_rate_hz'],8)
                self.assertEqual(value.metadata['time_start_s'],-.25)
            else:
                self.assertAlmostEqual(value['signed_alias_hz'],-2)
                self.assertAlmostEqual(value['digital_alias_rad_sample'],-np.pi/2)
                self.assertFalse(value['strict_nyquist'])
                self.assertTrue(page.result_tabs.isTabVisible(0))
                self.assertTrue(page.result_tabs.isTabVisible(1))

    def test_decimation_phase_is_optional_and_ignored_when_interpolating(self):
        window=self.window()
        route=ROUTES['sampling',2]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        signal=Signal([2,7,0,4],-2,metadata={'sample_rate_hz':8,'time_start_s':-.25})
        page.context.source.set_source(signal)
        panel.factor.setText('2')
        self.assertFalse(panel.advanced.button.isChecked())
        panel.phase.setText('2')
        window.calculate_active()
        self.assertIs(page.workspace.input_issue.field(),panel.phase)
        self.assertTrue(panel.advanced.button.isChecked())
        self.assertEqual(window.project.headers(),[])
        panel.phase.setText('1')
        window.calculate_active()
        self.wait_for_calculation(window)
        value=page.output.result
        np.testing.assert_array_equal(value.values,[7,4])
        self.assertEqual(value.origin,0)
        self.assertEqual(value.metadata['sample_rate_hz'],4)
        self.assertEqual(value.metadata['time_start_s'],-.125)
        self.assertIn('M*m',value.metadata['procedure'][0]['after'])
        panel.rate_method.setCurrentIndex(2)
        self.assertTrue(panel.advanced.button.isHidden())
        self.assertEqual(panel.phase.text(),'1')
        window.calculate_active()
        self.wait_for_calculation(window)
        value=page.output.result
        np.testing.assert_array_equal(value.values,[2,4.5,7,3.5,0,2,4])
        self.assertEqual(value.origin,-4)
        self.assertEqual(value.metadata['sample_rate_hz'],16)
        self.assertEqual(value.metadata['time_start_s'],-.25)

    def test_quantizer_keeps_both_outputs_on_their_clock_and_reveals_invalid_snr_rows(self):
        window=self.window()
        route=ROUTES['sampling',4]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        source=Signal([-2,.25,.75,2],-3,
                      metadata={'sample_rate_hz':8,'time_start_s':.125,
                                'amplitude_units':'V','calculated_formula':{'source':'n'}})
        page.context.source.set_source(source)
        panel.bits.setText('2')
        panel.low.setText('-1.5')
        panel.high.setText('1.5')
        window.calculate_active()
        self.wait_for_calculation(window)
        quantized,residual=page.output.result
        np.testing.assert_array_equal(quantized.values,[-1.5,.5,.5,1.5])
        np.testing.assert_array_equal(residual.values,[.5,.25,-.25,-.5])
        for value,key in zip((quantized,residual),page.output.result_ids,strict=True):
            self.assertEqual(window.project.get(key).name,value.name)
            self.assertEqual(value.origin,-3)
            self.assertEqual(value.metadata['sample_rate_hz'],8)
            self.assertEqual(value.metadata['time_start_s'],.125)
            self.assertEqual(value.metadata['amplitude_units'],'V')
            self.assertNotIn('calculated_formula',value.metadata)
        self.assertIs(page.context.result,quantized)
        self.assertEqual(quantized.metadata['snr_rows_inclusive'],[0,3])
        self.assertAlmostEqual(quantized.metadata['snr_db'],10*np.log10(8.625/.625))
        page.output.prepare_cas()
        self.assertEqual([action.text() for action in page.output.cas_menu.actions()],
                         [quantized.name,residual.name])
        accepted=window.project.headers()
        self.assertFalse(panel.advanced.button.isChecked())
        panel.last.setText('4')
        window.calculate_active()
        self.assertTrue(panel.advanced.button.isChecked())
        self.assertIs(page.workspace.input_issue.field(),panel.last)
        self.assertEqual(window.project.headers(),accepted)
        self.assertIs(page.output.result[0],quantized)
        panel.last.setText('1')
        panel.quant_method.setCurrentIndex(1)
        window.calculate_active()
        self.wait_for_calculation(window)
        quantized,residual=page.output.result
        np.testing.assert_array_equal(quantized.values,[-1.5,-.5,.5,1.5])
        self.assertEqual(quantized.metadata['method'],'floor')
        self.assertEqual(quantized.metadata['snr_rows_inclusive'],[0,1])
        self.assertAlmostEqual(quantized.metadata['snr_db'],10*np.log10(4.0625/.8125))

    def test_late_input_error_does_not_switch_tools_or_replace_the_accepted_result(self):
        window=self.window()
        route=ROUTES['basic','dft']
        another_route=ROUTES['basic','generate']
        window.open_tool(route)
        page=window.pages[route]
        page.dft_phase_reference.setCurrentIndex(page.dft_phase_reference.findData('sample_indices'))
        first=Signal([3,2],-1)
        page.first.set_source(first)
        window.calculate_active()
        self.wait_for_calculation(window)
        old=page.basic_result.result
        old_records=window.project.headers()
        self.assertIsNotNone(old)
        page.first.set_source(Signal([7,-3j,2],-5))
        started,release=Event(),Event()

        def rejected(*_args,**_kwargs):
            started.set()
            if not release.wait(10):
                raise TimeoutError('Timed out waiting for the alternate surface.')
            raise ValueError('El cálculo de prueba no pudo leer el registro.')

        with patch('signallab_pc.operations.dft',side_effect=rejected):
            window.calculate_active()
            try:
                self.assertTrue(started.wait(4))
                window.open_tool(another_route)
                concurrent=window.pages[another_route]
                concurrent.first.expression.setText('5*n')
                window.calculate_active()
                self.info.assert_called_once()
            finally:
                release.set()
            self.wait_for_calculation(window,timeout_ms=12000)
        self.assertEqual(window.current_operation,another_route)
        self.assertEqual(window.project.headers(),old_records)
        self.assertIs(page.basic_result.result,old)
        self.assertIn('no pudo leer',page.workspace.input_issue.message.text())
        window.open_tool(route)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertIsNot(page.basic_result.result,old)
        self.assertTrue(page.workspace.input_issue.isHidden())
        value=page.basic_result.result
        k=np.arange(-1,2)
        expected=np.exp(-2j*np.pi*np.outer(k,[-5,-4,-3])/3)@np.array([7,-3j,2])
        np.testing.assert_allclose(value.values,expected,atol=1e-13)

    def test_incompatible_input_clocks_leave_no_records_and_recovery_links_sources(self):
        window=self.window()
        route=ROUTES['signal_product',0]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        panel.first.set_source(Signal([2,3,5],-1,metadata={'sample_rate_hz':8}))
        panel.second.set_source(Signal([7,11],0,metadata={'sample_rate_hz':4}))
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(window.project.headers(),[])
        self.assertFalse(page.workspace.input_issue.isHidden())

        panel.second.set_source(Signal([7,11],0,metadata={'sample_rate_hz':8}))
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertTrue(page.workspace.input_issue.isHidden())
        self.assertEqual(panel.result.origin,-1)
        self.assertEqual(panel.result.metadata['sample_rate_hz'],8)
        np.testing.assert_array_equal(panel.result.values,[0,21,55])
        result_id=panel.output.result_ids[0]
        header=next(row for row in window.project.headers() if row['id']==result_id)
        self.assertCountEqual(header['parents'],[panel.first.reference_id,panel.second.reference_id])

    def test_cancelled_product_discards_the_draft_even_if_the_worker_finishes(self):
        from signallab_pc.windowing import multiply_signals

        window=self.window()
        route=ROUTES['signal_product',0]
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.first.set_source(Signal([2,3],-1))
        panel.second.set_source(Signal([7,11],0))
        started,release=Event(),Event()

        def compute(first,second):
            started.set()
            if not release.wait(10):
                raise TimeoutError('Timed out waiting for cancellation.')
            return multiply_signals(first,second)

        with patch('signallab_pc.signal_combination_panel.multiply_signals',side_effect=compute):
            window.calculate_active()
            try:
                self.assertTrue(started.wait(4))
                window.cancel_button.click()
            finally:
                release.set()
            self.wait_for_calculation(window)
        self.assertIsNone(panel.result)
        self.assertEqual(window.project.headers(),[])
        self.assertIn('cancelado',window.statusBar().currentMessage().lower())

    def test_psd_validation_registers_only_the_recovered_input_and_power(self):
        window=self.window()
        route=ROUTES['fourier',7]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        field=page.context.source
        field.set_source(Signal([2,-2,2,-2],metadata={'sample_rate_hz':8}))
        panel.estimator.setCurrentIndex(0)
        panel.window.setCurrentIndex(0)
        panel.segment.setText('5')
        window.calculate_active()
        self.assertFalse(window._workers)
        self.assertEqual(window.project.headers(),[])
        self.assertIsNone(field.reference_id)

        panel.segment.setText('4')
        panel.overlap.setText('0')
        window.calculate_active()
        self.wait_for_calculation(window)
        result = panel.result
        self.assertEqual(result.units,'Hz')
        self.assertAlmostEqual(float(result.values.real.sum()*result.step),4.)
        output_id=window.published_value_id(result)
        rows={row['id']:row for row in window.project.headers()}
        self.assertEqual(rows[output_id]['parents'],[field.reference_id])

    def test_restoring_inherited_resampling_clock_keeps_the_source_as_a_draft(self):
        window=self.window()
        route=ROUTES['rational_resampling',0]
        window.open_tool(route)
        panel=window.pages[route].panel
        source=Signal([1,-2,3],-1,metadata={'sample_rate_hz':8,'time_start_s':.125})
        panel.source.set_source(source)
        panel.override.setChecked(True)
        panel.rate.setText('12')
        panel.start.setText('-2')
        panel.read_clock()
        self.assertFalse(panel.override.isChecked())
        self.assertEqual(float(panel.rate.text()),8.)
        self.assertEqual(float(panel.start.text()),.125)
        self.assertEqual(window.project.headers(),[])

        panel.up.setText('1')
        panel.down.setText('1')
        window.calculate_active()
        self.wait_for_calculation(window)
        result=panel.result.result
        self.assertEqual(result.metadata['sample_rate_hz'],8.)
        self.assertEqual(result.metadata['time_start_s'],.125)
        np.testing.assert_array_equal(result.values,source.values)
        output_id=panel.result.result_ids[0]
        rows={row['id']:row for row in window.project.headers()}
        self.assertEqual(rows[output_id]['parents'],[panel.source.reference_id,panel.filter_actions.key])
        self.assertEqual(rows[panel.filter_actions.key]['parents'],[panel.source.reference_id])
        np.testing.assert_allclose(panel.filter_actions.system.response([0,.5,1]),1)
