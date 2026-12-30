"""Worksheet keyboard, typed results, cancellation and reuse through Qt."""
from threading import Event
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
import sympy as sp

from signallab_pc.cas_engine import restore
from signallab_pc.cas_reference import CAS_ROUTE
from signallab_pc.cas_transfer import send_to_cas
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class WorksheetControlContracts(DesktopSessionFixture):
    def test_history_preserves_selection_on_rejected_reuse_and_imports_the_chosen_result(self):
        from PySide6.QtWidgets import QLabel

        window, sheet = self.worksheet()
        self.evaluation(window, sheet, '1+exp(-i*w)')
        first = sheet.selected_entry()
        sheet.operate_result('unsupported')
        self.assertEqual(len(sheet.entries), 1)
        for restrictions, message in ((dict(context_rewrite=False), 'condiciones'),
                                      (dict(frequency_units='incompatible'), 'mezcla')):
            with self.subTest(restrictions=restrictions), patch.dict(first['answer'], restrictions), \
                    patch.object(QMessageBox, 'information') as alert:
                sheet.send_result('frequency')
                self.assertIn(message, alert.call_args.args[2])
                self.assertEqual(window.current_operation, CAS_ROUTE)
        sheet.update_numeric_actions()
        sheet.update_numeric_actions()
        self.evaluation(window, sheet, 'solve(x^5-x+1,x)')
        sheet.show_result(exact=True)
        dialog = sheet.formula_dialogs[-1]
        self.assertTrue(any('CRootOf' in label.text() for label in dialog.findChildren(QLabel)))
        dialog.close()
        sheet.jump_to_cell(sheet.history.findData(first['cell']))
        self.assertEqual(sheet.selected_entry()['result_id'], first['result_id'])
        with patch.object(window, 'choose_record', return_value=first['result_id']):
            sheet.choose_source()
            self.wait_for_calculation(window)
        self.assertEqual(sheet.entries[-1]['status'], 'done')
        self.assertTrue(sheet.entries[-1]['imported'])
        self.assertEqual(window.project.dependencies()[sheet.entries[-1]['result_id']], (first['result_id'],))

    def worksheet(self):
        window = self.window()
        window.open_cas()
        return window,window.pages[CAS_ROUTE]

    def evaluation(self, window, sheet, expression):
        sheet.input.setPlainText(expression)
        QTest.keyClick(sheet.input,Qt.Key.Key_Return)
        self.wait_for_calculation(window,timeout_ms=12000)
        entry = sheet.entries[-1]
        self.assertEqual(entry['status'],'done',entry.get('error'))
        return restore(sheet.state['results'][str(entry['cell'])])

    def test_cas_history_and_partial_fractions_retain_their_own_references(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtWidgets import QInputDialog,QMessageBox
        from unittest.mock import patch
        window,sheet=self.worksheet()
        sheet.show_result()
        sheet.operate_result('apart')
        sheet.jump_to_cell(-1)
        sheet.follow_link(QUrl('cas-input:999'))
        sheet.follow_link(QUrl('file:1'))
        self.assertFalse(sheet.entries)
        self.assertFalse(sheet.formula_dialogs)
        with patch.object(window,'choose_record',return_value=None):
            sheet.choose_source()
        self.assertFalse(sheet.entries)
        value=self.evaluation(window,sheet,'1/(x*(x+y))')
        parent=sheet.selected_entry()['result_id']
        with patch.object(QInputDialog,'getItem',return_value=('',False)) as choose:
            sheet.operate_result('apart')
            self.assertEqual(len(sheet.entries),1)
            choose.return_value=('x',True)
            sheet.operate_result('apart')
        self.wait_for_calculation(window)
        self.assertEqual(sheet.entries[-1]['status'],'done')
        result=restore(sheet.state['results']['2'])
        self.assertEqual(sp.simplify(result-value),0)
        self.assertEqual(window.project.dependencies()[sheet.entries[-1]['result_id']],(parent,))
        sheet.follow_link(QUrl('cas-input:1'))
        self.assertEqual(sheet.input.toPlainText(),'1/(x*(x+y))')
        sheet.follow_link(QUrl('cas-exact:1'))
        self.assertEqual(sheet.selected,1)
        self.assertEqual(len(sheet.formula_dialogs),1)
        sheet.formula_dialogs[0].close()
        self.evaluation(window,sheet,'[1,2]')
        with patch.object(QMessageBox,'information') as alert:
            sheet.operate_result('apart')
            self.assertIn('escalar',alert.call_args.args[2])
        self.assertEqual(len(sheet.entries),3)

    def test_cas_rejects_an_unresolved_handoff_before_replacing_the_destination(self):
        from PySide6.QtWidgets import QMessageBox
        from unittest.mock import patch
        window,sheet=self.worksheet()
        for formula,destination,reason in (('x+1','frequency','w'),('n+2','analog','s'),
                                           ('f(n)','discrete','evaluada'),('x+y','digital','parámetros')):
            with self.subTest(formula=formula):
                self.evaluation(window,sheet,formula)
                before=window.project.document()
                with patch.object(QMessageBox,'information') as alert:
                    sheet.send_result(destination)
                self.assertIn(reason,alert.call_args.args[2])
                self.assertEqual(window.project.document(),before)
                self.assertEqual(window.current_operation,CAS_ROUTE)

    def test_root_commands_solve_and_reuse_an_equation_with_provenance(self):
        window, sheet = self.worksheet()
        self.assertEqual(self.evaluation(window, sheet, 'solve_real(x^2=2,x)'),
                         sp.FiniteSet(-sp.sqrt(2), sp.sqrt(2)))
        self.evaluation(window, sheet, 'z^2 + 1 = 0')
        parent = sheet.selected_entry()['result_id']
        sheet.command_button.click()
        sheet.command_dialog.search.setText('resolver en complejos')
        sheet.command_dialog.insert_button.click()
        self.assertEqual(sheet.input.toPlainText(), 'solve(r2,z)')
        QTest.keyClick(sheet.input, Qt.Key.Key_Return)
        self.wait_for_calculation(window, timeout_ms=12000)
        entry = sheet.selected_entry()
        self.assertEqual(restore(sheet.state['results']['3']), sp.FiniteSet(-sp.I, sp.I))
        self.assertEqual(window.project.dependencies()[entry['result_id']], (parent,))
        solution = self.evaluation(window, sheet, 'nsolve(cos(t)=t,t,pi/4)')
        self.assertLess(abs(float(sp.cos(solution) - solution)), 1e-13)
        self.assertEqual(sheet.selected_entry()['answer']['result_status'], 'approximate')

    def test_command_catalog_inserts_interval_and_multiplicity_searches(self):
        window, sheet = self.worksheet()
        sheet.input.setPlainText('sin(x)')
        sheet.command_button.click()
        sheet.command_dialog.search.setText('solve_in')
        sheet.command_dialog.insert_button.click()
        self.assertEqual(sheet.input.toPlainText(), 'solve_in(sin(x),x,a,b)')
        self.assertEqual(self.evaluation(window, sheet, 'solve_in(sin(x),x,0,2*pi)'),
                         sp.FiniteSet(0, sp.pi, 2*sp.pi))
        sheet.input.setPlainText('(x-2)^3')
        sheet.command_button.click()
        sheet.command_dialog.search.setText('poly_roots')
        sheet.command_dialog.insert_button.click()
        command = sheet.input.toPlainText()
        self.assertEqual(command, 'poly_roots((x-2)^3,x)')
        self.assertEqual(self.evaluation(window, sheet, command), {sp.Integer(2): sp.Integer(3)})

    def test_command_help_opens_the_selected_alias_and_keeps_the_cas_draft(self):
        from signallab_pc.cas_reference import command_argument_locations
        from signallab_pc.theory_panel import TheoryPanel

        window, sheet = self.worksheet()
        sheet.input.setPlainText('x^2-1')
        sheet.command_button.click()
        sheet.command_dialog.search.setText('arccosh')
        with patch.object(TheoryPanel, 'open_chapter', autospec=True) as chapter:
            sheet.command_dialog.help_button.click()
        library = window.pages['menu', 'Biblioteca']
        article, syntax = command_argument_locations()['arccosh']
        self.assertEqual(library.selected_article_id, article)
        self.assertIn('form:' + syntax, library.guide_anchors)
        chapter.assert_called_with(library, 'form:' + syntax)
        self.assertEqual(sheet.input.toPlainText(), 'x^2-1')
        self.assertEqual(library.return_route, CAS_ROUTE)

    def test_coefficients_and_phasors_are_reusable_from_the_cas_sheet(self):
        from signallab_pc.symbolic import S

        window,sheet=self.worksheet()
        sheet.command_button.click()
        sheet.command_dialog.search.setText('cos')
        self.assertEqual(sheet.command_dialog.commands.currentItem().text(1),'cos(expr)')
        sheet.command_dialog.search.setText('arccosh')
        self.assertEqual(sheet.command_dialog.commands.currentItem().text(1),'acosh(x)')
        sheet.command_dialog.reject()
        sheet.input.setPlainText('2*s+1')
        sheet.command_button.click()
        sheet.command_dialog.search.setText('coeffs')
        sheet.command_dialog.insert_button.click()
        self.assertEqual(sheet.input.toPlainText(),'coeffs(2*s+1,x)')
        self.assertEqual(self.evaluation(window,sheet,'coeffs(2*s+1,s)'),[2,1])
        self.assertEqual(self.evaluation(window,sheet,'coeffs(s^2+2,s)'),[1,0,2])
        first,second=(entry['result_id'] for entry in sheet.entries)
        value=self.evaluation(window,sheet,'tf(r1,r2,s)')
        self.assertEqual(sp.cancel(value-(2*S+1)/(S*S+2)),0)
        self.assertCountEqual(window.project.dependencies()[sheet.selected_entry()['result_id']],(first,second))
        self.assertEqual(self.evaluation(window,sheet,'exponential(1+i)'),1+sp.I)
        self.assertIn('exp(',sheet.selected_entry()['answer']['text'])
        self.assertEqual(self.evaluation(window,sheet,'rectangular(r4*conj(r4))'),2)

    def test_z_command_reuses_the_bilateral_roc_in_desktop_tools(self):
        from signallab_pc.result_expressions import send_expression
        from signallab_pc.symbolic import N
        window,sheet=self.worksheet()
        source='(1/2)^n*Step(n)-2^n*Step(-n-1)'
        sheet.input.setPlainText(source)
        sheet.command_button.click()
        sheet.command_dialog.search.setText('Z directa bilateral')
        sheet.command_dialog.insert_button.click()
        self.assertEqual(sheet.input.toPlainText(),f'z_transform({source},n,z)')
        self.evaluation(window,sheet,sheet.input.toPlainText())
        key=sheet.selected_entry()['result_id']
        solved=self.evaluation(window,sheet,'inverse_z_transform(r1,z,n)')
        self.assertEqual(solved.subs(N,-2),-sp.Rational(1,4))
        self.assertEqual(solved.subs(N,2),sp.Rational(1,4))
        send_expression(window,key,'inverse')
        panel=window.pages[ROUTES['transform_lab','z']].panel
        self.assertEqual(panel.mode.currentIndex(),1)
        self.assertEqual(panel.roc.currentIndex(),2)
        self.assertEqual(panel.radius.text(),'1.25')
        send_expression(window,key,'system')
        system=window.pages[ROUTES['system_analysis',0]].panel
        self.assertEqual(system.roc_choice.currentIndex(),2)
        self.assertEqual(system.roc_radius.text(),'1.25')

    def test_cas_dft_reuses_centered_bins_in_desktop_idft(self):
        from signallab_pc.model import Signal
        window,sheet=self.worksheet()
        source=Signal([2-1j,3,-1],-4,metadata={'sample_rate_hz':16.,'time_start_s':-.25})
        key=window.publish(source,operation='Entrada DFT')
        send_to_cas(window,key)
        self.wait_for_calculation(window)
        self.evaluation(window,sheet,'dft(r1,5)')
        spectrum_id=sheet.selected_entry()['result_id']
        sheet.update_numeric_actions()
        next(action for action in sheet.numeric_actions if action.text()=='DFT inversa').trigger()
        self.wait_for_calculation(window)
        route=ROUTES['basic','idft']
        self.assertEqual(window.current_operation,route)
        page=window.pages[route]
        spectrum=page.first.loaded
        self.assertEqual(window.project.dependencies()[page.first.loaded_reference_id],(spectrum_id,))
        self.assertEqual(spectrum.metadata['dft_order'],'centered')
        self.assertEqual(spectrum.metadata['input_clock']['sample_rate_hz'],16.)
        self.assertFalse(page.restore_dft_origin.isHidden())
        window.calculate_active()
        self.wait_for_calculation(window)
        result=page.basic_result.result
        np.testing.assert_allclose(result.values,[2-1j,3,-1,0,0],atol=2e-14)
        self.assertEqual((result.origin,result.metadata['time_start_s']),(-4,-.25))

    def test_correlation_command_reuses_the_lag_formula_as_a_continuous_signal(self):
        from signallab_pc.continuous_expression import sample_continuous
        from signallab_pc.result_expressions import expression_result

        window, sheet = self.worksheet()
        pulse = 'Step(t)-Step(t-1)'
        sheet.input.setPlainText(pulse)
        sheet.command_button.click()
        sheet.command_dialog.search.setText('Correlación continua bilateral')
        sheet.command_dialog.insert_button.click()
        self.assertEqual(sheet.input.toPlainText(),f'correlate({pulse},y,t)')
        self.evaluation(window,sheet,f'correlate({pulse},{pulse},t)')
        key = sheet.selected_entry()['result_id']
        self.assertEqual(expression_result(window.project.get(key)).variable,'tau')
        sheet.send_result('continuous')
        page = window.pages[ROUTES['basic','generate']]
        self.assertEqual(window.current_operation,ROUTES['basic','generate'])
        self.assertEqual(page.source_domain.currentIndex(),1)
        self.assertEqual(page.first._expression_origin[1],key)
        samples = sample_continuous(page.first.expression.text(),-1,.5,5)
        np.testing.assert_allclose(samples.values,[0,.5,1,.5,0])

    def test_transfer_command_handoff_loads_the_exact_digital_model(self):
        from signallab_pc.symbolic import Z,parse

        error = self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error'))
        window,sheet = self.worksheet()
        sheet.command_button.click()
        sheet.command_dialog.search.setText('Transferencia discreta por coeficientes')
        sheet.command_dialog.insert_button.click()
        self.assertEqual(sheet.input.toPlainText(),'tf([b0,b1],[a0,a1],z)')
        value = self.evaluation(window,sheet,'tf([1],[1,-1/2],z)')
        key = sheet.selected_entry()['result_id']
        self.assertEqual(value,2*Z/(2*Z-1))
        sheet.send_result('digital')
        route = ROUTES['system_analysis',0]
        panel = window.pages[route].panel
        self.assertEqual(window.current_operation,route)
        self.assertEqual(panel.domain.currentIndex(),1)
        self.assertEqual(panel.roc_choice.currentIndex(),3)
        self.assertEqual(panel.input_id,key)
        self.assertEqual(sp.cancel(parse(panel.transfer_formula.text())-value),0)
        window.calculate_active()
        self.wait_for_calculation(window)
        error.assert_not_called()

    def test_state_model_from_cas_reaches_the_state_workbench_with_its_clock(self):
        error=self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error'))
        window,sheet=self.worksheet()
        self.evaluation(window,sheet,'tf2ss(z/(z-1/2),z,1/8)')
        root=sheet.selected_entry()['result_id']
        sheet.update_numeric_actions()
        next(action for action in sheet.numeric_actions if action.text()=='Analizar espacio de estados').trigger()
        self.wait_for_calculation(window)
        error.assert_not_called()
        route=ROUTES['state_space','analysis']
        self.assertEqual(window.current_operation,route)
        panel=window.pages[route].panel
        model=panel.read_model()
        self.assertEqual(model.dt,.125)
        np.testing.assert_allclose([model.A.item(),model.B.item(),model.C.item(),model.D.item()],[.5,1,.5,1])
        self.assertEqual(window.project.dependencies()[panel.model_parent],(root,))
        window.calculate_active()
        self.wait_for_calculation(window)
        error.assert_not_called()

    def test_recurrence_handoff_uses_the_first_valid_sample(self):
        from signallab_pc.result_expressions import send_expression
        from signallab_pc.validation import FieldError

        window,sheet=self.worksheet()
        self.evaluation(window,sheet,'recurrence([1,-1/2],1,4,[4])')
        key=sheet.selected_entry()['result_id']
        sheet.send_result('discrete')
        page=window.pages[ROUTES['basic','generate']]
        self.assertEqual(page.first.origin.text(),'4')
        page.first.count.setText('3')
        signal=page.first.read(register=False)
        np.testing.assert_allclose(signal.values,[3,2.5,2.25])
        page.first.origin.setText('3')
        with self.assertRaisesRegex(FieldError,'queda fuera del dominio'):
            page.first.read(register=False)
        send_expression(window,key,'direct')
        panel=window.pages[ROUTES['transform_lab','z']].panel
        self.assertEqual(panel.lower.text(),'4')
        self.assertEqual(panel.upper.text(),'oo')
        panel.lower.setText('-oo')
        with self.assertRaisesRegex(FieldError,'definida desde n=4'):
            panel.validate_fields()

    def test_desktop_ode_keeps_the_forcing_reference_and_solution_domain(self):
        from signallab_pc.cas_transfer import payload
        from signallab_pc.symbolic import T

        error=self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error'))
        window,sheet=self.worksheet()
        self.evaluation(window,sheet,'exp(-t)')
        parent=sheet.selected_entry()['result_id']
        route=ROUTES['symbolic',4]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        with patch.object(window,'choose_record',return_value=parent):
            panel.expression._expression_import.click()
        panel.coefficients.setText('1, 1')
        panel.initial.setText('0')
        window.calculate_active()
        self.wait_for_calculation(window)
        error.assert_not_called()
        key=page.context.output.result_ids[0]
        self.assertEqual(window.project.dependencies()[key],(parent,))
        exported=payload(window.project.get(key))
        self.assertEqual(restore(exported['encoded']),T*sp.exp(-T)*sp.Heaviside(T))
        self.assertEqual(restore(exported['domain_condition']),sp.Symbol('t')>=0)

    def test_laplace_command_and_desktop_inverse_reuse_the_selected_interpretation(self):
        from signallab_pc.result_expressions import send_expression
        from signallab_pc.symbolic import S,T

        error = self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error'))
        window, sheet = self.worksheet()
        source = 'exp(-t)*Step(t)+exp(2*t)*Step(-t)'
        sheet.input.setPlainText(source)
        sheet.command_button.click()
        sheet.command_dialog.search.setText('Laplace bilateral')
        sheet.command_dialog.insert_button.click()
        command = sheet.input.toPlainText()
        self.assertEqual(command,f'laplace({source},t,s,bilateral)')
        transform = self.evaluation(window,sheet,command)
        self.assertEqual(transform,1/(S+1)+1/(2-S))
        parent = sheet.selected_entry()['result_id']
        send_expression(window,parent,'inverse')
        panel = window.pages[ROUTES['transform_lab','laplace']].panel
        self.assertEqual(panel.interpretation.currentIndex(),1)
        self.assertEqual(panel.laplace_roc.currentIndex(),2)
        self.assertEqual(panel.sigma.text(),'1/2')
        window.calculate_active()
        self.wait_for_calculation(window)
        error.assert_not_called()
        request,result,key,_,_ = panel.records[panel.record_key()]
        self.assertEqual(request['sigma'],'1/2')
        self.assertEqual(restore(result['cas_encoded']),sp.exp(-T)*sp.Heaviside(T)+sp.exp(2*T)*sp.Heaviside(-T))
        self.assertEqual(window.project.dependencies()[key],(parent,))
        window.open_cas()
        self.evaluation(window,sheet,'laplace(Dirac(t),t,s)')
        send_expression(window,sheet.selected_entry()['result_id'],'inverse')
        self.assertEqual(panel.interpretation.currentIndex(),0)

    def test_cas_discrete_series_handoff_keeps_the_synthesis_mode(self):
        error=self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error'))
        window,sheet=self.worksheet()
        self.evaluation(window,sheet,'dfs([1+i,2,-3],-5)')
        sheet.update_numeric_actions()
        next(action for action in sheet.numeric_actions if action.text()=='Reconstruir serie discreta').trigger()
        self.wait_for_calculation(window)
        error.assert_not_called()
        route=ROUTES['fourier',5]
        self.assertEqual(window.current_operation,route)
        page=window.pages[route]
        self.assertEqual(page.series_operation.currentIndex(),1)
        record=page.context.source.loaded
        self.assertEqual(record.metadata['input_origin'],-5)
        window.calculate_active()
        self.wait_for_calculation(window)
        error.assert_not_called()
        result=page.panel.result
        np.testing.assert_allclose(result.values,[1+1j,2,-3],atol=2e-14)
        self.assertEqual(result.origin,-5)

    def test_matrix_from_cas_reaches_the_solver_and_roundtrips_as_approximate(self):
        window,sheet=self.worksheet()
        self.evaluation(window,sheet,'matrix([[2,1],[1,2]])')
        matrix_id=sheet.selected_entry()['result_id']
        self.assertTrue(sheet.reuse_result.isEnabled())
        sheet.update_numeric_actions()
        action=next(item for item in sheet.numeric_actions if item.text().endswith('matriz A'))
        action.trigger()
        self.wait_for_calculation(window,timeout_ms=12000)
        route=ROUTES['numerical_matrix',0]
        panel=window.pages[route].panel
        self.assertEqual(panel.matrix_a_id,matrix_id)
        panel.operation.setCurrentIndex(panel.operation.findData('solve'))
        panel.matrix_b.setText('5; 4')
        panel.calculate()
        self.wait_for_calculation(window,timeout_ms=12000)
        computed=next(row['id'] for row in window.project.headers() if row['operation']=='solve')
        self.assertEqual(window.project.dependencies()[computed],(matrix_id,))
        send_to_cas(window,computed)
        self.wait_for_calculation(window,timeout_ms=12000)
        self.assertEqual(sheet.selected_entry()['answer']['result_status'],'approximate')
        imported=restore(sheet.selected_entry()['answer']['encoded_value'])
        solution=imported[sp.Symbol('study')][sp.Symbol('arrays')][sp.Symbol('solution')]
        np.testing.assert_allclose(np.asarray(solution,dtype=float),[[2],[1]],rtol=0,atol=2e-14)
        panel.matrix_a.setText('2, 0; 0, 2')
        self.assertIsNone(panel.matrix_a_id)

    def test_command_palette_keyboard_history_and_new_sheet_restore_the_right_draft(self):
        window,sheet = self.worksheet()
        sheet.calculate()
        QTest.keyClick(sheet.input,Qt.Key.Key_Up,Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(sheet.entries,[])
        sheet.input.setPlainText('2+3')
        sheet.input.selectAll()
        sheet.command_button.click()
        dialog = sheet.command_dialog
        dialog.search.setText('unavailable-test-operator')
        self.assertFalse(dialog.insert_button.isEnabled())
        dialog.search.setText('simplificar')
        dialog.insert_button.click()
        self.assertEqual(sheet.input.toPlainText(),'simplify(2+3)')
        QTest.keyClick(sheet.input,Qt.Key.Key_Return)
        self.wait_for_calculation(window,timeout_ms=12000)
        self.assertEqual(restore(sheet.state['results']['1']),5)
        sheet.command_button.click()
        self.assertIs(sheet.command_dialog,dialog)
        dialog.close()

        sheet.input.setPlainText('integrate(x,')
        sheet.input.moveCursor(QTextCursor.MoveOperation.End)
        QTest.keyClick(sheet.input,Qt.Key.Key_Return,Qt.KeyboardModifier.ShiftModifier)
        multiline = sheet.input.toPlainText()
        self.assertIn('\n',multiline)
        self.assertEqual(len(sheet.entries),1)
        QTest.keyClick(sheet.input,Qt.Key.Key_Up,Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(sheet.input.toPlainText(),'simplify(2+3)')
        QTest.keyClick(sheet.input,Qt.Key.Key_Down,Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(sheet.input.toPlainText(),multiline)
        sheet.follow_link(QUrl('cas-input:1'))
        self.assertEqual(sheet.input.toPlainText(),'simplify(2+3)')
        sheet.input.clear()
        sheet.follow_link(QUrl('cas-result:1'))
        self.assertEqual(sheet.input.toPlainText(),'r1')
        sheet.follow_link(QUrl('cas-view:1'))
        self.assertEqual(len(sheet.formula_dialogs),1)
        sheet.formula_dialogs[-1].close()
        self.assertEqual(sheet.formula_dialogs,[])
        sheet.copy_result()
        self.assertEqual(QApplication.clipboard().text(),'5')
        sheet.check_pending()
        self.assertTrue(sheet.new_button.isEnabled())
        self.question.return_value = QMessageBox.StandardButton.Cancel
        sheet.new_button.trigger()
        self.assertEqual(len(sheet.entries),1)
        records = window.project.headers()
        self.question.return_value = QMessageBox.StandardButton.Yes
        sheet.new_button.trigger()
        self.assertEqual(sheet.session_snapshot()['draft'],'')
        self.assertEqual(sheet.entries,[])
        self.assertIsNone(sheet.state['ans'])
        self.assertEqual(window.project.headers(),records)

    def test_typed_mapping_import_preserves_values_and_rejects_colliding_labels(self):
        window,sheet = self.worksheet()
        data = {'matriz': {'shape':[2,2],'dtype':'complex128',
                           'values':[[1,1],[2,0],[0,3],[4,0]]},
                'piso': {'nonfinite':'-infinity'},
                'coeficiente': {'real':3,'imag':-2},
                'enumeración': [4,{'real':1,'imag':1}]}
        key = window.publish({'report':'Matriz de coeficientes', 'calculated_data':data})
        send_to_cas(window,key)
        self.wait_for_calculation(window,timeout_ms=12000)
        result_id = sheet.selected_entry()['result_id']
        value = restore(sheet.state['results']['1'])
        self.assertEqual(value[sp.Symbol('piso')],-sp.oo)
        self.assertEqual(value[sp.Symbol('coeficiente')],3-2*sp.I)
        self.assertEqual(value[sp.Symbol('matriz')],sp.Matrix([[1+sp.I,2],[3*sp.I,4]]))
        self.assertEqual(self.evaluation(window,sheet,'r1[matriz][1,0] + r1[coeficiente]'),3+sp.I)
        records = {row['id']:row for row in window.project.headers()}
        self.assertEqual(records[result_id]['parents'],[key])
        self.assertEqual(records[sheet.selected_entry()['result_id']]['parents'],[result_id])
        preserved = sheet.state
        before = window.project.headers()
        send_to_cas(window,value={'R-A':1,'R+A':2})
        self.wait_for_calculation(window,timeout_ms=12000)
        self.assertEqual(sheet.entries[-1]['status'],'error')
        self.assertIn('coinciden como R_A',sheet.entries[-1]['error'])
        self.assertIs(sheet.state,preserved)
        self.assertEqual(window.project.headers(),before)

    def test_cancelled_cell_keeps_last_exact_result_and_allows_recovery(self):
        window,sheet = self.worksheet()
        self.assertEqual(self.evaluation(window,sheet,'a:=2/3'),sp.Rational(2,3))
        started,release = Event(),Event()
        preserved = sheet.state
        before = window.project.headers()

        def pending(_request):
            started.set()
            if not release.wait(8):
                raise TimeoutError('Worksheet cancellation was not delivered.')
            return {'error':'Terminado después de la cancelación'}

        with patch('signallab_pc.cas_panel.run_request',side_effect=pending):
            sheet.input.setPlainText('r1^5')
            sheet.calculate()
            try:
                self.assertTrue(started.wait(4))
                sheet.input.setPlainText('r1+1')
                sheet.calculate()
                self.assertEqual(len(sheet.entries),2)
                self.assertEqual(len(sheet.session_snapshot()['entries']),1)
                sheet.new_sheet()
                self.assertEqual(len(sheet.entries),2)
                window.cancel_button.click()
            finally:
                release.set()
            self.wait_for_calculation(window,timeout_ms=12000)
        sheet.check_pending()
        self.assertEqual(sheet.entries[-1]['status'],'error')
        self.assertIn('Cálculo detenido',sheet.entries[-1]['error'])
        self.assertEqual(window.project.headers(),before)
        self.assertIs(sheet.state,preserved)
        self.assertEqual(self.evaluation(window,sheet,'r1+1'),sp.Rational(5,3))

    def test_frequency_reuse_waits_for_units_and_keeps_the_selected_result(self):
        window,sheet = self.worksheet()
        self.evaluation(window,sheet,'1+exp(-i*w)')
        key = sheet.selected_entry()['result_id']
        with patch.object(QInputDialog,'getItem',return_value=('',False)):
            sheet.send_result('frequency')
        self.assertEqual(window.current_operation,CAS_ROUTE)
        self.assertEqual(sheet.selected_entry()['result_id'],key)
        with patch.object(QInputDialog,'getItem',return_value=('rad/muestra',True)):
            sheet.send_result('frequency')
        route = ROUTES['system_analysis',0]
        self.assertEqual(window.current_operation,route)
        panel = window.pages[route].panel
        panel.count.setText('17')
        window.calculate_active()
        self.wait_for_calculation(window,timeout_ms=12000)
        data = panel.frequency_data
        self.assertEqual(data.units,'rad/muestra')
        np.testing.assert_allclose(data.response,1+np.exp(-1j*data.omega),atol=1e-13)
