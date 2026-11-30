from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import sympy as sp

from signallab_pc import session
from signallab_pc.cas_engine import calculate,restore
from signallab_pc.cas_import import import_result
from signallab_pc.cas_numerical import matrix_input, run_cas_matrix, run_cas_scalar, scalar_input
from signallab_pc.cas_transfer import payload,saved_answer
from signallab_pc.matrix_application import MatrixRequest,store_matrix
from signallab_pc.numerical_application import NumericalRequest,store_numerical
from signallab_pc.project import Project


def calculate_record(project, expression, state=None, cell=1):
    result=calculate({'source':expression,'state':state,'cell':cell})
    answer=saved_answer(result,result['state'],cell)
    return project.add({'cas_answer':answer,'source':expression}),answer,result['state']


class CasNumericalHandoffTests(unittest.TestCase):
    def test_symbolic_domain_is_enforced_and_integral_returns_approximate(self):
        project=Project()
        _,_,state=calculate_record(project,'assume(x>0)')
        key,answer,_=calculate_record(project,'simplify(sqrt(x^2))',state,2)
        source=scalar_input(answer)
        self.assertEqual(source.expression,'x')
        request=NumericalRequest('integrate','gauss',(source.expression,),(('bounds',((1,2),)),('size',8)))
        result,proof=run_cas_scalar(project,key,request)
        self.assertAlmostEqual(result.result.value.real,1.5,delta=2e-14)
        self.assertEqual(result.document['cas_inputs']['expression']['variable'],'x')
        self.assertIn('Interval.open(0, oo)',result.document['report'])
        output=store_numerical(project,result,source_proofs=proof)
        imported=import_result({'cell':1,'payload':payload(project.get(output))})
        data=restore(imported['encoded_value'])
        estimate=data[sp.Symbol('result')][sp.Symbol('value')]
        self.assertAlmostEqual(float(estimate),1.5,delta=2e-14)
        self.assertEqual(imported['result_status'],'approximate')
        self.assertTrue(imported['numeric_origin'])
        error=calculate({'source':'abs(r1[result][value] - 3/2)','cell':2,'state':imported['state']})
        self.assertLess(float(restore(error['state']['results']['2'])),2e-14)
        self.assertEqual(error['result_status'],'approximate')
        self.assertEqual(project.dependencies()[output],(key,))
        invalid=NumericalRequest('integrate','gauss',(source.expression,),(('bounds',((-1,2),)),('size',8)))
        before=project.headers()
        with self.assertRaisesRegex(ValueError,'intervalo válido'):
            run_cas_scalar(project,key,invalid)
        self.assertEqual(project.headers(),before)
        restored=Project.from_document(project.document())
        self.assertEqual(restored.get(output),project.get(output))

    def test_quadrature_rejects_an_interval_that_crosses_an_excluded_point(self):
        project=Project()
        _,_,state=calculate_record(project,'assume(x!=0)')
        key,answer,_=calculate_record(project,'x^2',state,2)
        source=scalar_input(answer)
        request=NumericalRequest('integrate','gauss',(source.expression,),(('bounds',((-1,1),)),('size',8)))
        with self.assertRaisesRegex(ValueError,'mismo intervalo válido'):
            run_cas_scalar(project,key,request)

    def test_equation_from_cas_uses_residual_and_respects_its_valid_interval(self):
        project=Project()
        _,_,state=calculate_record(project,'assume(t>0)')
        key,answer,_=calculate_record(project,'t^2=2',state,2)
        source=scalar_input(answer,allow_equation=True)
        self.assertTrue(source.equation)
        self.assertEqual((source.variable,source.units),('t','s'))
        request=NumericalRequest('root','brent',(source.expression,),(('interval',(1,2)),))
        result,_=run_cas_scalar(project,key,request)
        self.assertAlmostEqual(result.result.estimate[0],2**.5,delta=1e-11)
        limited=NumericalRequest('root','brent',(source.expression,),(('interval',(-2,-1)),))
        with self.assertRaisesRegex(ValueError,'intervalo válido'):
            run_cas_scalar(project,key,limited)
        with self.assertRaisesRegex(ValueError,'raíces'):
            scalar_input(answer)

    def test_numeric_matrix_keeps_sources_and_rejects_unresolved_entries(self):
        project=Project()
        left,a,_=calculate_record(project,'matrix([[2,1],[1,2]])')
        right,b,_=calculate_record(project,'matrix([[5],[4]])')
        request=MatrixRequest('solve',matrix_input(a),matrix_input(b))
        result,proof=run_cas_matrix(project,request,{'a':left,'b':right})
        np.testing.assert_allclose(result.study.arrays['solution'],[[2],[1]],rtol=0,atol=2e-14)
        identifier=store_matrix(project,result,source_proofs=proof)
        self.assertEqual(project.dependencies()[identifier],(left,right))
        imported=import_result({'cell':1,'payload':payload(project.get(identifier))})
        self.assertEqual(imported['result_status'],'approximate')
        self.assertIn('cas_inputs',imported['provenance'])
        _,unknown,_=calculate_record(project,'matrix([[x]])')
        with self.assertRaisesRegex(ValueError,'constantes'):
            matrix_input(unknown)
        with self.assertRaisesRegex(ValueError,'difiere'):
            run_cas_matrix(project,MatrixRequest('solve',[[1,0],[0,1]],[[5],[4]]),{'a':left})

    def test_headless_cli_reuses_saved_equation(self):
        project=Project()
        key,_,_=calculate_record(project,'x^2=2')
        bootstrap=("import sys; from signallab_pc.__main__ import main; status=main(sys.argv[1:]); "
                   "assert not any(name.startswith(('PySide6','PyQt')) for name in sys.modules); raise SystemExit(status)")
        with TemporaryDirectory() as folder:
            path,request,output=(Path(folder)/name for name in ('cas.slproj','request.json','numeric.slproj'))
            session.save(path,project,session.empty_workspace())
            request.write_text(json.dumps({'schema':1,'kind':'scalar','operation':'root',
                                           'method':'brent','settings':{'interval':[1,2]}}),encoding='utf-8')
            result=subprocess.run([sys.executable,'-B','-X','utf8','-c',bootstrap,'project','from-cas',
                                   '--session',str(path),'--request',str(request),'--record',key,'--output',str(output)],
                                  capture_output=True,text=True,encoding='utf-8',timeout=35)
            self.assertEqual(result.returncode,0,result.stderr)
            restored,_=session.load(output)
            identifier=json.loads(result.stdout)['result_id']
            self.assertEqual(restored.dependencies()[identifier],(key,))
            self.assertTrue(restored.get(identifier)['result']['converged'])
