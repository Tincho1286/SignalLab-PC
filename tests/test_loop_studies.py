import unittest
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.filters import Transfer
from signallab_pc.loop_parameter_study import study_parameter
from signallab_pc.loop_sensitivity import analyze_loop
from signallab_pc.root_locus import study


class LoopStudyTests(unittest.TestCase):
    def test_locus_rejects_lost_coefficients_but_keeps_exact_degree_changes(self):
        for numerator, denominator, gain in (
                ([1e200], [1, 0], 1e300),
                ([1], [1, 1e-200, 0], 1e300),
                ([1e-200], [1, 1], 1e-200)):
            with self.subTest(numerator=numerator, denominator=denominator):
                with self.assertRaisesRegex(FloatingPointError, 'precisión'):
                    study(Transfer(numerator, denominator, 'analog'), 0, gain, 3)
        with self.assertRaisesRegex(ValueError, 'escala'):
            study(Transfer([1], [1, 1e-200, 1e200], 'analog'), 0, 1, 3)
        change = study(Transfer([-1, 1], [1, 3], 'analog'), 0, 2, 3)
        self.assertTrue(np.isnan(change.poles[1, 0]))
        self.assertEqual(change.singular_gains, (1,))
        large = study(Transfer([1], [1, 0], 'analog'), 0, 1e300, 3)
        assert_allclose(large.poles[:, 0], -large.gains)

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
            text=page.report.toPlainText()
            self.assertIn('Sensibilidad del lazo nominal',text)
            self.assertIn('S(s) =',text)
            self.assertIn('T(s) =',text)
            self.assertIn('∂T/∂K = PS(s)*S(s)',text)
            self.assertEqual(page.canvas.figure.axes[0].get_ylabel(),'Módulo')
            self.assertEqual(page.result_system.count(),3)
            report=host.project.headers('calculation')[-1]
            outputs=host.project.get(report['id'])['calculated_data']
            self.assertEqual(set(outputs),{'S','T','PS'})
            self.assertTrue(all(value['result_id'] in report['parents'] for value in outputs.values()))
            page.mode.setCurrentIndex(page.mode.findData('parameter'))
            page.scenarios.setText('5')
            page.calculate()
            self.assertIn('Barrido regular de K · 5 escenarios',page.report.toPlainText())
            self.assertEqual(len(page.canvas.figure.axes),2)
            self.assertTrue(page.actions.isHidden())
            page.mode.setCurrentIndex(page.mode.findData('sensitivity'))
            self.assertIn('Sensibilidad del lazo nominal',page.report.toPlainText())
            self.assertEqual(page.canvas.figure.axes[0].get_ylabel(),'Módulo')
        finally:
            panel.close()
            app.processEvents()

    def test_parameter_study_finds_stable_unstable_and_boundary_scenarios(self):
        plant=Transfer([1],[1,2],'analog')
        frequencies=np.linspace(0,1,25)
        result=study_parameter(plant,1,frequencies,-2,0,3,coefficient=1)
        self.assertEqual(result.parameter,'a[1]')
        assert_allclose(result.pole_margin,[-1,0,1],atol=1e-13)
        self.assertIn('Inestable',result.classifications[0])
        self.assertIn('frontera',result.classifications[1])
        self.assertIn('Estable',result.classifications[2])
        uncertain=study_parameter(plant,0,frequencies,.25,1,8,seed=813)
        same=study_parameter(plant,0,frequencies,.25,1,8,seed=813)
        assert_allclose(uncertain.values,same.values,atol=0)
        assert_allclose(uncertain.pole_margin,2+uncertain.values,atol=1e-13)
        assert_allclose(uncertain.peak_t,uncertain.values/(2+uncertain.values),atol=1e-13)
        self.assertEqual(uncertain.diagnostic['generation']['metadata']['generator'],'PCG64')

    def test_loop_cli_and_application_store_identical_curves_and_provenance(self):
        from signallab_pc import session
        from signallab_pc.__main__ import main
        from signallab_pc.execution import ExecutionContext
        from signallab_pc.jobs import OperationCancelled
        from signallab_pc.loop_application import LoopRequest,run_loop,store_loop
        from signallab_pc.project import Project

        plant=Transfer([0,1],[1,-.5],sample_period_s=.1)
        omega=[0,.1,.8,2.]
        request={'schema':1,'operation':'sensitivity','options':{'gain':.25},'frequencies':omega}
        project=Project()
        source=project.add(plant)
        with TemporaryDirectory() as tmp:
            original=Path(tmp)/'source.slproj'; desired=Path(tmp)/'study.json'; output=Path(tmp)/'out.slproj'
            session.save(original,project,session.empty_workspace())
            desired.write_text(json.dumps(request),encoding='utf-8')
            arguments=['loop','--request',str(desired),'--session',str(original),'--record',source,'--output',str(output)]
            program=('import sys; from signallab_pc.__main__ import main; code=main(sys.argv[1:]); '
                     'assert not any(name.startswith(("PySide6", "PyQt")) for name in sys.modules); raise SystemExit(code)')
            completed=subprocess.run([sys.executable,'-B','-X','utf8','-c',program,*arguments],capture_output=True,
                                     text=True,encoding='utf-8',timeout=30,check=False)
            self.assertEqual(completed.returncode,0,completed.stderr)
            receipt=json.loads(completed.stdout)
            recovered,_=session.load(output)
            calculation=recovered.get(receipt['result_id'])
            expected=run_loop(plant,LoopRequest.from_document(request))
            self.assertEqual(calculation['request_sha256'],expected.document['request_sha256'])
            self.assertEqual(calculation['result'],expected.document['result'])
            t=recovered.get(receipt['systems']['T'])
            np.testing.assert_allclose(t.response(omega),.25/(np.exp(1j*np.array(omega))-.25))
            self.assertEqual(t.sample_period_s,.1)
            proof=next(row for row in recovered.headers() if row['id']==receipt['result_id'])
            self.assertEqual(proof['parents'][0],source)
            self.assertEqual(proof['verified_provenance']['parents'][0],expected.source_sha256)
            before=output.read_bytes()
            self.assertEqual(main([*arguments,'--max-work-bytes','32']),1)
            self.assertEqual(output.read_bytes(),before)
        stop=Event();stop.set()
        with self.assertRaises(OperationCancelled):
            store_loop(project,expected,source_id=source,context=ExecutionContext(cancel=stop))
        wrong=project.add(Transfer([1],[1],sample_period_s=.1))
        with self.assertRaisesRegex(ValueError,'origen registrado'):
            store_loop(project,expected,source_id=wrong)
        self.assertEqual(len(project.headers()),2)
