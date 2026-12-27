"""Scientific reports and reuse of the same results in other tools."""
import unittest

import numpy as np
import sympy as sp

from signallab_pc import continuous, operations, sampling
from signallab_pc.cas_engine import calculate, empty_state
from signallab_pc.cas_transfer import saved_answer
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.result_expressions import (
    check_cas_destination, expression_destinations, expression_result,
    frequency_validity, numerical_cas_destinations, publish_signal_definition,
)
from signallab_pc.result_summary import (
    calculation_summary, measurement_summary, quantization_summary, signal_summary, transfer_summary,
)
from signallab_pc.symbolic import execute


class ResultReporting(unittest.TestCase):
    def test_sampled_and_symbolic_energy_agree_on_a_linear_ramp(self):
        record = Signal([0,1,2],domain='continuous',step=1,units='s')
        measured = operations.finite_measures(record)
        self.assertAlmostEqual(measured.energy,8/3)
        text = calculation_summary(measured).plain_text()
        self.assertIn('Duración T: 2 s',text)
        self.assertIn('interpolación lineal',text)
        request = dict(operation='signal_measures_expression',domain='continuous',mode='interval',
                       expression='t',lower='0',upper='2')
        result = execute(request)
        self.assertEqual(sp.sympify(result['energy']['exact']),sp.Rational(8,3))
        report = calculation_summary({'request':request,'result':result}).plain_text()
        self.assertIn('E = 8/3',report)
        self.assertIn('P = 4/3',report)
        self.assertIsNone(measurement_summary({'energy':0}))

    def test_record_phase_time_reference_and_lags_survive_project_round_trip(self):
        from signallab_pc.sequence_workflow import run_step
        from signallab_pc.execution import ExecutionContext

        x = Signal([1,2,3,4],origin=-2,metadata={'sample_rate_hz':8,'time_start_s':.25,
                                                   'time_reference':'absolute'})
        y = Signal([2,1],origin=0)
        spectrum = operations.dft(x)
        reference = np.exp(-2j*np.pi*np.outer(np.arange(4),np.arange(4))/4)@x.values
        np.testing.assert_allclose(spectrum.values,reference,atol=1e-13)
        project = Project()
        key = project.add(spectrum)
        restored = Project.from_document(project.document()).get(key)
        text = signal_summary(restored).plain_text()
        self.assertIn('primera muestra como m=0',text)
        self.assertIn('Índice inicial de la entrada n₀ = -2',text)
        self.assertNotIn('−π ≤ ω < π',text)
        self.assertIn('Referencia del eje temporal',signal_summary(x).plain_text())
        for result in (operations.correlation(x),operations.linear_correlation(x,x)):
            np.testing.assert_allclose(result.values,np.correlate(x.values,x.values,'full'))
            self.assertIn('retardo en muestras',signal_summary(result).plain_text())
        ramp = Signal([0,1,2],domain='continuous',step=1,units='s')
        self.assertIn('retardo en segundos',signal_summary(continuous.correlation(ramp)).plain_text())
        self.assertIsNone(signal_summary(()))
        self.assertIsNone(transfer_summary(x))
        left,right = project.add(Signal([1,2,3,4])),project.add(y)
        key, = run_step(project,'signal_taper',{'repeat':True},(left,right),ExecutionContext())
        result = project.get(key)
        np.testing.assert_array_equal(result.values,[2,2,6,4])
        self.assertIn(result.metadata['scope'],signal_summary(result).plain_text())

    def test_quantization_at_zero_and_alias_at_nyquist(self):
        for value,align,expected in ((0,True,'Indefinida'),(0,False,'−∞ dB'),(1,False,'+∞ dB')):
            quantized = sampling.quantize(Signal([value]*4),3,-1,1,align_zero=align)
            self.assertIn(expected,quantization_summary(quantized).plain_text())
        alias = sampling.alias_frequency(1500,1000)
        self.assertEqual(alias['signed_alias_hz'],-500)
        report = calculation_summary(alias).plain_text()
        self.assertIn('borde de Nyquist',report)
        self.assertIn('no cumple',report)

    def test_distribution_intervals_are_preserved_only_when_requested(self):
        from signallab_pc.statistical_inference import fit_distribution
        values = np.array([1.,2.,3.,4.])
        for metadata,options in (({},{}),({'amplitude_units':'V'},{'level':.95,'iid':True})):
            result = fit_distribution(Signal(values,metadata=metadata),'normal',**options)
            report = calculation_summary(result).plain_text()
            self.assertIn('Media: 2.5',report)
            self.assertAlmostEqual(result['estimated_distribution']['parameters']['std'],np.std(values))
            self.assertEqual('Unidad de entrada: V' in report,bool(metadata))
            self.assertEqual('Intervalos bilaterales (95 %)' in report,bool(options))
            if options:
                legacy = {key:value for key,value in result.items() if key!='inputs'}
                legacy['amplitude_units'] = 'V'
                self.assertIn('Unidad de entrada: V',calculation_summary(legacy).plain_text())
                interval = result['confidence_intervals']['parameters']['mean']
                self.assertLess(interval[0]['value'],2.5)
                self.assertGreater(interval[1]['value'],2.5)

    def test_ode_and_multibranch_results_have_distinct_meanings(self):
        request = dict(operation='ode',expression='0',coefficients=['1','1'],initial=['1'])
        result = execute(request)
        report = calculation_summary({'request':request,'result':result})
        self.assertIn('exp(-t)',report.plain_text())
        result = {'branches':[{'condition':'a>0','expression':'a'},{'condition':'a<=0','expression':'-a'}]}
        self.assertIn('Rama 2',calculation_summary({'result':result}).plain_text())
        self.assertIsNone(expression_result({'result':result}))
        self.assertIsNone(expression_result({'result':{'result':'1','mathematical_conditions':'invalid'}}))
        self.assertEqual(frequency_validity(None),'True')

    def test_cas_scalar_and_system_routes_keep_the_domain(self):
        def answer(source):
            result = calculate(dict(source=source,cell=1,state=empty_state()))
            return saved_answer(result,result['state'],1)

        equation = answer('x=1')
        self.assertEqual([target for _,target in numerical_cas_destinations(equation)],['root'])
        values = answer('dft([1,2,3])')
        self.assertIn(('DFT inversa','idft_samples'),numerical_cas_destinations(values))
        spectrum = answer('1/(1-1/(2*z))')
        check_cas_destination(spectrum,'system')
        older = {key:value for key,value in spectrum.items() if key!='domain_condition_analysis'}
        check_cas_destination(older,'digital')
        with self.assertRaisesRegex(ValueError,'dominio'):
            check_cas_destination(spectrum,'analog')
        with self.assertRaisesRegex(ValueError,'dominio'):
            check_cas_destination(answer('1/(s+1)'),'digital')
        check_cas_destination(answer('z/(z-1/2)'),'system')
        restricted = answer('(z-1)/(z-1)')
        with self.assertRaises(ValueError):
            check_cas_destination(restricted,'digital')
        self.assertIsNone(publish_signal_definition(None,Signal([1,2]),operation='generate',parents=()))

    def test_frequency_expression_keeps_its_axis_and_distribution_limits(self):
        record = {'result':{'transfer':'exp(-i*w)','output_variable':'w','frequency_units':'rad/muestra'}}
        value = expression_result(record)
        self.assertEqual(value.variable,'w')
        self.assertIn('inverse_dtft_numeric',{target for _,target in expression_destinations(value)})
        record['result'].update(transfer='Dirac(w)',distribution=True)
        routes = {target for _,target in expression_destinations(expression_result(record))}
        self.assertIn('inverse_dtft',routes)
        self.assertNotIn('inverse_dtft_numeric',routes)
        self.assertNotIn('system',routes)
        conflicted = expression_result({'result':{'transfer':'1/(z+1)','domain':'digital',
                                                  'output_variable':'s'}})
        self.assertIsNone(conflicted.variable)
        self.assertEqual({target for _,target in expression_destinations(conflicted)},{'copy','cas'})

    def test_fourier_coefficients_go_to_the_matching_synthesis(self):
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload
        from signallab_pc.fourier import continuous_series, discrete_series
        for series,route in ((continuous_series('cos(t)',0,2*np.pi,64,2),'cfs_samples'),
                             (discrete_series(Signal([1,0,-1,0])),'dfs_samples')):
            answer = import_result(dict(payload=payload(series),cell=1))
            targets = {key for _,key in numerical_cas_destinations(answer)}
            self.assertIn(route,targets)
            self.assertNotIn('idft_samples',targets)
            self.assertNotIn('dft_samples',targets)
            self.assertEqual(answer['sample_record']['role'],
                             'series_continuous' if route=='cfs_samples' else 'series_discrete')

    def test_periodic_boundary_and_parametric_inverse_are_reported_separately(self):
        for request,section in (
            (dict(operation='z_expression',expression='cos(pi*n/3)',lower='-oo',upper='oo'),
             'Transformada de Fourier (DTFT)'),
            (dict(operation='z_inverse_expression',expression='z/(z-a)',roc='right',include_samples=False),
             'Parámetros por asignar'),
        ):
            result = execute(request)
            report = calculation_summary(dict(request=request,result=result))
            self.assertIn(section,report.plain_text())
        request = dict(operation='z_expression',expression='sin(n^2)',lower='0',upper='oo')
        result = execute(request)
        self.assertFalse(result['evaluated'])
        self.assertIn('Cálculo pendiente',calculation_summary(dict(request=request,result=result)).plain_text())

    def test_paired_link_comparison_and_experiment_reports(self):
        from dataclasses import replace
        from signallab_pc.communications_experiment import ExperimentSpec, run_experiment
        from signallab_pc.communications_storage import store_experiment
        from signallab_pc.link_workflow import compare_communications

        spec = ExperimentSpec(bit_count=32,seed=11,eb_n0_db=None)
        project = Project()
        left,right = [store_experiment(project,run_experiment(config))
                      for config in (spec,replace(spec,eb_n0_db=6))]
        comparison = project.get(compare_communications(project,left,right))
        text = calculation_summary(comparison).plain_text()
        self.assertIn('BER: 0 →',text)
        self.assertIn('SER: 0 →',text)
        self.assertIn('pp',text)
        self.assertEqual(project.get(left)['report']['metrics']['ber']['errors'],0)
        self.assertIn('Eb/N₀ (dB): 6',calculation_summary(project.get(right)).plain_text())
        self.assertNotIn('Canal AWGN',calculation_summary(project.get(left)).plain_text())
        self.assertIsNone(calculation_summary({'format':'signallab-communications','kind':'experiment'}))

    def test_legacy_input_origin_and_inverse_phase_follow_the_actual_record(self):
        signal = Signal([1,3,2],origin=-2)
        spectrum = operations.dft(signal,centered=True,phase_reference='sample_indices')
        inverse = operations.idft(spectrum,restore_origin=True)
        np.testing.assert_allclose(inverse.values,signal.values,atol=1e-13)
        self.assertEqual(inverse.origin,-2)
        self.assertIn('n₀ = -2',signal_summary(inverse).plain_text())
        self.assertIn('−π ≤ ω < π',signal_summary(spectrum).plain_text())
        legacy = inverse.copy_with(metadata={'operation':'IDFT','input_dft_phase_reference':'sample_indices'})
        self.assertNotIn('corrige la fase',signal_summary(legacy).plain_text())
        self.assertNotIn('Índice inicial de la entrada',signal_summary(Signal([1,2],units='k',
                         metadata={'operation':'DFT','dft_phase_reference':'record_offset'})).plain_text())
