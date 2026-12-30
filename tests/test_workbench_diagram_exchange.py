"""Editable realization, imported clock and image export contracts."""
import json
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImageReader
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
import sympy as sp

from signallab_pc.filters import Transfer
from signallab_pc.realization import realize_system
from signallab_pc.realization_diagram import RealizationWindow
from signallab_pc.realization_editor import RealizationEditor
from signallab_pc.realization_graph import Block, RealizationGraph, Wire
from signallab_pc.realization_transfer_input import TransferBlockDialog
from signallab_pc.result_expressions import ExpressionResult
from signallab_pc.symbolic import S, Z
from test_desktop_session import DesktopSessionFixture


class DiagramExchangeContracts(DesktopSessionFixture):
    def test_diagram_zoom_tracks_vertical_input_and_ignores_horizontal_scroll(self):
        from PySide6.QtCore import QPoint, QPointF
        from PySide6.QtGui import QWheelEvent

        window = self.window()
        editor = RealizationEditor(RealizationGraph.empty('analog'), window, owner=window)
        self.addCleanup(editor.close)
        editor.show()
        self.app.processEvents()
        view = editor.view
        initial = view.transform().m11()

        def wheel(angle, pixels=QPoint()):
            position = view.viewport().rect().center()
            event = QWheelEvent(QPointF(position), QPointF(view.viewport().mapToGlobal(position)),
                                pixels, angle, Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                                Qt.ScrollPhase.ScrollUpdate, False)
            self.app.sendEvent(view.viewport(), event)
            self.assertTrue(event.isAccepted())

        wheel(QPoint(120, 0))
        self.assertEqual(view.transform().m11(), initial)
        self.assertTrue(editor.fit_mode)
        wheel(QPoint(0, 120))
        self.assertAlmostEqual(view.transform().m11(), initial*1.15)
        self.assertFalse(editor.fit_mode)
        wheel(QPoint(), QPoint(0, -12))
        self.assertAlmostEqual(view.transform().m11(), initial)
        QTest.keyClick(view, Qt.Key.Key_Escape)
        self.assertFalse(editor.wires)

    def test_diagram_interaction_and_formula_fallback_preserve_the_graph(self):
        window = self.window()
        empty = RealizationGraph.empty('analog')
        graph = RealizationGraph('analog', empty.blocks + (Block(3, 'gain', 170, 0, gain='4/3'),),
                                 (Wire(1, 3), Wire(3, 2)))
        with patch('signallab_pc.realization_editor.render_latex', side_effect=ValueError('Sin render')):
            editor = RealizationEditor(graph, window, owner=window)
        self.addCleanup(editor.close)
        editor.show()
        self.app.processEvents()
        view = editor.view
        self.assertFalse(view.viewport().grab().isNull())
        item = editor.blocks[3]
        self.assertEqual(item.fallback, '4/3')
        start = view.mapFromScene(editor.blocks[1].output.scenePos())
        self.assertIs(view.block_at(start), editor.blocks[1])
        QTest.mouseMove(view.viewport(), start)
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=start)
        self.assertIsNone(view.cable_preview)
        self.assertEqual(editor.graph().transfer(), sp.Rational(4, 3))
        with patch.object(QInputDialog, 'getText', return_value=('2', True)):
            QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton, pos=view.mapFromScene(item.scenePos()))
        self.assertEqual(editor.graph().transfer(), 2)
        self.assertEqual(len(editor.wires), 2)

    def test_sum_ports_and_feedback_preserve_the_exact_closed_loop(self):
        window = self.window()
        empty = RealizationGraph.empty('analog')
        graph = RealizationGraph('analog', empty.blocks + (
            Block(3, 'transfer', 170, 0, formula='1/(s+1)'), Block(4, 'sum', 390, 0)),
            (Wire(1, 3), Wire(4, 2)))
        editor = RealizationEditor(graph, window, owner=window)
        self.addCleanup(editor.close)
        editor.show()
        self.app.processEvents()
        view = editor.view
        summer = editor.blocks[4]
        start = view.mapFromScene(editor.blocks[3].output.scenePos())
        left = view.mapFromScene(summer.inputs[1].scenePos())
        lower = view.mapFromScene(summer.inputs[2].scenePos())
        QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(view.viewport(), lower)
        self.assertIs(view.cable_target, summer.inputs[2])
        QTest.mouseMove(view.viewport(), left)
        self.assertIs(view.cable_target, summer.inputs[1])
        QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=left)
        self.assertIsNone(view.cable_source)
        editor.start_connection(-1)
        editor.connect_block(summer)
        editor.connect_block(summer)
        self.assertEqual(editor.graph().transfer(), 1/(2*(S+1)))
        feedback = editor.wires[4, 4, 2]
        editor.scene.clearSelection()
        feedback.setSelected(True)
        self.assertIn('entrada inferior', editor.selection_label.text())
        editor.edit_selected_block()
        editor.editor_tabs.setCurrentWidget(editor.equations_view)
        editor.render_equations()
        self.assertFalse(editor.equations_dirty)
        editor.fit_diagram()
        editor.editor_tabs.setCurrentIndex(0)
        editor.fit_diagram()
        self.assertTrue(editor.fit_timer.isActive())
        editor.change_zoom(.5)
        self.assertFalse(editor.fit_mode)
        self.assertFalse(editor.fit_timer.isActive())
        scale = view.transform().m11()
        editor.change_zoom(.01)
        self.assertEqual(view.transform().m11(), scale)
        editor.resize(780, 560)
        self.app.processEvents()
        self.assertEqual(view.transform().m11(), scale)
        editor.blocks[3].setPos(160, 95)
        self.assertEqual(editor.graph().transfer(), 1/(2*(S+1)))
        self.assertEqual(editor.graph().blocks[2].y, 95)
        self.assertFalse(view.grab().isNull())
        editor.scene.clearSelection()
        editor.blocks[3].setSelected(True)
        with patch.object(TransferBlockDialog, 'exec', return_value=0):
            editor.edit_selected_block()
            editor.add_block('transfer')
        self.assertEqual(len(editor.blocks), 4)
        self.assertEqual(editor.graph().transfer(), 1/(2*(S+1)))

    def test_network_file_edits_are_reversible_and_keep_unsaved_changes(self):
        window = self.window()
        editor = RealizationEditor(RealizationGraph.empty('digital'), window, owner=window)
        self.addCleanup(editor.close)
        with patch.object(QInputDialog, 'getText', return_value=('1/3', True)):
            editor.add_block('gain')
        editor.finish_wire(Wire(1, 3))
        editor.finish_wire(Wire(3, 2))
        saved = editor.graph()
        with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')):
            editor.save_file()
        self.assertNotEqual(editor.saved_graph, saved)
        path = self.path/'gain'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
            editor.save_file()
        self.assertEqual(editor.saved_graph, saved)
        with patch.object(QInputDialog, 'getText', return_value=('4', True)):
            editor.edit_selected_block()
        self.assertEqual(editor.graph().transfer(), 4)
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No):
            editor.new_diagram()
        self.assertEqual(editor.graph().transfer(), 4)
        with patch.object(QFileDialog, 'getOpenFileName', return_value=('', '')):
            editor.open_file()
        self.assertEqual(editor.graph().transfer(), 4)
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(path.with_suffix('.json')), '')), \
                patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            editor.open_file()
        self.assertEqual(editor.graph().transfer(), sp.Rational(1, 3))
        self.assertEqual(editor.graph(), saved)
        editor.new_diagram()
        self.assertEqual(editor.graph(), RealizationGraph.empty('digital'))

    def test_transfer_block_checks_domain_and_roc_before_replacing_the_clock(self):
        window = self.window()
        block = Block(3, 'transfer', 160, 0)
        dialog = TransferBlockDialog(block, 'digital', None, window)
        self.addCleanup(dialog.close)
        expression = ExpressionResult('1/(z-1/2)', 'z')
        record = {'request': {'roc_spec': {'mode': 'right'}}, 'result': {'sample_period_s': .02}}
        dialog.load_expression(expression, record=record)
        expected = dialog.definition()
        self.assertEqual(expected.sample_period_s, .02)
        self.assertEqual(expected.formula, expression.source)
        with self.assertRaisesRegex(ValueError, 'en z'):
            dialog.receive_system(Transfer([1], [1, 2], 'analog'))
        with self.assertRaisesRegex(ValueError, 'en z'):
            dialog.load_expression(ExpressionResult('1/(s+1)', 's'))
        with self.assertRaisesRegex(ValueError, 'no es derecha'):
            dialog.load_expression(expression, record={'request': {'roc_spec': {'mode': 'left'}}})
        self.assertEqual(dialog.definition(), expected)
        dialog.receive_system(Transfer([.5], [1, -.25], sample_period_s=.01))
        self.assertEqual(dialog.definition().sample_period_s, .01)
        self.assertNotEqual(dialog.definition().formula, expected.formula)

    def test_cancel_connection_delete_signed_wire_and_restore_gain(self):
        window = self.window()
        editor = RealizationEditor(RealizationGraph.empty('analog'),window,owner=window)
        self.addCleanup(editor.close)
        editor.show()
        self.app.processEvents()
        with patch.object(QInputDialog,'getText',return_value=('4/3',True)):
            editor.palette_buttons[1].click()
        self.assertEqual(editor.blocks[3].block.gain,'4/3')
        view = editor.view
        start = view.mapFromScene(editor.blocks[1].output.scenePos())
        QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=start)
        self.assertIsNotNone(view.cable_source)
        QTest.keyClick(view,Qt.Key.Key_Escape)
        self.assertIsNone(view.cable_source)
        QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=start)
        self.assertFalse(editor.wires)

        editor.start_connection(-1)
        editor.connect_block(editor.blocks[2])
        self.assertIn('sólo recibe',editor.hint.text())
        QTest.keyClick(view,Qt.Key.Key_Escape)
        self.assertIsNone(editor.connection_sign)
        editor.start_connection(-1)
        editor.connect_block(editor.blocks[1])
        editor.connect_block(editor.blocks[3])
        editor.start_connection(1)
        editor.connect_block(editor.blocks[3])
        editor.connect_block(editor.blocks[2])
        self.assertEqual(editor.graph().transfer(),-sp.Rational(4,3))
        signed = next(item for item in editor.wires.values() if item.wire.sign == -1)
        editor.scene.clearSelection()
        signed.setSelected(True)
        self.assertIn('Conexión 1 → 3',editor.selection_label.text())
        self.assertTrue(editor.delete_button.isEnabled())
        editor.delete_button.click()
        self.assertFalse(editor.connection_state.property('complete'))
        with self.assertRaisesRegex(ValueError,'Conectá una señal a ganancia 3'):
            editor.graph().transfer()
        editor.finish_wire(Wire(1,3))
        editor.scene.clearSelection()
        editor.blocks[3].setSelected(True)
        with patch.object(QInputDialog,'getText',return_value=('5/2',True)):
            editor.edit_button.click()
        self.assertEqual(editor.graph().transfer(),sp.Rational(5,2))

    def test_transfer_block_same_formula_keeps_clock_and_edit_requires_new_clock(self):
        window = self.window()
        selected = Transfer.from_sos(
            [[.5,.25,0,1,-.25,0],[1,0,0,1,.5,0]], 'Dos secciones',sample_period_s=.125,
        )
        key = window.publish(selected)
        base = RealizationGraph.empty('digital')
        block = Block(3,'transfer',175,0)
        dialog = TransferBlockDialog(block,'digital',window,window)
        self.addCleanup(dialog.close)
        dialog.importer.load_result(key)
        imported = dialog.definition()
        self.assertEqual(imported.sample_period_s,.125)
        graph = RealizationGraph(base.domain,base.blocks+(imported,),(Wire(1,3),Wire(3,2)))
        reopened = RealizationGraph.from_document(graph.to_document())
        self.assertEqual(reopened.sample_period_s,.125)
        w = np.array([0.,.4,1.])
        z = np.exp(1j*w)
        curve = np.array([complex(reopened.transfer().subs(Z,value).evalf()) for value in z])
        np.testing.assert_allclose(curve,(.5+.25/z)/((1-.25/z)*(1+.5/z)),atol=1e-14)

        edit = TransferBlockDialog(imported,'digital',window,window)
        self.addCleanup(edit.close)
        edit.formula.setText('z^(-1)/2')
        result = edit.definition()
        self.assertIsNone(result.sample_period_s)
        self.assertEqual(result.formula,'z^(-1)/2')
        changed = RealizationGraph(base.domain,base.blocks+(result,),graph.wires)
        self.assertIsNone(changed.sample_period_s)
        self.assertEqual(sp.cancel(changed.transfer()-1/(2*Z)),0)

    def test_cascade_exports_a_readable_vector_image_and_editable_network(self):
        window = self.window()
        diagram = RealizationWindow(window)
        self.addCleanup(diagram.close)
        diagram.fit_width()
        diagram.export()
        system = Transfer.from_sos([[2,0,0,1,0,0],[1,.5,0,1,-.25,0]])
        value = realize_system(system)
        diagram.set_realization(value)
        self.assertTrue(value.cascade)
        self.assertEqual(tuple(stage.order for stage in value.stages),(0,1))
        diagram.resize(660,450)
        diagram.show()
        self.app.processEvents()
        diagram.fit_width()
        self.assertGreater(diagram.view.transform().m11(),0)
        with patch.object(QFileDialog,'getSaveFileName',return_value=('','')):
            diagram.export()
        for extension,label in [('svg','Diagrama vectorial SVG'),('png','Imagen PNG'),
                                ('json','Diagrama editable JSON')]:
            with self.subTest(extension=extension):
                target = self.path/('cascada-'+extension)
                with patch.object(QFileDialog,'getSaveFileName',return_value=(str(target),label)):
                    diagram.export()
                path = target.with_suffix('.'+extension)
                self.assertTrue(path.is_file())
                if extension=='svg':
                    vector = QSvgRenderer(str(path))
                    self.assertTrue(vector.isValid())
                    self.assertGreater(vector.defaultSize().height(),100)
                elif extension=='png':
                    bitmap = QImageReader(str(path))
                    self.assertTrue(bitmap.canRead())
                    self.assertGreater(bitmap.size().width(),100)
                else:
                    graph = RealizationGraph.from_document(json.loads(path.read_text(encoding='utf-8')))
                    self.assertEqual(sp.cancel(graph.transfer()-2*(1+sp.Rational(1,2)/Z)/(1-sp.Rational(1,4)/Z)),0)
        self.warning.assert_not_called()
        diagram.set_realization(realize_system(Transfer([3],[1,2],'analog')))
        target = self.path/'analogica.json'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(target),'Diagrama editable JSON')):
            diagram.export()
        graph = RealizationGraph.from_document(json.loads(target.read_text(encoding='utf-8')))
        self.assertEqual(sp.cancel(graph.transfer()-3/(S+2)),0)
