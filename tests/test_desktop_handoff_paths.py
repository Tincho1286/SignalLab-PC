"""Exercise real workbench selection, domain switches and stale references."""
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QFileDialog
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.state_space import StateModel
from signallab_pc.toolbox import LocalInput
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class HandoffPaths(DesktopSessionFixture):
    def test_removed_and_incompatible_entries_keep_the_loaded_sequence(self):
        w=self.window()
        a=w.publish(Signal([1,2],-1))
        b=w.publish(Signal([4,5]))
        c=w.publish(Transfer([1],[1,.2]))
        d=w.publish(Signal([1,2],0,.1,'s','Analog','continuous'))
        source=LocalInput('Entrada')
        self.addCleanup(source.deleteLater)
        source.bind_project(w)
        source.use_recent(source.recent.findData(a))
        self.assertEqual(source.loaded_reference_id,a)
        w.project.remove_unreferenced(b,workspace={})
        source.use_recent(source.recent.findData(b))
        self.assertIn('disponible',self.warning.call_args.args[2])
        self.assertEqual(source.recent.findData(b),-1)
        with patch.object(w,'choose_record',side_effect=[None,c,d,b]):
            for _ in range(4):
                source.choose_project()
                self.assertEqual(source.loaded_reference_id,a)
                np.testing.assert_equal(source.read().values,[1,2])
        self.assertEqual(self.warning.call_count,4)
        self.assertEqual(source.recent.currentData(),a)

    def test_archived_current_source_survives_recent_limit(self):
        w=self.window()
        key=w.publish(Signal([1,3],name='Primera'))
        source=LocalInput('Entrada')
        self.addCleanup(source.deleteLater)
        source.bind_project(w)
        source.set_source(w.project.get(key),key)
        for i in range(24):
            w.project.add(Signal([i]))
        w.project.organize(key,archived=True)
        source.refresh_recent()
        self.assertEqual(source.recent.currentData(),key)
        self.assertEqual(source.recent.count(),22)
        self.assertIn('Primera',source.recent.currentText())
        source.use_recent(0)
        self.assertEqual(source.read().values.tolist(),[1,3])

    def test_removed_catalog_row_cannot_launch_export_or_reuse(self):
        w=self.window()
        key=w.publish(Signal([1,2]))
        w.focus_result(key)
        w.prepare_selected_reuse()
        self.assertTrue(w.reuse_actions)
        w.project.remove_unreferenced(key,workspace={})
        with patch.object(QFileDialog,'getSaveFileName') as picker:
            w.export_selected()
            picker.assert_not_called()
        w.prepare_selected_reuse()
        self.assertFalse(w.reuse_actions)
        self.assertIn('ya no está',w.statusBar().currentMessage())
        w.refresh_project()
        w.export_selected()
        w.prepare_selected_reuse()
        self.assertFalse(w.reuse_actions)

    def test_filter_inputs_switch_domains_without_mixing_response_and_signal(self):
        w=self.window()
        route=ROUTES['frequency_filter',0]
        for i,(domain,units) in enumerate([('discrete','rad/muestra'),('continuous','rad/s')]):
            x=Signal([1,-2,3],0,.125 if i else 1,'s' if i else 'n','x',domain)
            h=Signal([1,0,1],-1,1,units,'H','frequency',metadata={'operation':'frequency_response'})
            a,b=w.publish(x),w.publish(h)
            w.send_signal(x,a,route)
            panel=w.pages[route].panel
            self.assertEqual(panel.operation.currentIndex(),1)
            self.assertEqual(panel.domain.currentIndex(),i)
            w.send_signal(h,b,route)
            self.assertEqual(panel.h.reference_id,b)
            self.assertEqual(panel.h.read().units,units)
            self.assertEqual((panel.xc if i else panel.xd).reference_id,a)
        self.assertNotEqual(panel.xd.reference_id,panel.xc.reference_id)
        self.warning.assert_not_called()

    def test_temporal_and_precision_keep_digital_clock_and_stimulus(self):
        from signallab_pc.transfer_input import read_system
        w=self.window()
        x=Signal([2,1,0],origin=-2,metadata={'sample_rate_hz':200.})
        h=Transfer([1],[1,-.5],sample_period_s=.005)
        a,b=w.publish(x),w.publish(h)
        for route in (ROUTES['systems',9],ROUTES['sampling',5]):
            w.send_system(h,b,route)
            w.send_signal(x,a,route)
            panel=w.pages[route].panel
            self.assertEqual(panel.parent_id,b)
            loaded=read_system(panel)
            self.assertAlmostEqual(loaded.sample_period_s,.005)
            self.assertAlmostEqual(loaded.response([0])[0],2.)
            if route[1]=='systems':
                self.assertEqual(panel.stimulus.currentIndex(),2)
                self.assertEqual(panel.discrete_input.loaded_reference_id,a)
                self.assertEqual(panel.discrete_input.read().origin,-2)
            else:
                self.assertEqual(panel.study.currentIndex(),2)
                self.assertIn(a,[f.reference_id for f in panel.findChildren(LocalInput)])
        self.warning.assert_not_called()

    def test_state_domain_constraints_precede_registration(self):
        w=self.window()
        analog=StateModel([[-2]],[[1]],[[1]],[[0]])
        digital=StateModel([[.8]],[[1]],[[2]],[[0]],dt=.05)
        for model,destination in [(digital,('state_space','discretize')),
                                  (analog,('estimation','kalman')),
                                  (analog,('multirate_cascade',0))]:
            with self.assertRaises(ValueError):
                w.send_model(model,None,ROUTES[destination])
        self.assertFalse(w.project.headers())
        r=ROUTES['state_space','analysis']
        w.send_model(digital,None,r)
        self.assertEqual(len(w.project.headers()),1)
        restored=w.pages[r].panel.read_model()
        self.assertAlmostEqual(restored.dt,.05)
        np.testing.assert_allclose(restored.A,[[.8]])
        self.warning.assert_not_called()
