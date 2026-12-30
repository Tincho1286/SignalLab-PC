"""Import, design and inspect filters through their actual workbench tools."""
import csv
import json
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QFileDialog, QInputDialog

from signallab_pc.filters import Transfer
from signallab_pc.project import Project
from signallab_pc.realization_graph import Block, RealizationGraph, Wire
from signallab_pc.state_space import StateModel
from signallab_pc.symbolic import execute
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class SystemSurfaceContracts(DesktopSessionFixture):
    def test_root_editor_navigation_preserves_roots_and_pointer_anchor(self):
        from PySide6.QtWidgets import QComboBox, QPushButton, QVBoxLayout, QWidget

        window = self.window()
        route = ROUTES['systems', 6]
        window.open_tool(route)
        page = window.pages[route]
        editor, panel = page.pole_editor, page.panel
        panel.fields['zeros'].clear()
        panel.fields['poles'].setText('1/2')
        editor.manual()
        axis = panel.figure.axes[0]
        original = np.array([axis.get_xlim(), axis.get_ylim()])
        holder = QWidget(window)
        layout = QVBoxLayout(holder)
        for _ in range(2):
            editor.install_plot_controls(holder, layout)
        controls = editor.plot_controls
        buttons = {button.text(): button for button in controls.findChildren(QPushButton)}
        buttons['Acercar +'].click()
        np.testing.assert_allclose(axis.get_xlim(), original[0]*.8)
        buttons['Alejar −'].click()
        np.testing.assert_allclose(axis.get_xlim(), original[0])
        anchor = np.array([.25, -.25])
        event = SimpleNamespace(name='motion_notify_event', inaxes=axis, step=1, button=1,
                                xdata=anchor[0], ydata=anchor[1], x=-500, y=-500)
        editor.scroll(event)
        expected = anchor[:, None] + .8*(original-anchor[:, None])
        editor.scroll(SimpleNamespace(inaxes=None))
        editor.zoom(-1)
        np.testing.assert_allclose([axis.get_xlim(), axis.get_ylim()], expected)
        controls.findChild(QComboBox).setCurrentIndex(2)
        self.assertEqual(editor.mode.currentIndex(), 2)
        editor.press(event)
        self.assertIn('punto existente', editor.note.text())
        editor.move(event)
        editor.release(event)
        event.button = 3
        editor.press(event)
        leave = SimpleNamespace(name='axes_leave_event', inaxes=None)
        editor.cursor_event(leave)
        editor.cursor_event(leave)
        self.assertFalse(editor._inside)
        toolbar = panel.canvas.toolbar
        for activate in (toolbar.pan, toolbar.zoom):
            activate()
            editor.cursor_event(event)
            self.assertFalse(editor._inside)
            editor.refresh_cursor()
            editor.choose_mode()
            self.assertFalse(toolbar.mode)
        with patch.object(editor, 'busy', return_value=True):
            editor.refresh_cursor()
            editor.scroll(event)
            editor.manual()
        self.assertEqual(editor.data(), [[], [.5]])
        editor.coordinates.setCurrentIndex(1)
        editor.redraw()
        polar = panel.figure.axes[0]
        radius = polar.get_ylim()
        editor.zoom(0)
        self.assertEqual(polar.get_ylim(), radius)
        editor.remember_view(axis)
        self.assertEqual(editor._saved_view[0], 'polar')
        panel.figure.clear()
        editor.zoom(2)
        self.assertFalse(panel.figure.axes)

    def test_reusing_roots_does_not_publish_an_uncalculated_duplicate(self):
        window = self.window()
        route = ROUTES['systems', 6]
        for source in (Transfer([0, 2], [1, -.75], sample_period_s=.002),
                       Transfer([1, 2], [1, 4], 'analog')):
            key = window.publish(source, operation='Sistema de referencia')
            before = window.project.headers('system')
            window.send_system(source, key, route)
            page = window.pages[route]
            self.assertEqual(window.project.headers('system'), before)
            self.assertEqual(page.context.last_system_id, key)
            self.assertEqual(page.panel.domain.currentIndex(), int(source.domain == 'analog'))
            self.assertEqual(page.pole_editor.data()[1], [.75] if source.domain == 'digital' else [-4])

    def test_root_recalculation_preserves_sections_clock_and_region(self):
        window = self.window()
        route = ROUTES['systems', 6]
        source = Transfer([1], [1], sos=[[1, 0, 0, 1, -.5, 0], [2, -1, 0, 1, -1.5, 0]],
                          sample_period_s=.002, roc={'mode': 'radius', 'radius': 1.})
        key = window.publish(source, operation='Filtro en secciones')
        window.send_system(source, key, route)
        panel = window.pages[route].panel
        panel.design_roots()
        self.wait_for_calculation(window)
        record = window.project.headers('system')[-1]
        self.assertEqual(record['parents'], [key])
        rebuilt = window.project.get(record['id'])
        self.assertEqual(rebuilt.roc, source.roc)
        self.assertEqual(rebuilt.sample_period_s, .002)
        np.testing.assert_array_equal(rebuilt.sos, source.sos)
        panel.fields['gain'].setText('4')
        panel.design_roots()
        self.wait_for_calculation(window)
        changed = window.project.get(window.project.headers('system')[-1]['id'])
        self.assertEqual(changed.sample_period_s, .002)
        self.assertEqual(changed.roc, source.roc)
        np.testing.assert_array_equal(changed.sos[:, 3:], source.sos[:, 3:])
        np.testing.assert_array_equal(changed.sos[1], source.sos[1])
        np.testing.assert_array_equal(changed.sos[0, :3], 2 * source.sos[0, :3])
        w = np.linspace(0, np.pi, 21)
        np.testing.assert_allclose(changed.response(w), 2 * source.response(w), atol=1e-13)
        panel.fields['poles'].setText('0.25')
        panel.design_roots()
        self.wait_for_calculation(window)
        moved = window.project.get(window.project.headers('system')[-1]['id'])
        self.assertEqual(moved.sample_period_s, .002)
        self.assertIsNone(moved.roc)
        np.testing.assert_allclose(moved.poles_zeros()[1], [.25])
        panel.domain.setCurrentIndex(1)
        panel.design_roots()
        self.wait_for_calculation(window)
        analog = window.project.get(window.project.headers('system')[-1]['id'])
        self.assertEqual(analog.domain, 'analog')
        self.assertIsNone(analog.sample_period_s)
        self.assertIsNone(analog.roc)
        self.assertEqual(window.project.get(key).to_document(), source.to_document())

    def analysis(self):
        window = self.window()
        route = ROUTES['system_analysis',0]
        window.open_tool(route)
        return window,window.pages[route].panel

    def test_realization_diagram_exports_and_sends_a_clocked_state_model(self):
        from signallab_pc.symbolic import Z
        import sympy as sp

        window, panel = self.analysis()
        view = panel.realization_view
        view.open_diagram()
        view.send_model('analysis')
        self.assertIsNone(view.diagram)
        source = Transfer([1], [1, -.5], sample_period_s=.25)
        key = window.project.add(source)
        view.set_system(source, key=key)
        view.open_button.click()
        self.app.processEvents()
        diagram = view.diagram
        self.assertTrue(diagram.isVisible())
        scene = diagram.view.scene()
        self.assertTrue(scene.items())
        view.set_system(source, key=key)
        diagram.view.resetTransform()
        diagram.zoom(1.15)
        self.assertAlmostEqual(diagram.view.transform().m11(), 1.15)
        diagram.zoom(100)
        self.assertAlmostEqual(diagram.view.transform().m11(), 1.15)
        for extension in ('json', 'png', 'svg'):
            path = self.path / ('realization.' + extension)
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
                diagram.export()
            self.assertGreater(path.stat().st_size, 100)
        graph = RealizationGraph.from_document(json.loads((self.path/'realization.json').read_bytes()))
        self.assertEqual(sp.simplify(graph.transfer() - Z/(Z-sp.S.Half)), 0)
        with patch.object(QFileDialog, 'getSaveFileName',
                          return_value=(str(self.path/'missing'/'diagram.png'), '')):
            diagram.export()
        self.warning.assert_called_once()
        self.warning.reset_mock()
        diagram.close()
        view.open_button.click()
        self.assertIs(diagram.view.scene(), scene)
        view.period.setText('0')
        view.send_model('analysis')
        self.warning.assert_called_once()
        view.period.setText('.125')
        view.states_button.menu().actions()[0].trigger()
        self.wait_for_calculation(window)
        stored = window.project.headers('state_space')[-1]
        self.assertEqual(stored['parents'], [key])
        self.assertEqual(window.project.get(stored['id']).dt, .125)
        view.set_system(Transfer([1], [1, -.5]), advance=1)
        self.assertFalse(view.open_button.isEnabled())
        self.assertFalse(diagram.isVisible())
        self.assertIn('avance', view.report.toPlainText())
        view.set_system(source, key=key)
        with patch.object(diagram, 'set_realization', side_effect=ValueError('diagrama inválido')):
            view.open_diagram()
        self.assertIn('diagrama inválido', self.warning.call_args.args[-1])
        self.assertFalse(diagram.isVisible())

    def test_loop_plots_share_the_response_and_invalidate_only_after_recalculation(self):
        window, panel = self.analysis()
        with patch('signallab_pc.plot_view.enlarge_plot') as present:
            panel.draw_frequency()
            panel.show_realization()
            panel.show_poles_zeros()
            panel.export_response()
            panel.prepare_root_figure(present)
            panel.prepare_transfer_figure(present)
            panel.prepare_loop_figure('nyquist', present)
            present.assert_not_called()
            self.assertFalse(panel.frequency_export.isEnabled())

            panel.a.setText('1, 1')
            panel.b.setText('1')
            panel.count.setText('21')
            panel.margins.setChecked(True)
            window.calculate_active()
            self.wait_for_calculation(window)
            response = 1 / (1 + 1j * panel.frequency_data.omega)
            for view, (index, canvas) in panel.loop_figures.items():
                panel._result_tab_changed(index)
                self.assertIs(present.call_args.args[0], canvas)
                curve, reference = canvas.figure.axes[0].lines
                if view == 'nyquist':
                    np.testing.assert_allclose(curve.get_xdata(), response.real)
                    np.testing.assert_allclose(curve.get_ydata(), response.imag)
                    np.testing.assert_array_equal(reference.get_xdata(), [-1])
                else:
                    np.testing.assert_allclose(curve.get_xdata(), np.angle(response, deg=True))
                    np.testing.assert_allclose(curve.get_ydata(), 20 * np.log10(abs(response)))
                    np.testing.assert_array_equal(reference.get_ydata(), [0, 0])
                panel._result_tab_changed(index)
                self.assertIs(canvas.figure.axes[0].lines[0], curve)

            with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')) as choose:
                panel.export_response()
                choose.assert_called_once()
            panel.b.setText('2')
            window.calculate_active()
            self.wait_for_calculation(window)
            index, canvas = panel.loop_figures['nyquist']
            panel._result_tab_changed(index)
            np.testing.assert_allclose(canvas.figure.axes[0].lines[0].get_xdata(), 2 * response.real)
            with patch.object(panel.realization_view, 'open_diagram') as open_diagram:
                panel._result_tab_changed(3)
                open_diagram.assert_called_once()

    def test_system_picker_preserves_exact_inputs_and_complex_coefficients(self):
        window, panel = self.analysis()
        source = Transfer([1+2j, -3], [1, -.5], sample_period_s=.004)
        metadata = window.project.add({'request': {'operation': 'other'}})
        with patch.object(window, 'choose_record', return_value=None) as choose:
            panel.choose()
            self.assertIsNone(panel.input_id)
            for request in (None, {'operation': 'system_analysis', 'b': ['1+2*i', '-3'],
                                   'a': ['1', '-1/2']},
                            {'operation': 'system_formula', 'expression': '((1+2*i)*z-3)/(z-1/2)'}):
                parents = [metadata]
                if request:
                    parents.append(window.project.add({'request': request}))
                choose.return_value = window.project.add(source, parents=parents)
                panel.choose()
                self.assertEqual(panel.input_id, choose.return_value)
                if request and 'expression' in request:
                    self.assertEqual(panel.definition_mode.currentIndex(), 1)
                    self.assertEqual(panel.transfer_formula.text(), request['expression'])
                else:
                    self.assertEqual(panel.definition_mode.currentIndex(), 0)
                    if request:
                        self.assertEqual(panel.a.text(), '1, -1/2')
                    else:
                        self.assertIn('coeficientes numéricos', panel.report.toPlainText())
                        self.assertIn('2.0*i', panel.b.text())
                    self.assertEqual(panel._preserved_system.sample_period_s, .004)

    def test_simulation_cancellation_and_clock_for_a_discrete_delay(self):
        window, panel = self.analysis()
        graph = RealizationGraph('digital', RealizationGraph.empty('digital').blocks +
                                 (Block(3, 'transfer', 180, 0, formula='1/z'),),
                                 (Wire(1, 3), Wire(3, 2)))
        panel.simulate_diagram()
        panel.definition_mode.setCurrentIndex(3)
        with patch('signallab_pc.realization_editor.RealizationEditor.exec', return_value=False):
            panel.calculate()
        self.assertIsNone(panel.diagram_input.graph)
        panel.load_diagram(graph)
        window.calculate_active()
        self.wait_for_calculation(window)
        before = window.project.headers()
        with patch.object(QInputDialog, 'getText', return_value=('', False)) as clock:
            panel.simulate_diagram()
            clock.assert_called_once()
            self.assertEqual(window.project.headers(), before)
            clock.return_value = ('1/48000', True)
            panel.simulate_diagram()
            self.wait_for_calculation(window)
        models = [window.project.get(r['id']) for r in window.project.headers() if r not in before]
        model, = [value for value in models if isinstance(value, StateModel)]
        self.assertAlmostEqual(model.dt, 1/48000)
        np.testing.assert_allclose(model.D, [[0]])
        np.testing.assert_allclose(model.C @ model.B, [[1]])
        np.testing.assert_allclose(model.C @ model.A @ model.B, [[0]])

    def test_figure_launcher_keeps_calculated_views_after_switching_workspace_layout(self):
        from PySide6.QtTest import QTest

        window = self.window()
        window.resize(800,600)
        window.show()
        route = ROUTES['system_analysis',0]
        window.open_tool(route)
        page = window.pages[route]
        panel = page.panel
        panel.count.setText('31')
        self.app.processEvents()
        self.assertTrue(page.workspace.compact)
        window.calculate_active()
        self.wait_for_calculation(window,12000)
        measurement = panel.measurements
        panel.result_tabs.setCurrentIndex(panel.measurements_index)
        measurement.points.setText('1')
        measurement.calculate_button.click()
        self.wait_for_calculation(window,12000)
        reading, = measurement.result['rows']
        self.assertAlmostEqual(reading['magnitude'],1/np.sqrt(2))
        self.assertAlmostEqual(reading['delay'],0.5)

        launcher = page.workspace.results.graph_launcher
        for width,compact in ((800,True),(1200,False),(800,True)):
            with self.subTest(width=width):
                window.resize(width,600)
                QTest.qWait(30)
                self.assertEqual(page.workspace.compact,compact)
                self.assertTrue(launcher.isEnabled())
                entries = {entry[0]():entry for entry in launcher.available()}
                self.assertIn(panel.canvas,entries)
                self.assertIn(measurement.canvas,entries)
                launcher.open_entry(entries[measurement.canvas])
                self.assertTrue(measurement.canvas._signallab_window.isVisible())
                measurement.canvas._signallab_window.hide()

    def test_project_import_selects_the_last_system_and_rejects_unrelated_records(self):
        window,panel = self.analysis()
        panel.count.setText('21')
        unrelated = Project()
        unrelated.add({'report':'Apuntes de muestreo'})
        path = self.path/'sin-sistema.json'
        unrelated.save(path)
        panel.system_import.open_file(path)
        self.assertIn('no contiene una definición',self.warning.call_args.args[-1])
        self.assertEqual(window.project.headers(),[])

        request = dict(operation='system_formula',expression='z/(z-1/2)',domain='digital')
        result = execute(request)
        request['roc_spec'] = {'mode':'right'}
        result['sample_period_s'] = .125
        external = Project()
        external.add(Transfer([3],[1,1],'analog','Sistema anterior'))
        origin = external.add({'report':'Notas de la identificación'})
        external.add(dict(request=request,result=result),parents=[origin])
        external.add({'report':'Comentario más reciente'})
        path = self.path/'sistemas.json'
        external.save(path)
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'JSON')):
            panel.system_import.open_file()
        self.assertEqual(panel.definition_mode.currentIndex(),1)
        self.assertEqual(panel.domain.currentIndex(),1)
        definitions = window.project.headers()
        self.assertEqual(definitions[-1]['operation'],'Importación de definición de sistema')
        stored_key = definitions[-1]['id']
        selected = window.project.get(stored_key)
        self.assertEqual(selected['request']['expression'],request['expression'])
        window.calculate_active()
        self.wait_for_calculation(window,timeout_ms=12000)
        frequency = panel.frequency_data
        self.assertIsNotNone(frequency)
        z = np.exp(1j*frequency.omega)
        np.testing.assert_allclose(frequency.response,z/(z-.5),atol=1e-13)
        self.assertEqual(panel.system.sample_period_s,.125)
        self.assertEqual(panel.system.roc,{'mode':'right'})
        self.assertEqual(window.project.describe(stored_key)['kind'],'calculation')

    def test_zero_transfer_explains_undefined_phase_then_draws_and_exports_margins(self):
        window,panel = self.analysis()
        panel.b.setText('0')
        panel.a.setText('1')
        panel.count.setText('13')
        window.calculate_active()
        self.wait_for_calculation(window,timeout_ms=12000)
        response = panel.frequency_data
        self.assertTrue(np.all(response.response==0))
        self.assertFalse(np.isfinite(response.phase).any())
        panel.magnitude_scale.setCurrentIndex(1)
        self.assertIn('Módulo cero',panel.figure.axes[0].texts[0].get_text())
        self.assertIn('Ángulo no definido',panel.figure.axes[1].texts[0].get_text())

        panel.margins.setChecked(True)
        panel.frequency_scale.setCurrentIndex(1)
        panel.w0.setText('1/10')
        panel.w1.setText('8')
        panel.count.setText('81')
        panel.b.setText('16')
        panel.a.setText('1, 3, 3, 1')
        window.calculate_active()
        self.wait_for_calculation(window,timeout_ms=12000)
        response = panel.frequency_data
        expected_gain = np.sqrt(16**(2/3)-1)
        expected_phase = np.sqrt(3)
        gain, = response.margins['gain_crossings']
        phase, = response.margins['phase_crossings']
        self.assertAlmostEqual(gain['frequency'],expected_gain,places=6)
        self.assertAlmostEqual(phase['frequency'],expected_phase,places=6)
        self.assertEqual(panel.figure.axes[0].get_xscale(),'log')
        self.assertIn('Cruce de ganancia',panel.figure.axes[0].get_legend_handles_labels()[1])
        panel.response_components.setCurrentIndex(1)
        np.testing.assert_allclose(panel.figure.axes[1].lines[0].get_ydata(),
                                   (16/(1+1j*response.omega)**3).imag,atol=1e-13)
        target = self.path/'margenes'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(target),'Tabla CSV')):
            panel.export_response()
        with target.with_suffix('.csv').open(newline='',encoding='utf-8-sig') as stream:
            rows = list(csv.reader(line for line in stream if not line.startswith('#')))
        self.assertEqual(len(rows),1+len(response.omega))
        self.assertTrue(all(np.isfinite(float(row[0])) for row in rows[1:]))

    def test_existing_roots_open_without_frequency_data_and_are_cached(self):
        window,panel = self.analysis()
        system = Transfer([1,0],[1,-.5],name='Filtro con retardo')
        key = window.publish(system)
        window.open_root_analysis(system,key)
        self.wait_for_calculation(window,timeout_ms=12000)
        self.assertIsNone(panel.frequency_data)
        self.assertIs(panel.result_tabs.currentWidget(),panel.roots_view)
        self.assertFalse(panel.frequency_export.isEnabled())
        self.assertIs(panel.system,system)
        cached = panel._roots_cache
        self.assertIs(cached[0],system)
        before = window.project.headers()
        panel.show_poles_zeros()
        self.assertIs(panel._roots_cache[2],cached[2])
        self.assertEqual(window.project.headers(),before)

    def test_phase_tool_rejects_analog_sources_and_keeps_a_digital_expression_exact(self):
        from signallab_pc.transfer_input import read_system

        window = self.window()
        route = ROUTES['course_tools','phase']
        window.open_tool(route)
        panel = window.pages[route].panel
        analog_transfer = Transfer([1],[1,2],'analog','Filtro analógico')
        wrong = self.path/'analogico.json'
        wrong.write_text(json.dumps(analog_transfer.to_document()),encoding='utf-8')
        panel.system_import.open_file(wrong)
        self.assertIn('dominio no corresponde',self.warning.call_args.args[-1])
        self.assertEqual(window.project.headers(),[])
        request = dict(operation='system_formula',expression='1/(s+2)',domain='analog')
        analog = window.publish(dict(request=request,result=execute(request)))
        panel.system_import.load_result(analog)
        self.assertIn('otro dominio',self.warning.call_args.args[-1])
        self.assertEqual(len(window.project.headers()),1)

        request = dict(operation='system_formula',expression='(z+2)/(z-1/2)',domain='digital')
        result = execute(request)
        result['sample_period_s']=.25
        request['roc_spec']={'mode':'right'}
        key = window.publish(dict(request=request,result=result))
        panel.system_import.load_result(key)
        self.wait_for_calculation(window,timeout_ms=12000)
        self.assertEqual(panel.definition_mode.currentIndex(),1)
        self.assertEqual(panel.transfer_formula.text(),result['transfer'])
        system = read_system(panel)
        self.assertEqual(system.sample_period_s,.25)
        self.assertEqual(system.roc,{'mode':'right'})
        self.assertEqual(window.project.headers()[-1]['parents'],[key])
        z = np.exp(1j*np.array([0,.4,1.2]))
        np.testing.assert_allclose(system.response([0,.4,1.2]),(z+2)/(z-.5),atol=1e-13)

    def test_polar_editor_adds_a_negative_zero_and_removes_a_conjugate_pair(self):
        window = self.window()
        route = ROUTES['systems',6]
        window.open_tool(route)
        page = window.pages[route]
        panel,editor = page.panel,page.pole_editor
        panel.fields['zeros'].clear()
        panel.fields['poles'].setText('i/2, -i/2')
        editor.pairs.setChecked(True)
        editor.coordinates.setCurrentIndex(1)
        editor.manual()
        axis = panel.figure.axes[0]
        before = axis.get_ylim()[1]
        editor.zoom(2)
        self.assertAlmostEqual(axis.get_ylim()[1],2*before)

        def event(x,y,name='button_press_event'):
            axis = panel.figure.axes[0]
            px,py = axis.transData.transform((x,y))
            return SimpleNamespace(button=1,inaxes=axis,xdata=x,ydata=y,x=px,y=py,name=name)

        editor.mode.setCurrentIndex(1)
        editor.cursor_event(event(np.pi,2,'axes_enter_event'))
        self.assertIn('agregar un cero',editor.note.text())
        editor.press(event(np.pi,2))
        self.wait_for_calculation(window,timeout_ms=12000)
        self.assertEqual(editor.data()[0],[-2])
        self.assertEqual(editor.data()[1],[.5j,-.5j])
        editor.mode.setCurrentIndex(3)
        editor.press(event(np.pi/2,.5))
        self.wait_for_calculation(window,timeout_ms=12000)
        self.assertEqual(editor.data(),[[-2],[]])
        key = window.project.headers('system')[-1]['id']
        system = window.project.get(key)
        omega = np.array([0.,.3,1.])
        np.testing.assert_allclose(system.response(omega),np.exp(1j*omega)+2,atol=1e-13)
        editor.cursor_event(SimpleNamespace(name='axes_leave_event',inaxes=None))
        self.assertFalse(editor._inside)
