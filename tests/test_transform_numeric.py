import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc import session
from signallab_pc.transform_numeric import evaluate_rational,inverse_laplace_numeric,inverse_z_numeric
from signallab_pc.transform_numeric_application import TransformNumericRequest,run_transform_numeric,store_transform_numeric


class NumericalTransformTests(unittest.TestCase):
    def test_requests_validate_plane_coordinates_and_inverse_limits(self):
        request=TransformNumericRequest('evaluate',(1+2j, -2j),formal=True)
        doc=json.loads(json.dumps(request.document()))
        self.assertEqual(TransformNumericRequest.from_document(doc),request)
        for changes in ({'schema':True},{'coordinates':[[1]]},{'coordinates':[[False,0]]},
                        {'operation':'other'},{'formal':1},{'radius':1},{'coordinates':[]},
                        {'coordinates':[[1,np.inf]]},{'rtol':1},{'atol':0}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                TransformNumericRequest.from_document({**doc,**changes})
        for options in ({'formal':True},{'radius':0},{'radius':np.inf}):
            with self.assertRaises(ValueError):
                TransformNumericRequest('inverse',(1,),**options)
        analog=Transfer([1],[1,1],'analog')
        digital=Transfer([1],[1,-.5])
        for system,coordinates,radius,reason in (
                (analog,(1,),1,'radio'),(analog,tuple(range(1,66)),None,'64'),
                (digital,(1,),None,'radio'),(digital,(1.5,),1,'enteros')):
            with self.subTest(reason=reason),self.assertRaisesRegex(ValueError,reason):
                run_transform_numeric(system,TransformNumericRequest('inverse',coordinates,radius=radius))
        with self.assertRaisesRegex(TypeError,'Transfer'):
            run_transform_numeric(analog,doc)

    def test_irregular_coordinates_keep_verified_values_without_inventing_a_clock(self):
        project=Project()
        digital=Transfer([1],[1,-.5],roc={'mode':'right'})
        analog=Transfer([1],[1,1],'analog',roc={'mode':'right'})
        for system,coords,radius,expected in (
                (digital,(0,2,4),1,[1,.25,.0625]),
                (analog,(.5,),None,np.exp([-.5])),
                (analog,(.5,1.,2.),None,np.exp([-.5,-1,-2]))):
            with self.subTest(coords=coords):
                request=TransformNumericRequest('inverse',coords,radius=radius)
                execution=run_transform_numeric(system,request)
                assert_allclose(execution.result.values,expected,atol=1e-8)
                self.assertIsNone(execution.signal)
                record=store_transform_numeric(project,execution)
                self.assertIsNone(record['signal_id'])
                self.assertEqual(project.get(record['result_id'])['request'],request.document())
        regular=run_transform_numeric(analog,TransformNumericRequest('inverse',(.5,1,1.5)))
        assert_allclose(regular.signal.values,np.exp([-.5,-1,-1.5]),atol=1e-8)
        evaluation=run_transform_numeric(analog,TransformNumericRequest('evaluate',(1j,-1j)))
        assert_allclose(evaluation.result.values,[.5-.5j,.5+.5j])
        self.assertIsNone(evaluation.signal)

    def test_complex_evaluation_distinguishes_formal_values_from_regions(self):
        h=Transfer([1],[1,-1],'analog',roc={'mode':'left'})
        points=np.array([1+1j,0,-1+2j,2])
        restricted=evaluate_rational(h,points)
        self.assertEqual(restricted.inside_roc.tolist(),[False,True,True,False])
        self.assertTrue(np.isnan(restricted.values[[0,3]]).all())
        assert_allclose(restricted.values[[1,2]],1/(points[[1,2]]-1))
        formal=evaluate_rational(h,points,formal=True)
        assert_allclose(formal.values,1/(points-1))
        unknown=evaluate_rational(Transfer([1],[1,-.5]),[1+0j])
        self.assertFalse(unknown.roc_known)
        self.assertTrue(np.isnan(unknown.values).all())

    def test_inverse_z_uses_the_roc_to_distinguish_two_supports(self):
        n=np.arange(-8,9)
        right=Transfer([1],[1,-.6],roc={'mode':'right'})
        result=inverse_z_numeric(right,n,1)
        expected=np.where(n>=0,.6**n,0)
        self.assertTrue(result.converged.all())
        assert_allclose(result.values,expected,rtol=1e-7,atol=1e-10)
        left=Transfer([1],[1,-.6],roc={'mode':'left'})
        result=inverse_z_numeric(left,n,.45)
        self.assertTrue(result.converged.all())
        assert_allclose(result.values,np.where(n<0,-.6**n,0),rtol=1e-7,atol=1e-10)
        with self.assertRaisesRegex(ValueError,'dentro de la ROC'):
            inverse_z_numeric(left,n,1)

    def test_bilateral_inverse_and_a_laurent_advance(self):
        n=np.arange(-5,6)
        h=Transfer([2,-2.5],[1,-2.5,1],roc={'mode':'radius','radius':1})
        result=inverse_z_numeric(h,n,1)
        self.assertTrue(result.converged.all())
        assert_allclose(result.values,np.where(n>=0,.5**n,-2.**n),rtol=1e-7,atol=1e-10)
        shift=Transfer([2],[1],advance=3,roc={'mode':'right'})
        result=inverse_z_numeric(shift,n,1)
        assert_allclose(result.values,np.where(n==-3,2,0),atol=1e-10)

    def test_laplace_inverses_match_repeated_poles_oscillation_and_growth(self):
        time=np.array([.05,.4,1.])
        for a,expected in (
            ([1,4,4],time*np.exp(-2*time)),
            ([1,0,1],np.sin(time)),
            ([1,-2],np.exp(2*time)),
        ):
            with self.subTest(a=a):
                result=inverse_laplace_numeric(Transfer([1],a,'analog'),time)
                self.assertTrue(result.converged.all())
                assert_allclose(result.values,expected,rtol=1e-7,atol=1e-10)

    def test_laplace_does_not_drop_distribution_or_apply_the_wrong_support(self):
        for invalid in (Transfer([1,2],[1,1],'analog'),Transfer([1],[1,1],'analog',roc={'mode':'left'})):
            with self.subTest(system=invalid),self.assertRaises(ValueError):
                inverse_laplace_numeric(invalid,[.5])
        event=Event()
        event.set()
        with self.assertRaises(OperationCancelled):
            inverse_laplace_numeric(Transfer([1],[1,1],'analog'),[.5],context=ExecutionContext(cancel=event))

    def test_numerical_profiles_reject_underresolved_oscillations_and_large_advances(self):
        with self.assertRaisesRegex(ResourceLimitError,'oscilación'):
            inverse_laplace_numeric(Transfer([1],[1,0,1],'analog'),[150.])
        advance=Transfer([1],[1],advance=100_000,roc={'mode':'right'})
        for operation in (lambda:evaluate_rational(advance,[.8]),lambda:inverse_z_numeric(advance,[0],1)):
            with self.subTest(operation=operation),self.assertRaisesRegex(ResourceLimitError,'grado'):
                operation()

    def test_cli_matches_analytic_samples_and_keeps_clock_and_provenance_without_qt(self):
        request=TransformNumericRequest('inverse',tuple(range(-3,3)),radius=1)
        system=Transfer([1],[1,-.5],sample_period_s=.01,roc={'mode':'right'})
        with TemporaryDirectory() as folder:
            system_file,request_file,output=(Path(folder,name) for name in ('system.json','request.json','project.json'))
            system_file.write_text(json.dumps(system.to_document()),encoding='utf-8')
            request_file.write_text(json.dumps(request.document()),encoding='utf-8')
            program=("import sys; from signallab_pc.__main__ import main; rc=main(sys.argv[1:]); "
                     "assert not any(k.startswith(('PySide6','PyQt')) for k in sys.modules); raise SystemExit(rc)")
            cli=subprocess.run([sys.executable,'-B','-X','utf8','-c',program,'transform-numeric','--system',str(system_file),
                                '--request',str(request_file),'--output',str(output)],capture_output=True,text=True,
                               encoding='utf-8',timeout=30)
            self.assertEqual(cli.returncode,0,cli.stderr)
            receipt=json.loads(cli.stdout)
            project,_=session.load(output)
            signal=project.get(receipt['signal_id'])
            assert_allclose(signal.values,[0,0,0,1,.5,.25],atol=1e-10)
            self.assertEqual(signal.origin,-3)
            self.assertEqual(signal.metadata['sample_rate_hz'],100)
            self.assertEqual(project.get(receipt['result_id'])['request'],request.document())
            self.assertEqual(project.headers('signal')[0]['parents'],[receipt['result_id']])

    def test_using_a_different_region_keeps_the_source_and_cancel_does_not_publish(self):
        project=Project()
        source=project.add(Transfer([1],[1,-.5],roc={'mode':'right'}))
        execution=run_transform_numeric(Transfer([1],[1,-.5],roc={'mode':'left'}),
                                        TransformNumericRequest('inverse',(-2,-1,0),radius=.25))
        event=Event()
        event.set()
        with self.assertRaises(OperationCancelled):
            store_transform_numeric(project,execution,source_id=source,context=ExecutionContext(cancel=event))
        self.assertEqual(len(project.headers()),1)
        receipt=store_transform_numeric(project,execution,source_id=source)
        self.assertEqual(project.headers('system')[1]['parents'],[source])
        self.assertEqual(project.get(receipt['system_id']).roc,{'mode':'left'})
        assert_allclose(project.get(receipt['signal_id']).values,[-4,-2,0],atol=1e-10)

    def test_desktop_selects_discrete_coordinates_and_reuses_the_same_system(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.operation_guides import panel_guide
        from signallab_pc.transform_numeric_panel import TransformNumericPanel
        from test_workflow_contracts import Host

        app=QApplication.instance() or QApplication([])
        host=Host()
        panel=TransformNumericPanel(host)
        try:
            system=Transfer([1],[1,-.5],sample_period_s=.01,roc={'mode':'right'})
            key=host.project.add(system)
            panel.load_system(system,key)
            panel.operation.setCurrentIndex(panel.operation.findData('inverse'))
            self.assertEqual(panel_guide(('transform_numeric',0),panel).key,'transform-invert')
            panel.start.setText('-2');panel.stop.setText('2')
            panel.calculate()
            self.assertIn('5 / 5',panel.report.toPlainText())
            self.assertTrue(panel.tabs.isTabVisible(1))
            self.assertFalse(panel.reuse.isHidden())
            systems=host.project.headers('system')
            self.assertEqual([entry['id'] for entry in systems],[key])
            signal=host.project.get(host.project.headers('signal')[0]['id'])
            assert_allclose(signal.values,[0,0,1,.5,.25],atol=1e-10)
        finally:
            panel.close()
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
