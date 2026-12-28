"""Draft copies and Fourier results through the real variant selector."""
import math

import numpy as np
import sympy as sp
from scipy.integrate import quad

from signallab_pc.cas_engine import restore
from signallab_pc.model import Signal
from signallab_pc.result_expressions import ExpressionResult, send_expression
from signallab_pc.symbolic import N, W, parse
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class FourierVariantContracts(DesktopSessionFixture):
    def test_series_defaults_and_manual_override_for_both_methods(self):
        window=self.window()
        for route,formula,expected_period,expected in (
            (('fourier',4),'cos(4*pi*t)',.5,[.5,0,.5]),
            (('fourier',5),'cos(pi*n/2)',4,[0,.5,0,.5]),
        ):
            with self.subTest(route=route):
                window.open_tool(ROUTES[route])
                page=window.pages[ROUTES[route]];panel=page.panel
                if route[1]==4:
                    panel.expression.setText(formula);panel.harmonics.setText('1')
                    period=panel.period;origin=panel.t0;period_metadata='period_s'
                else:
                    entry=page.context.source;entry.expression.setText(formula)
                    period=entry.series_length.field;origin=entry.origin;period_metadata='period_samples'
                for method in (0,1):
                    panel.series_method.setCurrentIndex(method)
                    # Clearing a manual value restores auto (it must not be
                    # mistaken for a missing required field).
                    period.setText('12');period.clear();origin.clear()
                    window.calculate_active();self.wait_for_calculation(window)
                    self.assertIsNotNone(panel.result)
                    self.assertEqual(panel.result.metadata[period_metadata],expected_period)
                    np.testing.assert_allclose(panel.result.values,expected,atol=1e-13)
                origin.setText('-2')
                window.calculate_active();self.wait_for_calculation(window)
                np.testing.assert_allclose(panel.result.values,expected,atol=1e-13)

    def test_automatic_series_falls_back_and_marks_the_project_signal(self):
        from unittest.mock import patch
        from signallab_pc import calculation_mode
        window=self.window()
        route=ROUTES['fourier',4]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        panel.expression.setText('PulseTrain(t,2,1)+1')
        panel.harmonics.setText('1')
        with patch.object(calculation_mode,'ALGEBRAIC_SECONDS',.1):
            window.calculate_active()
            self.wait_for_calculation(window)
        self.assertIn('superó los 30 segundos',panel.report.toPlainText())
        self.assertEqual(page.context.output.formula_keys,[])
        stored=window.project.get(page.context.output.result_ids[0])
        self.assertEqual(stored.metadata['calculation_status'],'approximate')
        self.assertTrue(stored.metadata['automatic_fallback'])
        np.testing.assert_allclose(stored.values,[1j/np.pi,1.5,-1j/np.pi],atol=1e-10)

    def test_header_shares_the_method_with_the_formula_and_the_full_values_table(self):
        window=self.window()
        window.show()
        route=ROUTES['dtft_symbolic',0]
        window.open_tool(route)
        panel=window.pages[route].panel
        selector=window.variant_strip
        method=selector.header_groups[1][1]
        self.assertTrue(panel.method.isHidden())
        self.assertEqual(method.currentText(),'Automático')
        panel.expression.setText('Dirac(n-1)')
        panel.lower.setText('0')
        panel.upper.setText('3')
        panel.numeric_count.setText('5')
        method.activate_choice(method.findText('Numérico'))
        self.assertEqual(window.current_operation,route)
        self.assertEqual(panel.expression.text(),'Dirac(n-1)')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertIn('Registro numérico',panel.report.toPlainText())
        self.assertEqual(panel.output.views.currentIndex(),panel.output.table_index)
        np.testing.assert_allclose(panel.output.result.values,[-1,1j,1,-1j,-1],atol=1e-12)
        window.show_tool_help(route)
        text=window.pages['menu','Biblioteca'].text.toPlainText()
        self.assertIn('Método en el encabezado',text)
        for label in ('Automático','Algebraico','Numérico'):
            self.assertIn(label,text)

    def test_dtft_reuses_one_frequency_grid_for_the_record_and_the_figure(self):
        window=self.window()
        window.show()
        route=ROUTES['dtft_symbolic',0]
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.expression.setText('Dirac(n-1)')
        panel.lower.setText('0')
        panel.upper.setText('3')
        panel.count.setText('9')
        for method in ('Algebraico','Numérico'):
            with self.subTest(method=method):
                panel.start.setText('pi/2')
                panel.stop.setText('3*pi/2')
                panel.method.setCurrentText(method)
                window.calculate_active()
                self.wait_for_calculation(window)
                self.assertIsNone(panel.sample_button.menu())
                panel.sample_button.click()
                self.wait_for_calculation(window)
                expected=np.linspace(np.pi/2,3*np.pi/2,9)
                np.testing.assert_allclose(panel.output.result.axis,expected)
                np.testing.assert_allclose(panel.output.result.values,np.exp(-1j*expected),atol=1e-12)
                np.testing.assert_allclose(panel.output.figure.axes[0].get_xlim(),expected[[0,-1]])
                self.assertEqual(panel.tabs.tabText(panel.tabs.currentIndex()),'Registro numérico')
                panel.start.setText('0')
                panel.stop.setText('pi/4')
                panel.sample_button.click()
                self.wait_for_calculation(window)
                np.testing.assert_allclose(panel.output.result.axis,np.linspace(0,np.pi/4,9))
                np.testing.assert_allclose(panel.output.figure.axes[0].get_xlim(),[0,np.pi/4])
                panel.output.canvas._signallab_window.hide()

    def test_series_register_contains_every_coefficient_alongside_the_report(self):
        window=self.window()
        route=ROUTES['fourier',4]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        panel.expression.setText('cos(2*pi*t)')
        panel.harmonics.setText('14')
        for method in ('Algebraico','Numérico'):
            with self.subTest(method=method):
                panel.series_method.setCurrentText(method)
                window.calculate_active()
                self.wait_for_calculation(window)
                tabs,index,registry=page.context.output.record_tab
                self.assertTrue(tabs.isTabVisible(index))
                self.assertEqual(tabs.tabText(index),'Registro numérico')
                self.assertEqual(tabs.tabText(tabs.currentIndex()),'Informe')
                self.assertIn('Registro numérico',panel.report.toPlainText())
                self.assertEqual(registry.model.rowCount(),29)
                np.testing.assert_array_equal(registry.signals[0].axis,np.arange(-14,15))

    def test_historical_dtft_drafts_restore_the_effective_grid(self):
        from signallab_pc.session_fields import field_values, restore_fields

        window=self.window()
        route=ROUTES['dtft_symbolic',0]
        window.open_tool(route)
        panel=window.pages[route].panel
        old=dict(start='0',stop='2*pi',count='11',numeric_start='-2',numeric_stop='3',numeric_count='21')
        restore_fields(panel,{**old,'method':0},window.project)
        self.assertEqual(panel.grid_input(),('0','2*pi','11'))
        restore_fields(panel,{**old,'method':1},window.project)
        self.assertEqual(panel.grid_input(),('-2','3','21'))
        self.assertNotIn('numeric_start',field_values(panel,{}))

    def test_both_directions_expose_the_method_on_z_and_laplace(self):
        window=self.window()
        window.show()
        for kind,formula,expected in (
            ('laplace','exp(-t)*Step(t)',np.array([1/(1-1j),1,1/(1+1j)])),
            ('z','Dirac(n-1)',np.exp(-1j*np.arange(-1,2))),
        ):
            with self.subTest(kind=kind):
                route=ROUTES['transform_lab',kind]
                window.open_tool(route)
                panel=window.pages[route].panel
                direction,method=[row[1] for row in window.variant_strip.header_groups]
                self.assertTrue(panel.method.isHidden())
                self.assertTrue(panel.direction_row.isHidden())
                self.assertEqual(direction.currentText(),'Directa')
                direction.activate_choice(1)
                self.assertEqual(panel.mode.currentIndex(),1)
                self.assertEqual(method.currentText(),'Automático')
                direction.activate_choice(0)
                panel.expression.setText(formula)
                if kind=='z':
                    panel.lower.setText('-1')
                    panel.upper.setText('2')
                panel.direct_start.setText('-1')
                panel.direct_stop.setText('1')
                panel.direct_count.setText('3')
                method.activate_choice(method.findText('Numérico'))
                window.calculate_active()
                self.wait_for_calculation(window)
                self.warning.assert_not_called()
                self.assertEqual(panel.tabs.currentIndex(),0)
                self.assertIn('Registro numérico',panel.report.toPlainText())
                self.assertEqual(panel.output.views.currentIndex(),panel.output.table_index)
                np.testing.assert_allclose(panel.output.result.values,expected,atol=1e-9)
                direction.activate_choice(1)
                self.assertEqual(method.currentText(),'Numérico')
                if kind=='z':
                    panel.start.setText('0')
                    panel.count.setText('3')
                    inverse=np.array([1.,.5,.25])
                else:
                    panel.numeric_stop.setText('1')
                    panel.numeric_count.setText('3')
                    inverse=np.exp(-np.linspace(.1,1,3))
                window.calculate_active()
                self.wait_for_calculation(window)
                np.testing.assert_allclose(panel.output.result.values,inverse,atol=1e-8)
                selector=window.variant_strip
                selector.prepare_short_menu()
                self.assertEqual([action.text() for action in selector.short_choice.menu().actions()],
                                 ['Dirección','Método'])

    def test_inverse_system_handoffs_require_an_explicit_roc_and_preserve_the_selected_side(self):
        from signallab_pc.filters import Transfer
        from signallab_pc.validation import FieldError
        window=self.window()
        for kind,domain,denominator,region,position in (
                ('z','digital',[1,-.5],{'mode':'radius','radius':.25},.25),
                ('laplace','analog',[1,1],{'mode':'line','sigma':-2},-2)):
            with self.subTest(kind=kind):
                route=ROUTES['transform_lab',kind]
                window.open_tool(route)
                panel=window.pages[route].panel
                panel.set_system(Transfer([1],denominator,domain))
                self.assertEqual(panel.mode.currentIndex(),1)
                choice=panel.roc if kind=='z' else panel.laplace_roc
                self.assertEqual(choice.currentIndex(),-1)
                with self.assertRaises(FieldError):
                    panel.validate_fields()
                system=Transfer([1],denominator,domain,roc=region)
                key=window.publish(system,operation='Sistema con ROC')
                panel.set_system(system,key)
                self.assertEqual(choice.currentIndex(),2)
                self.assertEqual(float((panel.radius if kind=='z' else panel.sigma).text()),position)
                panel.validate_fields()
                panel.set_system(Transfer([1],denominator,domain,roc={'mode':'left'}))
                self.assertEqual(choice.currentIndex(),1)
                panel.validate_fields()
                panel.mode.setCurrentIndex(0)
                panel.explore_roc()
                self.assertIsNone(getattr(panel,'roc_picker',None))

    def test_roc_exploration_discards_obsolete_results_and_preserves_the_current_formula(self):
        from unittest.mock import patch
        from signallab_pc.symbolic import execute
        window=self.window()
        route=ROUTES['transform_lab','z']
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.mode.setCurrentIndex(1)
        panel.expression.setText('z/(z-1/2)')
        before=window.project.document()
        pending=[]
        with patch.object(window,'_run_operation',side_effect=lambda label,work,accept:pending.append(accept)):
            panel.explore_roc()
        data=execute({'operation':'roc_regions','kind':'z','expression':'z/(z-1/2)'})
        panel.expression.setText('z/(z-2)')
        pending.pop()(data)
        self.assertEqual(window.project.document(),before)
        self.assertIn('cambió',window.statusBar().currentMessage())
        self.assertIsNone(getattr(panel,'roc_picker',None))
        panel.expression.setText('z/(z-1/2)')
        panel.explore_roc()
        self.wait_for_calculation(window)
        picker=panel.roc_picker
        self.assertEqual(len(picker.data['regions']),2)
        self.assertEqual(panel.expression.text(),'z/(z-1/2)')
        self.assertEqual(window.project.headers()[-1]['operation'],'Explorar ROC')
        picker.close()

    def test_transform_result_menus_distinguish_definitions_and_independent_samples(self):
        from unittest.mock import patch
        window=self.window()
        route=ROUTES['transform_lab','z']
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.prepare_reuse()
        panel.prepare_cas()
        self.assertFalse(panel.cas_menu.actions())
        self.assertFalse(panel.reuse_button.menu().actions())
        panel.to_system()
        panel.to_inverse()
        panel.to_cas()
        self.assertEqual(window.project.headers(),[])
        key=window.publish({'result':{'result':'(1/2)^n','output_variable':'n'}},operation='Secuencia')
        with patch.object(window,'choose_record',return_value=None):
            previous=panel.expression.text()
            panel.choose_expression()
            self.assertEqual(panel.expression.text(),previous)
        with patch.object(window,'choose_record',return_value=key):
            panel.choose_expression()
        self.assertEqual(panel.expression.text(),window.project.expression(key).source)
        panel.mode.setCurrentIndex(1)
        panel.roc.setCurrentIndex(0)
        panel.expression.setText('z/(z-1/2)')
        panel.include_samples.setChecked(True)
        panel.sample_scope.setCurrentIndex(0)
        panel.start.setText('0')
        panel.count.setText('4')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        panel.prepare_cas()
        panel.prepare_reuse()
        self.assertEqual([item.text() for item in panel.cas_menu.actions()],
                         ['Fórmula de la secuencia','Muestras de la inversa'])
        self.assertIn('Muestras de la inversa',[item.text() for item in panel.reuse_button.menu().actions()])
        record=panel.records[panel.record_key()]
        sample_key=panel._sample_ids[record[2]]
        self.assertEqual(window.project.dependencies()[sample_key],(record[2],))
        np.testing.assert_allclose(window.project.get(sample_key).values,[1,.5,.25,.125])

    def test_forced_numeric_dtft_inverse_publishes_a_signal_without_a_formula(self):
        window=self.window()
        route=ROUTES['dtft_symbolic',1]
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.method.setCurrentText('Numérico')
        panel.expression.setText('exp(-2*i*w)')
        panel.numeric_start.setText('0')
        panel.numeric_count.setText('5')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(panel.tabs.currentIndex(),0)
        self.assertIn('es una aproximación',panel.report.toPlainText())
        self.assertIsNone(panel.last)
        key=panel.output.result_ids[0]
        signal=window.project.get(key)
        self.assertEqual(signal.metadata['calculation_status'],'approximate')
        self.assertFalse(signal.metadata['automatic_fallback'])
        np.testing.assert_allclose(signal.values,[0,0,1,0,0],atol=1e-12)

    def test_discrete_series_defaults_to_an_exact_coefficient_with_cas_reuse(self):
        from signallab_pc.series_algebra import K
        window=self.window();route=ROUTES['fourier',5];window.open_tool(route)
        page=window.pages[route];panel=page.panel
        self.assertEqual(panel.series_method.currentText(),'Automático')
        page.context.source.mode.setCurrentIndex(1)
        page.context.source.samples.setText('1, 0, -1, 0')
        page.context.source.origin.setText('0')
        window.calculate_active();self.wait_for_calculation(window)
        self.assertIn('Coeficientes algebraicos',panel.report.toPlainText())
        key=dict(page.context.output.formula_keys)['Coeficientes a[k]']
        expression=restore(window.project.get(key)['result']['cas_encoded'])
        self.assertEqual(sp.simplify(expression.subs(K,1)),sp.Rational(1,2))
        self.assertEqual(sp.simplify(expression.subs(K,0)),0)
        np.testing.assert_allclose(panel.result.values,[0,.5,0,.5])

    def test_symbolic_discrete_series_is_not_blocked_by_a_missing_numerical_amplitude(self):
        from signallab_pc.series_algebra import K
        window=self.window();route=ROUTES['fourier',5];window.open_tool(route)
        page=window.pages[route];entry=page.context.source
        entry.expression.setText('a*cos(pi*n/2)');entry.series_length.field.setText('4')
        window.calculate_active();self.wait_for_calculation(window)
        self.assertIsNone(page.panel.result)
        key=dict(page.context.output.formula_keys)['Coeficientes a[k]']
        expression=restore(window.project.get(key)['result']['cas_encoded'])
        self.assertEqual(str(expression.subs(K,1)),'a/2')

    def test_algebraic_series_reuses_exact_coefficients_and_reconstruction(self):
        from signallab_pc.series_algebra import K
        window=self.window()
        route=ROUTES['fourier',4]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        self.assertTrue(panel.nt.isHidden())
        panel.series_method.setCurrentIndex(1)
        self.assertFalse(panel.nt.isHidden())
        panel.series_method.setCurrentIndex(0)
        panel.expression.setText('PulseTrain(t,2,1)+1')
        panel.harmonics.setText('1')
        window.calculate_active()
        self.wait_for_calculation(window)
        np.testing.assert_allclose(panel.result.values,[1j/np.pi,1.5,-1j/np.pi],atol=1e-15)
        self.assertEqual(panel.result.metadata['period_s'],2)
        self.assertIn('Reconstrucción con los armónicos elegidos',panel.report.toPlainText())
        exact=dict(page.context.output.formula_keys)
        coefficient=window.project.get(exact['Coeficientes c[k]'])
        labelled=restore(coefficient['result']['cas_encoded'])
        self.assertEqual(labelled.subs(K,0),sp.Rational(3,2))
        self.assertEqual(window.project.dependencies()[exact['Coeficientes c[k]']],(exact['Reconstrucción algebraica'],))

    def test_dft_preview_uses_list_length_and_shows_padding_or_truncation(self):
        window=self.window()
        route=ROUTES['basic','dft']
        window.open_tool(route)
        page=window.pages[route]
        page.first.mode.setCurrentIndex(1)
        page.first.samples.setText('1, 2, 1')
        page.dft_length.setText('5')
        self.assertIn('Se observan 3 de 3 muestras',page.dft_study.spacing.text())
        self.assertIn('2 ceros',page.dft_study.spacing.text())
        page.dft_length.setText('2')
        self.assertIn('Se observan 2 de 3 muestras',page.dft_study.spacing.text())
        self.assertIn('inicio del registro',page.dft_study.spacing.text())
        page.dft_observed.setText('3')
        self.assertIn('N debe ser mayor o igual',page.dft_study.spacing.text())

    def test_dft_preview_validates_clock_for_automatic_length(self):
        window = self.window()
        route = ROUTES['basic', 'dft']
        window.open_tool(route)
        page = window.pages[route]
        for rate, expected in [('12', '4 Hz'), (-1, 'Fs registrada')]:
            source = Signal([1, 2, 3], metadata={'sample_rate_hz': rate})
            page.first.set_source(source, window.publish(source, operation='Registro'))
            page.dft_study.refresh()
            self.assertIn(expected, page.dft_study.spacing.text())

    def test_direct_dft_adjusts_window_and_resolution_in_the_same_workspace(self):
        from scipy.signal.windows import hann

        window = self.window()
        window.show()
        window.open_tool(ROUTES['fourier', 0])
        transform = window.variant_strip.selectors[0][1]
        index = transform.findText('DFT / FFT')
        transform.setCurrentIndex(index)
        transform.activated.emit(index)
        route = ROUTES['basic', 'dft']
        self.assertEqual(window.current_operation, route)
        calculation = window.variant_strip.selectors[2][1]
        self.assertEqual(calculation.findText('Ventanas y resolución'), -1)
        method=window.variant_strip.header_groups[1][1]
        self.assertEqual(method.currentText(),'Numérico')
        self.assertFalse(method.isEnabled())
        page = window.pages[route]
        source = Signal([1, 2, 3, 4, 5, 6], -3, metadata={
            'sample_rate_hz': 16, 'time_start_s': .25, 'amplitude_units': 'V',
        })
        record = window.publish(source, operation='Registro para DFT')
        page.first.set_source(source, record)
        page.dft_observed.setText('4')
        page.dft_window.setCurrentIndex(page.dft_window.findData('hann'))
        page.dft_length.setText('8')
        self.assertFalse(page.dft_overlay.isChecked())
        page.dft_overlay.setChecked(True)
        page.dft_points.setText('17')
        window.calculate_active()
        self.wait_for_calculation(window)

        spectrum, curve = page.basic_result.result
        observed = source.values[:4] * hann(4, sym=True)
        expected = np.exp(-1j * np.outer(spectrum.axis, source.axis[:4])) @ observed
        np.testing.assert_allclose(spectrum.values, expected, atol=1e-13)
        np.testing.assert_allclose(curve.values[:16:2], expected, atol=1e-13)
        self.assertEqual(spectrum.metadata['input_clock']['sample_rate_hz'], 16)
        self.assertEqual(spectrum.metadata['input_clock']['time_start_s'], .25)
        self.assertEqual(spectrum.metadata['amplitude_units'], 'V')
        self.assertEqual(curve.metadata['amplitude_units'], 'V')
        headers = {item['id']: item for item in window.project.headers('signal')}
        observed_id = headers[page.basic_result.result_ids[0]]['parents'][0]
        self.assertEqual(headers[observed_id]['parents'], [record])

        page.dft_study.pin()
        page.dft_study.show_resolution()
        self.assertIs(page.focusWidget(), page.dft_length)
        page.dft_length.setText('12')
        window.calculate_active()
        self.wait_for_calculation(window)
        updated, _, reference = page.basic_result.result
        self.assertEqual((updated.values.size, reference.values.size), (12, 8))
        page.dft_study.output.setCurrentIndex(page.dft_study.output.findData('bins'))
        self.assertEqual(page.basic_result.result, (updated, reference))
        self.assertFalse(page.basic_result.dft_axis.isHidden())
        page.dft_study.output.setCurrentIndex(page.dft_study.output.findData('window_spectrum'))
        np.testing.assert_allclose(page.basic_result.result.values, np.exp(
            -1j * np.outer(updated.axis, source.axis[:4])) @ hann(4, sym=True), atol=1e-13)
        self.assertEqual(page.first.loaded_reference_id, record)
        self.assertIs(window.pages[route], page)

    def test_dtft_report_and_cas_use_the_actual_record_in_both_plot_modes(self):
        from unittest.mock import patch
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload

        window=self.window()
        route=ROUTES['fourier',0]
        window.open_tool(route)
        page=window.pages[route]
        signal=Signal([3,1j,-2],origin=-2)
        page.context.source.set_source(signal,window.publish(signal,operation='Registro de prueba'))
        with patch.object(window,'_run_operation',side_effect=lambda _label,work,accept:accept(work())):
            for compute in (page.panel.dtft,page.panel.compare):
                compute()
                self.assertIn('Fórmula del resultado',page.panel.report.toPlainText())
                key=page.output.expression_key
                self.assertEqual(window.project.expression(key).units,'rad/muestra')
                value=restore(import_result({'payload':payload(window.project.get(key)),'cell':1})['encoded_value'])
                expected=sum(signal.values*np.exp(-.4j*signal.axis))
                self.assertAlmostEqual(complex(value.subs(W,.4)),expected,places=12)

    def test_continuous_window_copies_impulses_at_both_ends_to_algebraic_fourier(self):
        numerical = ('fourier',1)
        algebraic = ('fourier_symbolic',0)
        window = self.window()
        window.open_tool(ROUTES[numerical])
        field = window.pages[ROUTES[numerical]].context.source
        field.expression.setText('cos(2*t)+2*DiracDelta(t)+DiracDelta(t-1)')
        field.origin.setText('0')
        field.step.setText('1/8')
        field.count.setText('9')
        window.variant_strip.select(algebraic)
        panel = window.pages[ROUTES[algebraic]].panel
        self.assertIn('soporte finito',window.statusBar().currentMessage())
        self.assertTrue(any('pesos de Dirac' in text for text in panel._input_conditions))
        window.calculate_active()
        self.wait_for_calculation(window,timeout_ms=15000)
        key,result = panel.last
        self.assertTrue(result['evaluated'])
        exact = restore(result['cas_encoded']) if 'cas_encoded' in result else parse(result['result'])
        dc = sp.limit(exact,W,0) if exact.subs(W,0).is_finite is not True else exact.subs(W,0)
        self.assertAlmostEqual(complex(dc.evalf()),3+math.sin(2)/2,places=11)
        for frequency in (-1.7,0.35):
            ordinary = quad(lambda t: math.cos(2*t)*np.exp(-1j*frequency*t),0,1,complex_func=True)[0]
            self.assertAlmostEqual(complex(exact.subs(W,frequency).evalf()),
                                   ordinary+2+np.exp(-1j*frequency),places=11)
        self.assertIn('pesos de Dirac',panel.report.toPlainText())
        self.assertEqual(window.project.get(key)['request']['input_conditions'],list(panel._input_conditions))

    def test_dtft_variant_maps_finite_sample_indices_and_keeps_dft_inverse_separate(self):
        numerical = ('basic','dft')
        algebraic = ('dtft_symbolic',0)
        window = self.window()
        window.open_tool(ROUTES[numerical])
        field = window.pages[ROUTES[numerical]].first
        field.mode.setCurrentIndex(0)
        field.expression.setText('n+3')
        field.origin.setText('-3')
        field.count.setText('4')
        window.variant_strip.select(algebraic)
        panel = window.pages[ROUTES[algebraic]].panel
        self.assertEqual(panel.lower.text(),'-3')
        self.assertEqual(parse(panel.upper.text()).doit(),0)
        window.calculate_active()
        self.wait_for_calculation(window,timeout_ms=12000)
        result = panel.last[1]
        transform = restore(result['cas_encoded']) if 'cas_encoded' in result else parse(result['result'])
        for frequency in (0.,.3,1.2):
            expected = sum((n+3)*np.exp(-1j*frequency*n) for n in range(-3,1))
            self.assertAlmostEqual(complex(transform.subs(W,frequency).evalf()),expected,places=12)
        window.variant_strip.select(('basic','idft'))
        self.assertIn('N coeficientes X[k]',window.statusBar().currentMessage())
        self.assertEqual(field.origin.text(),'-3')
        before = len(window.project.headers())
        window.variant_strip.select(('fourier',1))
        self.assertEqual(len(window.project.headers()),before)

    def test_dtft_variant_keeps_an_analytic_draft_when_switching_from_samples(self):
        numerical = ('fourier',0)
        algebraic = ('dtft_symbolic',0)
        window = self.window()
        window.open_tool(ROUTES[algebraic])
        target = window.pages[ROUTES[algebraic]].panel
        target.expression.setText('impulse(n-2)')
        window.variant_strip.select(numerical)
        source = window.pages[ROUTES[numerical]].context.source
        samples = Signal([3,1,4],origin=-1)
        source.set_source(samples,window.publish(samples,operation='Muestras importadas'))
        window.variant_strip.select(algebraic)
        self.assertIn('no define una fórmula analítica única',window.statusBar().currentMessage())
        self.assertTrue(window.variant_strip.copy_button.isHidden())
        self.assertEqual(target.expression.text(),'impulse(n-2)')

    def test_inverse_copy_rejects_wrong_units_and_nonperiodic_grid_without_replacing_draft(self):
        numerical = ('inverse_dtft',0)
        algebraic = ('dtft_symbolic',1)
        window = self.window()
        window.open_tool(ROUTES[algebraic])
        target = window.pages[ROUTES[algebraic]].panel
        target.expression.setText('2*cos(w)')
        window.open_tool(ROUTES[numerical])
        panel = window.pages[ROUTES[numerical]].panel
        field = panel.source
        field.expression.setText('cos(w)')
        field.frequency_units.setCurrentText('rad/s')
        window.variant_strip.select(algebraic)
        self.assertEqual(target.expression.text(),'2*cos(w)')
        self.assertIn('no se convierten',window.statusBar().currentMessage())
        window.open_tool(ROUTES[numerical])
        field.frequency_units.setCurrentText('rad/muestra')
        field.origin.setText('-pi')
        field.count.setText('11')
        field.step.setText('pi/10')
        window.variant_strip.select(algebraic)
        self.assertIn('cubrir un período',window.statusBar().currentMessage())
        self.assertEqual(target.expression.text(),'2*cos(w)')

        window.open_tool(ROUTES[numerical])
        field.count.setText('21')
        panel.start.setText('-2')
        panel.count.setText('5')
        window.variant_strip.select(algebraic)
        window.variant_strip.copy_button.click()
        self.assertEqual(target.start.text(),'-2')
        self.assertEqual(target.count.text(),'5')
        self.assertEqual(target._frequency_origin,'-pi')
        window.calculate_active()
        self.wait_for_calculation(window,timeout_ms=12000)
        answer = target.last[1]
        exact = restore(answer['cas_encoded'])
        self.assertEqual([sp.simplify(exact.subs(N,n)) for n in range(-2,3)],
                         [0,sp.S.Half,0,sp.S.Half,0])
        self.assertEqual(field.expression.text(),'cos(w)')

    def test_inverse_ctft_preserves_conditions_only_on_the_copied_frequency_interval(self):
        from signallab_pc.session_fields import restore as restore_field, snapshot

        numerical = ('fourier',3)
        algebraic = ('fourier_symbolic',1)
        window = self.window()
        origin = window.project.add({'result':{'result':'1/(1+w^2)','evaluated':True,
                     'output_variable':'w','frequency_units':'rad/s','frequency_condition':'Ne(w,0)'}})
        window.open_tool(ROUTES[algebraic])
        target = window.pages[ROUTES[algebraic]].panel
        target.load_expression(ExpressionResult('exp(-t)','t'))
        self.assertIn('espera una expresión en w',self.info.call_args.args[-1])
        target.load_expression(ExpressionResult('cos(w)','w',units='rad/muestra'))
        self.assertIn('No se convierte',self.info.call_args.args[-1])
        send_expression(window,origin,'fourier_inverse')
        window.variant_strip.select(numerical)
        field = window.pages[ROUTES[numerical]].context.source
        self.assertEqual(field._expression_origin[1],origin)
        field.origin.setText('-1')
        field.count.setText('5')
        field.step.setText('1/2')
        historical = snapshot(field,{origin})
        historical['expression']['conditions'] = []
        restore_field(field,historical,window.project)
        window.variant_strip.select(algebraic)
        window.variant_strip.copy_button.click()
        validity = parse(target._frequency_condition)
        self.assertIs(sp.simplify(validity.subs(W,0)),sp.false)
        self.assertIs(sp.simplify(validity.subs(W,2)),sp.true)
        self.assertEqual(target._expression_origin[1],origin)
        self.assertIn('Ne(w,0)',target._input_conditions)
        finite = parse(target.expression.text())
        self.assertEqual(sp.simplify(finite.subs(W,2)),0)
        self.assertEqual(sp.simplify(finite.subs(W,sp.S.Half)),sp.Rational(4,5))

    def test_inverse_dtft_roundtrip_keeps_the_shifted_period_of_the_spectrum(self):
        numerical=('inverse_dtft',0)
        algebraic=('dtft_symbolic',1)
        window=self.window()
        window.open_tool(ROUTES[numerical])
        panel=window.pages[ROUTES[numerical]].panel
        field=panel.source
        field.expression.setText('w')
        field.origin.setText('0')
        field.count.setText('33')
        panel.start.setText('0')
        panel.count.setText('3')
        window.variant_strip.select(algebraic)
        self.assertEqual(window.pages[ROUTES[algebraic]].panel._frequency_origin,'0')

        field.origin.setText('-pi')
        field.count.setText('65')
        window.variant_strip.select(numerical)
        window.variant_strip.copy_button.click()
        self.assertEqual((field.origin.text(),field.count.text()),('0','65'))
        window.calculate_active()
        self.wait_for_calculation(window,timeout_ms=12000)
        self.assertEqual(panel.result.origin,0)
        # (1/2π) integral from 0 to 2π of ω dω. Using [-π,π] instead would give zero.
        self.assertAlmostEqual(panel.result.values[0].real,math.pi,places=12)

    def test_partial_drafts_and_spectral_dirac_keep_the_algebraic_input(self):
        window=self.window()
        numerical,algebraic=('basic','dft'),('dtft_symbolic',0)
        window.open_tool(ROUTES[algebraic])
        panel=window.pages[ROUTES[algebraic]].panel
        panel.expression.setText('n^2')
        window.open_tool(ROUTES[numerical])
        field=window.pages[ROUTES[numerical]].first
        field.expression.setText('n+1')
        field.count.setText('0')
        window.variant_strip.select(algebraic)
        self.assertIn('cantidad de muestras debe ser positiva', window.statusBar().currentMessage())
        self.assertEqual(panel.expression.text(),'n^2')

        numerical,algebraic=('fourier',3),('fourier_symbolic',1)
        window.open_tool(ROUTES[algebraic])
        panel=window.pages[ROUTES[algebraic]].panel
        panel.expression.setText('cos(w)')
        window.open_tool(ROUTES[numerical])
        field=window.pages[ROUTES[numerical]].context.source
        field.expression.setText('DiracDelta(w)')
        window.variant_strip.select(algebraic)
        self.assertIn('espectro ordinario', window.statusBar().currentMessage())
        self.assertEqual(panel.expression.text(),'cos(w)')
