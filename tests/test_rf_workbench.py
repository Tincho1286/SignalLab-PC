from unittest.mock import patch

import numpy as np
from numpy.testing import assert_allclose
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QInputDialog

from signallab_pc.rf_storage import load_network
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class RFWorkbenchTests(DesktopSessionFixture):
    def test_touchstone_sources_survive_archive_and_flow_without_the_external_files(self):
        from hashlib import sha256
        from signallab_pc import session
        from signallab_pc.session_desktop import capture
        from signallab_pc.touchstone import read_touchstone, write_touchstone
        from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, workflow_definition

        paths = [self.path/'izquierda.ts', self.path/'derecha.ts']
        header = ('[Version] 2.0\n# GHz S RI R 50\n[Number of Ports] 2\n'
                  '[Number of Frequencies] 2\n')
        paths[0].write_text(header + '[Two-Port Data Order] 21_12\n[Reference] 50 75\n'
                            '[Network Data]\n.1 0 0 .5 -.125 .1 .2 0 0\n'
                            '.2 0 0 .4 .3 .2 0 0 0\n[End]\n', encoding='ascii')
        paths[1].write_text(header + '[Two-Port Data Order] 12_21\n[Reference] 75 100\n'
                            '[Network Data]\n.1 0 0 .25 0 .6 .1 0 0\n'
                            '.2 0 0 .3 -.1 .5 -.1 0 0\n[End]\n', encoding='ascii')
        fingerprints = [sha256(path.read_bytes()).hexdigest() for path in paths]
        expected = np.zeros((2,2,2), complex)
        expected[:,0,1] = [(0.1+.2j)*.25, .2*(.3-.1j)]
        expected[:,1,0] = [(.5-.125j)*(.6+.1j), (.4+.3j)*(.5-.1j)]

        window = self.window()
        panel = self.panel(window, 'network')
        panel.mode.setCurrentIndex(panel.mode.findData('cascade'))
        for index, path in enumerate(paths):
            panel._set_input(index, path, None)
        panel.calculate()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        self.assertFalse(panel.state.property('resultStale'))
        left, right = (selection[1] for selection in panel.inputs)
        self.assertEqual([load_network(window.project, key).metadata['source_sha256']
                          for key in (left, right)], fingerprints)
        assert_allclose(load_network(window.project,panel.active_record).values, expected, atol=1e-15)

        archive = self.path/'redes.slproj'
        session.save(archive,window.project,capture(window))
        for path in paths:
            path.write_text('Contenido externo sustituido', encoding='ascii')
        reopened = self.window()
        self.assertTrue(reopened.sessions.open_path(archive))
        panel = reopened.pages[ROUTES['rf','network']].panel
        self.assertEqual([selection[1] for selection in panel.inputs], [left, right])
        panel.calculate()
        self.wait_for_calculation(reopened)
        self.warning.assert_not_called()
        assert_allclose(load_network(reopened.project,panel.active_record).values, expected, atol=1e-15)

        project = reopened.project
        flow = WorkflowDefinition(dict(schema=1, title='Cascada de redes importadas',
            inputs=['left','right'], steps=[dict(id='series', operation='rf_cascade',
            inputs=['left','right'], parameters={})], outputs=['series']))
        run = run_workflow(project, flow, {'left':left,'right':right})
        self.assertEqual(workflow_definition(project, run.result_id)[1], {'left':left,'right':right})
        network = load_network(project, run.outputs['series'])
        self.assertEqual(project.dependencies()[run.outputs['series']], (left, right))
        np.testing.assert_array_equal(network.frequencies_hz, [1e8, 2e8])
        np.testing.assert_array_equal(network.reference_ohm, [[50, 100], [50, 100]])
        assert_allclose(network.values, expected, atol=1e-15)
        exported = self.path/'cascada.ts'
        write_touchstone(exported, network)
        imported = read_touchstone(exported)
        np.testing.assert_array_equal(imported.frequencies_hz, network.frequencies_hz)
        np.testing.assert_array_equal(imported.reference_ohm, network.reference_ohm)
        np.testing.assert_array_equal(imported.values, network.values)

    def test_finished_import_does_not_replace_a_file_selected_during_calculation(self):
        first, second = (self.path/name for name in ('first.s1p', 'second.s1p'))
        first.write_text('# Hz S RI R 50\n1 .25 0\n', encoding='ascii')
        second.write_text('# Hz S RI R 50\n1 .75 0\n', encoding='ascii')
        window = self.window()
        panel = self.panel(window, 'network')
        panel._set_input(0, first, None)
        panel.calculate()
        panel._set_input(0, second, None)
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        self.assertEqual(panel.inputs[0], (second, None))
        self.assertTrue(panel.state.property('resultStale'))
        self.assertEqual(load_network(window.project, panel.active_record).values[0,0,0], .25)
        panel.calculate()
        self.wait_for_calculation(window)
        self.assertFalse(panel.state.property('resultStale'))
        self.assertEqual(load_network(window.project, panel.inputs[0][1]).values[0,0,0], .75)

    def test_library_network_examples_use_the_packaged_touchstone_and_known_matrices(self):
        from signallab_pc.guide_context import configured_guide
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        window=self.window()
        route=ROUTES['rf','network']
        cases=[case for case in guided_example_records() if case['id'].startswith('red-atenuador-')]
        self.assertEqual(len(cases),6)
        for case in cases:
            with self.subTest(example=case['id']):
                apply_example(window,case)
                page=window.pages[route]
                panel=page.panel
                self.assertEqual(configured_guide(route,page).operation.key,case['guide'])
                previous=panel.active_result
                window.calculate_active()
                self.wait_for_calculation(window)
                result=panel.active_result
                self.assertIsNot(result,previous)
                network=result.network
                mode=case['form']['mode']
                if mode=='convert':
                    expected=np.array([[250,200],[200,250]])/3
                    self.assertEqual(network.representation,'Z')
                elif mode=='renormalize':
                    expected=np.array([[-5,16],[16,-5]])/33
                    assert_allclose(network.reference_ohm,75)
                elif mode=='cascade':
                    expected=np.array([[0,.25],[.25,0]])
                elif mode=='terminate':
                    expected=np.zeros((1,1))
                else:
                    expected=np.array([[0,.5],[.5,0]])
                assert_allclose(network.values,np.broadcast_to(expected,network.values.shape),atol=1e-12)
                if mode=='interpolate':
                    assert_allclose(network.frequencies_hz,[99998500,100000500])
        self.warning.assert_not_called()

    def panel(self,window,task):
        route=ROUTES['rf',task]
        window.open_tool(route)
        return window.pages[route].panel

    def test_network_picker_and_touchstone_export_preserve_the_complex_reference(self):
        from signallab_pc.model import Signal
        from signallab_pc.touchstone import read_touchstone

        window = self.window()
        panel = self.panel(window, 'network')
        panel._reuse()
        self.assertFalse(panel.reuse_menu.actions())
        panel._select_project(0)
        self.assertIn('Todavía no hay redes', window.statusBar().currentMessage())
        path = self.path/'input.s1p'
        path.write_text('# MHz S RI R 75\n1 .25 -.5\n2 .125 .25\n', encoding='ascii')
        with patch.object(QFileDialog, 'getOpenFileName', return_value=('', '')) as choose:
            panel._select_file(0)
            self.assertIsNone(panel.inputs[0])
            choose.return_value = (str(path), '')
            panel._select_file(0)
        self.assertEqual(panel.snapshot_network_sources(set()), {'0': {'path': str(path)}})
        panel.restore_network_sources({'1': {'path': str(path)}}, window.project)
        self.assertEqual(panel.inputs[1], (path, None))
        original = panel.inputs.copy()
        key = window.project.add(Signal([1, 2]))
        for bad in ({'2': {'path': str(path)}}, {'1': {}}, {'0': {'record': key}}, {'0': {'path': ' '}}):
            with self.assertRaises(ValueError):
                panel.restore_network_sources(bad, window.project)
            self.assertEqual(panel.inputs, original)
        panel.mode.setCurrentIndex(panel.mode.findData('analyze'))
        panel.calculate()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        record = panel.active_record
        panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('polar'))
        magnitude, phase = panel.figure.axes
        self.assertTrue(magnitude.get_shared_x_axes().joined(magnitude, phase))
        values = np.array([.25 - .5j, .125 + .25j])
        assert_allclose(magnitude.lines[0].get_xdata(), [1e6, 2e6])
        assert_allclose(magnitude.lines[0].get_ydata(), np.abs(values))
        assert_allclose(phase.lines[0].get_ydata(), np.angle(values))
        panel.canvas.draw()
        probe = panel.canvas._signallab_probe
        amplitude, angle = (probe.trace_by_key[id(axis.lines[0])] for axis in (magnitude, phase))
        probe.focus(amplitude, 1e6, 'a')
        probe.focus(amplitude, 2e6, 'b')
        assert_allclose(probe.a[angle.key], (1e6, np.angle(values[0])))
        assert_allclose(probe.b[angle.key], (2e6, np.angle(values[1])))
        self.assertEqual(panel.active_record, record)
        panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('complex'))
        real, imag = panel.figure.axes[0].lines
        assert_allclose(real.get_ydata(), [.25, .125])
        assert_allclose(imag.get_ydata(), [-.5, .25])
        with patch.object(QInputDialog, 'getItem', return_value=('', False)) as choose:
            panel._select_project(1)
            self.assertEqual(panel.inputs[1], (path, None))
            choose.return_value = (choose.call_args.args[3][0], True)
            panel._select_project(1)
        self.assertIsNotNone(panel.inputs[1][1])
        assert_allclose(load_network(window.project, panel.inputs[1][1]).values[:, 0, 0],
                        [.25-.5j, .125+.25j])
        out = self.path/'exported.ts'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')) as save:
            panel._export()
            self.assertFalse(out.exists())
            save.return_value = (str(out), '')
            panel._export()
        exported = read_touchstone(out)
        assert_allclose(exported.reference_ohm, 75)
        assert_allclose(exported.frequencies_hz, [1e6, 2e6])
        assert_allclose(exported.values[:, 0, 0], [.25-.5j, .125+.25j])

    def test_invalid_references_and_port_selections_cannot_publish_an_rf_network(self):
        window = self.window()
        panel = self.panel(window, 'network')
        panel.mode.setCurrentIndex(panel.mode.findData('define'))
        panel.network_matrices.frequency.setText('100e6')
        reference = panel.editors['reference']
        for value in ('50+2i', '50,0', '50,75,100'):
            reference.setText(value)
            with self.assertRaises(ValueError):
                panel._settings()
        panel.mode.setCurrentIndex(panel.mode.findData('terminate'))
        panel.editors['keep'].setText('1.5')
        with self.assertRaisesRegex(ValueError, 'enteros'):
            panel._settings()
        panel.editors['keep'].setText('1')
        with self.assertRaisesRegex(ValueError, 'Cargá las redes'):
            panel._settings()
        with self.assertRaisesRegex(ValueError, 'una o dos'):
            panel.load_example_form({'example_networks': 3})
        self.assertFalse(window.project.headers())

    def test_matching_grid_keeps_the_design_frequency_and_displays_standing_waves(self):
        window = self.window()
        panel = self.panel(window, 'line')
        panel.mode.setCurrentIndex(panel.mode.findData('match'))
        panel.editors['method'].setCurrentIndex(panel.editors['method'].findData('quarter_wave'))
        panel.editors['load'].setText('100')
        panel.editors['minimum'].setText('500e6')
        panel.editors['maximum'].setText('1500e6')
        panel.editors['points'].setText('5')
        for center, expected in ((1e9, 5), (1.1e9, 6), (2e9, 5)):
            panel.editors['frequency_hz'].setText(str(center))
            request, _, _ = panel._settings()
            grid = request.parameters['frequencies_hz']
            self.assertEqual(len(grid), expected)
            self.assertEqual(grid.count(center), int(center <= 1.5e9))
            self.assertEqual(grid, sorted(grid))
        panel.editors['frequency_hz'].setText('1e9')
        panel.calculate()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        network, record = panel._selected_network()
        self.assertEqual(record, panel.active_record)
        self.assertEqual(network.frequencies_hz[2], 1e9)
        panel.mode.setCurrentIndex(panel.mode.findData('line'))
        panel.editors['load'].setText('100')
        panel.editors['attenuation_db_per_m'].setText('0')
        panel.calculate()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        panel.channel.setCurrentIndex(panel.channel.findData(2))
        panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('standing'))
        axis, = panel.figure.axes
        self.assertIn('Distancia', axis.get_xlabel())
        curve, = axis.lines
        distance = curve.get_xdata()
        assert_allclose(distance[[0, -1]], [0, .1])
        beta = 2*np.pi*1e9/(.8*299792458)
        assert_allclose(curve.get_ydata(), np.abs(1+np.exp(-2j*beta*distance)/3), atol=1e-12)

    def test_rf_network_definition_publishes_and_reuses_the_result(self):
        window=self.window()
        panel=self.panel(window,'network')
        panel.mode.setCurrentIndex(panel.mode.findData('define'))
        panel.editors['reference'].setText('50,75')
        matrices=panel.network_matrices
        matrices.frequency.setText('3e6')
        self.app.clipboard().setText('0\t0.01\n0.5\t0')
        QTest.keyClick(matrices.matrix.table,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
        matrices.add_button.click()
        matrices.frequency.setText('1e6')
        self.app.clipboard().setText('0\t0.02\n0.7+0.1i\t0')
        QTest.keyClick(matrices.matrix.table,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
        matrices.selector.setCurrentIndex(0)
        self.assertEqual(matrices.frequency.text(),'3e6')
        self.assertEqual(matrices.matrix.model.data(matrices.matrix.model.index(1,0)),'0.5')
        panel.calculate()
        self.wait_for_calculation(window)
        net=load_network(window.project,panel.active_record)
        assert_allclose(net.frequencies_hz,[1e6,3e6])
        assert_allclose(net.values[:,1,0],[.7+.1j,.5])
        assert_allclose(net.values[:,0,1],[.02,.01])
        matrices.matrix.model.setData(matrices.matrix.model.index(1,0),'0.6')
        self.assertTrue(panel.state.property('resultStale'))
        self.assertTrue(panel.canvas._signallab_has_plot_result)
        previous=panel.active_record
        panel.mode.setCurrentIndex(panel.mode.findData('renormalize'))
        panel._set_input(0,net.name,previous)
        panel.editors['new_reference'].setText('50')
        panel.calculate()
        self.wait_for_calculation(window)
        self.assertNotEqual(previous,panel.active_record)
        assert_allclose(load_network(window.project,panel.active_record).reference_ohm,50)
        self.assertIn('Frecuencias',panel.report.toPlainText())
        result=panel.active_record
        window.focus_result(result)
        self.assertTrue(window.reuse_selection.isEnabled())
        self.assertIn('Huella de matrices',window.project_details.toPlainText())
        window.prepare_selected_reuse()
        next(action for action in window.reuse_actions if 'Analizar' in action.text()).trigger()
        self.assertEqual(panel.inputs[0][1],result)
        self.assertEqual(panel.mode.currentData(),'analyze')
        panel._reuse()
        flows=next(action.menu() for action in panel.reuse_menu.actions() if action.text()=='Flujos')
        rf=next(action.menu() for action in flows.actions() if action.text()=='RF y microondas')
        cascade=next(action for action in rf.actions() if action.text().endswith('Red RF de entrada'))
        cascade.trigger()
        builder=window._workflow_builder
        self.addCleanup(builder.discard)
        step,=builder.draft.steps
        self.assertEqual(step['operation'],'rf_cascade')
        self.assertEqual(builder.draft.bindings[step['inputs'][0]],result)
        self.assertEqual(step['inputs'][1],'')

    def test_matching_chart_contains_smith_grid_and_reflection_marker(self):
        window=self.window()
        panel=self.panel(window,'line')
        panel.mode.setCurrentIndex(panel.mode.findData('match'))
        panel.editors['method'].setCurrentIndex(panel.editors['method'].findData('quarter_wave'))
        panel.editors['load'].setText('100')
        panel.calculate()
        self.wait_for_calculation(window)
        self.assertIn('Longitud de línea',panel.report.toPlainText())
        panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('admittance'))
        axis=panel.figure.axes[0]
        from signallab_pc.probe_data import SmithPointer, collect
        pointer,=collect(panel.figure)
        self.assertIsInstance(pointer,SmithPointer)
        f,gamma=pointer.frequency,pointer.reflection
        panel.canvas.draw()
        probe=panel.canvas._signallab_probe
        self.assertTrue(probe.action.isVisible())
        at=np.flatnonzero(f==1e9)[0]
        assert_allclose(gamma[at],0,atol=1e-15)
        from types import SimpleNamespace
        probe.motion(SimpleNamespace(inaxes=axis,xdata=gamma[at].real,ydata=gamma[at].imag),force=True)
        self.assertEqual(probe.live[pointer.key][2],at)
        self.assertIn('1000000000 Hz',probe.hint.text())
        self.assertIn('Ω',probe.hint.text())
        probe.pin('a')
        marker=probe.a.copy()
        probe.motion(SimpleNamespace(inaxes=axis,xdata=-.9,ydata=.7),force=True)
        self.assertEqual(probe.a,marker)
        self.assertIn('Posición libre',probe.hint.text())
        self.assertEqual(list(axis.texts),[])
        panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('reflection'))
        panel.canvas.draw()
        self.assertTrue(panel.canvas._signallab_probe.action.isVisible())

    def test_network_form_context_and_session_preserve_multiple_matrices(self):
        from signallab_pc.session_fields import snapshot_page, restore_page

        window=self.window()
        panel=self.panel(window,'network')
        route=ROUTES['rf','network']
        panel.mode.setCurrentIndex(panel.mode.findData('define'))
        matrices=panel.network_matrices
        matrices.frequency.setText('100e6')
        matrices.matrix.model.setData(matrices.matrix.model.index(1,0),'0.8+0.1j')
        matrices.add_button.click()
        matrices.frequency.setText('200e6')
        matrices.matrix.model.setData(matrices.matrix.model.index(0,1),'0.02')
        self.assertIn('S₂₁',matrices.note.text())
        self.assertEqual(matrices.matrix.model.headerData(1,Qt.Orientation.Vertical),'Puerto 2')
        representation=panel.editors['representation']
        representation.setCurrentIndex(representation.findData('ABCD'))
        self.assertFalse(matrices.ports.isEnabled())
        self.assertIn('A, B',matrices.note.text())
        representation.setCurrentIndex(representation.findData('S'))
        self.assertTrue(matrices.ports.isEnabled())
        panel.mode.setCurrentIndex(panel.mode.findData('convert'))
        conversion=panel.editors['conversion_representation']
        conversion.setCurrentIndex(conversion.findData('ABCD'))
        panel.mode.setCurrentIndex(panel.mode.findData('renormalize'))
        panel.editors['new_reference'].setText('75')
        panel.mode.setCurrentIndex(panel.mode.findData('define'))
        self.assertEqual(representation.currentData(),'S')
        self.assertEqual(panel.editors['reference'].text(),'50')
        panel.calculate()
        self.wait_for_calculation(window)
        record=panel.active_record
        panel._set_input(0,'Red RF',record)
        panel._set_input(1,self.path/'no-se-lee-al-restaurar.s2p',None)
        draft=snapshot_page(window.pages[route],{record})

        restored=self.window()
        restored.project=window.project
        restored_panel=self.panel(restored,'network')
        restore_page(restored.pages[route],draft,restored.project)
        self.assertEqual(restored_panel.mode.currentData(),'define')
        self.assertEqual(restored_panel.network_matrices.draft(),matrices.draft())
        self.assertEqual(restored_panel.inputs[0][1],record)
        self.assertEqual(restored_panel.inputs[1][0],self.path/'no-se-lee-al-restaurar.s2p')
        self.assertIsNone(restored_panel.active_record)
        restored.open_help()
        guide=restored.pages['menu','Biblioteca'].guide_context.operation
        self.assertEqual(guide.key,'definir')

    def test_line_plots_reflection_and_vswr_on_the_real_frequency_band(self):
        window=self.window()
        panel=self.panel(window,'line')
        panel.editors['load'].setText('82')
        panel.calculate()
        self.wait_for_calculation(window)
        gamma=(82-50)/(82+50)
        for mode,expected in (('reflection',20*np.log10(gamma)),('vswr',82/50)):
            with self.subTest(mode=mode):
                panel.figure_choice.setCurrentIndex(panel.figure_choice.findData(mode))
                axis,=panel.figure.axes
                curve,=axis.lines
                assert_allclose(curve.get_xdata()[[0,-1]],[5e8,1.5e9])
                assert_allclose(curve.get_ydata(),expected,atol=1e-12)
                self.assertLessEqual(axis.get_xlim()[0],5e8)
                self.assertGreaterEqual(axis.get_xlim()[1],1.5e9)

    def test_line_reveals_an_invalid_advanced_input_and_keeps_the_draft(self):
        window=self.window()
        window.show()
        panel=self.panel(window,'line')
        field=panel.editors['points']
        self.assertFalse(panel.options.button.isChecked())
        panel.editors['load'].setText('82')
        field.setText('1')
        panel.calculate()
        self.assertTrue(panel.options.button.isChecked())
        self.assertTrue(field.property('inputError'))
        self.assertEqual(field.text(),'1')
        self.assertEqual(panel.editors['load'].text(),'82')
        self.assertIsNone(panel.active_record)
        field.setText('5')
        panel.options.button.setChecked(False)
        panel.calculate()
        self.wait_for_calculation(window)
        panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('vswr'))
        curve,=panel.figure.axes[0].lines
        self.assertEqual(len(curve.get_xdata()),5)

    def test_library_line_examples_match_transmission_and_circuit_equations(self):
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        def transform_line(load, impedance, phase):
            cosine, sine = np.cos(phase), np.sin(phase)
            return (load*cosine + 1j*impedance*sine)/(cosine + 1j*load*sine/impedance)

        window = self.window()
        route = ROUTES['rf','line']
        cases = [item for item in guided_example_records() if item['id'].startswith('rf-line-')]
        self.assertEqual(len(cases),10)
        for example in cases:
            with self.subTest(case=example['id']):
                apply_example(window,example)
                page = window.pages[route]
                panel = page.panel
                guide = configured_guide(route,page).operation
                self.assertEqual(guide.key,example['guide'])
                self.assertEqual(field_in_focus(page,panel.editors['load'],guide),guide.field_labels['load'])
                previous = panel.active_result
                window.calculate_active()
                self.wait_for_calculation(window)
                self.assertIsNot(panel.active_result,previous)
                self.assertTrue(panel.canvas._signallab_has_plot_result)
                request = panel.active_result.request
                data = panel.active_result.data
                mode = example['form']['mode']
                self.assertEqual(request.operation,mode)
                if mode == 'line':
                    assert_allclose(abs(data.input_reference_reflection),32/132)
                    assert_allclose(data.input_reference_vswr,82/50)
                    assert_allclose(data.intrinsic_loss_db,0)
                elif mode == 'rlgc':
                    assert_allclose(data.phase_velocity_m_s,2e8)
                    assert_allclose(data.characteristic_ohm,50)
                    assert_allclose(data.input_reference_vswr,1)
                elif mode == 'match':
                    for design,response in zip(data['designs'],data['responses'],strict=True):
                        center = response.network.frequencies_hz.tolist().index(1e9)
                        assert_allclose(response.input_impedance_ohm[center],50,atol=1e-12)
                        assert_allclose(response.delivered_power_fraction[center],1,atol=1e-12)
                        parts = dict(design.elements)
                        if design.method == 'quarter_wave':
                            self.assertAlmostEqual(parts['line_ohm'],np.sqrt(5000))
                            self.assertAlmostEqual(parts['line_m'],.8*299792458/4e9)
                        if design.method == 'l' and design is data['designs'][0]:
                            self.assertAlmostEqual(parts['series_L_H']*2*np.pi*1e9,50)
                            self.assertAlmostEqual(parts['shunt_C_F']*2*np.pi*1e9,.01)
                else:
                    f, values = data.frequencies_hz, data.values[:,None]
                    method = example['form']['method']
                    if method == 'quarter_wave':
                        zin = transform_line(values,np.sqrt(5000),np.pi*f/2e9)
                    elif method == 'l':
                        omega = 2*np.pi*f
                        zin = 1/(.01 + 1j*.01*f/1e9) + 1j*omega*values
                    else:
                        beta = 2*np.pi*f/(.8*299792458)
                        # At the first solution the line rotates Γ by arg(-1/9+j√8/9).
                        theta = np.angle(complex(-1,np.sqrt(8)))
                        length = (2*np.pi-theta)*.8*299792458/(4*np.pi*1e9)
                        if example['form']['stub'] == 'open':
                            line_input = transform_line(100,50,beta*length)
                            stub_admittance = 1j*np.tan(beta*values)/50
                        else:
                            line_input = transform_line(100,50,beta*values)
                            normalized_y = (1-complex(-1,np.sqrt(8))/9)/(1+complex(-1,np.sqrt(8))/9)
                            beta_length = np.arctan2(1,normalized_y.imag) % np.pi
                            stub_admittance = -1j/np.tan(beta_length*f/1e9)/50
                        zin = 1/(1/line_input+stub_admittance)
                    assert_allclose(data.reflection,(zin-50)/(zin+50),atol=2e-14)
                    assert_allclose(data.delivered_power_fraction,1-abs(data.reflection)**2,atol=2e-14)
        self.warning.assert_not_called()

    def test_chirp_contour_and_complex_components_match_the_same_stored_transform(self):
        from signallab_pc.model import Signal
        window=self.window()
        panel=self.panel(window,'spectral')
        values=np.array([1+1j,-2,3])
        signal=Signal(values,origin=-1)
        key=window.publish(signal)
        panel.source.set_source(signal,key)
        panel.mode.setCurrentIndex(panel.mode.findData('czt'))
        for field,text in (('count','5'),('initial_radius','2'),('radius_ratio','1'),
                           ('initial_angle_rad','0'),('angle_step_rad','pi/4')):
            panel.editors[field].setText(text)
        panel.calculate()
        self.wait_for_calculation(window)
        result=panel.active_result
        z=2*np.exp(1j*np.arange(5)*np.pi/4)
        expected=z*(1+1j)-2+3/z
        assert_allclose(result.signal.values,expected,atol=1e-12)
        before=window.project.document()
        panel._reuse()
        self.assertTrue(panel.reuse_menu.actions())
        for mode,curves in (('complex',[expected.real,expected.imag]),('contour',[z.imag])):
            panel.figure_choice.setCurrentIndex(panel.figure_choice.findData(mode))
            panel.draw()
            axis=panel.figure.axes[0]
            self.assertEqual(len(axis.lines),len(curves))
            for line,values in zip(axis.lines,curves,strict=True):
                assert_allclose(line.get_ydata(),values,atol=1e-12)
                assert_allclose(line.get_xdata(),z.real if mode=='contour' else np.arange(5),atol=1e-12)
        self.assertEqual(window.project.document(),before)
        panel.editors['angle_step_rad'].setText('pi/2')
        panel.calculate()
        self.wait_for_calculation(window)
        panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('contour'))
        line=panel.figure.axes[0].lines[0]
        assert_allclose(line.get_xdata(),[2,0,-2,0,2],atol=1e-12)
        assert_allclose(line.get_ydata(),[0,2,0,-2,0],atol=1e-12)

    def test_zoom_preserves_origin_and_bessel_control_is_contextual(self):
        window=self.window()
        panel=self.panel(window,'spectral')
        panel.source.expression.setText('1+n')
        panel.source.origin.setText('-2')
        panel.source.count.setText('3')
        panel.editors['count'].setText('21')
        panel.calculate()
        self.wait_for_calculation(window)
        value=window.project.get(panel.active_record)
        expected=np.exp(-1j*np.outer(value.axis,[-2,-1,0])) @ [-1,0,1]
        assert_allclose(value.values,expected,atol=1e-14)
        route=ROUTES['course_tools','analog']
        window.open_tool(route)
        designer=window.pages[route].panel
        method=designer.fields['method']
        method.setCurrentIndex(method.findData('bessel_prototype'))
        self.assertTrue(designer.band_edges.isHidden())
        designer.fields['bessel_norm'].setCurrentIndex(designer.fields['bessel_norm'].findData('delay'))
        designer.calculate()
        self.wait_for_calculation(window)
        self.assertIn('Bessel',designer.report.toPlainText())

    def test_library_spectral_cases_preserve_origin_window_and_contour(self):
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        route=ROUTES['rf','spectral']
        window=self.window()
        cases=[item for item in guided_example_records() if item['id'].startswith('espectro-rf-')]
        self.assertEqual(len(cases),13)
        time=np.arange(9)
        phase=np.pi*time/4
        hann=.5-.5*np.cos(phase)
        tapers={
            'hann':hann, 'hamming':.54-.46*np.cos(phase),
            'blackman':.42-.5*np.cos(phase)+.08*np.cos(2*phase),
            'bartlett':1-np.abs(time-4)/4,
            'kaiser':np.i0(4*np.sqrt(1-((time-4)/4)**2))/np.i0(4),
            'tukey':hann,
            'flattop':sum(coefficient*np.cos(order*phase) for order,coefficient in enumerate(
                (.21557895,-.41663158,.277263158,-.083578947,.006947368))),
            'nuttall':sum(coefficient*np.cos(order*phase) for order,coefficient in enumerate(
                (.3635819,-.4891775,.1365995,-.0106411))),
        }
        half_band=2/9
        concentration=2*half_band*np.sinc(2*half_band*(time[:,None]-time))
        taper=np.linalg.eigh(concentration)[1][:,-1]
        tapers['dpss']=taper/taper[4]
        argument=np.cosh(np.arccosh(1000)/8)*np.cos(np.pi*time/9)
        response=np.polynomial.chebyshev.chebval(argument,[0]*8+[1])
        coeffs=np.array([sum(response*np.cos(2*np.pi*time*k/9)) for k in range(5)])
        tapers['chebwin']=np.r_[coeffs[1:][::-1],coeffs]/coeffs[0]
        for example in cases:
            with self.subTest(example=example['id']):
                apply_example(window,example)
                page=window.pages[route]
                panel=getattr(page,'panel',page)
                guide=configured_guide(route,page).operation
                self.assertEqual(guide.key,example['guide'])
                self.assertEqual(field_in_focus(page,panel.source.origin,guide),guide.field_labels['origin'])
                self.assertEqual(field_in_focus(page,panel.editors['count'],guide),guide.field_labels['count'])
                previous=panel.active_result
                window.calculate_active()
                self.wait_for_calculation(window)
                result=panel.active_result
                self.assertIsNot(previous,result)
                form=example['form']
                if form['mode']=='czt':
                    k=np.arange(5)
                    radii=2*1.25**k if form['angle_step_rad'] else np.ones(5)
                    angle=k*np.pi/4 if form['angle_step_rad'] else k*2*np.pi/5
                    points=radii*np.exp(1j*angle)
                    assert_allclose(result.data.z,points,atol=1e-12)
                    assert_allclose(result.signal.values,points+2,atol=1e-12)
                elif form['window']=='boxcar':
                    delta=2*np.pi*result.signal.axis/9600-.33*np.pi
                    expected=np.exp(-1j*np.outer(delta,time-4)).sum(axis=1)
                    assert_allclose(result.signal.values,expected,atol=1e-12)
                    self.assertAlmostEqual(result.data.nominal_dft_spacing,9600/9)
                    peak,=result.data.peaks
                    self.assertAlmostEqual(peak.refined_frequency,1584.)
                    self.assertAlmostEqual(peak.amplitude,1.)
                    assert_allclose(result.data.dft_bins,[0,9600/9,2*9600/9])
                else:
                    first,second=tapers[form['window']][4:6]
                    assert_allclose(result.signal.values,first+second*np.exp(-1j*result.signal.axis),atol=1e-12)
        self.warning.assert_not_called()

    def test_library_has_context_for_every_rf_tool(self):
        from PySide6.QtCore import QUrl
        from signallab_pc.guide_context import configured_guide
        from signallab_pc.library_catalog import sections
        from signallab_pc.visual_help import diagrams_for
        from signallab_pc.rf_panel import MODES

        window=self.window()
        for task in ('network','line','link','spectral'):
            article=next(a for a in sections() if a['article_id']==f'tool:rf:{task}')
            self.assertGreaterEqual(len(article['blocks']),4)
            self.assertTrue(diagrams_for(article))
            panel=self.panel(window,task)
            for _,mode in MODES[task]:
                with self.subTest(task=task,mode=mode):
                    panel.mode.setCurrentIndex(panel.mode.findData(mode))
                    guide=configured_guide(ROUTES['rf',task],panel).operation
                    self.assertEqual(guide.when['mode'],mode)
                    self.assertTrue(guide.reading)
                    self.assertTrue(guide.procedure)
                    self.assertTrue(guide.example)
        panel=self.panel(window,'network')
        panel.mode.setCurrentIndex(panel.mode.findData('define'))
        window.open_help()
        library=window.pages['menu','Biblioteca']
        self.assertIn('cargá una matriz por frecuencia',library.text.toPlainText())
        self.assertIn('Cómo interpretar la salida',library.text.toPlainText())
        self.assertIn(library.guide_context.operation.reading,library.text.toPlainText())
        library.follow_reference(QUrl('library:operation/terminar'))
        self.assertIn('Terminá el puerto 2',library.text.toPlainText())

    def test_rf_matrix_removal_and_rejected_drafts_preserve_the_other_frequencies(self):
        from signallab_pc.validation import FieldError

        window = self.window()
        panel = self.panel(window, 'network')
        panel.mode.setCurrentIndex(panel.mode.findData('define'))
        editor = panel.network_matrices
        editor.ports.setValue(3)
        for index, frequency in enumerate(('300', '200', '100')):
            if index:
                editor.add_button.click()
            editor.frequency.setText(frequency)
            editor.matrix.model.setData(editor.matrix.model.index(1, 0), str(index+1))
        editor.selector.setCurrentIndex(1)
        editor.remove_button.click()
        self.assertEqual(editor.selector.currentIndex(), 1)
        self.assertIn('Matriz 2', editor.selector.currentText())
        self.assertEqual(editor.frequency.text(), '100')
        grid, matrices = editor.definition()
        self.assertEqual(grid, [100, 300])
        self.assertEqual([m[1][0] for m in matrices], [[3., 0.], [1., 0.]])
        draft = editor.draft()
        for invalid in ({}, {**draft, 'ports': 0}, {**draft, 'selected': 2},
                        {**draft, 'selected': True}, {**draft, 'matrices': []}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                editor.restore_draft(invalid)
            self.assertEqual(editor.draft(), draft)
        for item in ({'frequency': '200'}, {'frequency': '200', 'cells': [[0, 1]]},
                     {'frequency': '200', 'cells': [[-1, 0, '1']]},
                     {'frequency': '200', 'cells': [[0, 1, '1'], [0, 1, '2']]}):
            with self.subTest(item=item), self.assertRaises(ValueError):
                editor.restore_draft({**draft, 'matrices': [draft['matrices'][0], item]})
            self.assertEqual(editor.draft(), draft)
        editor.frequency.setText('invalid')
        editor.selector.setCurrentIndex(0)
        with self.assertRaisesRegex(FieldError, 'frecuencia real'):
            editor.definition()
        self.assertEqual(editor.selector.currentIndex(), 1)
        editor.restore_draft(draft)
        self.assertEqual(editor.definition(), (grid, matrices))
        editor.selector.setCurrentIndex(-1)
        editor.selector.setCurrentIndex(1)
        self.assertEqual(editor.draft(), draft)

    def test_rf_matrix_points_to_duplicate_and_invalid_coefficient(self):
        from signallab_pc.validation import FieldError

        window=self.window()
        panel=self.panel(window,'network')
        panel.mode.setCurrentIndex(panel.mode.findData('define'))
        matrices=panel.network_matrices
        matrices.frequency.setText('100e6')
        matrices.add_button.click()
        matrices.frequency.setText('10^8')
        with self.assertRaisesRegex(FieldError,'frecuencia ya está cargada'):
            matrices.definition()
        self.assertEqual(matrices.selector.currentIndex(),1)
        matrices.frequency.setText('200e6')
        matrices.selector.setCurrentIndex(0)
        matrices.matrix.model.setData(matrices.matrix.model.index(1,0),'q+2')
        matrices.selector.setCurrentIndex(1)
        with self.assertRaisesRegex(FieldError,'Matriz 1 · fila 2, columna 1'):
            matrices.definition()
        self.assertEqual(matrices.selector.currentIndex(),0)

    def test_link_uncertainty_publishes_report_and_convergence(self):
        window=self.window()
        panel=self.panel(window,'link')
        panel.mode.setCurrentIndex(panel.mode.findData('link_campaign'))
        panel.editors['replicas'].setText('8')
        panel.editors['directory'].setText(str(self.path/'rf'))
        panel.calculate()
        self.wait_for_calculation(window)
        self.assertTrue(panel.canvas._signallab_has_plot_result)
        curve,=panel.figure.axes[0].lines
        assert_allclose(curve.get_xdata(),np.arange(1,9))
        self.assertTrue(np.isfinite(curve.get_ydata()).all())
        self.assertEqual(panel.active_result.data.report['replicas'],8)
        self.assertTrue((self.path/'rf'/'monte-carlo.json').is_file())
        saved=window.project.get(panel.active_record)
        self.assertEqual(len(saved['replicate_summaries']),8)

    def test_library_link_cases_follow_physical_reference_levels(self):
        from math import erf, log10, pi, sqrt
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        window=self.window()
        route=ROUTES['rf','link']
        cases=[item for item in guided_example_records() if item['id'].startswith('rf-link-')]
        self.assertEqual(len(cases),9)
        thermal=30+10*log10(1.380649e-23*290*1e6)
        path=20*log10(4*pi*100*1e9/299792458)
        margin=-path-(thermal+3+10)
        for example in cases:
            with self.subTest(example=example['id']):
                apply_example(window,example)
                page=window.pages[route]
                panel=getattr(page,'panel',page)
                guide=configured_guide(route,page).operation
                self.assertEqual(guide.key,example['guide'])
                self.assertEqual(field_in_focus(page,panel.mode,guide),guide.field_labels['mode'])
                form=example['form']
                mode=form['mode']
                folder=self.path/guide.key
                if mode=='link_campaign':
                    panel.editors['directory'].setText(str(folder))
                previous=panel.active_result
                window.calculate_active()
                self.wait_for_calculation(window)
                self.assertIsNot(panel.active_result,previous)
                self.assertEqual(panel.active_result.request.operation,mode)
                data=panel.active_result.data
                self.assertTrue(panel.canvas._signallab_has_plot_result)
                if mode=='link':
                    self.assertAlmostEqual(data.path_loss_db,path)
                    self.assertAlmostEqual(data.received_at_antenna_dbm,-path)
                    self.assertAlmostEqual(data.receiver_output_dbm,-path+15)
                    self.assertAlmostEqual(data.margin_db,margin)
                elif mode=='noise':
                    self.assertAlmostEqual(data.noise_figure_db,6)
                    self.assertAlmostEqual(data.input_noise_dbm,thermal+6)
                    self.assertAlmostEqual(data.output_noise_dbm,thermal+18)
                    self.assertAlmostEqual(data.sensitivity_dbm,thermal+16)
                elif mode=='noise_sweep':
                    assert_allclose([row.sensitivity_dbm for row in data['noise']], thermal+10+np.array([1,3,6]))
                elif mode=='device':
                    self.assertIn(form['calibration'],panel.active_result.request.parameters)
                    self.assertAlmostEqual(data.iip3_dbm,0)
                    self.assertAlmostEqual(data.fundamental_per_tone_dbm,-15+20*log10(1-(2*form['tones']-1)*.001))
                    self.assertAlmostEqual(data.third_harmonic_dbm,-75-20*log10(3))
                    if form['tones']==2:
                        self.assertAlmostEqual(data.im3_per_product_dbm,-75)
                    else:
                        self.assertIsNone(data.im3_per_product_dbm)
                else:
                    self.assertTrue((folder/'monte-carlo.json').is_file())
                    nominal=0 if form['metric']=='probability' else margin
                    scenario,=data.spec.scenarios
                    self.assertAlmostEqual(scenario.distribution.parameters['std'],sqrt(5))
                    self.assertAlmostEqual(scenario.distribution.parameters['mean'],nominal)
                    reference=.5*(1+erf(nominal/sqrt(10))) if form['metric']=='probability' else nominal
                    self.assertAlmostEqual(data.report['summaries'][0]['theory']['value'],reference)
        self.warning.assert_not_called()

    def test_noise_device_and_link_views_make_plots_available(self):
        window=self.window()
        panel=self.panel(window,'link')
        for operation, view in [('noise','noise_power'), ('device','device_products'), ('link','ledger')]:
            with self.subTest(operation=operation):
                panel.mode.setCurrentIndex(panel.mode.findData(operation))
                panel.calculate()
                self.wait_for_calculation(window)
                self.assertEqual(panel.figure_choice.currentData(),view)
                self.assertTrue(panel.canvas._signallab_plot_action_scope.isEnabled())
                line,=panel.figure.axes[0].lines
                measured=panel.active_result.data
                if operation=='noise':
                    assert_allclose(line.get_ydata(),[measured.input_noise_dbm,measured.output_noise_dbm])
                    self.assertAlmostEqual(np.diff(line.get_ydata())[0],15.)
                    panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('noise_temperature'))
                    assert_allclose([bar.get_height() for bar in panel.figure.axes[0].patches],
                                    [measured.source_temperature_k,measured.equivalent_temperature_k])
                elif operation=='device':
                    assert_allclose(line.get_ydata(),[measured.fundamental_per_tone_dbm,
                                                    measured.third_harmonic_dbm,measured.im3_per_product_dbm])
                    panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('device_compression'))
                    bar,=panel.figure.axes[0].patches
                    self.assertAlmostEqual(bar.get_height(),measured.compression_db)
                else:
                    assert_allclose(line.get_ydata(),[power for _,_,power in measured.ledger])

    def test_sensitivity_views_use_same_result_as_python(self):
        window=self.window()
        panel=self.panel(window,'line')
        panel.mode.setCurrentIndex(panel.mode.findData('matching_sweep'))
        panel.editors['method'].setCurrentIndex(panel.editors['method'].findData('quarter_wave'))
        panel.editors['load'].setText('100')
        panel.editors['minimum'].setText('1e9')
        panel.editors['maximum'].setText('2e9')
        panel.editors['points'].setText('2')
        panel.calculate()
        self.wait_for_calculation(window)
        data=panel.active_result.data
        assert_allclose(data.reflection[:,0],(100-data.values)/(100+data.values),atol=1e-15)
        self.assertIn('mayor',panel.report.toPlainText())
        link=self.panel(window,'link')
        link.mode.setCurrentIndex(link.mode.findData('noise_sweep'))
        link.calculate()
        self.wait_for_calculation(window)
        self.assertEqual(len(link.active_result.data['noise']),3)
        self.assertTrue(link.canvas._signallab_has_plot_result)
        curve,=link.figure.axes[0].lines
        assert_allclose(curve.get_xdata(),[1,3,6])
