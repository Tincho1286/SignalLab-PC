from pathlib import Path
import json
import math
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import sympy as sp

from signallab_pc import session
from signallab_pc.cas_engine import calculate,encode,restore
from signallab_pc.cas_import import import_result
from signallab_pc.cas_numerical import convert_worker_input, matrix_input, run_cas_matrix, run_cas_scalar, scalar_input
from signallab_pc.numeric_formula import compile_numeric_formula
from signallab_pc.cas_transfer import payload,saved_answer
from signallab_pc.matrix_application import MatrixRequest,store_matrix
from signallab_pc.numerical_application import NumericalRequest,store_numerical
from signallab_pc.project import Project


def calculate_record(project, expression, state=None, cell=1):
    result=calculate({'source':expression,'state':state,'cell':cell})
    answer=saved_answer(result,result['state'],cell)
    return project.add({'cas_answer':answer,'source':expression}),answer,result['state']


class CasNumericalHandoffTests(unittest.TestCase):
    def test_cas_domain_rejects_unrepresentable_constraints_and_retains_real_intervals(self):
        _,answer,_=calculate_record(Project(),'x+1')
        x=sp.Symbol('x')
        def convert(condition):
            return convert_worker_input({'answer':{**answer,'domain_condition':encode(condition)},'kind':'scalar'})

        limits=convert(sp.And(x>sp.Float('.5'),x<=2))['intervals']
        self.assertEqual(limits,[[math.nextafter(.5,math.inf),2.]])
        with self.assertRaisesRegex(ValueError, 'dominio excede'):
            convert(x > sp.Rational(*sys.float_info.max.as_integer_ratio()))
        with self.assertRaisesRegex(ValueError, 'intervalos reales'):
            convert(sp.Ne(sp.cosh(sp.sin(x)), 0, evaluate=False))
        with self.assertRaisesRegex(ValueError, 'intervalos reales'):
            convert(sp.Eq((x-1)/(x+1), 0))
        for condition in (sp.false,sp.Eq(x**2,4),sp.Ne(sp.cosh(x**9),0,evaluate=False),
                          sp.Ne(sp.cosh(sp.I*x),0,evaluate=False),sp.Eq(sp.sin(x),1),
                          sp.Gt(x,sp.Integer(10)**400),sp.Integer(1)):
            with self.subTest(condition=condition),self.assertRaises(ValueError):
                convert(condition)
        for changes in ({'result_status':None},{'domain_condition':42},
                        {'domain_condition':None,'frequency_condition':[]},
                        {'encoded_value':'x'*1_000_000}):
            with self.subTest(changes=tuple(changes)),self.assertRaises(ValueError):
                scalar_input({**answer,**changes})
        with self.assertRaises(ValueError):
            convert_worker_input({'answer':{**answer,'encoded_value':encode(sp.Matrix([[sp.oo]]))},
                                  'kind':'matrix'})

    def test_large_cas_operands_and_notes_bypass_the_small_conversion_cache(self):
        from unittest.mock import patch
        _,answer,_=calculate_record(Project(),'x+1')
        matrix=sp.ones(257,1)
        large=sp.ones(75,75)

        def worker_roundtrip(request, *, check):
            check()
            return json.loads(json.dumps(convert_worker_input(request)))

        with patch('signallab_pc.symbolic_process.run_request',side_effect=worker_roundtrip) as worker:
            for operand in (matrix,large):
                record={**answer,'encoded_value':encode(operand)}
                before=worker.call_count
                for _ in range(2):
                    np.testing.assert_equal(matrix_input(record),np.asarray(operand,dtype=complex))
                self.assertEqual(worker.call_count-before,2)
            for _ in range(2):
                source=scalar_input({**answer,'notices':['á'*12000]})
                self.assertEqual(source.metadata['conditions'],['á'*12000])
            self.assertEqual(worker.call_count,6)

    def test_measurements_keep_exact_and_approximate_values_distinct_on_import(self):
        from signallab_pc.symbolic import execute

        for method in ('expression', 'numerical'):
            operation = 'signal_measures_' + method
            request = dict(operation=operation, expression='t', lower=0, upper=1, start=0, stop=1,
                           count=65, domain='continuous', mode='interval')
            result = execute(request)
            if method == 'numerical':
                result.update(operation=operation, calculation_status='approximate')
            data = payload({'request': request, 'result': result})
            self.assertEqual(data['kind'], 'measures')
            self.assertIn(result['scope'], data['conditions'])
            answer = import_result({'cell': 1, 'payload': data})
            values = {str(key): value for key, value in restore(answer['state']['results']['1']).items()}
            self.assertEqual(answer['result_status'], 'exact' if method == 'expression' else 'approximate')
            if method == 'expression':
                self.assertEqual(values['energy'], sp.Rational(1, 3))
                self.assertEqual(values['rms'], sp.sqrt(3)/3)
            else:
                self.assertAlmostEqual(float(values['energy']), 1/3)
                self.assertAlmostEqual(float(values['rms']), math.sqrt(1/3))
            self.assertEqual(values['mean_square'], values['energy'])

    def test_array_shapes_and_complex_components_survive_transfer(self):
        from dataclasses import dataclass
        from signallab_pc.cas_transfer import can_send

        @dataclass
        class Measurement:
            peak: complex
            samples: np.ndarray

        measurement = Measurement(1-2j, np.array([[1, -1j], [2j, 0]]))
        self.assertTrue(can_send(measurement))
        answer = import_result({'cell': 1, 'payload': payload(measurement)})
        values = {str(k): v for k, v in restore(answer['state']['results']['1']).items()}
        self.assertEqual(complex(values['peak']), measurement.peak)
        np.testing.assert_array_equal(np.asarray(values['samples'], dtype=complex), measurement.samples)
        cube = np.arange(12).reshape(2, 2, 3)
        answer = import_result({'cell': 1, 'payload': payload(cube)})
        np.testing.assert_array_equal(restore(answer['state']['results']['1']), cube)
        for value, expected in ((np.inf, sp.oo), (-np.inf, -sp.oo), (np.nan, sp.nan)):
            answer = import_result({'cell': 1, 'payload': payload(value)})
            self.assertEqual(restore(answer['state']['results']['1']), expected)
        data = payload({'dtype': 'float64', 'shape': [2, 1], 'values': [1, -3]})
        self.assertEqual(data['values'], [[1, 0], [-3, 0]])

    def test_circular_references_and_unavailable_results_do_not_enter_the_cas(self):
        from types import SimpleNamespace
        from signallab_pc.cas_transfer import send_to_cas
        from unittest.mock import patch

        project = Project()
        first = project.add({'record': 'second'})
        second = project.add({'record': first})
        project_view = SimpleNamespace(get=lambda key: project.get(second if key == 'second' else key))
        window = SimpleNamespace(project=project_view)
        with self.assertRaisesRegex(ValueError, 'Referencia circular'):
            payload({'record': first}, window)
        with patch('PySide6.QtWidgets.QMessageBox.warning') as warning:
            send_to_cas(window)
            self.assertIn('seleccioná un resultado', warning.call_args.args[2])
            send_to_cas(window, value={'report': 'Sin datos'})
            self.assertIn('expresión evaluada', warning.call_args.args[2])
        self.assertEqual(len(project.headers()), 2)

    def test_conversion_cache_preserves_conditions_precision_and_cancellation(self):
        from threading import Event
        from unittest.mock import patch
        from collections import OrderedDict
        from signallab_pc.execution import ExecutionContext
        from signallab_pc.jobs import OperationCancelled
        _,answer,_=calculate_record(Project(),'1/(x-2)')
        def convert(request,*,check):
            check()
            return convert_worker_input(request)
        with patch('signallab_pc.cas_numerical._conversions', OrderedDict()), \
             patch('signallab_pc.symbolic_process.run_request',side_effect=convert) as worker:
            first=scalar_input(answer)
            first.metadata['conditions'].append('local')
            second=scalar_input(answer)
            self.assertNotIn('local',second.metadata['conditions'])
            self.assertEqual(second.intervals,((-math.inf,math.nextafter(2,-math.inf)),
                                               (math.nextafter(2,math.inf),math.inf)))
            cancel=Event()
            cancel.set()
            with self.assertRaises(OperationCancelled):
                scalar_input(answer,context=ExecutionContext(cancel=cancel))
            self.assertEqual(worker.call_count,1)
            scalar_input(answer,allow_equation=True)
            scalar_input(answer,context=ExecutionContext(max_work_bytes=1024**2))
            scalar_input(dict(answer,assumptions=[['x','real']]))
            restricted=scalar_input(dict(answer,domain_condition="StrictGreaterThan(Symbol('x'), Integer(3))"))
            self.assertEqual(restricted.intervals,((math.nextafter(3,math.inf),math.inf),))
            self.assertEqual(worker.call_count,5)

    def test_only_successful_conversions_are_reused_and_eviction_is_bounded(self):
        from collections import OrderedDict
        from unittest.mock import patch
        _,answer,_=calculate_record(Project(),'x+1')
        entries=OrderedDict()
        def convert(request,*,check):
            if worker.call_count==1:
                raise RuntimeError('interrupted')
            return convert_worker_input(request)
        with patch('signallab_pc.cas_numerical._conversions',entries), \
             patch('signallab_pc.symbolic_process.run_request',side_effect=convert) as worker:
            with self.assertRaises(RuntimeError):
                scalar_input(answer)
            self.assertFalse(entries)
            for i in range(35):
                result=scalar_input(dict(answer,notices=[str(i)]))
                self.assertEqual(result.metadata['conditions'],[str(i)])
            self.assertEqual(len(entries),32)
            scalar_input(dict(answer,notices=['34']))
            self.assertEqual(worker.call_count,36)
            scalar_input(dict(answer,notices=['0']))
            self.assertEqual(worker.call_count,37)
            self.assertLessEqual(sum(len(k)+len(v) for k,v in entries.items()),2*1024**2)

    def test_reused_matrices_are_independent_arrays(self):
        _,answer,_=calculate_record(Project(),'Matrix([[2,1],[0,3]])')
        values=matrix_input(answer)
        if values.flags.writeable:
            values[0,0]=999
        restored=matrix_input(answer)
        self.assertFalse(np.shares_memory(restored,values))
        np.testing.assert_array_equal(restored,[[2,1],[0,3]])

    def test_nonzero_factors_preserve_holes_and_complex_values(self):
        # A real coordinate may produce complex values. A pole is excluded on both sides.
        for formula, holes, point, expected in (
            ('1/abs(x-1)', (1,), -1, .5),
            ('1/abs(x+i)', (), 0, 1),
            ('1/(x-1)^100', (1,), 0, 1),
            ('1/(sqrt(x-1)*(x+2))', (-2,1), 0, -.5j),
            ('1/sqrt((x-1)/(x+1))', (-1,1), 0, -1j),
            ('1/(x-2)^(-3/2)', (2,), 6, 8),
            ('1/abs(1/(x-5))', (5,), 3, 2),
            ('tanh(x+1)', (), -1, 0),
            ('tanh(x+i*pi/2)', (0,), 1, 1/math.tanh(1)),
            ('tanh(1/(x-3))', (3,), 4, math.tanh(1)),
            ('coth((x-1)/(x+2))', (-2,1), 0, -1/math.tanh(.5)),
        ):
            with self.subTest(formula=formula):
                _,answer,_=calculate_record(Project(),formula)
                result=convert_worker_input({'answer':answer,'kind':'scalar'})
                left=[None]+[math.nextafter(h,math.inf) for h in holes]
                right=[math.nextafter(h,-math.inf) for h in holes]+[None]
                self.assertEqual(result['intervals'],[list(pair) for pair in zip(left,right)])
                f=compile_numeric_formula(result['expression'],('x',))
                self.assertAlmostEqual(f(float(point)),expected,delta=1e-13)

    def test_unresolved_periodic_poles_and_asymptotic_results_stay_protected(self):
        for formula in ('1/abs(sin(x))','tanh(i*x)','tanh(i*(x+1))'):
            with self.subTest(formula=formula):
                _,answer,_=calculate_record(Project(),formula)
                with self.assertRaisesRegex(ValueError,'intervalos reales'):
                    convert_worker_input({'answer':answer,'kind':'scalar'})
        _,answer,_=calculate_record(Project(),'series(exp(x),x,0,4)')
        for status in ('asymptotic','exact'):
            with self.subTest(status=status),self.assertRaisesRegex(ValueError,'término de orden'):
                convert_worker_input({'answer':dict(answer,result_status=status),'kind':'scalar'})

    def test_root_denominator_integrates_on_one_side_and_refuses_crossing(self):
        project=Project()
        key,answer,_=calculate_record(project,'1/sqrt(x)')
        expression=scalar_input(answer).expression
        def integrate(lo,hi):
            request=NumericalRequest('integrate','gauss',(expression,),(('bounds',((lo,hi),)),('size',32)))
            return run_cas_scalar(project,key,request)[0].result.value
        self.assertAlmostEqual(integrate(1,4),2,delta=1e-13)
        self.assertAlmostEqual(integrate(-4,-1),-2j,delta=1e-13)
        with self.assertRaisesRegex(ValueError,'mismo intervalo válido'):
            integrate(-1,1)
        self.assertEqual(len(project.headers()),1)

    def test_exported_spectrum_preserves_disjoint_bands_and_open_exact_endpoints(self):
        project=Project()
        answer=import_result({'cell':1,'payload':{'kind':'expression','source':'w^2','variable':'w',
            'frequency_units':'rad/s','frequency_condition':'(w<1/10) or (w>1)'}})
        key=project.add({'cas_answer':answer})
        source=scalar_input(answer)
        self.assertEqual((source.variable,source.units),('w','rad/s'))
        self.assertEqual(source.intervals,((-math.inf,math.nextafter(.1,-math.inf)),
                                          (math.nextafter(1.,math.inf),math.inf)))
        historical={key:value for key,value in answer.items() if key!='domain_condition'}
        self.assertEqual(scalar_input(historical).intervals,source.intervals)

        def integrate(bounds):
            request=NumericalRequest('integrate','gauss',(source.expression,),(('bounds',(bounds,)),('size',8)))
            return run_cas_scalar(project,key,request)[0]

        self.assertAlmostEqual(integrate((-1,0)).result.value.real,1/3,delta=2e-14)
        self.assertAlmostEqual(integrate((2,3)).result.value.real,19/3,delta=2e-14)
        for bounds in ((-1,.1),(0,2),(1,2)):
            with self.subTest(bounds=bounds),self.assertRaisesRegex(ValueError,'mismo intervalo válido'):
                integrate(bounds)
        self.assertEqual(len(project.headers()),1)

    def test_derivative_uses_the_cas_coordinate_and_rejects_incomplete_points(self):
        project=Project()
        _,_,state=calculate_record(project,'assume(t>0)')
        key,answer,_=calculate_record(project,'t^2',state,2)
        source=scalar_input(answer)
        self.assertEqual(source.intervals[0][0],math.nextafter(0.,math.inf))
        options=(('point',(1.,)),('step',.125))
        request=NumericalRequest('differentiate','central',(source.expression,),options)
        result,proof=run_cas_scalar(project,key,request)
        np.testing.assert_allclose(result.result.value,[2.],rtol=0,atol=2e-12)
        self.assertEqual(result.document['cas_inputs']['expression']['units'],'s')
        saved=store_numerical(project,result,source_proofs=proof)
        self.assertEqual(project.dependencies()[saved],(key,))
        with self.assertRaisesRegex(ValueError,'requiere un punto'):
            run_cas_scalar(project,key,NumericalRequest('differentiate','central',(source.expression,),(('point',1.),)))
        with self.assertRaisesRegex(ValueError,'mismo intervalo válido'):
            run_cas_scalar(project,key,NumericalRequest('differentiate','central',(source.expression,),(('point',(0.,)),)))
        with self.assertRaisesRegex(ValueError,'fórmula actual difiere'):
            run_cas_scalar(project,key,NumericalRequest('differentiate','central',('2*x',),options))

    def test_discrete_spectrum_and_unrepresentable_domain_require_specialized_handling(self):
        for expression,variable,units,message in (
            ('2^n','n','','coordenada real continua'),
            ('cos(w)','w','incompatible','unidades incompatibles'),
            ('DiracDelta(w)','w','rad/s','escalar evaluada'),
        ):
            with self.subTest(expression=expression),self.assertRaisesRegex(ValueError,message):
                answer=import_result({'cell':1,'payload':{'kind':'expression','source':expression,
                    'variable':variable,'frequency_units':units}})
                scalar_input(answer)

        x=sp.Symbol('x')
        first=sp.Integer(10)**70
        answer=import_result({'cell':1,'payload':{'kind':'expression','source':'x','variable':'x',
            'domain_condition':encode(sp.Contains(x,sp.Interval.open(first,first+1)))}})
        with self.assertRaisesRegex(ValueError,'intervalo utilizable en doble precisión'):
            scalar_input(answer)

    def test_cas_matrix_reports_out_of_range_coefficients_before_solver(self):
        project=Project()
        for source in ('matrix([[2^1200]])','matrix([[2^(-1200)]])'):
            with self.subTest(source=source):
                key,_,_=calculate_record(project,source)
                before=project.headers()
                with self.assertRaisesRegex(ValueError,'fuera del rango numérico'):
                    run_cas_matrix(project,{'operation':'solve'},{'a':key})
                self.assertEqual(project.headers(),before)

    def test_improper_integral_and_scalar_request_validation(self):
        project=Project()
        key,_,_=calculate_record(project,'exp(-x)')
        request=NumericalRequest('integrate','adaptive',('exp(-x)',),(('bounds',((0,'inf'),)),))
        result,proof=run_cas_scalar(project,key,request)
        self.assertAlmostEqual(result.result.value.real,1.,delta=1e-10)
        self.assertEqual(proof[0][0],key)

        wrong_bounds=NumericalRequest('integrate','adaptive',('exp(-x)',),(('bounds',((0,1),(0,1))),))
        wrong_root=NumericalRequest('root','newton',('exp(-x)',),(('initial','x'),))
        for invalid,message in ((wrong_bounds,'par de límites'),(wrong_root,'coordenadas reales'),
                                ({'operation':'system'},'búsqueda escalar')):
            with self.subTest(request=invalid),self.assertRaisesRegex(ValueError,message):
                run_cas_scalar(project,key,invalid)
        other_key=project.add({'result':{'result':'exp(-x)','evaluated':True,'output_variable':'x'}})
        with self.assertRaisesRegex(ValueError,'resultado guardado del CAS'):
            run_cas_scalar(project,other_key,request)
        self.assertEqual(len(project.headers()),2)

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
        newton=NumericalRequest('root','newton',(source.expression,),(('initial',1.5),))
        refined,_=run_cas_scalar(project,key,newton)
        self.assertAlmostEqual(refined.result.estimate[0],2**.5,delta=1e-11)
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
        cli_result,cli_proof=run_cas_matrix(project,{'operation':'solve'},{'a':left,'b':right})
        np.testing.assert_array_equal(cli_result.study.arrays['solution'],result.study.arrays['solution'])
        self.assertEqual(cli_proof,proof)
        with self.assertRaisesRegex(ValueError,'matriz A o B'):
            run_cas_matrix(project,request,{'rhs':right})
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

    def test_cli_matrix_request_checks_schema_and_reuses_both_saved_operands(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from signallab_pc.project_cli import main

        project = Project()
        left, _, _ = calculate_record(project, 'matrix([[2,1],[1,2]])')
        right, _, _ = calculate_record(project, 'matrix([[5],[4]])')
        with TemporaryDirectory() as folder:
            path, request, output = (Path(folder)/name for name in ('cas.slproj', 'matrix.json', 'result.slproj'))
            session.save(path, project, session.empty_workspace())
            args = ['from-cas', '--session', str(path), '--request', str(request), '--record', left,
                    '--output', str(output), '--rhs-record', right]
            document = {'schema': 1, 'kind': 'matrix', 'operation': 'solve'}
            for invalid in ({'kind': 'scalar'}, {'rcond': True}, {'unknown': 1}):
                request.write_text(json.dumps(document | invalid), encoding='utf-8')
                with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
                    self.assertEqual(main(args), 1)
                self.assertFalse(output.exists())
            request.write_text(json.dumps(document), encoding='utf-8')
            reply = StringIO()
            with redirect_stdout(reply):
                self.assertEqual(main(args), 0)
            stored, _ = session.load(output)
            key = json.loads(reply.getvalue())['result_id']
            self.assertEqual(stored.dependencies()[key], (left, right))
            values = stored.get(key)['study']['arrays']['solution']
            self.assertEqual(values['shape'], [2, 1])
            np.testing.assert_allclose(values['values'], [[2, 0], [1, 0]], atol=2e-14)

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
