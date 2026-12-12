"""Select a transfer from Results and distinguish its exact source and model."""
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QDialog, QFileDialog

from signallab_pc.filters import Transfer
from signallab_pc.project_picker import ProjectPicker
from signallab_pc.result_expressions import ExpressionResult
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class LtiSourceContracts(DesktopSessionFixture):
    def test_library_examples_cover_system_definitions_roc_and_control_studies(self):
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        window = self.window()
        route = ROUTES['system_analysis',0]
        cases = [case for case in guided_example_records() if case['id'].startswith('lti-')]
        self.assertEqual(len(cases),17)
        for case in cases:
            with self.subTest(case=case['id']):
                if case['id'] == 'lti-coeficientes-z':
                    from signallab_pc.transfer_input import remember_system

                    previous_system = Transfer([1],[1,-.6],sample_period_s=.25)
                    origin = window.publish(previous_system,operation='Sistema de otra sesión')
                    panel.set_system(previous_system,origin)
                    panel.a.setText(case['form']['a'])
                    remember_system(panel,previous_system)
                apply_example(window,case)
                page = window.pages[route]
                panel = page.panel
                before = panel._definition_id if hasattr(panel,'_definition_id') else None
                window.calculate_active()
                self.wait_for_calculation(window)
                self.assertNotEqual(panel._definition_id,before)
                form = case['form']
                result = window.project.get(panel._definition_id)['result']
                publication = next(header for header in window.project.headers() if header['id'] == panel._definition_id)
                self.assertFalse(publication['parents'])
                digital = form['domain'] == 1
                mode = form['definition_mode']
                data = panel.frequency_data
                if case['id'] == 'lti-roc-interior':
                    self.assertIsNone(data)
                    self.assertIn('no contiene la frontera de Fourier',result['frequency_notice'])
                    np.testing.assert_allclose(panel.analyzed_system.a,[1,-.6])
                    continue
                self.assertIsNotNone(data)
                omega = data.omega
                focus = panel.transfer_formula.table if mode == 2 and panel.transfer_formula.mode.currentIndex() else panel.domain
                guide = configured_guide(route,page,focus).operation
                self.assertIn(field_in_focus(page,focus,guide),guide.field_labels.values())
                if 'loop_inputs' not in form:
                    self.assertEqual(guide.key,case['guide'])
                if case['id'] == 'lti-roc-anillo':
                    z_inverse = np.exp(-1j*omega)
                    expected = 1/(1-.5*z_inverse)+1/(1-2*z_inverse)
                elif case['id'] == 'lti-roc-franja':
                    expected = 1/(1+1j*omega)-1/(1j*omega-2)
                elif mode == 2:
                    if case['id'].startswith('lti-retardo'):
                        delay = 2 if digital else .25
                        expected = np.exp(-1j*omega*delay)
                        np.testing.assert_allclose(data.delay,delay,atol=1e-10)
                    else:
                        first_edge = np.pi/4
                        expected = (np.abs(omega) <= first_edge).astype(float)
                        self.assertEqual(panel.transfer_formula.mode.currentIndex(),1)
                else:
                    expected = 1/(1-.6*np.exp(-1j*omega)) if digital else 1/(1+1j*omega)
                    if mode == 3:
                        expected *= 2
                        if digital:
                            self.assertEqual(panel.analyzed_system.sample_period_s,.01)
                    elif digital:
                        self.assertIsNone(panel.analyzed_system.sample_period_s)
                    if form.get('impulse'):
                        self.assertIn('exp(-t)',result['causal_impulse'])
                np.testing.assert_allclose(data.response,expected,atol=1e-12)
                if 'loop_inputs' not in form:
                    continue

                study = panel.loop_study
                panel.result_tabs.setCurrentWidget(study)
                self.assertEqual(configured_guide(route,page).operation.key,case['guide'])
                self.assertEqual(configured_guide(route,page,panel.domain).operation.key,'coeficientes-s')
                study.calculate()
                self.wait_for_calculation(window)
                operation = form['loop_inputs']['mode']
                outcome = study.studies[operation][0].result
                if operation == 'locus':
                    np.testing.assert_allclose(outcome.poles[:,0],[-1,-2,-3])
                elif operation == 'sensitivity':
                    np.testing.assert_allclose(outcome.transfers['S'].response(omega),(1+1j*omega)/(2+1j*omega))
                    np.testing.assert_allclose(outcome.transfers['T'].response(omega),1/(2+1j*omega))
                else:
                    margin = [1,2,3] if case['guide'] == 'parameter' else [1.5,2,2.5]
                    np.testing.assert_allclose(outcome.pole_margin,margin)
        self.warning.assert_not_called()

    def test_reopen_coefficient_view_with_exact_parent_and_imported_clock(self):
        window = self.window()
        route = ROUTES['system_analysis',0]
        window.open_tool(route)
        panel = window.pages[route].panel
        definitions = [
            ({'operation':'system_formula','expression':'1/(1-(1/3)/z)','domain':'digital'},1),
            ({'operation':'system_analysis','b':['1'],'a':['1','-1/3'],'domain':'digital'},0),
        ]
        for index,(request,mode) in enumerate(definitions):
            with self.subTest(mode=mode):
                parent = window.project.add({'request':request,'result':{'result':'1/(1-(1/3)/z)'}})
                model = Transfer([1],[1,-1/3],name=f'Reutilizable {index}',sample_period_s=0.25)
                key = window.publish(model,operation='Modelo digital',parents=[parent])
                with patch.object(window,'choose_record',return_value=key):
                    panel.choose()
                self.assertEqual(panel.definition_mode.currentIndex(),mode)
                self.assertEqual(panel.input_id,key)
                if mode:
                    self.assertEqual(panel.transfer_formula.text(),request['expression'])
                else:
                    self.assertEqual(panel.a.text(),'1, -1/3')
                window.calculate_active()
                self.wait_for_calculation(window,12000)
                self.assertIsNotNone(panel.analyzed_system)
                frequency = np.array([0.15,np.pi/3,1.9])
                np.testing.assert_allclose(panel.analyzed_system.response(frequency),
                                           1/(1-np.exp(-1j*frequency)/3),rtol=1e-14)
                self.assertEqual(panel.analyzed_system.sample_period_s,0.25)
                if mode:
                    panel.transfer_formula.setText('1/(1-(1/2)/z)')
                else:
                    panel.a.setText('1, -1/2')
                window.calculate_active()
                self.wait_for_calculation(window,12000)
                self.assertIsNone(panel.analyzed_system.sample_period_s)
                np.testing.assert_allclose(panel.analyzed_system.response(frequency),
                                           1/(1-np.exp(-1j*frequency)/2),rtol=1e-14)

    def test_incompatible_frequency_units_preserve_draft_and_expression_is_exportable(self):
        window = self.window()
        route = ROUTES['system_analysis',0]
        window.open_tool(route)
        panel = window.pages[route].panel
        original = panel.transfer_formula.text()
        with self.assertRaisesRegex(ValueError,'unidad de frecuencia única'):
            panel.load_expression(ExpressionResult('exp(-i*w)','w',units='Hz'))
        self.assertEqual(original,panel.transfer_formula.text())
        panel.load_expression(ExpressionResult('exp(-i*w)','w',units='rad/muestra'))
        window.calculate_active()
        self.wait_for_calculation(window,12000)
        self.assertIsNotNone(panel._definition_id)
        expression = window.project.expression(panel._definition_id)
        self.assertEqual((expression.variable,expression.units),('w','rad/muestra'))
        np.testing.assert_allclose(panel.frequency_data.magnitude,1,atol=1e-12)
        with patch.object(QFileDialog,'getSaveFileName',return_value=('','')):
            panel.export_expression()
        path = self.path/'delay.json'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),'')):
            panel.export_expression()
        self.assertTrue(path.is_file())
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')):
            picker = ProjectPicker(window,'expression',variables=['w'],units=['rad/muestra'])
            picker.import_button.click()
        self.assertEqual(picker.result(),QDialog.DialogCode.Accepted)
        exported = window.project.expression(picker.selected_id)
        self.assertEqual(exported,expression)
