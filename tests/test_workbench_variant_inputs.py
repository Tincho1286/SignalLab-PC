"""Draft handoffs remain explicit across related tools with different outputs."""
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QInputDialog, QVBoxLayout, QWidget

from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.realization_graph import RealizationGraph
from signallab_pc.result_expressions import ExpressionResult
from signallab_pc.state_space import StateModel
from signallab_pc.toolbox import LocalInput
from signallab_pc.workflow_inputs import copy_inputs, copy_local_input, prepare_inputs
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class VariantInputContracts(DesktopSessionFixture):
    def test_reuse_menu_routes_formula_and_rejects_unavailable_spectra(self):
        from PySide6.QtWidgets import QApplication, QMenu
        from signallab_pc.result_expressions import populate_reuse_menu, send_expression
        from signallab_pc.symbolic import execute

        window = self.window()
        menu = QMenu(window)
        populate_reuse_menu(menu,window,None)
        empty = window.project.add({'report':'Sin expresión'})
        populate_reuse_menu(menu,window,empty)
        self.assertFalse(menu.actions())
        with self.assertRaisesRegex(ValueError,'expresión única'):
            send_expression(window,empty,'signal')
        key = window.publish({'result':{'result':'(1/2)^n','output_variable':'n','evaluated':True}},
                             operation='Definición de señal')
        populate_reuse_menu(menu,window,key)
        self.assertIn('Enventanar como h[n] de un FIR',[a.text() for a in menu.actions()])
        send_expression(window,key,'copy')
        self.assertEqual(QApplication.clipboard().text(),'(1/2)^n')
        for destination,route in (('transform_signal',('basic','shift')),('sum',('basic','sum')),
                                  ('product',('signal_product',0)),('fir_window',('fir_window',0))):
            send_expression(window,key,destination)
            self.assertEqual(window.current_operation,ROUTES[route])
            panel = window.pages[ROUTES[route]].panel
            field = panel.h if destination=='fir_window' else panel.source if destination=='transform_signal' else panel.first
            value = field.read(register=False)
            self.assertEqual(field.input_registration(value)[2],(key,))
            self.assertIn('n',field.expression.text())

        request = dict(operation='z_expression',expression='cos(pi*n/3)',lower='-oo',upper='oo')
        spectrum = window.publish({'request':request,'result':execute(request)},operation='Transformada Z')
        for destination in ('system','inverse_dtft_numeric'):
            with self.assertRaisesRegex(ValueError,'espectro de líneas'):
                send_expression(window,spectrum,destination)
        send_expression(window,spectrum,'inverse_dtft')
        self.assertEqual(window.current_operation,ROUTES['dtft_symbolic',1])

    def test_frequency_and_correlation_handoffs_keep_the_correct_variable(self):
        from signallab_pc.result_expressions import send_expression
        window = self.window()
        key = window.publish({'result':{'result':'cos(w)','output_variable':'w',
                                        'frequency_units':'rad/muestra','evaluated':True}},operation='DTFT')
        send_expression(window,key,'inverse_dtft_numeric')
        self.assertEqual(window.current_operation,ROUTES['inverse_dtft',0])
        field = window.pages[window.current_operation].panel.source
        self.assertEqual(field.input_registration(field.read(register=False))[2],(key,))
        self.assertIn('cos',field.expression.text())
        for variable,target in (('k','n'),('tau','t')):
            key = window.publish({'result':{'result':f'exp(-abs({variable}))','output_variable':variable,
                                            'evaluated':True}},operation='Correlación')
            send_expression(window,key,'signal')
            field = window.pages[window.current_operation].first
            self.assertEqual(field.input_registration(field.read(register=False))[2],(key,))
            self.assertIn(f'abs({target})',field.expression.text())

    def test_cas_temporal_handoff_keeps_its_domain_and_replaces_old_repetition(self):
        from signallab_pc.cas_reference import CAS_ROUTE
        from signallab_pc.result_expressions import send_expression

        window = self.window()
        route = ROUTES['basic', 'generate']
        window.open_tool(route)
        generator = window.pages[route]
        generator.source_domain.setCurrentIndex(1)
        field = generator.first
        field.expression.setText('t')
        field.step.setText('1/2')
        field.count.setText('5')
        field.repeat_period.setChecked(True)
        field.period.setText('1')

        window.open_cas()
        worksheet = window.pages[CAS_ROUTE]
        for command in ('assume(t>=1)', 't+2'):
            worksheet.evaluate_source(command)
            self.wait_for_calculation(window)
        key = worksheet.selected_entry()['result_id']
        worksheet.send_result('continuous')
        self.info.assert_not_called()
        self.assertIs(window.pages[route].first, field)
        self.assertFalse(field.repeat_period.isChecked())
        self.assertEqual(field.origin.text(), '1')
        value = field.read(register=False)
        np.testing.assert_array_equal(value.axis, [1, 1.5, 2, 2.5, 3])
        np.testing.assert_array_equal(value.values, [3, 3.5, 4, 4.5, 5])
        self.assertTrue(any('Interval(1, oo)' in notice for notice in value.metadata['source_conditions']))
        field.origin.setText('0')
        with self.assertRaisesRegex(ValueError, 'queda fuera del dominio'):
            field.read(register=False)

        field.repeat_period.setChecked(True)
        send_expression(window, key, 'signal')
        self.assertFalse(field.repeat_period.isChecked())
        self.assertEqual(field.origin.text(), '1')
        value = field.read()
        np.testing.assert_array_equal(value.values, [3, 3.5, 4, 4.5, 5])
        self.assertEqual(window.project.headers('signal')[-1]['parents'], [key])

    def test_frequency_or_diagram_definition_leaves_temporal_draft_intact(self):
        window=self.window()
        analysis_key=('system_analysis',0)
        temporal_key=('systems',9)
        window.open_tool(ROUTES[temporal_key])
        destination=window.pages[ROUTES[temporal_key]].panel
        saved=Transfer([2],[1,-.5],sample_period_s=.125)
        origin=window.publish(saved,operation='Sistema guardado')
        destination.set_system(saved,origin)
        before=(destination.b.text(),destination.a.text(),destination.domain.currentIndex(),
                destination.definition_mode.currentIndex(),destination.sample_period.text(),destination.parent_id)
        for mode in ('frequency','diagram'):
            with self.subTest(mode=mode):
                window.open_tool(ROUTES[analysis_key])
                source=window.pages[ROUTES[analysis_key]].panel
                if mode=='frequency':
                    source.load_expression(ExpressionResult('abs(w)','w',units='rad/muestra'))
                else:
                    source.load_diagram(RealizationGraph.empty('digital'))
                window.variant_strip.select(temporal_key)
                self.assertIn('respuesta en frecuencia o un diagrama',window.statusBar().currentMessage())
                self.assertTrue(window.variant_strip.copy_button.isHidden())
                after=(destination.b.text(),destination.a.text(),destination.domain.currentIndex(),
                       destination.definition_mode.currentIndex(),destination.sample_period.text(),destination.parent_id)
                self.assertEqual(after,before)

    def test_copy_rejects_incompatible_samples_before_replacing_the_draft(self):
        window=self.window()
        sources,targets=QWidget(window),QWidget(window)
        fields={}
        for surface in (sources,targets):
            surface.tool_item=('Test','basic','generate')
            layout=QVBoxLayout(surface)
            pair=(LocalInput('Primera señal'),LocalInput('Segunda señal'))
            for field in pair:
                layout.addWidget(field)
            fields[surface]=pair
        first,second=fields[sources]
        current,other=fields[targets]
        current.expression.setText('n+2')
        other.expression.setText('3*n')
        other.count.setText('7')
        first.apply_pasted_signal(Signal([5,6],-3))
        second.dft_input=True
        second.set_source(Signal([1,2,3],0,units='bin k'),reference_id='dft')
        with self.assertRaises(ValueError):
            copy_local_input(second,other)
        note=copy_inputs(sources,targets)
        self.assertIn('no es compatible',note)
        self.assertEqual((current.expression.text(),other.expression.text(),other.count.text()),('n+2','3*n','7'))
        ordinary=Signal([2,3],-1)
        key=window.publish(ordinary,operation='Secuencia para copiar')
        second.set_source(ordinary,key)
        self.assertIn('Se copió la entrada',copy_inputs(sources,targets))
        np.testing.assert_array_equal(current.read(register=False).values,[5,6])
        self.assertEqual(other.loaded_reference_id,key)
        self.assertEqual(other.read(register=False).origin,-1)

    def test_saved_state_models_offer_only_compatible_destinations_and_round_trip_json(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog,QInputDialog
        from signallab_pc.state_result_actions import StateModelResultActions,read_model_results
        from signallab_pc.project import Project
        window=self.window()
        continuous=StateModel([[-2]],[[3]],[[1]],[[0]],name='Continuo')
        digital=StateModel([[.5]],[[1]],[[2]],[[.25]],.01,name='Discreto')
        actions=StateModelResultActions(window,'simulation')
        self.addCleanup(actions.deleteLater)
        actions.prepare_menu()
        actions.send_to_cas()
        actions.export()
        self.assertFalse(actions.menu.actions())
        self.assertFalse(actions.isEnabled())
        for model in (continuous,digital):
            actions.set_result(model,window.publish(model))
            actions.prepare_menu()
            labels=[a.text() for a in actions.menu.actions()]
            self.assertNotIn('Respuesta temporal',labels)
            self.assertEqual('Discretizar modelo' in labels,model.dt is None)
            self.assertEqual('Filtro de Kalman' in labels,model.dt is not None)
            self.assertIn('Obtener transferencia',labels)
        with TemporaryDirectory() as folder:
            path=Path(folder)/'modelo.json'
            with patch.object(QFileDialog,'getSaveFileName',return_value=('', '')) as save:
                actions.export()
                self.assertFalse(path.exists())
                save.return_value=(str(path),'')
                actions.export()
            [(title,restored)]=read_model_results(path)
            self.assertEqual(restored.dt,.01)
            np.testing.assert_array_equal(restored.A,digital.A)
            with self.assertRaisesRegex(ValueError,'continuo'):
                read_model_results(path,continuous_only=True)
            models=Project()
            models.add(continuous)
            models.add(digital)
            models.save(path)
            self.assertEqual(len(read_model_results(path,continuous_only=True)),1)
            route=ROUTES['state_space','simulation']
            window.open_tool(route)
            panel=window.pages[route].panel
            panel.set_model(continuous)
            with patch.object(QFileDialog,'getOpenFileName',return_value=('', '')) as choose,\
                 patch.object(QInputDialog,'getItem',return_value=('',False)) as model_choice:
                load=panel.model_import.actions()[1].trigger
                load()
                choose.return_value=(str(path),'')
                load()
                self.assertIsNone(panel.read_model().dt)
                model_choice.side_effect=lambda *args:(next(text for text in args[3] if 'Discreto' in text),True)
                load()
                self.assertEqual(panel.read_model().dt,.01)
                np.testing.assert_array_equal(panel.read_model().C,digital.C)
            self.assertEqual(window.project.dependencies()[panel.model_parent],())

    def test_static_model_validation_and_channel_export_keep_complex_values_and_missing_cells(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog
        import csv
        window=self.window()
        route=ROUTES['state_space','discretize']
        window.open_tool(route)
        panel=window.pages[route].panel
        with self.assertRaisesRegex(ValueError,'continuo'):
            panel.receive_model(StateModel([[.5]],[[1]],[[1]],[[0]],.1))
        for field in panel.fields.values():
            field.setText('')
        with self.assertRaisesRegex(ValueError,'matriz D'):
            panel.read_model()
        panel.fields['D'].setText('2')
        panel.fields['C'].setText('1')
        with self.assertRaisesRegex(ValueError,'Sin estados'):
            panel.read_model()
        panel.fields['C'].setText('')
        model=panel.read_model()
        self.assertEqual(model.states,0)
        np.testing.assert_array_equal(model.D,[[2]])
        route=ROUTES['state_space','frequency']
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.export_channels()
        panel.plot_data=(np.array([0.,1.]),[np.array([1+2j,np.nan]),np.array([3.,4.])],
                         ['H1','H2'],'ω',None)
        with TemporaryDirectory() as folder:
            file=Path(folder)/'channel.csv'
            with patch.object(QFileDialog,'getSaveFileName',return_value=('', '')) as save:
                panel.export_channels()
                self.assertFalse(file.exists())
                save.return_value=(str(file.with_suffix('')),'')
                panel.export_channels()
            with file.open(encoding='utf-8-sig',newline='') as stream:
                rows=list(csv.reader(stream))
            self.assertEqual(rows[0],['ω','H1 real','H1 imag','H2 real','H2 imag'])
            self.assertEqual(list(map(float,rows[1])),[0,1,2,3,0])
            self.assertEqual(rows[2][1:3],['',''])
            self.assertEqual(list(map(float,rows[2][3:])),[4,0])

    def test_state_copy_preserves_a_continuous_draft_and_rejects_discrete_discretization(self):
        window=self.window()
        simulation_key=('state_space','simulation')
        conversion_key=('state_space','discretize')
        window.open_tool(ROUTES[simulation_key])
        source=window.pages[ROUTES[simulation_key]]
        window.open_tool(ROUTES[conversion_key])
        target=window.pages[ROUTES[conversion_key]]
        original=StateModel([[-1]],[[2]],[[3]],[[0]],name='Modelo continuo')
        key=window.project.add(original)
        source.panel.set_model(original,key)
        self.assertIn('Se copió la entrada',copy_inputs(source,target))
        np.testing.assert_array_equal(target.panel.read_model().A,[[-1]])
        self.assertEqual(target.panel.model_parent,key)
        source.panel.set_model(StateModel([[.5]],[[1]],[[1]],[[0]],.25),None)
        plan=prepare_inputs(source,target)
        self.assertFalse(plan.actions)
        self.assertIn('modelo continuo',plan.note)
        np.testing.assert_array_equal(target.panel.read_model().A,[[-1]])

    def test_generator_detects_period_only_when_repetition_needs_it(self):
        from signallab_pc.signal_period import formula_period

        with patch('signallab_pc.signal_period.formula_period',wraps=formula_period) as detect:
            window=self.window()
            route=ROUTES['basic','generate']
            window.open_tool(route)
            field=window.pages[route].first
            field.expression.setText('cos(pi*n/2)')
            detect.assert_not_called()
            field.repeat_period.setChecked(True)
            self.assertEqual(field.period.text(),'4')
            self.assertEqual(detect.call_count,1)
            field.period.setText('8')
            field.repeat_period.setChecked(False)
            field.repeat_period.setChecked(True)
            self.assertEqual(field.period.text(),'8')
            self.assertEqual(detect.call_count,1)
            field.repeat_period.setChecked(False)
            field.expression.setText('cos(pi*n/3)')
            self.assertEqual(detect.call_count,1)
            field.repeat_period.setChecked(True)
            self.assertEqual(field.period.text(),'6')
            self.assertEqual(detect.call_count,2)
            field.repeat_period.setChecked(False)
            field.expression.setText('cos(pi*n/2)+sin(pi*n/3)')
            field.repeat_period.setChecked(True)
            self.assertTrue(field.repeat_length.timer.isActive())
            window.calculate_active()
            self.wait_for_calculation(window)
            self.assertEqual(field.period.text(),'12')
            self.assertFalse(field.repeat_length.timer.isActive())
            value=window.pages[route].basic_result.result
            n=value.axis
            np.testing.assert_allclose(value.values,np.cos(np.pi*n/2)+np.sin(np.pi*n/3),atol=1e-13)

    def test_discrete_series_reuses_full_period_definition_instead_of_just_the_plot(self):
        route = ROUTES['basic','generate']
        window = self.window()
        window.open_tool(route)
        generator = window.pages[route]
        field = generator.first
        field.expression.setText('2*n+1')
        field.repeat_period.setChecked(True)
        field.period.setText('3')
        field.period_origin.setText('-1')
        field.origin.setText('-3')
        field.count.setText('2')
        window.calculate_active()
        self.wait_for_calculation(window)
        preview = generator.basic_result.result
        self.assertIsNotNone(preview.full_definition)
        np.testing.assert_array_equal(preview.axis,[-3,-2])
        np.testing.assert_array_equal(preview.values,[1,3])
        headers = window.project.headers('signal')
        key = headers[-1]['id']
        series_route = ROUTES['fourier',5]
        with patch.object(QInputDialog,'getItem',return_value=('',False)) as chooser:
            window.send_signal(preview,key,series_route)
        chooser.assert_not_called()
        page = window.pages[series_route]
        window.calculate_active()
        self.wait_for_calculation(window)
        coefficients = page.panel.result
        energies = np.asarray([1,3,-1])
        expected = [sum(energies*np.exp(-2j*np.pi*k*np.arange(-3,0)/3))/3 for k in range(3)]
        self.assertEqual(coefficients.metadata['period_samples'],3)
        np.testing.assert_allclose(coefficients.values,expected,atol=1e-14)

    def test_generate_a_continuous_waveform_from_samples_of_one_period(self):
        route = ROUTES['basic','generate']
        window = self.window()
        window.open_tool(route)
        generator = window.pages[route]
        generator.source_domain.setCurrentIndex(1)
        field = generator.first
        field.mode.setCurrentIndex(1)
        field.samples.setText('1,3')
        field.repeat_period.setChecked(True)
        field.step.setText('1/2')
        field.origin.setText('-1/2')
        field.period_origin.setText('0')
        field.count.setText('5')
        window.calculate_active()
        self.wait_for_calculation(window)
        result = generator.basic_result.result
        self.assertIn('RepeatSamples',result.full_definition)
        np.testing.assert_array_equal(result.axis,[-0.5,0,0.5,1,1.5])
        np.testing.assert_array_equal(result.values,[3,1,3,1,3])
        self.assertEqual(result.units,'s')
        self.assertIsNotNone(generator.basic_result.expression_key)

    def test_sum_and_product_keep_both_inputs_and_their_distinct_intervals(self):
        first = ('basic','sum')
        second = ('signal_product',0)
        window = self.window()
        window.open_tool(ROUTES[first])
        summing = window.pages[ROUTES[first]].panel
        x = Signal([2,3,4],origin=-1)
        v = Signal([5,-2,6],origin=0)
        x_key = window.publish(x,operation='Entrada x')
        v_key = window.publish(v,operation='Entrada v')
        summing.first.set_source(x,x_key)
        summing.second.set_source(v,v_key)
        window.calculate_active()
        self.wait_for_calculation(window)
        np.testing.assert_array_equal(summing.result.axis,[-1,0,1,2])
        np.testing.assert_array_equal(summing.result.values,[2,8,2,6])

        window.variant_strip.select(second)
        product = window.pages[ROUTES[second]].panel
        self.assertEqual(product.input_tabs[0].currentIndex(),1)
        self.assertEqual(product.first.loaded_reference_id,x_key)
        self.assertEqual(product.second.loaded_reference_id,v_key)
        self.assertIsNone(product.result)
        window.calculate_active()
        self.wait_for_calculation(window)
        np.testing.assert_array_equal(product.result.axis,[-1,0,1])
        np.testing.assert_array_equal(product.result.values,[0,15,-8])

        product.swap_inputs()
        self.assertEqual(product.first.loaded_reference_id,v_key)
        self.assertEqual(product.second.loaded_reference_id,x_key)
        window.variant_strip.select(first)
        self.assertEqual(summing.first.loaded_reference_id,x_key)
        window.variant_strip.copy_button.click()
        self.assertEqual(summing.first.loaded_reference_id,v_key)
        self.assertEqual(summing.second.loaded_reference_id,x_key)
        window.calculate_active()
        self.wait_for_calculation(window)
        np.testing.assert_array_equal(summing.result.values,[2,8,2,6])
        signal_key = summing.output.result_ids[0]
        formula_key = summing.output.expression_key
        headers = {row['id']:row for row in window.project.headers()}
        self.assertEqual(headers[signal_key]['parents'],[v_key,x_key])
        self.assertEqual(headers[formula_key]['parents'],[signal_key])
        from signallab_pc.result_expressions import expression_result, signal_source
        expression = expression_result(window.project.get(formula_key))
        self.assertEqual(expression.variable,'n')
        from signallab_pc.engine import evaluate_expression
        np.testing.assert_array_equal(evaluate_expression(signal_source(expression.source),summing.result.axis),
                                      summing.result.values)

    def test_periodic_and_global_measures_share_the_formula_but_not_edited_provenance(self):
        global_key = ('expression_measures','global')
        periodic_key = ('expression_measures','periodic')
        window = self.window()
        window.open_tool(ROUTES[global_key])
        global_panel = window.pages[ROUTES[global_key]].panel
        text = '2*cos(pi*n/2)'
        origin = window.project.add({'result':{'result':text,'evaluated':True,'output_variable':'n'}})
        global_panel.load_expression(ExpressionResult(text,'n',('n entero',)),origin)
        window.variant_strip.select(periodic_key)
        periodic = window.pages[ROUTES[periodic_key]].panel
        self.assertEqual(periodic.domain.currentIndex(),1)
        self.assertEqual(periodic.request()['input_conditions'],['n entero'])
        window.calculate_active()
        self.wait_for_calculation(window,12000)
        self.assertEqual(periodic.period.text(),'4')
        self.assertEqual(periodic.last[1]['period_energy']['exact'],'8')
        self.assertEqual(periodic.last[1]['energy']['status'],'divergent')
        self.assertEqual(periodic.last[1]['mean_square']['exact'],'2')
        self.assertEqual(window.project.headers()[-1]['parents'],[origin])

        periodic.expression.setText('3*cos(pi*n)')
        window.variant_strip.select(global_key)
        window.variant_strip.copy_button.click()
        self.assertEqual(global_panel.request()['input_conditions'],[])
        self.assertIsNone(global_panel.parent_id)
        window.calculate_active()
        self.wait_for_calculation(window,12000)
        self.assertEqual(global_panel.last[1]['energy']['status'],'divergent')
        self.assertEqual(global_panel.last[1]['mean_square']['exact'],'9')
        self.assertEqual(window.project.headers()[-1]['parents'],[])

    def test_frequency_to_temporal_retains_system_clock_but_rejects_loaded_advances(self):
        analysis_key = ('system_analysis',0)
        temporal_key = ('systems',9)
        window = self.window()
        window.open_tool(ROUTES[analysis_key])
        panel = window.pages[ROUTES[analysis_key]].panel
        ordinary = Transfer([2],[1,-0.5],sample_period_s=0.125)
        ordinary_key = window.publish(ordinary,operation='Sistema causal')
        panel.set_system(ordinary,ordinary_key)
        window.variant_strip.select(temporal_key)
        temporal = window.pages[ROUTES[temporal_key]].panel
        self.assertEqual(temporal._preserved_system.sample_period_s,0.125)
        self.assertEqual(temporal.parent_id, ordinary_key)

        window.open_tool(ROUTES[analysis_key])
        advanced = Transfer([1],[1,-0.25],advance=1,sample_period_s=0.25)
        panel.set_system(advanced,window.publish(advanced,operation='Sistema con adelanto'))
        window.variant_strip.select(temporal_key)
        self.assertIn('realización causal',window.statusBar().currentMessage())
        self.assertTrue(window.variant_strip.copy_button.isHidden())
        self.assertEqual(temporal._preserved_system.sample_period_s,0.125)
        self.assertEqual(temporal.parent_id,ordinary_key)

    def test_formula_copy_keeps_the_original_clock_and_rejects_an_invalid_period(self):
        window = self.window()
        source_route = ROUTES['systems', 9]
        target_route = ROUTES['system_analysis', 0]
        window.open_tool(source_route)
        source = window.pages[source_route]
        window.open_tool(target_route)
        target = window.pages[target_route]
        original = Transfer([1], [1, -.5], sample_period_s=.125)
        key = window.project.add(original)
        source.panel.set_system(original, key)
        source.panel.definition_mode.setCurrentIndex(1)
        source.panel.transfer_formula.setText('z/(z-1/2)')
        source.panel.sample_period.setText('0')
        self.assertIn('período T', copy_inputs(source, target))
        self.assertIsNone(target.panel.input_id)
        source.panel.sample_period.setText('1/8')
        self.assertIn('Se copió', copy_inputs(source, target))
        self.assertEqual(target.panel.definition_mode.currentIndex(), 1)
        self.assertEqual(target.panel.transfer_formula.text(), 'z/(z-1/2)')
        self.assertEqual(target.panel.input_id, key)
        from signallab_pc.system_clock import editor_period
        self.assertEqual(editor_period(target.panel), .125)

    def test_advanced_transfer_copy_keeps_its_formula_and_independent_system(self):
        from signallab_pc.transfer_input import read_system

        window = self.window()
        source_route = ROUTES['system_analysis', 0]
        target_route = ROUTES['course_tools', 'gain']
        window.open_tool(source_route)
        source = window.pages[source_route]
        window.open_tool(target_route)
        target = window.pages[target_route]
        original = Transfer([1], [1, -.25], advance=1, sample_period_s=.25)
        key = window.project.add(original)
        source.panel.set_system(original, key)
        self.assertIn('Se copió', copy_inputs(source, target))
        self.assertEqual(target.panel.definition_mode.currentIndex(), 1)
        self.assertEqual(target.panel.transfer_formula.text(), source.panel.transfer_formula.text())
        self.assertEqual(target.panel.parent_id, key)
        copied = read_system(target.panel, allow_advance=True)
        self.assertIsNot(copied, original)
        self.assertEqual((copied.advance, copied.sample_period_s), (1, .25))
        np.testing.assert_array_equal(copied.a, original.a)

    def test_filter_designs_without_shared_specs_keep_their_own_inputs(self):
        window = self.window()
        first, second = ROUTES['systems', 6], ROUTES['fir_window', 0]
        window.open_tool(first)
        window.open_tool(second)
        plan = prepare_inputs(window.pages[first], window.pages[second])
        self.assertFalse(plan.actions)
        self.assertIn('Cada método', plan.note)

    def test_gain_to_phase_respects_domain_and_the_selected_reconstruction_mode(self):
        gain_key = ('course_tools','gain')
        phase_key = ('course_tools','phase')
        window = self.window()
        window.open_tool(ROUTES[gain_key])
        gain = window.pages[ROUTES[gain_key]].panel
        continuous = Transfer([2],[1,1],'analog')
        gain.set_system(continuous,window.publish(continuous,operation='Sistema RC'))
        window.variant_strip.select(phase_key)
        phase = window.pages[ROUTES[phase_key]].panel
        self.assertIn('necesita H(z)',window.statusBar().currentMessage())
        self.assertIsNone(phase.parent_id)

        def phase_mode(key):
            select = phase.fields['phase_mode']
            select.setCurrentIndex(select.findData(key))

        phase_mode('reconstruct')
        window.variant_strip.select(gain_key)
        self.assertIn('datos de módulo o fase independientes',window.statusBar().currentMessage())
        digital = Transfer([1,-1.5],[1,-0.25],sample_period_s=0.2)
        origin = window.publish(digital,operation='Sistema digital')
        gain.set_system(digital,origin)
        window.variant_strip.select(phase_key)
        self.assertTrue(window.variant_strip.copy_button.isHidden())
        self.assertIsNone(phase.parent_id)
        phase_mode('factor')
        window.variant_strip.select(gain_key)
        window.variant_strip.select(phase_key)
        window.variant_strip.copy_button.click()
        self.assertEqual(phase.parent_id,origin)
        window.calculate_active()
        self.wait_for_calculation(window,12000)
        minimum,allpass,complement = phase.items
        frequencies = np.array([0.13,0.75,2.9])
        np.testing.assert_allclose(minimum.response(frequencies)*allpass.response(frequencies),
                                   digital.response(frequencies),rtol=1e-13)
        np.testing.assert_allclose(allpass.response(frequencies)*complement.response(frequencies),1,rtol=1e-13)
        self.assertAlmostEqual(abs(minimum.poles_zeros()[0][0]),2/3)
        self.assertTrue(all(value.sample_period_s==0.2 for value in phase.items))
