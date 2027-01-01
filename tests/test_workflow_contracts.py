"""Real Qt widgets: transform/result/import -> system analysis -> reuse/export."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from numpy.testing import assert_allclose
from PySide6.QtWidgets import QApplication,QStatusBar
from signallab_pc.project import Project
from signallab_pc.workspaces import ROUTES
from signallab_pc.system_analysis_panel import SystemAnalysisPanel
from signallab_pc.transform_lab import TransformLab
from signallab_pc.symbolic import execute
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal

SOURCE='sin(0.3*pi*(n-4))/(pi*(n-4))'


class Host:
    def __init__(self):self.project=Project();self.pages={};self._workers=[];self.current_operation=None;self.bar=QStatusBar();self.publications={}
    def statusBar(self):return self.bar
    def publish(self,value,**options):return self.project.add(value,**options)
    def register_publication(self,key,value):self.publications[key]=value
    def _run_operation(self,label,compute,accept,*,on_start=None):
        # This host delivers synchronously. Pool lifecycle is verified with the real host.
        accept(compute())
    def open_tool(self,route):
        self.current_operation=tuple(route)
        if self.current_operation not in self.pages:
            if self.current_operation in (ROUTES['transform_lab','z'],ROUTES['transform_lab','laplace']):panel=TransformLab(self,'z' if self.current_operation==ROUTES['transform_lab','z'] else 'laplace')
            elif route[1] in ('dtft_symbolic','fourier_symbolic'):
                from signallab_pc.symbolic_fourier_panel import SymbolicFourierPanel
                panel=SymbolicFourierPanel(self,inverse=bool(route[2]),discrete=route[1]=='dtft_symbolic')
            else:panel=SystemAnalysisPanel(self)
            self.pages[self.current_operation]=SimpleNamespace(panel=panel)
    def open_cas(self):
        from signallab_pc.cas_panel import CasWorksheet
        from signallab_pc.cas_reference import CAS_ROUTE
        if CAS_ROUTE not in self.pages:self.pages[CAS_ROUTE]=CasWorksheet(self)
        self.current_operation=CAS_ROUTE

    def send_system(self,*args):raise AssertionError('An expression must not be converted before choosing analysis capabilities.')
    def choose_record(self,*args,**kwargs):return None


class WorkflowContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.host=Host();self.widgets=[];self.warnings=[]
        self.warning_patch=patch('PySide6.QtWidgets.QMessageBox.warning',side_effect=lambda *a:self.warnings.append(str(a[2])));self.warning_patch.start()
        self.exception_patch=patch('sys.excepthook',side_effect=lambda kind,value,tb:self.warnings.append(kind.__name__+': '+str(value)));self.exception_patch.start()
    def tearDown(self):
        self.exception_patch.stop();self.warning_patch.stop()
        for widget in [*self.widgets,*[getattr(p,"panel",p) for p in self.host.pages.values()],self.host.bar]:widget.close();widget.deleteLater()
        self.app.processEvents()
    def transform(self):
        panel=TransformLab(self.host,'z');self.widgets.append(panel);panel.expression.setText(SOURCE);panel.lower.setText('0');panel.upper.setText('oo');panel.calculate_button.click()
        self.assertEqual(self.warnings,[]);return panel
    def calculated_analysis(self):
        panel=self.host.pages[self.host.current_operation].panel;panel.count.setText('101');panel.calculate_button.click();self.assertEqual(self.warnings,[])
        self.assertIsNotNone(panel.frequency_data);return panel
    def source_record(self):
        request=dict(operation='z_expression',expression=SOURCE,lower='0',upper='oo')
        return dict(request=request,result=execute(request))

    def transform_analysis_action(self, panel):
        if panel.mode.currentIndex()==1:
            menu = panel.input_reuse_button.menu()
        else:
            panel.prepare_reuse()
            menu = panel.reuse_button.menu()
        return next(action for action in menu.actions() if action.text().startswith('Analizar'))

    def test_series_period_is_refreshed_and_required_only_when_unknown(self):
        from PySide6.QtWidgets import QPushButton
        from signallab_pc.toolbox import ToolPage

        continuous = ToolPage(self.host,ROUTES['fourier',4])
        discrete = ToolPage(self.host,ROUTES['fourier',5])
        self.widgets.extend([continuous,discrete])
        for page,title,source,expected in (
            (continuous,'Serie continua de la expresión','ImpulseTrain(t,2)','2'),
            (discrete,'Serie discreta: registro = un periodo','cos(pi*n/2)','4'),
        ):
            with self.subTest(source=source):
                editor=page.panel.expression if page is continuous else page.context.source.expression
                field=page.panel.period if page is continuous else page.context.source.series_length.field
                editor.setText(source)
                detector=page.panel.series_period if page is continuous else page.context.source.series_length
                self.assertFalse(detector.timer.isActive())
                self.assertEqual(field.text(),expected)
                button=next(item for item in page.findChildren(QPushButton) if item.property('actionTitle')==title)
                button.click()
                if page is continuous:
                    assert_allclose(page.panel.result.values,.5)
                else:
                    assert_allclose(page.panel.result.values,[0,.5,0,.5],atol=1e-14)
                editor.setText('exp(-t)' if page is continuous else 'cos(n)')
                button.click()
                self.assertEqual(field.text(),'')
                self.assertIn('Ingresá un período',self.warnings.pop())
                field.setText('3')
                button.click()
                key='period_s' if page is continuous else 'period_samples'
                self.assertEqual(page.panel.result.metadata[key],3)
        self.assertEqual(self.warnings,[])

    def test_function_help_explains_and_copies_repeat_arguments(self):
        from PySide6.QtCore import QUrl
        from signallab_pc.engine import sequence_from_expression
        from signallab_pc.continuous_expression import sample_continuous
        from signallab_pc.theory_panel import TheoryPanel

        library = TheoryPanel()
        self.widgets.append(library)
        library.select_functions()
        library.select_article('reference:repeat')
        article = library.text.document().toPlainText()
        for expected in ('Repeat(fórmula, n, N[, n0])','N · Cantidad de muestras',
                         'n0 · Primer índice','T · Duración del período','Copiar fórmula'):
            self.assertIn(expected,article)
        self.assertIn('n0 · Primer índice',library.text.toPlainText())
        library.text.anchorClicked.emit(QUrl('library:copy-formula/0'))
        discrete = self.app.clipboard().text()
        self.assertEqual(discrete,'Repeat(n+2,n,3,-1)')
        assert_allclose(sequence_from_expression(discrete,-4,9).values,[1,2,3]*3)
        library.text.anchorClicked.emit(QUrl('library:copy-formula/1'))
        continuous = self.app.clipboard().text()
        self.assertEqual(continuous,'Repeat(t,t,2,1)')
        assert_allclose(sample_continuous(continuous,0,.5,7).values,[2,2.5,1,1.5,2,2.5,1])
        library.select_article('reference:repeat-samples')
        self.assertIn('paso · Tiempo entre valores',library.text.toPlainText())
        library.text.anchorClicked.emit(QUrl('library:copy-formula/0'))
        assert_allclose(sequence_from_expression(self.app.clipboard().text(),-1,6).values,[2,0,3]*2)
        library.select_article('reference:cas-arguments')
        self.assertIn('inferior, superior · Límites',library.text.toPlainText())

    def test_realization_editor_to_transfer_and_frequency(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from signallab_pc.realization_editor import RealizationEditor
        from signallab_pc.realization_graph import RealizationGraph

        self.host.open_tool(ROUTES['system_analysis', 0])
        panel = self.host.pages[self.host.current_operation].panel
        editor = RealizationEditor(RealizationGraph.empty('digital'), panel)
        self.widgets.append(editor)
        editor.show()
        self.app.processEvents()
        editor.add_block('memory')
        for source, target in ((1, 3), (3, 2)):
            editor.connect_button.click()
            for ident in (source, target):
                pos = editor.view.mapFromScene(editor.blocks[ident].pos())
                QTest.mouseClick(editor.view.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        self.assertEqual(len(editor.graph().wires), 2)
        editor.hide()

        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'retardo.json')
            with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName', return_value=(path, 'JSON')):
                editor.save_file()
            reader = RealizationEditor(RealizationGraph.empty('analog'), panel)
            self.widgets.append(reader)
            with patch('PySide6.QtWidgets.QFileDialog.getOpenFileName', return_value=(path, 'JSON')):
                reader.open_file()
            self.assertEqual(reader.graph(), editor.graph())

        panel.load_diagram(reader.graph())
        panel.roc_choice.setCurrentIndex(2)
        panel.roc_radius.setText('campo fuera de uso')
        panel = self.calculated_analysis()
        self.assertTrue(panel.roc_choice.isHidden())
        self.assertTrue(panel.roc_radius.isHidden())
        self.assertEqual(panel.system.roc, {'mode': 'right'})
        assert_allclose(panel.frequency_data.response, np.exp(-1j * panel.frequency_data.omega), atol=2e-14)
        record = self.host.project.get(panel._definition_id)
        self.assertEqual(record['request']['diagram'], editor.graph().to_document())
        self.assertEqual(record['result']['transfer'], '1/z')
        self.assertIn('Diagrama de entrada', panel.report.toPlainText())
        with patch('signallab_pc.cas_transfer.send_to_cas') as send:
            panel.result_actions.cas_button.click()
            send.assert_called_once_with(self.host, panel._definition_id)

    def test_realization_editor_changes_sum_signs_without_moving_cables(self):
        import json
        import sympy as sp
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QComboBox, QDialog
        from signallab_pc.realization_editor import RealizationEditor
        from signallab_pc.realization_graph import Block, RealizationGraph
        from signallab_pc.symbolic import Z, parse

        self.host.open_tool(ROUTES['system_analysis',0])
        panel = self.host.pages[self.host.current_operation].panel
        default = RealizationGraph.empty('digital')
        editor = RealizationEditor(RealizationGraph('digital',default.blocks+
            (Block(3,'sum',160,0),Block(4,'transfer',370,0,formula='1/(2*z)')),()),panel)
        self.widgets.append(editor)
        editor.show()
        self.app.processEvents()
        for source, target, entry in ((1,3,1),(3,4,1),(4,2,1),(4,3,2)):
            start = editor.view.mapFromScene(editor.blocks[source].output.scenePos())
            end = editor.view.mapFromScene(editor.blocks[target].inputs[entry].scenePos())
            QTest.mousePress(editor.view.viewport(),Qt.MouseButton.LeftButton,pos=start)
            QTest.mouseMove(editor.view.viewport(),end)
            QTest.mouseRelease(editor.view.viewport(),Qt.MouseButton.LeftButton,pos=end)
        before = editor.graph()
        self.assertEqual(len(before.wires),4)
        self.assertEqual(before.transfer(),1/(2*Z+1))

        def edit(dialog):
            self.assertEqual(dialog.windowTitle(),'Signos del sumador')
            selectors = dialog.findChildren(QComboBox)
            self.assertEqual([selector.currentData() for selector in selectors],[1,-1])
            selectors[1].setCurrentIndex(selectors[1].findData(1))
            return True

        summer = editor.blocks[3]
        with patch.object(QDialog,'exec',new=edit):
            QTest.mouseDClick(editor.view.viewport(),Qt.MouseButton.LeftButton,
                             pos=editor.view.mapFromScene(summer.pos()))
        after = editor.graph()
        self.assertEqual(after.wires,before.wires)
        self.assertEqual([port.sign for port in summer.inputs.values()],[1,1])
        self.assertEqual(after.to_document()['version'],3)
        restored = RealizationGraph.from_document(json.loads(json.dumps(after.to_document())))
        self.assertEqual(restored,after)
        editor.hide()
        panel.load_diagram(restored)
        panel = self.calculated_analysis()
        result = self.host.project.get(panel._definition_id)['result']
        self.assertEqual(sp.cancel(parse(result['transfer'])-1/(2*Z-1)),0)

    def test_realization_cascade_loads_saved_system_and_formula(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from signallab_pc.realization_editor import RealizationEditor
        from signallab_pc.realization_graph import RealizationGraph
        from signallab_pc.realization_transfer_input import TransferBlockDialog
        from signallab_pc.symbolic import Z, parse
        import sympy as sp

        key = self.host.publish(Transfer([0, 1], [1], sample_period_s=.125))
        self.host.open_tool(ROUTES['system_analysis', 0])
        panel = self.host.pages[self.host.current_operation].panel
        editor = RealizationEditor(RealizationGraph.empty('digital'), panel, owner=self.host)
        self.widgets.append(editor)

        def enter(dialog):
            if dialog.block.id == 3:
                dialog.importer.load_result(key)
            else:
                dialog.formula.setText('1+z^(-1)/3')
            return True

        editor.show()
        self.app.processEvents()
        with patch.object(TransferBlockDialog, 'exec', new=enter):
            editor.transfer_button.click()
            editor.transfer_button.click()
        self.assertEqual(self.warnings, [])
        for source, target in ((1, 3), (3, 4), (4, 2)):
            start = editor.view.mapFromScene(editor.blocks[source].output.scenePos())
            end = editor.view.mapFromScene(editor.blocks[target].inputs[1].scenePos())
            viewport = editor.view.viewport()
            QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(viewport, end)
            self.assertIs(editor.view.cable_target, editor.blocks[target].inputs[1])
            QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
        self.assertEqual(len(editor.graph().wires), 3)
        self.assertTrue(all(block.formula is not None for block in editor.blocks.values()))
        editor.hide()
        panel.load_diagram(editor.graph())
        panel = self.calculated_analysis()
        self.assertEqual(panel.system.sample_period_s, .125)
        result = self.host.project.get(panel._definition_id)['result']
        self.assertEqual(sp.cancel(parse(result['transfer']) - (1+1/(3*Z))/Z), 0)

    def test_impulse_alias_transform_to_analysis_and_cas(self):
        from signallab_pc.cas_transfer import payload
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_engine import empty_state,restore
        panel=TransformLab(self.host,'z');self.widgets.append(panel)
        for expression,delay,gain in [('Dirac(n)',0,1),('2*Dirac(n-3)',3,2),('Dirac(n+2)',-2,1)]:
            panel.expression.setText(expression);panel.lower.setText('-oo');panel.upper.setText('oo');panel.calculate_button.click()
            self.assertEqual(self.warnings,[]);self.assertTrue(panel.last['evaluated'])
            analysis_action = self.transform_analysis_action(panel)
            self.assertTrue(analysis_action.isEnabled())
            imported=import_result(dict(state=empty_state(),cell='1',payload=payload(dict(request=dict(operation='z_expression',expression=expression,lower='-oo',upper='oo'),result=panel.last))))
            value=restore(imported['state']['results']['1'])
            from signallab_pc.symbolic import Z
            self.assertEqual((value-gain*Z**(-delay)).simplify(),0)
            analysis_action.trigger();analysis=self.calculated_analysis()
            data=analysis.frequency_data
            assert_allclose(data.response,gain*np.exp(-1j*data.omega*delay),atol=2e-12)
            self.assertTrue(np.isfinite(data.response).all())

    def test_transform_button_to_general_system_analysis(self):
        source=self.transform();before=self.host.project.records();self.transform_analysis_action(source).trigger();panel=self.calculated_analysis()
        self.assertIsNone(panel.system);self.assertIsNone(panel.analyzed_system)
        self.assertFalse(panel.result_tabs.isTabVisible(2));self.assertFalse(panel.result_tabs.isTabVisible(3))
        self.assertFalse(panel.expression_actions.isHidden());self.assertEqual(len(self.host.project.headers('system')),0)
        self.assertTrue(panel.roc_choice.isHidden());self.assertIsNone(self.host.project.get(panel._definition_id)['request']['roc_spec'])
        data=panel.frequency_data;self.assertTrue(np.isfinite(data.response[0]));self.assertTrue(np.isnan(data.response[30]));self.assertTrue(np.isfinite(data.delay[10]))
        saved=self.host.project.get(panel._definition_id);self.assertEqual(saved['result']['model_kind'],'expression');self.assertEqual(saved['request']['source_calculation']['request']['expression'],SOURCE)
        self.assertEqual(self.host.project.records()[:len(before)],before)

    def test_result_library_path_preserves_expression_and_conditions(self):
        from signallab_pc.result_expressions import send_expression
        record=self.source_record();key=self.host.publish(record);send_expression(self.host,key,'system');panel=self.calculated_analysis()
        saved=self.host.project.get(panel._definition_id)
        self.assertEqual(saved['request']['source_calculation'],record);self.assertIn('DTFT calculada',saved['result']['frequency_interpretation'])
        self.assertEqual(self.host.project.get(key),record)

    def test_system_import_path_accepts_nonrational_expression(self):
        record=self.source_record();key=self.host.publish(record);self.host.open_tool(ROUTES['system_analysis',0]);panel=self.host.pages[self.host.current_operation].panel
        panel.system_import.load_result(key);self.assertEqual(self.warnings,[]);self.assertEqual(panel.definition_mode.currentIndex(),1)
        self.calculated_analysis();self.assertIsNone(panel.system);self.assertTrue(panel.frequency_export.isEnabled())

    def test_general_hs_limits_derivative_and_export(self):
        from signallab_pc.result_expressions import ExpressionResult
        from signallab_pc.frequency_analysis import export_frequency
        self.host.open_tool(ROUTES['system_analysis',0]);panel=self.host.pages[self.host.current_operation].panel
        panel.load_expression(ExpressionResult('log(1+s)/s','s'));panel.w0.setText('0');panel.w1.setText('2');panel.count.setText('21');panel.calculate();self.assertEqual(self.warnings,[])
        data=panel.frequency_data;self.assertIsNotNone(data);assert_allclose(data.response[0],1,atol=1e-13);assert_allclose(data.delay[0],.5,atol=1e-13)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'response.json';export_frequency(data,path);document=json.loads(path.read_text())
            self.assertEqual(document['system']['format'],'signallab-expression-system');self.assertEqual(document['response_real'][0],1)

    def test_exported_definition_reloads_without_losing_original_support(self):
        from signallab_pc.result_expressions import send_expression
        key=self.host.publish(self.source_record());send_expression(self.host,key,'system');panel=self.calculated_analysis();original=panel.frequency_data.response.copy()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'system.json';self.host.project.export_record(panel._definition_id,path)
            panel.system_import.open_file(path);self.assertEqual(self.warnings,[]);panel=self.calculated_analysis()
        assert_allclose(panel.frequency_data.response,original,atol=1e-13,equal_nan=True)
        record=self.host.project.get(panel._definition_id);self.assertIn('DTFT calculada',record['result']['frequency_interpretation'])

    def test_bilateral_sinc_to_frequency_analysis_and_library_reload(self):
        from signallab_pc.result_expressions import expression_result,send_expression
        source=TransformLab(self.host,'z');self.widgets.append(source)
        source.expression.setText('sin(0.5*pi*(n-4))/(pi*(n-4))');source.lower.setText('-oo');source.upper.setText('oo');source.calculate_button.click()
        self.assertEqual(self.warnings,[]);self.assertFalse(source.last['evaluated']);self.assertTrue(source.last['convergence_empty'])
        action = self.transform_analysis_action(source)
        self.assertTrue(action.isEnabled());self.assertIn('exp(iw)',action.text());action.trigger()
        panel=self.calculated_analysis();self.assertEqual(panel.definition_mode.currentIndex(),2)
        data=panel.frequency_data;assert_allclose(data.magnitude[:50],1,atol=1e-13);assert_allclose(data.magnitude[51:],0,atol=1e-13)
        assert_allclose(data.magnitude[50],.5,atol=1e-13);assert_allclose(data.delay[:50],4,atol=1e-13);self.assertTrue(np.isnan(data.delay[50:]).all())
        saved=self.host.project.get(panel._definition_id);self.assertEqual(saved['result']['model_kind'],'frequency');self.assertFalse(saved['request']['source_calculation']['result']['evaluated'])
        expression=expression_result(saved);self.assertEqual(expression.variable,'w');self.assertEqual(expression.units,'rad/muestra')
        send_expression(self.host,panel._definition_id,'system');panel=self.calculated_analysis();assert_allclose(panel.frequency_data.response,data.response,atol=1e-13)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ideal.json';self.host.project.export_record(panel._definition_id,path);panel.system_import.open_file(path);panel=self.calculated_analysis()
        assert_allclose(panel.frequency_data.response,data.response,atol=1e-13);self.assertIsNone(panel.system);self.assertTrue(panel.roc_choice.isHidden())

    def test_dtft_plot_button_opens_and_reopens_real_figure(self):
        from signallab_pc.symbolic_fourier_panel import SymbolicFourierPanel
        panel=SymbolicFourierPanel(self.host,discrete=True);self.widgets.append(panel)
        panel.expression.setText('sin(0.5*pi*(n-4))/(pi*(n-4))');panel.lower.setText('-oo');panel.upper.setText('oo');panel.calculate_button.click()
        self.assertIs(panel.result_actions.slots['graph'], panel.sample_button)
        self.assertIs(panel.sample_button.parentWidget(), panel.result_actions)
        self.assertEqual(self.warnings,[]);self.assertTrue(panel.sample_button.isEnabled());panel.sample_button.click();self.app.processEvents()
        window=panel.output.canvas._signallab_window;self.widgets.append(window)
        self.assertTrue(window.isVisible());self.assertEqual(panel.output.views.currentIndex(),0);self.assertGreater(len(panel.output.figure.axes[0].lines),0)
        values=panel.output.result.values;self.assertAlmostEqual(abs(values[len(values)//2]),1);self.assertAlmostEqual(abs(values[0]),0)
        count = len(self.host.project.headers())
        window.hide();panel.tabs.setCurrentIndex(0);panel.sample_button.click();self.app.processEvents();self.assertTrue(window.isVisible());self.assertEqual(self.warnings,[])
        self.assertEqual(len(self.host.project.headers()), count)
        panel.expression.setText('0')
        self.assertFalse(panel.sample_button.isEnabled())
        self.assertFalse(window.isVisible())
        panel.calculate_button.click();self.app.processEvents()
        self.assertFalse(window.isVisible())
        panel.sample_button.click();self.app.processEvents()
        self.assertTrue(window.isVisible());assert_allclose(panel.output.result.values, 0)

    def test_periodic_dtft_draws_spectral_lines(self):
        from signallab_pc.distributions import dirac_terms
        from signallab_pc.symbolic_fourier_panel import SymbolicFourierPanel
        panel=SymbolicFourierPanel(self.host,discrete=True);self.widgets.append(panel)
        panel.expression.setText('ImpulseTrain(n-1,4)');panel.lower.setText('-oo');panel.upper.setText('oo')
        panel.calculate_button.click();panel.sample_button.click();self.app.processEvents()
        window=panel.output.canvas._signallab_window;self.widgets.append(window)
        self.assertTrue(window.isVisible());self.assertEqual(self.warnings,[])
        lines=dirac_terms(panel.output.result)
        assert_allclose([position for position,_ in lines],[-np.pi,-np.pi/2,0,np.pi/2])
        assert_allclose([abs(weight) for _,weight in lines],np.pi/2)

    def test_generalized_fourier_graph_preserves_lines_and_principal_value_breaks(self):
        from signallab_pc.distributions import dirac_terms
        from signallab_pc.symbolic_fourier_panel import SymbolicFourierPanel

        panel=SymbolicFourierPanel(self.host);self.widgets.append(panel)
        panel.expression.setText('Step(t-1)*PulseTrain(t-1,4,2)')
        panel.start.setText('-pi');panel.stop.setText('pi');panel.count.setText('18')
        panel.calculate_button.click();panel.sample_button.click();self.app.processEvents()
        self.assertEqual(self.warnings,[])
        self.assertEqual(panel.masked.data['undefined_count'],0)
        assert_allclose(panel.masked.data['principal_value_poles'],[-np.pi/2,0,np.pi/2])
        self.assertAlmostEqual(dict(dirac_terms(panel.masked.source))[0],np.pi/2)
        self.assertTrue(np.isnan(panel.masked.figure.axes[0].lines[0].get_ydata()).any())
        self.widgets.append(panel.masked.canvas._signallab_window)

    def test_periodic_laplace_spectrum_reused_by_inverse_fourier(self):
        from signallab_pc.result_expressions import send_expression
        source=TransformLab(self.host,'laplace');self.widgets.append(source)
        source.interpretation.setCurrentIndex(1);source.expression.setText('PulseTrain(t-1/4,1,1/4)')
        source.calculate_button.click()
        self.assertEqual(self.warnings,[])
        self.assertTrue(source.last['convergence_empty']);self.assertTrue(source.reuse_button.isEnabled())
        key=source.records[source.record_key()][2]
        send_expression(self.host,key,'fourier_inverse')
        panel=self.host.pages[self.host.current_operation].panel
        panel.calculate_button.click();panel.start.setText('0');panel.stop.setText('1');panel.count.setText('9');panel.sample_button.click()
        self.app.processEvents();self.assertEqual(self.warnings,[])
        self.assertEqual(panel.last[1]['method'],'periodic_fourier_pair')
        assert_allclose(panel.output.result.values,[0,0,.5,1,.5,0,0,0,0])

    def test_typed_periodic_formula_survives_exact_amplitude_adjustment_and_dtft(self):
        import sympy as sp
        from signallab_pc.result_expressions import send_expression
        from signallab_pc.signal_transform_panel import SignalTransformPanel
        from signallab_pc.symbolic import N,parse
        from signallab_pc.toolbox import LocalInput

        generator=LocalInput('Crear una señal','discrete');self.widgets.append(generator)
        generator.enable_periodic_definition();generator.expression.setText('PulseTrain(n-1,5,2)')
        self.assertFalse(generator.repeat_period.isChecked())
        signal=generator.read();self.assertEqual(signal.metadata['periodic_definition'],generator.expression.text())
        panel=SignalTransformPanel(self.host,'discrete','scale');self.widgets.append(panel)
        panel.source.set_source(signal);panel.offset.setText('1/3');panel.amplitude.setText('2/3');panel.calculate()
        self.assertEqual(self.warnings,[])
        formula=parse(panel.result.expression)
        self.assertEqual(sp.simplify(formula.subs(N,11)),1)
        self.assertEqual(sp.simplify(formula.subs(N,-2)),sp.Rational(1,3))
        send_expression(self.host,panel.output.expression_key,'fourier_direct')
        dtft=self.host.pages[self.host.current_operation].panel;dtft.calculate_button.click()
        self.assertEqual(self.warnings,[])
        self.assertTrue(dtft.last[1]['evaluated'] and dtft.last[1]['distribution'])

    def test_generated_multicycle_formula_reaches_global_power_after_offset(self):
        import sympy as sp
        from PySide6.QtWidgets import QPushButton
        from signallab_pc.expression_measures_panel import ExpressionMeasuresPanel
        from signallab_pc.result_expressions import send_expression
        from signallab_pc.signal_transform_panel import SignalTransformPanel
        from signallab_pc.toolbox import ToolPage

        route = ROUTES['expression_measures','global']
        measures = ExpressionMeasuresPanel(self.host,'global')
        self.host.pages[route] = SimpleNamespace(panel=measures)
        generator = ToolPage(self.host, ROUTES['basic','generate'])
        self.widgets.append(generator)
        generator.source_domain.setCurrentIndex(1)
        formula = 'PulseTrain(t,1,1/4)+PulseTrain(t,sqrt(2),1/2)'
        generator.first.expression.setText(formula)
        generator.first.count.setText('51')
        calculate = next(button for button in generator.findChildren(QPushButton) if button.text()=='Calcular')
        with patch('signallab_pc.expression_measures_panel.run_request',new=execute):
            calculate.click()
            key = self.host.project.headers('expression')[0]['id']
            self.assertEqual(self.host.project.expression(key).source,formula)
            send_expression(self.host,key,'measures')
            measures.calculate_button.click()
            power = sp.Rational(1,4)+3*sp.sqrt(2)/8
            self.assertEqual(sp.simplify(sp.sympify(measures.last[1]['mean_square']['exact'])-power),0)

            offset = SignalTransformPanel(self.host,'continuous','scale')
            self.widgets.append(offset)
            signal = generator.first.read()
            self.assertIsNone(signal.copy_with(values=signal.values+1).full_definition)
            offset.source.set_source(signal)
            offset.offset.setText('2/3')
            offset.calculate_button.click()
            send_expression(self.host,offset.output.expression_key,'measures')
            measures.calculate_button.click()
            expected = power+sp.Rational(4,9)+sp.Rational(4,3)*(sp.Rational(1,4)+sp.sqrt(2)/4)
            self.assertEqual(sp.simplify(sp.sympify(measures.last[1]['mean_square']['exact'])-expected),0)
        self.assertEqual(self.warnings,[])

    def test_parity_samples_and_publishes_both_whole_axis_definitions(self):
        import sympy as sp
        from signallab_pc.distributions import dirac_terms
        from signallab_pc.signal_transform_panel import SignalTransformPanel
        from signallab_pc.symbolic import N, parse
        from signallab_pc.toolbox import LocalInput

        for domain, formula, origin, step in (
            ('discrete', 'PulseTrain(n-1,4,1)', '2', '1'),
            ('continuous', 'ImpulseTrain(t-1/4,1)', '1', '1/4'),
        ):
            with self.subTest(domain=domain):
                generator = LocalInput('Entrada', domain)
                generator.enable_periodic_definition()
                generator.expression.setText(formula)
                generator.origin.setText(origin)
                generator.step.setText(step)
                generator.count.setText('3')
                panel = SignalTransformPanel(self.host,domain,'parity')
                self.widgets.extend((generator,panel))
                panel.source.set_source(generator.read())
                panel.calculate()
                self.assertEqual(self.warnings,[])
                even, odd = panel.result
                self.assertEqual([label for label, _ in panel.output.formula_keys],
                                 ['Fórmula de la parte par','Fórmula de la parte impar'])
                if domain == 'discrete':
                    for signal, sign, (_, key) in zip((even,odd),(1,-1),panel.output.formula_keys):
                        expression = parse(self.host.project.expression(key).source)
                        self.assertEqual(sp.simplify(expression.subs(N,-5)-sign*sp.S.Half),0)
                        index = list(signal.axis).index(-1)
                        self.assertEqual(signal.values[index],sign/2)
                else:
                    self.assertEqual(dict(dirac_terms(even))[-.25],.5)
                    self.assertEqual(dict(dirac_terms(odd))[-.25],-.5)

    def test_dtft_result_reused_as_frequency_system(self):
        request=dict(operation='dtft_expression',expression='sin(0.3*pi*(n-4))/(pi*(n-4))',lower='-oo',upper='oo')
        from signallab_pc.symbolic_fourier_panel import SymbolicFourierPanel
        source=SymbolicFourierPanel(self.host,discrete=True);self.widgets.append(source)
        source.expression.setText(request['expression']);source.lower.setText('-oo');source.upper.setText('oo')
        source.calculate_button.click()
        source.to_cas_button.menu().aboutToShow.emit()
        source.to_cas_button.menu().actions()[0].trigger()
        sheet=self.host.pages[self.host.current_operation]
        self.assertEqual(sheet.entries[-1]['status'],'done',sheet.entries[-1].get('error'))
        sheet.input.setPlainText('subst(r1,w,3*pi/10)');sheet.calculate()
        from signallab_pc.cas_engine import restore
        import sympy as sp
        expected=sp.exp(-sp.I*4*3*sp.pi/10)/2
        self.assertEqual(sp.simplify(restore(sheet.state['results']['2'])-expected),0)
        source.reuse_button.menu().aboutToShow.emit()
        action=next(action for action in source.reuse_button.menu().actions() if action.text()=='Analizar como sistema H(w)')
        action.trigger()
        panel=self.calculated_analysis()
        assert_allclose(panel.frequency_data.magnitude[:30],1,atol=1e-13);assert_allclose(panel.frequency_data.magnitude[31:],0,atol=1e-13)
        self.assertEqual(panel.definition_mode.currentIndex(),2);self.assertIsNone(panel.system)

    def test_unhandled_qt_button_failure_reaches_visible_error_handler(self):
        import sys
        from PySide6.QtWidgets import QPushButton
        from signallab_pc.runtime_diagnostics import install_exception_hook
        seen=[];button=QPushButton();self.widgets.append(button)
        def fail():raise NameError('Callback failure probe')
        button.clicked.connect(fail)
        with patch('signallab_pc.runtime_diagnostics.report_error',side_effect=lambda *a,**k:seen.append((a,k))):
            previous=install_exception_hook(self.app)
            try:button.click()
            finally:sys.excepthook=previous
        self.assertEqual(len(seen),1);self.assertIn('NameError',seen[0][1]['details']);self.assertEqual(self.warnings,[])

    def test_failed_presentation_sets_terminal_status_and_ignores_duplicate(self):
        from PySide6.QtWidgets import QMainWindow,QPushButton
        from signallab_pc.ui import SignalLabWindow
        shell=QMainWindow();self.widgets.append(shell);shell.cancel_button=QPushButton(shell);calls=[]
        def fail(result):calls.append(result);raise RuntimeError('Presentation probe')
        worker=SimpleNamespace(cancel_event=__import__('threading').Event(),on_success=fail,label='Calculation probe',origin=('Health','probe'))
        shell._workers=[worker];shell.statusBar().showMessage('Calculando…')
        with patch('signallab_pc.runtime_diagnostics.report_error') as report:
            SignalLabWindow._worker_finished(shell,worker,42);SignalLabWindow._worker_finished(shell,worker,42)
        self.assertEqual(calls,[42]);self.assertEqual(shell._workers,[]);self.assertIn('no se pudo presentar',shell.statusBar().currentMessage());report.assert_called_once()

    def test_worker_diagnostic_preserves_trace_and_stays_local(self):
        from signallab_pc.ui import _OperationWorker
        from signallab_pc.runtime_diagnostics import diagnostic
        def fail():raise ArithmeticError('Health worker probe')
        worker=_OperationWorker(fail);seen=[];worker.signals.failed.connect(lambda sender,error:seen.append(error));worker.run()
        self.assertEqual(seen,['Health worker probe']);self.assertIn('ArithmeticError',worker.failure_details)
        with tempfile.TemporaryDirectory() as folder:
            text,path=diagnostic(seen[0],worker.failure_details,'Health probe',folder)
            self.assertEqual(path.parent,Path(folder));self.assertIn('ArithmeticError',path.read_text(encoding='utf-8'));self.assertIn('Referencia:',text)

    def test_worker_coalesces_progress_before_queueing_ui_updates(self):
        from signallab_pc import jobs
        from signallab_pc.ui import _OperationWorker

        now = 0.0

        def calculate():
            nonlocal now
            for now, value in ((0., 0), (.01, 1), (.03, 2), (.09, 3), (.18, 3), (.19, 4)):
                jobs.publish_progress(value)
            return 'resultado'

        worker = _OperationWorker(calculate)
        progress, results = [], []
        worker.signals.progressed.connect(lambda _worker, value: progress.append(value))
        worker.signals.finished.connect(lambda _worker, value: results.append(value))
        with patch('time.monotonic', side_effect=lambda: now):
            worker.run()
        self.assertEqual(progress, [0, 3, 4])
        self.assertEqual(results, ['resultado'])

    def test_numerical_frequency_limits_reach_report_and_export(self):
        from signallab_pc.frequency_analysis import export_frequency
        self.host.open_tool(ROUTES['system_analysis',0]);panel=self.host.pages[self.host.current_operation].panel
        panel.domain.setCurrentIndex(1);panel.definition_mode.setCurrentIndex(1);panel.transfer_formula.setText('1/(1-z^(-1))')
        panel.w0.setText('0');panel.w1.setText('2*pi');panel.count.setText('9');panel.calculate_button.click();self.assertEqual(self.warnings,[])
        data=panel.frequency_data;self.assertTrue(np.isnan(data.response[[0,-1]]).all());self.assertTrue(np.isfinite(data.response[1:-1]).all())
        self.assertTrue(np.isnan(data.delay[[0,-1]]).all())
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'response.json';export_frequency(data,path);saved=json.loads(path.read_text())
            self.assertEqual(len(saved['frequency']),9);self.assertIsNone(saved['response_real'][0]);self.assertIsNone(saved['response_real'][-1]);self.assertIsNone(saved['group_delay'][0])
        panel.domain.setCurrentIndex(0);panel.transfer_formula.setText('(s^2+2*s+1)/(s^2+3*s+2)')
        panel.w0.setText('1e160');panel.w1.setText('1e200');panel.count.setText('3');panel.calculate_button.click();self.assertEqual(self.warnings,[])
        self.assertTrue(np.isfinite(panel.frequency_data.response).all());assert_allclose(panel.frequency_data.magnitude,1,atol=1e-13)

    def test_cas_library_inverse_preserves_roc_and_requires_unknown_selection(self):
        from signallab_pc.cas_panel import CasWorksheet
        from signallab_pc.cas_transfer import payload
        from signallab_pc.result_expressions import send_expression
        from signallab_pc.signal_notation import read
        from signallab_pc.symbolic import N,T
        for domain,roc in [('digital',{'mode':'left'}),('digital',{'mode':'radius','radius':.75}),('analog',{'mode':'left'}),('analog',{'mode':'line','sigma':-1})]:
            system=Transfer([1],[1,-.5] if domain=='digital' else [1,.5],domain=domain,roc=roc);key=self.host.publish(system)
            sheet=CasWorksheet(self.host);self.widgets.append(sheet);sheet.import_result(payload(system),'Sistema',key)
            sheet.input.setPlainText('simplify(r1)');sheet.input.evaluateRequested.emit();self.assertEqual(sheet.entries[-1]['status'],'done')
            result_id=sheet.entries[-1]['result_id'];send_expression(self.host,result_id,'inverse');panel=self.host.pages[self.host.current_operation].panel
            if domain=='digital':
                self.assertEqual(panel.roc.currentIndex(),1 if roc['mode']=='left' else 2);panel.include_samples.setChecked(False)
                if roc['mode']=='radius':self.assertEqual(float(panel.radius.text()),.75)
            else:
                self.assertEqual(panel.interpretation.currentIndex(),1);self.assertEqual(panel.laplace_roc.currentIndex(),1 if roc['mode']=='left' else 2)
                if roc['mode']=='line':self.assertEqual(float(panel.sigma.text()),-1)
            self.transform_analysis_action(panel).trigger();self.assertEqual(self.warnings,[])
            analysis=self.host.pages[self.host.current_operation].panel;self.assertEqual(analysis.roc_choice.currentIndex(),1 if roc['mode']=='left' else 2)
            self.host.open_tool(ROUTES['transform_lab','z' if domain=='digital' else 'laplace'])
            panel.calculate_button.click();self.assertEqual(self.warnings,[]);self.assertTrue(panel.last['evaluated'])
            value=read(panel.last['result'],('n',))
            if domain=='digital':self.assertAlmostEqual(float(value.subs(N,-1)),-2 if roc['mode']=='left' else 0)
            else:self.assertAlmostEqual(float(value.subs(next(v for v in value.free_symbols if v.name=='t'),-1)),-float(np.exp(.5)))
            sheet.input.setPlainText('2*r2');sheet.input.evaluateRequested.emit();changed=sheet.entries[-1]['result_id']
            send_expression(self.host,changed,'inverse');panel=self.host.pages[self.host.current_operation].panel
            self.assertEqual((panel.roc if domain=='digital' else panel.laplace_roc).currentIndex(),-1)
            before=len(self.host.project.records());panel.calculate_button.click();self.assertEqual(len(self.host.project.records()),before)
            self.assertEqual(len(self.warnings),1);self.warnings.clear()

    def test_cas_system_roc_and_clock_reach_analysis_and_survive_reload(self):
        from signallab_pc.cas_panel import CasWorksheet
        from signallab_pc.cas_transfer import payload
        for domain,roc,period in [('digital',{'mode':'left'},.01),('analog',{'mode':'left'},None)]:
            system=Transfer([1],[1,-.5] if domain=='digital' else [1,.5],domain=domain,roc=roc,sample_period_s=period);key=self.host.publish(system)
            sheet=CasWorksheet(self.host);self.widgets.append(sheet);sheet.import_result(payload(system),'Sistema',key)
            sheet.input.setPlainText('simplify(r1)');sheet.input.evaluateRequested.emit();self.assertEqual(sheet.entries[-1]['status'],'done')
            saved=self.host.project.get(sheet.entries[-1]['result_id']);self.assertEqual(saved['cas_answer']['system_context']['roc'],roc)
            sheet.send_result('digital' if domain=='digital' else 'analog');panel=self.host.pages[self.host.current_operation].panel
            self.assertEqual(panel.roc_choice.currentIndex(),1);panel.count.setText('17');panel.calculate_button.click();self.assertEqual(self.warnings,[])
            self.assertEqual(panel.system.roc,roc);self.assertEqual(panel.system.sample_period_s,period)
            self.assertIsNone(panel.frequency_data)
            with tempfile.TemporaryDirectory() as directory:
                path=Path(directory)/'system.json';self.host.project.export_record(panel._definition_id,path);panel.system_import.open_file(path)
                panel.calculate_button.click();self.assertEqual(self.warnings,[]);self.assertEqual(panel.system.roc,roc)
                self.assertEqual(panel.system.sample_period_s,period)

    def test_cas_worksheet_rewrite_and_send_to_frequency_analysis(self):
        from signallab_pc.cas_panel import CasWorksheet
        from signallab_pc.cas_transfer import payload
        sheet=CasWorksheet(self.host);self.widgets.append(sheet)
        request=dict(operation='dtft_expression',expression='sin(pi*n/2)/(pi*n)',lower='-oo',upper='oo');record=dict(request=request,result=execute(request));key=self.host.publish(record)
        sheet.import_result(payload(record),'DTFT',key);sheet.input.setPlainText('simplify(r1)');sheet.input.evaluateRequested.emit()
        self.assertEqual(sheet.entries[-1]['status'],'done');saved=self.host.project.get(sheet.entries[-1]['result_id']);self.assertEqual(saved['cas_answer']['frequency_units'],'rad/muestra')
        sheet.send_result('frequency');panel=self.calculated_analysis();self.assertEqual(panel.definition_mode.currentIndex(),2)
        self.assertEqual(panel.frequency_data.units,'rad/muestra');self.assertEqual(self.warnings,[])

    def test_dtft_numeric_input_copy_preserves_period_origin_and_domain(self):
        import sympy as sp
        from signallab_pc.cas_engine import restore
        from signallab_pc.symbolic import N
        from signallab_pc.inverse_dtft_panel import InverseDtftPanel
        from signallab_pc.symbolic_fourier_panel import SymbolicFourierPanel
        from signallab_pc.fourier_workflow import prepare_fourier_inputs
        numeric=InverseDtftPanel(self.host)
        algebra=SymbolicFourierPanel(self.host,inverse=True,discrete=True)
        self.widgets.extend((numeric,algebra))
        numeric.source.origin.setText('0')
        numeric.source.expression.setText('where(w<=pi/3,1,0)')
        numeric.source._expression_origin=(numeric.source.expression.text(),None)
        numeric.source._expression_frequency_condition='w>=0'
        one=SimpleNamespace(panel=numeric,tool_item=ROUTES['inverse_dtft',0])
        two=SimpleNamespace(panel=algebra,tool_item=ROUTES['dtft_symbolic',1])
        prepare_fourier_inputs(one,two).apply()
        self.assertEqual(algebra._frequency_origin,'0')
        self.assertEqual(algebra._frequency_condition,'w>=0')
        algebra.calculate_button.click()
        self.assertEqual(self.warnings,[])
        self.assertEqual(restore(algebra.last[1]['cas_encoded']).subs(N,0),sp.Rational(1,6))

    def test_dtft_send_button_preserves_frequency_exclusions(self):
        from signallab_pc.symbolic_fourier_panel import SymbolicFourierPanel
        panel=SymbolicFourierPanel(self.host,discrete=True);self.widgets.append(panel)
        panel.expression.setText('1/n');panel.lower.setText('1')
        panel.calculate_button.click()
        panel.to_cas_button.menu().aboutToShow.emit()
        panel.to_cas_button.menu().actions()[0].trigger()
        sheet=self.host.pages[self.host.current_operation]
        self.assertEqual(self.warnings,[])
        self.assertEqual(sheet.entries[-1]['status'],'done',sheet.entries[-1].get('error'))
        self.assertEqual(sheet.entries[-1]['answer']['frequency_units'],'rad/muestra')
        response=self.host.publish({'result':{'result':'exp(I*w)','output_variable':'w','frequency_units':'rad/muestra'}})
        from signallab_pc.cas_transfer import payload
        from signallab_pc.cas_import import import_result
        typed=import_result({'cell':1,'payload':payload(self.host.project.get(response))})
        transformed=execute(dict(operation='cas_worksheet',state=typed['state'],cell=2,source='conj(r1)'))
        self.assertEqual(transformed['expression'],'exp(-I*w)')
        sheet.input.setPlainText('subst(r1,w,0)');sheet.input.evaluateRequested.emit()
        self.assertEqual(sheet.entries[-1]['status'],'error')
        self.assertIn('fuera del dominio',sheet.entries[-1]['error'])
        sheet.input.setPlainText('subst(r1,w,pi)');sheet.input.evaluateRequested.emit()
        self.assertEqual(sheet.entries[-1]['status'],'done',sheet.entries[-1].get('error'))
        self.assertEqual(sheet.entries[-1]['answer']['expression'],'-log(2)')

    def test_discrete_bins_do_not_become_temporal_filter_inputs(self):
        from signallab_pc.operations import dft
        from signallab_pc.windowing import multiply_signals,window_impulse
        from signallab_pc.state_simulation_inputs import prepare_inputs
        from signallab_pc.state_space import StateModel
        bins=dft(Signal([1,2,3]))
        model=StateModel([[.5]],[[1]],[[1]],[[0]],dt=1)
        for operation in (lambda:multiply_signals(bins,bins),lambda:window_impulse(bins),
                          lambda:prepare_inputs(model,[bins])):
            with self.assertRaisesRegex(ValueError,'señal temporal'):operation()

    def test_spectral_roles_remain_distinct_in_comparison_and_energy(self):
        from signallab_pc.fourier import energy_density
        from signallab_pc.result_comparison import compare
        filt=Signal([1,1,1],-1,1,'rad/muestra',domain='frequency',metadata={'operation':'frequency_filter'})
        with self.assertRaisesRegex(ValueError,'respuesta de un filtro'):energy_density(filt)
        density=filt.copy_with(metadata={'operation':'energy_density'})
        with self.assertRaisesRegex(ValueError,'misma clase'):compare(filt,density)

    def test_piecewise_cas_and_report_use_readable_mathematical_conditions(self):
        from signallab_pc.frequency_filter_panel import FrequencyFilterPanel
        from signallab_pc.cas_presentation import presentation_html
        from signallab_pc.cas_engine import calculate
        from signallab_pc.math_display import latex
        from signallab_pc.vector_math import render_latex
        from signallab_pc.expression_structure import parse_cases,periodic_display
        from signallab_pc.report_view import ReportView
        panel=FrequencyFilterPanel(self.host);self.widgets.append(panel)
        panel.h.expression.setText('Piecewise((1,abs(w)<=pi/5),(0,(abs(w)>pi/5) & (abs(w)<=pi/2)),(2,(abs(w)>pi/2) & (abs(w)<=pi)))')
        panel.calculate_button.click();panel.cas_definition.trigger()
        sheet=self.host.pages[self.host.current_operation]
        answer=sheet.entries[-1]['answer']
        body=presentation_html(sheet.report,answer['presentation'],900)
        self.assertNotIn('<pre',body)
        self.assertIn('Frecuencia dentro del período',body)
        self.assertNotIn('Fuera de estos casos',body)
        partial='Piecewise((1,Abs(-pi+Mod(w+pi,2*pi))<pi/5))'
        partial_view=ReportView();self.widgets.append(partial_view)
        self.assertIn('Fuera de estos casos',partial_view._render_formula(partial))
        shown,definitions=periodic_display(answer['presentation']['text'])
        self.assertEqual(len(definitions),1)
        cases=parse_cases(shown)
        self.assertEqual([value for value,_ in cases[0]],['1','0','2'])
        for expression,expected in [('subst(r1,w,0)','1'),('subst(r1,w,pi/3)','0'),('subst(r1,w,3*pi/4)','2')]:
            result=calculate(dict(cell=2,state=sheet.state,source=expression))
            self.assertEqual(result['expression'],expected)
        self.assertEqual(latex('Eq(0,n)'),'n=0')
        self.assertEqual(latex('Eq(n,0)'),'n=0')
        self.assertEqual(latex('Ne(n,0)'),r'n\neq 0')
        for expression in ('Eq(n,0)','Abs(w)','Mod(w+pi,2*pi)','(w>0) & (w<=pi)','And(w>0,w<pi)'):
            render_latex(latex(expression))
        view=ReportView();self.widgets.append(view)
        formula=view._render_formula('h[n] = '+self.host.project.get(panel.impulse_key)['result']['result'])
        self.assertIsNotNone(formula)
        nested='Piecewise((1,w<0),(Piecewise((2,w<1),(3,True)),True))'
        self.assertEqual(parse_cases(nested),([('1','w < 0'),('2','w < 1')],'3'))
        self.assertEqual(self.warnings,[])

    def test_ideal_filter_sends_each_formula_and_selected_samples(self):
        from signallab_pc.frequency_filter_panel import FrequencyFilterPanel
        from signallab_pc.cas_engine import restore
        panel=FrequencyFilterPanel(self.host);self.widgets.append(panel)
        panel.h.expression.setText('Piecewise((exp(-2*i*w), (w >= -pi/2) & (w <= pi/2)), (0, True))')
        panel.calculate_button.click()
        self.assertTrue(panel.cas_definition.isEnabled())
        self.assertTrue(panel.cas_impulse.isEnabled())
        self.assertEqual(panel.reuse_button.text(),'Usar filtro en…')
        self.assertIs(panel.cas_button.parentWidget(),panel.reuse_button.parentWidget())
        self.assertIs(panel.view.actions.parentWidget(),panel.tabs.parentWidget())
        panel.reuse_button.menu().aboutToShow.emit()
        inverse=next(action for action in panel.reuse_button.menu().actions() if action.text()=='DTFT inversa algebraica')
        inverse.trigger()
        destination=self.host.pages[self.host.current_operation].panel
        self.assertIn('Piecewise',destination.expression.text())
        panel.cas_definition.trigger();sheet=self.host.pages[self.host.current_operation]
        self.assertEqual(sheet.input.toPlainText(),'r1')
        response=execute(dict(operation='cas_worksheet',state=sheet.state,cell=3,source='subst(r1,w,pi)'))
        self.assertEqual(response['expression'],'0')
        panel.cas_impulse.trigger()
        self.assertEqual(sheet.input.toPlainText(),'r2')
        self.assertEqual(sheet.entries[-1]['status'],'done',sheet.entries[-1].get('error'))
        check=execute(dict(operation='cas_worksheet',state=sheet.state,cell=3,source='subst(r2,n,2)'))
        self.assertEqual(check['expression'],'1/2')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            execute(dict(operation='cas_worksheet',state=sheet.state,cell=3,source='subst(r2,n,1/2)'))
        sheet.input.setPlainText('simplify(r2)')
        panel.selector.setCurrentIndex(1)
        self.assertEqual(panel.reuse_button.text(),'Usar señal en…')
        panel.cas_samples.trigger()
        self.assertEqual(sheet.input.toPlainText(),'simplify(r2)')
        self.assertEqual(restore(sheet.state['results']['3']).shape,(65,2))
        self.assertEqual(self.warnings,[])

    def test_conditional_dtft_plot_and_export_keep_undefined_frequency(self):
        from signallab_pc.symbolic_fourier_panel import SymbolicFourierPanel
        panel=SymbolicFourierPanel(self.host,discrete=True);self.widgets.append(panel)
        panel.expression.setText('1/n');panel.lower.setText('1');panel.upper.setText('oo');panel.calculate_button.click();self.assertEqual(self.warnings,[])
        self.assertTrue(panel.sample_button.isEnabled());panel.start.setText('-1');panel.stop.setText('1');panel.count.setText('5');panel.sample_button.click();self.app.processEvents()
        self.assertEqual(self.warnings,[]);self.assertEqual(panel.masked.data['samples'][2],None);self.assertEqual(panel.masked.table.model.value(2,1),'No definido')
        window=panel.masked.canvas._signallab_window;self.widgets.append(window);self.assertTrue(window.isVisible())
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'grid.json';panel.masked.save(path);data=json.loads(path.read_text());self.assertEqual(data['samples'][2],None);self.assertEqual(len(data['samples']),5)
        panel.expression.setText('(1/2)^n');panel.lower.setText('0');panel.calculate_button.click();self.assertFalse(panel.tabs.isTabVisible(panel.masked_index))

    def test_rational_transfer_still_retains_numeric_system(self):
        from signallab_pc.result_expressions import ExpressionResult
        self.host.open_tool(ROUTES['system_analysis',0]);panel=self.host.pages[self.host.current_operation].panel
        panel.load_expression(ExpressionResult('z^2/(z-1/2)','z'));panel.count.setText('21');panel.calculate();self.assertEqual(self.warnings,[])
        self.assertIsInstance(panel.system,Transfer);self.assertEqual(panel.system.advance,1)
        z=np.exp(1j*panel.frequency_data.omega);assert_allclose(panel.frequency_data.response,z*z/(z-.5),atol=2e-13)
        self.assertTrue(panel.expression_actions.isHidden());self.assertTrue(panel.result_tabs.isTabVisible(2));self.assertFalse(panel.roc_choice.isHidden())



    def test_report_header_opens_and_selects_available_figures(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QWidget,QVBoxLayout,QTabWidget
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
        from signallab_pc.plot_view import install_enlarge
        tabs=QTabWidget();self.widgets.append(tabs);canvases=[];toolbars=[]
        for label in ('Frecuencia','Polos y ceros'):
            page=QWidget();box=QVBoxLayout(page);tabs.addTab(page,label)
            canvas=FigureCanvasQTAgg(Figure());bar=NavigationToolbar2QT(canvas,page);box.addWidget(bar);box.addWidget(canvas)
            canvases.append(canvas);toolbars.append(bar)
        # Figure order follows the result tabs, even when components bind in a different order.
        for bar in reversed(toolbars):
            install_enlarge(bar);self.widgets.append(bar.canvas._signallab_window)
        report=QWidget();tabs.addTab(report,'Informe');tabs.resize(820,480);tabs.show();self.app.processEvents()
        launcher=tabs.cornerWidget(Qt.Corner.TopRightCorner);self.assertIsNotNone(launcher);self.assertFalse(launcher.isEnabled())
        for canvas in canvases:canvas.figure.add_subplot(111).plot([0,1],[0,1]);canvas.draw()
        self.app.processEvents()
        for canvas in canvases:canvas._signallab_window.hide()
        tabs.setCurrentWidget(report);self.app.processEvents();self.assertTrue(launcher.isVisible());launcher.click();self.app.processEvents()
        self.assertTrue(canvases[0]._signallab_window.isVisible());canvases[0]._signallab_window.hide()
        launcher.rebuild()
        self.assertEqual([a.text() for a in launcher.menu.actions() if not a.isSeparator()],
                         ['Frecuencia','Polos y ceros','Abrir varios gráficos…'])
        launcher.menu.actions()[1].trigger();self.app.processEvents();self.assertTrue(canvases[1]._signallab_window.isVisible())
        source = canvases[1]._signallab_window
        additional = next(action.menu() for action in source.alternatives.menu().actions() if action.text() == 'Abrir también')
        additional.actions()[0].trigger()
        self.app.processEvents()
        self.assertTrue(all(canvas._signallab_window.isVisible() for canvas in canvases))
        self.assertIsNot(canvases[0]._signallab_window, source)
        tabs.setTabVisible(1,False);launcher.rebuild();self.assertEqual(len(launcher.menu.actions()),1)
        tabs.setTabEnabled(0,False);launcher.refresh();self.assertFalse(launcher.isEnabled());self.assertEqual(launcher.available(),[])
        self.assertEqual(self.warnings,[])

    def test_numeric_measures_keep_reports_and_reject_stale_windows(self):
        from PySide6.QtWidgets import QFileDialog
        from signallab_pc.expression_measures_panel import ExpressionMeasuresPanel

        panel = ExpressionMeasuresPanel(self.host, 'interval')
        self.widgets.append(panel)
        panel.method.setCurrentIndex(1)
        panel.domain.setCurrentIndex(1)
        panel.expression.setText('n')
        panel.lower.setText('-2')
        panel.upper.setText('2')
        panel.choose()
        with self.assertRaisesRegex(ValueError, 'temporal'):
            panel.load_expression(None)
        panel.calculate()
        self.assertEqual(panel.last[1]['calculation_status'], 'approximate')
        self.assertAlmostEqual(panel.last[1]['energy'], 10)
        self.assertIn('Energía del intervalo', panel.report.toPlainText())
        panel.start.setText('1')
        panel.stop.setText('-1')
        with patch.object(panel.sample_button, 'invalid_interval') as invalid:
            panel.sample()
        invalid.assert_called_once()
        panel.start.setText('-1')
        panel.stop.setText('1')
        with patch.object(self.host, '_run_operation') as pending:
            panel.sample()
        _, compute, accept = pending.call_args.args
        data = compute()
        panel.expression.setText('2*n')
        self.assertFalse(panel.sample_button.isEnabled())
        accept(data)
        panel.sample()
        self.assertEqual(len(self.host.project.headers()), 1)
        self.assertIsNone(panel.sample_key)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'report.txt'
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
                panel.save()
            self.assertIn('Energía del intervalo', path.read_text(encoding='utf8'))
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(directory, '')):
                panel.save()
            self.assertEqual(len(self.warnings), 1)

    def test_periodic_measures_request_a_period_when_detection_fails(self):
        from signallab_pc.expression_measures_panel import ExpressionMeasuresPanel

        panel = ExpressionMeasuresPanel(self.host, 'periodic')
        self.widgets.append(panel)
        panel.expression.setText('exp(-abs(t))')
        panel.period.clear()
        panel.calculate()
        self.assertEqual(len(self.warnings), 1)
        self.assertIn('período', self.warnings[0])
        self.assertIsNone(panel.last)
        self.assertEqual(self.host.project.headers(), [])

    def test_measures_plot_action_stays_with_report(self):
        from signallab_pc.expression_measures_panel import ExpressionMeasuresPanel
        panel=ExpressionMeasuresPanel(self.host,'interval');self.widgets.append(panel);panel.resize(1040,620);panel.show()
        from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
        from signallab_pc.plot_view import install_enlarge
        for toolbar in panel.findChildren(NavigationToolbar2QT):install_enlarge(toolbar)
        self.assertIs(panel.result_actions.slots['graph'], panel.sample_button)
        self.assertIs(panel.sample_button.parentWidget(), panel.result_actions)
        self.assertFalse(panel.sample_button.isEnabled())
        panel.domain.setCurrentIndex(1);panel.expression.setText('Impulse(n)');panel.lower.setText('-2');panel.upper.setText('2');panel.start.setText('-2');panel.stop.setText('2');panel.calculate_button.click()
        self.assertEqual(self.warnings,[]);self.assertTrue(panel.sample_button.isEnabled());self.app.processEvents();self.assertTrue(panel.sample_button.isVisible())
        panel.sample_button.click();self.app.processEvents();self.assertEqual(self.warnings,[]);window=panel.output.canvas._signallab_window;self.widgets.append(window);self.assertTrue(window.isVisible())
        assert_allclose(panel.output.result.values,[0,0,1,0,0]);self.assertAlmostEqual(panel.output.result.metadata['energy'],1)
        panel.prepare_cas()
        self.assertTrue(panel.cas_menu.actions())
        panel.prepare_signal_reuse()
        self.assertTrue(panel.signal_menu.actions())
        with patch('signallab_pc.cas_transfer.send_to_cas') as send:
            panel.prepare_cas()
            action = next(a for a in panel.cas_menu.actions() if a.text() == 'Muestras de la ventana')
            action.trigger()
            send.assert_called_once_with(self.host, panel.sample_key)
        count = len(self.host.project.headers())
        window.hide();panel.tabs.setCurrentIndex(0);panel.sample_button.click();self.app.processEvents();self.assertTrue(window.isVisible());self.assertEqual(self.warnings,[])
        self.assertEqual(len(self.host.project.headers()), count)

    def test_temporal_panel_rejects_incompatible_roc_without_publishing(self):
        from signallab_pc.temporal_panel import TemporalPanel
        panel = TemporalPanel(self.host);self.widgets.append(panel)
        for domain, denominator in (('digital', [1,-2]), ('analog', [1,-1])):
            with self.subTest(domain=domain):
                system = Transfer([1], denominator, domain, roc={'mode':'left'})
                key = self.host.project.add(system)
                panel.set_system(system, key);panel.stimulus.setCurrentIndex(1);panel.count.setText('5')
                count = len(self.host.project.headers())
                panel.calculate_button.click()
                self.assertIn('cola anticausal', self.warnings[-1])
                self.assertIn('inversa', self.warnings[-1])
                self.assertEqual(len(self.host.project.headers()), count)
                self.assertIsNone(panel.output.result)
                panel.set_system(Transfer([1], denominator, domain, roc={'mode':'right'}))
                self.warnings.clear()
                panel.calculate_button.click()
                self.assertEqual(self.warnings, [])
                self.assertIsNotNone(panel.output.result)
                panel.output.result = None

    def test_z_conditional_transform_reaches_worksheet_without_preselecting_a_branch(self):
        from signallab_pc.cas_engine import restore
        from signallab_pc.cas_transfer import can_send,payload
        panel=TransformLab(self.host,'z');self.widgets.append(panel)
        panel.expression.setText('where(a<2,1,0)');panel.lower.setText('0');panel.upper.setText('oo')
        panel.calculate_button.click()
        self.assertEqual(self.warnings,[])
        key=panel.records[panel.record_key()][2]
        record=self.host.project.get(key)
        self.assertTrue(can_send(record))
        self.assertIsNone(payload(record)['system_roc'])
        self.assertFalse(panel.reuse_button.isEnabled())
        panel.to_inverse()
        self.assertEqual(panel.mode.currentIndex(),0)
        self.assertTrue(panel.to_cas_button.isEnabled())
        panel.to_cas_button.click()
        self.assertEqual(self.warnings,[])
        sheet=self.host.pages[self.host.current_operation]
        for cell,(a,expected) in enumerate([(1,2),(2,0)],2):
            sheet.input.setPlainText(f'subst(subst(r1,a,{a}),z,2)');sheet.calculate()
            self.assertEqual(sheet.entries[-1]['status'],'done',sheet.entries[-1].get('error'))
            self.assertEqual(restore(sheet.state['results'][str(cell)]),expected)
        sheet.input.setPlainText('subst(r1,a,1)');sheet.calculate()
        sheet.input.setPlainText('inverse_z_transform(r4,z,n)');sheet.calculate()
        self.assertEqual(sheet.entries[-1]['status'],'done',sheet.entries[-1].get('error'))
        from signallab_pc.symbolic import N
        sequence=restore(sheet.state['results']['5'])
        self.assertEqual([sequence.subs(N,n) for n in (-1,0,1)],[0,1,1])

    def test_z_reciprocal_tail_from_direct_to_inverse(self):
        panel = TransformLab(self.host, 'z');self.widgets.append(panel)
        panel.expression.setText('Step(n-1)/n');panel.lower.setText('1');panel.upper.setText('oo')
        panel.calculate_button.click();panel.to_inverse()
        self.assertEqual(panel.roc.currentIndex(), 0)
        panel.include_samples.setChecked(True);panel.start.setText('-1');panel.count.setText('5')
        panel.calculate_button.click()
        self.assertEqual(self.warnings, [])
        _, result, _, _, signal = panel.records[panel.record_key()]
        self.assertEqual(result['method'], 'reciprocal_series_pairs')
        assert_allclose(signal.values, [0,0,1,.5,1/3])


    def test_fir_window_switch_ignores_hidden_manual_length(self):
        from signallab_pc.course_tools_panel import CourseToolsPanel
        panel=CourseToolsPanel(self.host,'fir');self.widgets.append(panel)
        panel.show();self.app.processEvents()
        self.assertTrue(panel.form.isRowVisible(panel.fields['taps']))
        self.assertNotIn('search',panel.fields)
        panel.band_edges.edits[1].setText('0.32*pi')
        panel.fields['dp'].setText('0.03');panel.fields['ds'].setText('0.03')
        panel.calculate_button.click()
        self.assertEqual(self.warnings,[])
        self.assertIn('dentro de tolerancias',panel.report.toPlainText())
        self.assertGreater(len(next(item for item in panel.items if isinstance(item,Transfer)).b),158)
        panel.fields['taps'].setText('158')
        panel.calculate_button.click()
        self.assertEqual(self.warnings,[])
        self.assertIn('Longitud fijada manualmente',panel.report.toPlainText())
        self.assertEqual(len(next(item for item in panel.items if isinstance(item,Transfer)).b),158)
        panel.fields['taps'].setText('entrada manual inválida')
        panel.fields['window'].setCurrentIndex(panel.fields['window'].findData('hamming'))
        self.assertFalse(panel.form.isRowVisible(panel.fields['taps']))
        panel.calculate_button.click()
        self.assertEqual(self.warnings,[])
        self.assertEqual(sum(isinstance(item,Transfer) for item in panel.items),1)
        self.assertIn('Búsqueda automática',panel.report.toPlainText())


    def test_power_and_amplitude_ranges_keep_distinct_references(self):
        from signallab_pc.vertical_ranges import Ordinate

        amplitude = Ordinate('magnitude')
        relative = Ordinate('magnitude', db=True, reference=2.)
        power = Ordinate('power', factor=10)
        power_db = Ordinate('power', db=True, factor=10)
        assert_allclose(amplitude.convert((.2, 2.), relative), [-20.,0.])
        assert_allclose(relative.convert((-20.,0.), amplitude), [.2,2.])
        assert_allclose(power.convert((.01, 10.), power_db), [-20.,10.])
        assert_allclose(power_db.convert((-20.,10.), power), [.01,10.])
        self.assertIsNone(power.convert((.01, 10.), relative))
        self.assertIsNone(amplitude.convert((-2., -1.), relative))

    def test_vertical_range_keeps_db_samples_and_frequency_zoom(self):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure
        from signallab_pc.plot_limits_dialog import VerticalRangeDialog
        from signallab_pc.plot_scale import apply_stable_scale
        figure=Figure();canvas=FigureCanvasQTAgg(figure);self.widgets.append(canvas)
        axis=figure.add_subplot(211);axis.set_ylabel('Módulo (dB)')
        frequencies=np.linspace(0,np.pi,401)
        values=np.where(frequencies<.3*np.pi,0.,-48.-8*np.sin(20*frequencies)**2)
        values[-1]=-400.
        line=axis.plot(frequencies,values)[0];axis.set_xlim(.1,3.1)
        phase=figure.add_subplot(212);phase.set_ylabel('Fase (rad)');phase.plot(frequencies,-frequencies)
        original_phase=phase.get_ylim();original_x=axis.get_xlim()
        self.assertEqual(apply_stable_scale(figure),[axis]);self.assertGreater(axis.get_ylim()[0],-100)
        dialog=VerticalRangeDialog(canvas);self.widgets.append(dialog)
        dialog.mode.setCurrentIndex(dialog.mode.findData('full'));dialog.apply()
        apply_stable_scale(figure);self.assertLessEqual(axis.get_ylim()[0],-400)
        dialog=VerticalRangeDialog(canvas);self.widgets.append(dialog)
        dialog.mode.setCurrentIndex(dialog.mode.findData('manual'))
        dialog.minimum.setText('-70');dialog.maximum.setText('2');dialog.apply()
        apply_stable_scale(figure);self.assertEqual(axis.get_ylim(),(-70.,2.))
        self.assertEqual(axis.get_xlim(),original_x);self.assertEqual(phase.get_ylim(),original_phase)
        assert_allclose(line.get_ydata(),values)



    def test_inverse_z_automatic_scope_does_not_block_an_infinite_sequence(self):
        panel=TransformLab(self.host,'z');self.widgets.append(panel)
        panel.mode.setCurrentIndex(1);panel.sample_scope.setCurrentIndex(1)
        panel.expression.setText('-18/(z+1)');panel.start.setText('-2');panel.count.setText('7')
        panel.calculate_button.click()
        self.assertEqual(self.warnings,[]);self.assertTrue(panel.last['evaluated'])
        self.assertEqual(panel.last['origin'],-2)
        self.assertEqual([v[0] for v in panel.last['numeric_samples']],[0,0,0,-18,18,-18,18])
        self.assertIn('El soporte no es finito',panel.report.toPlainText())
        self.assertFalse(panel.start.isHidden());self.assertFalse(panel.count.isHidden())
        self.assertTrue(panel.to_cas_button.isEnabled());self.assertTrue(panel.reuse_button.isEnabled())
        panel.expression.setText('z^2+3/z');panel.calculate_button.click()
        self.assertEqual(self.warnings,[]);self.assertEqual(panel.last['origin'],-2)
        self.assertEqual([v[0] for v in panel.last['numeric_samples']],[1,0,0,3])
        panel.expression.setText('1/(1-1000000/z)');panel.start.setText('0');panel.count.setText('65')
        panel.calculate_button.click()
        self.assertEqual(self.warnings,[]);self.assertTrue(panel.last['evaluated'])
        self.assertIsNone(panel.last['numeric_samples']);self.assertIn('No se generó el gráfico',panel.report.toPlainText())
        self.assertTrue(panel.to_cas_button.isEnabled());self.assertTrue(panel.reuse_button.isEnabled())


    def test_system_definition_survives_invalid_frequency_view(self):
        panel=SystemAnalysisPanel(self.host);self.widgets.append(panel)
        panel.definition_mode.setCurrentIndex(1);panel.domain.setCurrentIndex(1)
        panel.transfer_formula.setText('1/(1-1/(2*z))');panel.w0.setText('pi');panel.w1.setText('0')
        panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertIsNotNone(panel._definition_id)
        self.assertIsNotNone(panel.system);self.assertIsNone(panel.frequency_data)
        self.assertIn('Intervalo de frecuencia',panel.report.toPlainText())
        panel.w0.setText('0');panel.w1.setText('pi');panel.count.setText('1000000000000000');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertIsNotNone(panel.system);self.assertIsNone(panel.frequency_data)
        self.assertIn('Rejilla de frecuencia',panel.report.toPlainText())

    def test_system_exact_only_definition_remains_reusable(self):
        from signallab_pc.result_expressions import expression_result
        panel=SystemAnalysisPanel(self.host);self.widgets.append(panel)
        panel.definition_mode.setCurrentIndex(1);panel.domain.setCurrentIndex(1)
        panel.transfer_formula.setText('10^400/(1-1/(2*z))');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertIsNotNone(panel._definition_id)
        self.assertIsNone(panel.system);self.assertIsNone(panel.frequency_data)
        self.assertFalse(panel.expression_actions.isHidden())
        record=self.host.project.get(panel._definition_id)
        self.assertEqual(expression_result(record).variable,'z')
        self.assertIn('realización numérica',panel.report.toPlainText())

    def test_z_invalid_view_fields_preserve_formula_and_finite_automatic_scope(self):
        panel=TransformLab(self.host,'z');self.widgets.append(panel);panel.mode.setCurrentIndex(1)
        panel.expression.setText('-18/(z+1)');panel.start.setText('mal');panel.count.setText('0');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertTrue(panel.last['evaluated'])
        self.assertIsNone(panel.last['numeric_samples']);self.assertTrue(panel.to_cas_button.isEnabled())
        self.assertIn('No se generó el gráfico',panel.report.toPlainText())
        panel.sample_scope.setCurrentIndex(1);panel.expression.setText('1-18/z');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertEqual([v[0] for v in panel.last['numeric_samples']],[1,-18])

    def test_fir_window_design_survives_frequency_memory_limit(self):
        from signallab_pc.fir_window_panel import FirWindowPanel
        panel=FirWindowPanel(self.host);self.widgets.append(panel)
        panel.h.expression.setText('1');panel.length.setText('9')
        panel.frequency.count.setText('1000000000000000');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertIsNotNone(panel.system)
        self.assertIsNone(panel.frequency.data);self.assertTrue(len(panel.series_keys)>0)
        self.assertIn('Rejilla de frecuencia',panel.report.toPlainText())

    def test_ideal_filter_retains_formula_cas_and_reuse_when_temporal_view_fails(self):
        from signallab_pc.frequency_filter_panel import FrequencyFilterPanel
        panel=FrequencyFilterPanel(self.host);self.widgets.append(panel)
        panel.h.expression.setText('where(abs(w)<=pi/2,1,0)');panel.h.count.setText('33');panel.h.step.setText('pi/16')
        panel.count.setText('1');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertIsNotNone(panel.algebraic_key);self.assertIsNotNone(panel.impulse_key)
        self.assertTrue(panel.cas_impulse.isEnabled());self.assertTrue(panel.cas_definition.isEnabled())
        self.assertIn('Vista temporal no generada',panel.report.toPlainText())
        panel.reuse_button.menu().aboutToShow.emit()
        self.assertTrue(any(a.text()=='Respuesta al impulso h' for a in panel.reuse_button.menu().actions()))
        panel.start.setText('mal');panel.count.setText('65');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertIsNotNone(panel.impulse_key)

    def test_random_model_survives_optional_realization_errors(self):
        from signallab_pc.random_model_panel import RandomModelPanel
        panel=RandomModelPanel(self.host,'model');self.widgets.append(panel)
        panel.count.setText('-1');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertIsNotNone(panel.model);self.assertTrue(panel.records)
        self.assertIn('Realización no generada',panel.report.toPlainText())
        panel.count.setText('1024');panel.seed.setText('mal');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertIsNotNone(panel.model)



    def test_sampling_reports_fixed_point_and_rejects_invalid_quantizer_ranges(self):
        from PySide6.QtWidgets import QFileDialog
        from signallab_pc.sampling_panel import SamplingPanel

        panel = SamplingPanel(self.host)
        self.widgets.append(panel)
        self.host.signal = None
        panel.low.setText('1')
        panel.high.setText('1')
        with self.assertRaisesRegex(ValueError, 'máximo'):
            panel.quantize()
        panel.high.setText('2')
        panel.zero.setChecked(True)
        with self.assertRaisesRegex(ValueError, 'cero'):
            panel.quantize()
        panel.zero.setChecked(False)
        with self.assertRaisesRegex(ValueError, 'señal'):
            panel.quantize()
        panel.fixed_value.setText('-0.75')
        panel.integer_bits.setText('2')
        panel.fractional_bits.setText('2')
        panel.fixed()
        report = panel.report.toPlainText()
        self.assertIn('-3/4', report)
        self.assertIn('11.01', report)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'informe.txt'
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
                panel.save_report()
            self.assertEqual(path.read_text(encoding='utf8'), report)
            with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')):
                panel.save_report()
            self.assertEqual(path.read_text(encoding='utf8'), report)

    def test_sampling_only_validates_controls_used_by_the_selected_operation(self):
        from signallab_pc.sampling_panel import SamplingPanel
        self.host.signal=Signal([1,2,3]);self.host._set_signal=lambda signal:setattr(self.host,'signal',signal)
        panel=SamplingPanel(self.host);self.widgets.append(panel)
        panel.rate_method.setCurrentIndex(1);panel.factor.setText('2');panel.phase.setText('mal')
        panel.change_rate();self.assertEqual(self.warnings,[])
        assert_allclose(self.host.signal.values,[1,0,2,0,3]);self.assertFalse(panel.phase.isEnabled())
        panel.rate_method.setCurrentIndex(0)
        with self.assertRaises(ValueError):panel.change_rate()
        from signallab_pc.rational_resampling_panel import RationalResamplingPanel
        rational=RationalResamplingPanel(self.host);self.widgets.append(rational)
        rational.source.set_source(Signal([1,2,3],metadata={'sample_rate_hz':10.,'time_start_s':2.}))
        rational.rate.setText('mal');rational.start.setText('mal');rational.up.setText('2');rational.down.setText('1')
        rational.calculate();self.assertEqual(self.warnings,[])
        self.assertEqual(rational.result.result.metadata['sample_rate_hz'],20.)
        self.assertEqual(rational.result.result.metadata['time_start_s'],2.)



    def test_statistics_survive_an_unavailable_histogram(self):
        from signallab_pc.random_panel import RandomPanel
        panel=RandomPanel(self.host,'statistics');self.widgets.append(panel)
        panel.source.set_source(Signal([1,2,3]))
        for bins in ['0','mal','1000000000000000']:
            panel.bins.setText(bins);panel.calculate()
            self.assertEqual(self.warnings,[])
            self.assertIn('Media real: 2.0',panel.report.toPlainText())
            self.assertIn('El resultado principal se conserva',panel.report.toPlainText())


    def test_bilateral_absolute_exponential_reuses_as_system_with_matching_frequency(self):
        panel=TransformLab(self.host,'z');self.widgets.append(panel)
        panel.expression.setText('2^(-abs(n))');panel.lower.setText('-oo');panel.upper.setText('oo');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertTrue(panel.last['evaluated']);self.transform_analysis_action(panel).trigger()
        analysis=self.calculated_analysis();data=analysis.frequency_data
        assert_allclose(data.response,3/(5-4*np.cos(data.omega)),rtol=3e-12,atol=3e-12)

    def test_continuous_sinc_fourier_can_be_imported_inverted_and_reused(self):
        from signallab_pc.symbolic_fourier_panel import SymbolicFourierPanel
        from signallab_pc.result_expressions import expression_result
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload
        from signallab_pc.cas_engine import empty_state,restore
        from signallab_pc.symbolic import T
        panel=SymbolicFourierPanel(self.host);self.widgets.append(panel)
        panel.expression.setText('sin(t)/t');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertTrue(panel.last[1]['evaluated'])
        record=self.host.project.get(panel.last[0])
        imported=import_result(dict(payload=payload(record),state=empty_state(),cell=1))
        self.assertIsNotNone(restore(imported['encoded_value']))
        inverse=SymbolicFourierPanel(self.host,inverse=True);self.widgets.append(inverse)
        inverse.load_expression(expression_result(record),panel.last[0]);inverse.calculate()
        self.assertEqual(self.warnings,[]);self.assertTrue(inverse.last[1]['evaluated'])
        formula=restore(inverse.last[1]['cas_encoded'])
        self.assertAlmostEqual(complex(formula.subs(T,1).evalf()).real,float(np.sin(1)),places=12)

    def test_memoryless_equation_panels_ignore_unused_history_fields(self):
        from signallab_pc.difference_panel import DifferencePanel
        from signallab_pc.symbolic_panel import SymbolicPanel
        difference=DifferencePanel(self.host);self.widgets.append(difference)
        difference.coefficients.setText('2, 0');difference.expression.setText('1')
        difference.rest.setChecked(False);difference.initial.setText('mal');difference.calculate()
        self.assertEqual(self.warnings,[]);self.assertEqual(difference.result['result']['order'],0)
        self.assertFalse(difference.initial.isVisible())
        symbolic=SymbolicPanel(self.host);self.widgets.append(symbolic);symbolic.operation.setCurrentIndex(4)
        symbolic.coefficients.setText('2,0');symbolic.initial.setText('mal');symbolic.expression.setText('sin(t^2)');symbolic.calculate()
        self.assertEqual(self.warnings,[]);self.assertEqual(symbolic.result['result']['order'],0)
        self.assertIn('Sin',symbolic.result['result']['scope']);self.assertFalse(symbolic.initial.isVisible())

    def test_discrete_temporal_response_accepts_one_sample(self):
        from signallab_pc.temporal_panel import TemporalPanel
        panel=TemporalPanel(self.host);self.widgets.append(panel)
        panel.set_system(Transfer([2],[1]));panel.count.setText('1');panel.calculate()
        self.assertEqual(self.warnings,[])
        assert_allclose(panel.output.result.values,[2]);self.assertEqual(len(panel.output.result.values),1)



    def test_library_example_button_loads_real_tool_inputs_without_calculating(self):
        from signallab_pc.theory_panel import TheoryPanel
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import example_records
        class ExampleHost(Host):
            signal=None
            def open_tool(self,route):
                self.current_operation=tuple(route)
                if self.current_operation not in self.pages:
                    if route[1]=='symbolic':
                        from signallab_pc.symbolic_panel import SymbolicPanel
                        self.pages[self.current_operation]=SimpleNamespace(panel=SymbolicPanel(self))
                    elif route[1]=='difference_equation':
                        from signallab_pc.difference_panel import DifferencePanel
                        self.pages[self.current_operation]=SimpleNamespace(panel=DifferencePanel(self))
                    else:super().open_tool(route)
            def send_system(self,value,key,route):
                self.open_tool(route);self.pages[tuple(route)].panel.set_system(value,key)
        host=ExampleHost();library=TheoryPanel(host.open_tool,lambda value:apply_example(host,value));self.widgets.extend([library,host.bar])
        with patch.object(host,'_run_operation',side_effect=AssertionError('Loading must not calculate')):
            for example in example_records():
                with self.subTest(example=example['id']):
                    library.search.setText(example['title']);library.kind.setCurrentIndex(4);library.filter(example['title'])
                    self.assertEqual(library.filtered[0]['article_id'],'example:'+example['id'])
                    self.assertEqual(library.selected_example['id'],example['id'])
                    self.assertEqual(library.open_button.text(),'Cargar datos del ejemplo')
                    library.open_button.click();self.assertEqual(host.current_operation,ROUTES[tuple(example['tool'])])
                    panel=host.pages[host.current_operation].panel
                    if 'system' in example:self.assertEqual(panel.roc_choice.currentIndex(),1)
                    else:
                        from signallab_pc.symbolic import parse
                        import sympy as sp
                        self.assertEqual(sp.simplify(parse(panel.expression.text())-parse(example['request']['expression'])),0)
                    if example['request']['operation']=='ode':self.assertEqual(panel.initial.text(),', '.join(example['request']['initial']))
                    if example['request']['operation']=='inverse_laplace':self.assertEqual(panel.laplace_roc.currentIndex(),1)
        self.widgets.extend(page.panel for page in host.pages.values());self.assertEqual(self.warnings,[])

    def test_library_example_links_and_original_tool_help_remain_accessible(self):
        from PySide6.QtCore import QUrl
        from signallab_pc.theory_panel import TheoryPanel
        library=TheoryPanel(lambda route:None,lambda value:None);self.widgets.append(library)
        library.select_tool(ROUTES['symbolic',4]);self.assertIsNone(library.selected_example)
        self.assertIn('Ejemplos resueltos',library.text.toPlainText())
        library.follow_reference(QUrl('library:example/edo-impulso-origen'))
        self.assertEqual(library.selected_example['id'],'edo-impulso-origen')
        self.assertIn('Procedimiento verificado',library.text.toPlainText())
        library.select_tool(ROUTES['symbolic',4]);self.assertIsNone(library.selected_example)
        self.assertEqual(library.open_button.text(),'Abrir herramienta')
        from signallab_pc.cas_reference import CAS_ROUTE
        library.select_tool(CAS_ROUTE);self.assertIn('Calculadora CAS',library.text.toPlainText())
        self.assertEqual(self.warnings,[])



    def test_bilinear_recorded_procedure_is_visible_with_the_result(self):
        from signallab_pc.course_tools_panel import CourseToolsPanel
        from signallab_pc.cas_transfer import payload
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_engine import empty_state,restore
        from signallab_pc.symbolic import Z
        import sympy as sp
        panel=CourseToolsPanel(self.host,'convert');self.widgets.append(panel)
        panel.set_system(Transfer([1],[1,-2],'analog'))
        panel.fields['period'].setText('1');panel.fields['method'].setCurrentIndex(panel.fields['method'].findData('bilinear'))
        panel.calculate();self.assertEqual(self.warnings,[])
        self.assertTrue(panel.view.views.isTabVisible(panel.view.development_index))
        self.assertIn('Sustitución bilineal',panel.view.development.toPlainText())
        self.assertEqual(panel.items[0].advance,1)
        records=self.host.project.headers('calculation')
        exact=next(self.host.project.get(r['id']) for r in records if r['title']=='H exacta de la conversión')
        data=payload(exact);self.assertEqual(data['period'],1.)
        imported=import_result(dict(payload=data,cell=1,state=empty_state()))
        self.assertEqual(sp.cancel(restore(imported['encoded_value'])+(Z+1)/4),0)



    def test_library_related_links_open_the_existing_article(self):
        from PySide6.QtCore import QUrl
        from signallab_pc.theory_panel import TheoryPanel
        library=TheoryPanel(lambda route:None);self.widgets.append(library)
        library.select_tool(ROUTES['transform_lab','z'])
        selected=library.filtered[library.selected_index()]
        identifier,title=selected['related'][0]
        self.assertIn('Temas relacionados',library.text.toPlainText())
        library.follow_reference(QUrl('library:article/'+identifier))
        target=library.filtered[library.selected_index()]
        self.assertEqual(target['article_id'],identifier);self.assertEqual(target['title'],title)
        self.assertEqual(self.warnings,[])

if __name__=='__main__':unittest.main()
