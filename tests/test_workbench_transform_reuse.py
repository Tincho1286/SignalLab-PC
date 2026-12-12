"""Verified finite inverses and ROC-sensitive transform reuse in the workbench."""
from types import SimpleNamespace

import numpy as np
from PySide6.QtWidgets import QMessageBox
import sympy as sp

from signallab_pc.cas_engine import restore
from signallab_pc.cas_panel import CAS_ROUTE
from signallab_pc.model import Signal
from signallab_pc.symbolic import N, Z, parse
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class TransformReuseContracts(DesktopSessionFixture):
    def test_periodic_series_cas_archive_and_flow_keep_the_scientific_record(self):
        from signallab_pc import session
        from signallab_pc.cas_transfer import send_to_cas
        from signallab_pc.filters import Transfer
        from signallab_pc.session_desktop import capture
        from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, workflow_definition

        window = self.window()
        definition = 'Repeat(2*n+1,n,3,-1)'
        preview = Signal([1, 3], -3, units='índice', expression=definition,
                         metadata={'periodic_definition': definition, 'sample_rate_hz': 8.,
                                   'time_start_s': .125, 'amplitude_units': 'V'})
        preview_id = window.publish(preview, operation='Vista parcial de un período')
        route = ROUTES['fourier', 5]
        window.send_signal(preview, preview_id, route)
        page = window.pages[route]
        page.panel.series_method.setCurrentIndex(1)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        coefficients = page.panel.result
        self.assertEqual(coefficients.metadata['input_clock']['sample_rate_hz'], 8.)
        self.assertEqual(coefficients.metadata['input_clock']['time_start_s'], .125)
        self.assertEqual(page.context.source.loaded_reference_id, preview_id)

        parents = {row['id']: row['parents'] for row in window.project.headers()}
        spectrum_id = page.context.output.result_ids[0]
        period_id, = parents[spectrum_id]
        self.assertEqual(parents[period_id], [preview_id])
        self.assertEqual(window.project.get(period_id).full_definition, definition)
        np.testing.assert_array_equal(window.project.get(period_id).values, [1, 3, -1])
        expected = [sum(x*np.exp(-2j*np.pi*k*n/3) for n, x in zip(range(-3, 0), [1, 3, -1]))/3
                    for k in range(3)]
        np.testing.assert_allclose(coefficients.values, expected, atol=1e-14)

        send_to_cas(window, spectrum_id)
        self.wait_for_calculation(window)
        worksheet = window.pages[CAS_ROUTE]
        worksheet.evaluate_source('idfs(ans)')
        self.wait_for_calculation(window)
        inverse_id = worksheet.selected_entry()['result_id']
        worksheet.send_result('dft_samples')
        self.wait_for_calculation(window)
        field = window.pages[ROUTES['basic', 'dft']].first
        recovered_id = field.loaded_reference_id
        recovered = window.project.get(recovered_id)
        self.assertEqual(window.project.headers()[-1]['parents'], [inverse_id])
        self.assertEqual((recovered.origin, recovered.units), (-3, 'índice'))
        for name in ('sample_rate_hz', 'time_start_s', 'amplitude_units'):
            self.assertEqual(recovered.metadata[name], preview.metadata[name])
        np.testing.assert_allclose(recovered.values, [1, 3, -1], atol=1e-14)

        system = window.publish(Transfer([.5, .5], [1], sample_period_s=1/8))
        path = self.path/'serie-y-flujo.slproj'
        session.save(path, window.project, capture(window))
        reopened = self.window()
        self.assertTrue(reopened.sessions.open_path(path))
        project = reopened.project
        self.assertEqual(reopened.pages[ROUTES['basic', 'dft']].first.loaded_reference_id, recovered_id)
        self.assertEqual(reopened.pages[CAS_ROUTE].selected_entry()['result_id'], inverse_id)
        document = WorkflowDefinition(dict(schema=1, title='Filtrar un período recuperado en CAS',
            inputs=['x', 'fir'], steps=[
                dict(id='filtered', operation='apply_fir', inputs=['x', 'fir'], parameters={}),
                dict(id='power', operation='measure', inputs=['filtered'], parameters={}),
            ], outputs=['filtered', 'power']))
        run = run_workflow(project, document, {'x': recovered_id, 'fir': system})
        result = project.get(run.outputs['filtered'])
        np.testing.assert_allclose(result.values, [.5, 2, 1], atol=1e-14)
        self.assertEqual((result.origin, result.units), (-3, 'índice'))
        for name in ('sample_rate_hz', 'time_start_s', 'amplitude_units'):
            self.assertEqual(result.metadata[name], preview.metadata[name])
        self.assertAlmostEqual(project.get(run.outputs['power'])['energy'], 5.25)
        self.assertEqual(workflow_definition(project, run.result_id)[1], {'x': recovered_id, 'fir': system})

    def test_fresh_algebraic_transforms_preserve_negative_time_and_index(self):
        from signallab_pc.symbolic import S,W,execute
        window=self.window()
        for route,source,expected in (
            (('transform_lab','laplace'),'Dirac(t+2)',sp.exp(2*S)),
            (('transform_lab','z'),'Impulse(n+2)',Z**2),
            (('dtft_symbolic',0),'Impulse(n+2)',sp.exp(2*sp.I*W)),
            (('fourier_symbolic',0),'Dirac(t+2)',sp.exp(2*sp.I*W)),
        ):
            with self.subTest(route=route):
                window.open_tool(ROUTES[route])
                panel=window.pages[ROUTES[route]].panel
                if route[1]=='laplace':
                    self.assertEqual(panel.interpretation.currentIndex(),1)
                    initial=execute(dict(operation='laplace',expression=panel.expression.text(),interpretation='bilateral'))
                    self.assertEqual(sp.simplify(restore(initial['cas_encoded'])-1/(S+1)),0)
                elif route[0] in ('transform_lab','dtft_symbolic'):
                    self.assertEqual((panel.lower.text(),panel.upper.text()),('-oo','oo'))
                    if route[1]=='z':
                        initial=execute(dict(operation='z_expression',expression=panel.expression.text(),lower='-oo',upper='oo'))
                        self.assertEqual(sp.simplify(restore(initial['cas_encoded'])-Z/(Z-sp.S.Half)),0)
                        self.assertEqual(initial['inverse_roc_spec'],{'mode':'right'})
                panel.expression.setText(source)
                window.calculate_active();self.wait_for_calculation(window)
                result=panel.last if route[0]=='transform_lab' else panel.last[1]
                self.assertTrue(result['evaluated'])
                value=restore(result['cas_encoded']) if 'cas_encoded' in result else parse(result['result'])
                self.assertEqual(sp.simplify(value-expected),0)
                if route[1]=='z':
                    panel.lower.setText('0')
                    window.calculate_active();self.wait_for_calculation(window)
                    self.assertEqual(parse(panel.last['result']),0)
                elif route[1]=='laplace':
                    panel.interpretation.setCurrentIndex(0)
                    window.calculate_active();self.wait_for_calculation(window)
                    self.assertEqual(parse(panel.last['result']),0)

    def test_global_measures_and_bilateral_products_are_initial_workflows(self):
        from signallab_pc.tool_catalog import BY_KEY
        from signallab_pc.symbolic import T,TAU
        window=self.window()
        entry=BY_KEY['expression_measures','interval']
        window.open_workflow(entry)
        self.assertEqual(window.current_operation,ROUTES['expression_measures','global'])
        panel=window.pages[window.current_operation].panel
        self.assertEqual((panel.request()['lower'],panel.request()['upper']),('-oo','oo'))
        window.calculate_active();self.wait_for_calculation(window)
        record=window.project.get(window.project.headers('calculation')[-1]['id'])
        self.assertEqual(record['result']['energy']['exact'],'1')
        self.assertEqual(record['request']['mode'],'global')
        window.open_tool(ROUTES['expression_measures','interval'])
        panel=window.pages[window.current_operation].panel
        self.assertEqual((panel.lower.text(),panel.upper.text()),('-5','5'))
        for route in (('convolution_algebra',0),('correlation_algebra',0)):
            with self.subTest(route=route):
                window.open_tool(ROUTES[route]);panel=window.pages[window.current_operation].panel
                self.assertEqual(panel.support.currentIndex(),1)
                if route[0]=='convolution_algebra':
                    panel.left.setText('2*Dirac(t+2)');panel.right.setText('3*Dirac(t+1)')
                else:
                    self.assertEqual(panel.model.currentIndex(),2)
                    self.assertTrue(panel.period.isHidden())
                    panel.left.setText('Step(t+2)-Step(t+1)')
                    panel.right.setText('Step(t)-Step(t-1)')
                window.calculate_active();self.wait_for_calculation(window,timeout_ms=20000)
                record=window.project.get(panel.result.expression_key)
                self.assertFalse(record['request']['causal'])
                self.assertTrue(record['result']['evaluated'])
                expression=restore(record['result']['cas_encoded'])
                if route[0]=='convolution_algebra':
                    self.assertEqual(sp.simplify(expression-6*sp.DiracDelta(T+3)),0)
                else:
                    self.assertIsNone(record['result']['period'])
                    # Both intervals have width one. For tau=-2 they overlap
                    # fully; at either end of the overlap the integral is zero.
                    for lag,expected in ((-3,0),(-2,1),(-1,0),(0,0)):
                        self.assertEqual(sp.simplify(expression.subs(TAU,lag)),expected)
                    panel.model.setCurrentIndex(1)
                    self.assertFalse(panel.period.isHidden())
                    panel.left.setText('cos(2*pi*t)');panel.right.setText('cos(2*pi*t)')
                    window.calculate_active();self.wait_for_calculation(window,timeout_ms=20000)
                    record=window.project.get(panel.result.expression_key)
                    self.assertEqual(record['result']['period'],'1')
                    self.assertEqual(sp.simplify(restore(record['result']['cas_encoded']).subs(TAU,0)),sp.S.Half)

    def test_algebraic_correlation_displays_its_exact_formula_and_plot(self):
        window = self.window()
        window.show()
        route = ROUTES['correlation_algebra', 0]
        window.open_tool(route)
        panel = window.pages[route].panel
        panel.model.setCurrentIndex(2)
        pulse = 'Step(t)-Step(t-1)'
        panel.left.setText(pulse)
        panel.right.setText(pulse)
        window.calculate_active()
        self.wait_for_calculation(window, timeout_ms=20000)

        view = panel.result
        plotted = view.result
        self.assertIsInstance(plotted, Signal)
        self.assertLess(plotted.axis[0], -1)
        self.assertGreater(plotted.axis[-1], 1)
        np.testing.assert_allclose(plotted.values, np.maximum(0, 1-abs(plotted.axis)), atol=1e-12)
        self.assertTrue(view._plot_pending)
        self.assertEqual(len(view.figure.axes),0)
        graph = window.desktop_keys.workspace().results.action_dock.graph
        self.assertTrue(graph.isEnabled())
        graph.click()
        self.assertEqual(view.figure.axes[-1].get_xlabel(), 'Retardo τ (s)')
        self.assertTrue(view.canvas._signallab_has_plot_result)
        self.assertTrue(view.canvas._signallab_window.isVisible())
        view.canvas._signallab_window.close()
        graph_key = window.published_signal_id(plotted)
        self.assertIsNotNone(graph_key)
        formula = window.project.get(view.expression_key)['result']
        self.assertEqual(formula['output_variable'], 'tau')
        self.assertIn('Max(', formula['result'])
        self.assertIn(formula['display_result'], view.text.toPlainText())
        self.assertNotIn('Max(', view.text.toPlainText())
        self.assertNotIn('Min(', view.text.toPlainText())
        self.assertIn('R(tau) = Integral(x(v)*conjugate(y(v-tau)),(v,-oo,oo))', view.development.toPlainText())
        self.assertNotIn('Definición integral', view.development.document().toPlainText())
        view.views.setCurrentIndex(view.development_index)
        self.app.processEvents()
        self.assertIn('Definición integral', view.development.document().toPlainText())
        self.assertTrue(view.cas_button.isEnabled())
        self.assertTrue(view.send.isEnabled())

    def test_manual_plot_interval_keeps_the_equation_and_reveals_an_incomplete_bound(self):
        window = self.window()
        window.show()
        route = ROUTES['convolution_algebra', 0]
        window.open_tool(route)
        page = window.pages[route]
        panel = page.panel
        self.assertFalse(panel.plot_options.button.isChecked())
        panel.plot_options.button.setChecked(True)
        panel.plot_start.setText('1/2')
        panel.plot_options.button.setChecked(False)
        window.calculate_active()
        self.assertFalse(window._workers)
        self.assertIs(page.workspace.input_issue.field(), panel.plot_stop)
        self.assertTrue(panel.plot_options.button.isChecked())
        self.assertEqual(panel.plot_start.text(), '1/2')
        panel.plot_stop.setText('2')
        self.assertFalse(panel.plot_stop.property('inputError'))
        window.calculate_active()
        self.wait_for_calculation(window, timeout_ms=20000)
        signal = panel.result.result
        self.assertAlmostEqual(signal.axis[0], 0.5)
        self.assertAlmostEqual(signal.axis[-1], 2)
        np.testing.assert_allclose(signal.values, np.exp(-signal.axis)-np.exp(-2*signal.axis), atol=1e-12)

    def test_loading_library_transform_examples_replaces_stale_input_mode_and_bounds(self):
        from signallab_pc.library_catalog import example_records

        window=self.window()
        route=ROUTES['transform_lab','z']
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.use_finite_input()
        panel.source.entry_modes.select(1)
        panel.source.samples.setText('99,8')
        panel.lower.setText('4')
        panel.upper.setText('7')
        library={example['id']:example for example in example_records()}
        direct=library['z-impulso-desplazado']
        self.question.return_value=QMessageBox.StandardButton.No
        window.open_library_example(direct)
        self.assertEqual(panel.lower.text(),'4')
        self.question.return_value=QMessageBox.StandardButton.Yes
        window.open_library_example(direct)
        self.assertEqual(panel.direct_input.currentIndex(),0)
        self.assertEqual(panel.lower.text(),str(direct['request']['lower']))
        self.assertEqual(panel.upper.text(),str(direct['request']['upper']))
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(sp.cancel(parse(panel.last['result'])-Z**-3),0)
        panel.sample_scope.setCurrentIndex(1)
        panel.start.setText('100')
        panel.count.setText('1')
        inverse=library['z-anticausal']
        window.open_library_example(inverse)
        self.assertEqual(panel.roc.currentIndex(),1)
        self.assertEqual(panel.start.text(),str(inverse['request'].get('start',-16)))
        self.assertEqual(panel.count.text(),str(inverse['request'].get('count',65)))
        window.calculate_active()
        self.wait_for_calculation(window)
        exact=restore(panel.last['cas_encoded'])
        for index in range(-3,3):
            expected=-sp.Integer(2)**index if index<0 else 0
            self.assertEqual(sp.simplify(exact.subs(N,index)),expected)

    def test_finite_z_roundtrip_keeps_origin_and_both_cas_destinations(self):
        window=self.window()
        route=ROUTES['transform_lab','z']
        x=Signal([3,2+1j,4],-2,name='Secuencia original')
        source=window.publish(x,operation='Entrada')
        window.send_signal(x,source,route)
        panel=window.pages[route].panel
        window.calculate_active()
        self.wait_for_calculation(window)
        direct=panel.records[panel.record_key()]
        expected=3*Z**2+(2+sp.I)*Z+4
        self.assertEqual(sp.cancel(parse(direct[1]['result'])-expected),0)
        self.assertEqual(window.project.headers()[-1]['parents'],[source])
        panel.prepare_reuse()
        next(action for action in panel.reuse_button.menu().actions() if action.text()=='Z inversa').trigger()
        self.assertEqual(panel.mode.currentIndex(),1)
        self.assertEqual(panel.sample_scope.currentIndex(),1)
        window.calculate_active()
        self.wait_for_calculation(window)
        inverse=panel.records[panel.record_key()]
        saved=panel.output.result_ids[0]
        samples=window.project.get(saved)
        np.testing.assert_array_equal(samples.axis,[-2,-1,0])
        np.testing.assert_array_equal(samples.values,x.values)
        provenance={record['id']:record['parents'] for record in window.project.headers()}
        self.assertEqual(provenance[saved],[inverse[2]])
        self.assertEqual(provenance[inverse[2]],[direct[2]])
        panel.prepare_cas()
        self.assertEqual([action.text() for action in panel.cas_menu.actions()],
                         ['Fórmula de la secuencia','Muestras de la inversa'])
        panel.cas_menu.actions()[1].trigger()
        self.wait_for_calculation(window)
        worksheet=window.pages[CAS_ROUTE]
        matrix=restore(worksheet.state['results']['1'])
        self.assertIsInstance(matrix,sp.MatrixBase)
        self.assertEqual(list(matrix[:,0]),[-2,-1,0])
        np.testing.assert_array_equal([complex(value) for value in matrix[:,1]],x.values)
        self.assertEqual(window.project.headers()[-1]['parents'],[saved])

    def test_explorer_rejects_a_pole_and_applies_a_bilateral_region_to_inverse_and_analysis(self):
        window=self.window()
        route=ROUTES['transform_lab','z']
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.mode.setCurrentIndex(1)
        panel.expression.setText('z/((z-1/2)*(z-2))')
        panel.roc.setCurrentIndex(-1)
        panel.start.setText('-2')
        panel.count.setText('5')
        panel.roc_button.click()
        self.wait_for_calculation(window)
        picker=panel.roc_picker
        self.assertIsNotNone(picker)
        axis=picker.figure.axes[0]
        picker.clicked(SimpleNamespace(inaxes=axis,xdata=2.,ydata=0.,button=1))
        self.assertEqual(picker.choice.currentIndex(),-1)
        self.assertIn('borde',picker.status.text())
        picker.clicked(SimpleNamespace(inaxes=axis,xdata=1.,ydata=0.,button=1))
        self.assertEqual(picker.choice.currentIndex(),1)
        picker.calculate_button.click()
        self.wait_for_calculation(window)
        self.assertEqual(panel.roc.currentIndex(),2)
        exact=restore(panel.records[panel.record_key()][1]['cas_encoded'])
        for n,expected in zip(range(-2,3),[-sp.Rational(1,6),-sp.Rational(1,3),
                                         -sp.Rational(2,3),-sp.Rational(1,3),-sp.Rational(1,6)]):
            self.assertEqual(sp.simplify(exact.subs(N,n)),expected)
        panel.input_reuse_button.menu().actions()[0].trigger()
        analysis=window.pages[ROUTES['system_analysis',0]].panel
        self.assertEqual(analysis.roc_choice.currentIndex(),2)
        analysis.count.setText('17')
        window.calculate_active()
        self.wait_for_calculation(window, timeout_ms=15000)
        data=analysis.frequency_data
        self.assertIsNotNone(data)
        z=np.exp(1j*data.omega)
        np.testing.assert_allclose(data.response,z/((z-.5)*(z-2)),atol=1e-13)
