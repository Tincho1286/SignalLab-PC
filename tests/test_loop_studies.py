import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.filters import Transfer
from signallab_pc.loop_sensitivity import analyze_loop
from signallab_pc.root_locus import study


class LoopStudyTests(unittest.TestCase):
    def test_locus_marks_breakaway_and_uses_derivatives_between_simple_roots(self):
        plant=Transfer([1],[1,2,0],'analog')
        result=study(plant,0,2,61)
        for gain,row in zip(result.gains,result.poles):
            expected=np.array([-1-np.sqrt(1-gain+0j),-1+np.sqrt(1-gain+0j)])
            direct=np.max(abs(row-expected))
            reversed_order=np.max(abs(row-expected[::-1]))
            self.assertLess(min(direct,reversed_order),3e-8)
        self.assertEqual(len(result.multiple_roots),1)
        gain,pole=result.multiple_roots[0]
        self.assertAlmostEqual(gain,1)
        self.assertAlmostEqual(pole,-1)
        self.assertTrue(result.uncertain_links[[29,30]].all())
        self.assertFalse(result.uncertain_links[:25].any())
        self.assertEqual(result.asymptote_center,-1)
        assert_allclose(result.asymptote_angles,[np.pi/2,3*np.pi/2])

    def test_negative_leading_ratio_rotates_asymptotes_and_degree_loss_is_detected(self):
        negative=study(Transfer([-1],[1,2,0],'analog'),0,2,11)
        assert_allclose(negative.asymptote_angles,[0,np.pi])
        changing=study(Transfer([-1,1],[1,3],'analog'),.2,2,6)
        self.assertEqual(changing.singular_gains,(1,))
        i=int(np.searchsorted(changing.gains,1))
        self.assertTrue(changing.uncertain_links[i-1])

    def test_analog_sensitivity_includes_removable_open_loop_pole(self):
        plant=Transfer([1],[1,0],'analog',roc={'mode':'right'})
        omega=np.linspace(0,5,51)
        result=analyze_loop(plant,2,omega)
        denominator=2+1j*omega
        assert_allclose(result.tracks['S'],1j*omega/denominator,atol=1e-14)
        assert_allclose(result.tracks['T'],2/denominator,atol=1e-14)
        assert_allclose(result.tracks['PS'],1/denominator,atol=1e-14)
        assert_allclose(result.tracks['dT_dK'],1j*omega/denominator**2,atol=1e-14)
        self.assertAlmostEqual(result.margin,2)
        self.assertAlmostEqual(result.separation,abs(denominator[-1])/5)

    def test_discrete_disturbance_transfer_preserves_delay_clock_and_feedback(self):
        omega=np.linspace(0,np.pi,51)
        p=Transfer([0,1],[1,-.5],sample_period_s=.1,roc={'mode':'right'})
        result=analyze_loop(p,.25,omega)
        z=np.exp(1j*omega)
        assert_allclose(result.tracks['PS'],1/(z-.25),atol=1e-14)
        assert_allclose(result.tracks['S']+result.tracks['T'],1,atol=1e-14)
        self.assertEqual(result.transfers['PS'].sample_period_s,.1)
        self.assertEqual(result.units,'rad/muestra')
        self.assertAlmostEqual(result.margin,.75)
        with self.assertRaisesRegex(ValueError,'mal planteada'):
            analyze_loop(Transfer([-1],[1]),1,omega)

    def test_control_study_is_reachable_from_the_desktop_and_outputs_transfers(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.system_analysis_panel import SystemAnalysisPanel
        from test_workflow_contracts import Host

        app=QApplication.instance() or QApplication([])
        host=Host()
        panel=SystemAnalysisPanel(host)
        try:
            panel.calculate()
            self.assertTrue(panel.result_tabs.isTabVisible(panel.loop_study_index))
            page=panel.loop_study
            page.mode.setCurrentIndex(page.mode.findData('sensitivity'))
            page.calculate()
            self.assertIn('Sensibilidad del lazo nominal',page.report.toPlainText())
            self.assertTrue(page.plot_button.isEnabled())
            self.assertEqual(page.result_system.count(),3)
            report=host.project.headers('calculation')[-1]
            outputs=host.project.get(report['id'])['calculated_data']
            self.assertEqual(set(outputs),{'S','T','PS'})
            self.assertTrue(all(value['result_id'] in report['parents'] for value in outputs.values()))
        finally:
            panel.close()
            app.processEvents()
