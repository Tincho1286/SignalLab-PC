"""Run the library's guided examples through the same desktop forms as user data."""

import numpy as np
from numpy.testing import assert_allclose
from PySide6.QtWidgets import QMessageBox
from unittest.mock import patch

from signallab_pc.library_catalog import guided_example_records
from signallab_pc.rf_storage import load_network
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class GuidedExampleTests(DesktopSessionFixture):
    def setUp(self):
        super().setUp()
        self.diagnostic=self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error'))

    def tearDown(self):
        if self.diagnostic.called:self.fail(self.diagnostic.call_args.kwargs.get('details') or str(self.diagnostic.call_args.args))

    def test_network_draft_replacement_requires_an_explicit_choice(self):
        window = self.window()
        route = ROUTES['rf','network']
        window.open_tool(route)
        panel = window.pages[route].panel
        panel.mode.setCurrentIndex(panel.mode.findData('define'))
        panel.network_matrices.frequency.setText('30e6')
        example = next(example for example in guided_example_records() if example['id'] == 'red-s-dos-puertos')
        self.question.return_value = QMessageBox.StandardButton.No
        window.open_library_example(example)
        self.assertEqual(panel.network_matrices.frequency.text(), '30e6')
        self.question.return_value = QMessageBox.StandardButton.Yes
        window.open_library_example(example)
        self.assertEqual(panel.network_matrices.frequency.text(), '100e6')
        self.assertFalse(window.project.headers())

    def test_examples_load_without_writing_and_match_their_expected_results(self):
        expected = {
            'red-s-dos-puertos': self.network,
            'adaptacion-un-cuarto-de-onda': self.matching,
            'enlace-qpsk-sin-ruido': self.qpsk,
            'canal-dos-trayectorias': self.multipath,
            'markov-alternante': self.markov,
            'estimacion-ruido-independiente': self.gaussian,
            'lms-identificar-ganancia': self.lms,
            'empate-q-par': self.exact_word,
            'fir-q-impulso': self.fixed_fir,
            'iir-ciclo-dos-muestras': self.limit_cycle,
            'cic-decimacion-por-bloques': self.cic,
            'adc-dac-escalones': self.adc,
            'sigma-delta-continua': self.sigma_delta,
            'fir-halfband-exportacion': self.halfband,
            'edo-oscilador-segundo-orden': self.oscillator,
            'integrar-una-onda-senoidal': self.quadrature,
            'matriz-ajuste-minimos-cuadrados': self.least_squares,
            'poisson-contorno-campo-armonico': self.harmonic,
            'z-inversa-roc-interior-numero': self.left_sequence,
            'muestreo-pasabanda-margen':self.bandpass_margin,
            'parseval-lineas-armonicas':self.periodic_power,
            'filtro-ideal-pasabajos-sinc':self.ideal_lowpass,
            'evaluar-transferencia-plano':self.complex_plane,
            'laplace-inversa-exponencial-numerica':self.right_exponential,
            'interpolacion-lineal-dos-nodos':self.linear_interpolation,
            'raiz-real-brent':self.brent_root,
            'minimo-cuadratico-acotado':self.bounded_minimum,
            'wiener-correlaciones-escalar':self.wiener_model,
            'wiener-ajuste-ganancia':self.wiener_records,
            'kalman-estado-constante':self.kalman_scalar,
            'calidad-etiquetas-iq':self.quality_labels,
            'cascada-retardo-retencion':self.multirate_hold,
            'monte-carlo-bernoulli-extremos':self.deterministic_campaign,
            'barrido-qpsk-sin-ruido':self.noiseless_sweep,
        }
        examples = {example['id']: example for example in guided_example_records()}
        self.assertFalse(expected.keys() - examples.keys(), 'Faltan ejemplos de referencia en la Biblioteca.')
        window = self.window()
        for identifier, verify in expected.items():
            with self.subTest(example=identifier):
                example = examples[identifier]
                original = {record['id'] for record in window.project.headers()}
                self.question.return_value = QMessageBox.StandardButton.Yes
                try:
                    window.open_library_example(example)
                finally:
                    self.question.return_value = QMessageBox.StandardButton.Discard
                route = ROUTES[tuple(example['tool'])]
                self.assertEqual(window.current_operation, route)
                self.assertEqual({record['id'] for record in window.project.headers()}, original)
                self.assertFalse(window._workers)
                if tuple(example['tool']) in (('statistical_experiment','campaign'),('communications','sweep')):
                    from signallab_pc.operation_guides import panel_fields
                    field=panel_fields(window.pages[route].panel)['directory']
                    self.assertEqual(field.text(),'')
                    folder=self.path/example['id'];self.assertFalse(folder.exists())
                    field.setText(str(folder))
                window.calculate_active()
                self.wait_for_calculation(window)
                records = [record for record in window.project.headers() if record['id'] not in original]
                self.assertTrue(records)
                verify(window.pages[route].panel, window.project, records)

    def network(self, panel, project, records):
        red = load_network(project, panel.active_record)
        assert_allclose(red.frequencies_hz, [1e8])
        assert_allclose(red.values[0], [[0, .02], [.8, 0]])

    def matching(self, panel, project, records):
        panel.figure_choice.setCurrentIndex(panel.figure_choice.findData('vswr'))
        curve, = panel.figure.axes[0].lines
        x, y = curve.get_data()
        assert_allclose(y[x == 1e9], [1], atol=1e-12)
        self.assertIn('70.710', panel.report.toPlainText())

    def qpsk(self, panel, project, records):
        received = panel.records['Símbolos recibidos'][0].values
        transmitted = panel.records['Símbolos transmitidos'][0].values
        self.assertEqual(transmitted.size, 4)
        assert_allclose(received, transmitted, atol=1e-12)

    def multipath(self, panel, project, records):
        output = [project.get(record['id']) for record in records if record['kind'] == 'signal'][-1]
        indices = np.flatnonzero(abs(output.values) > 1e-12)
        assert_allclose(output.axis[indices], [0, 4])
        assert_allclose(output.values[indices], [1, .25])

    def markov(self, panel, project, records):
        result, = [project.get(record['id']) for record in records if record['kind'] == 'signal']
        assert_allclose(result.values, [0, 1, 0, 1, 0, 1])

    def gaussian(self, panel, project, records):
        result = project.get(records[-1]['id'])['ml']
        assert_allclose(result['estimate'], [2])
        assert_allclose(result['variance'], [.5])

    def lms(self, panel, project, records):
        system, = [project.get(record['id']) for record in records if record['kind'] == 'system']
        assert_allclose(system.b, [1.875])
        error, = [project.get(record['id']) for record in records if record['kind'] == 'signal'
                  and 'error' in record['title'].lower()]
        assert_allclose(error.values, [2, 1, .5, .25])

    def exact_word(self,panel,project,records):
        self.assertEqual(project.get(panel.result_id)['output']['binary'],'00010')
        self.assertEqual(project.get(panel.result_id)['output']['binary_display'],'00.010')
        self.assertIn('I2Q3',panel.report.toPlainText())
        self.assertIn('00.010',panel.report.toPlainText())

    def fixed_fir(self,panel,project,records):
        self.assertEqual(project.get(panel.result_id)['output_codes'],[4,8,4,0])

    def limit_cycle(self,panel,project,records):
        self.assertEqual(project.get(panel.result_id)['cycle']['period'],2)

    def cic(self,panel,project,records):
        result=project.get(panel.result.result_ids[0])
        self.assertEqual(result.metadata['sample_rate_hz'],2048)
        self.assertAlmostEqual(result.values[-1].real,1)

    def adc(self,panel,project,records):
        code_id=panel._ids['outputs']['codes']
        assert_allclose(project.get(code_id).values,[0,1,2,3])
        window=panel.window
        window.send_signal(project.get(code_id),code_id,ROUTES['converter',0])
        self.assertEqual(panel.mode.currentData(),'dac')
        self.assertEqual(panel.dac_source.loaded_reference_id,code_id)
        window.calculate_active()
        self.wait_for_calculation(window)
        levels_id=panel._ids['outputs']['levels']
        levels=project.get(levels_id)
        assert_allclose(levels.values,[.5,1.5,2.5,3.5])
        self.assertEqual(levels.metadata['sample_rate_hz'],16)
        record=next(row for row in project.headers('signal') if row['id']==levels_id)
        self.assertEqual(record['parents'],[code_id])

    def sigma_delta(self,panel,project,records):
        data=project.get(panel._ids['outputs']['oversampled'])
        self.assertEqual(data.values.mean(),.25)
        self.assertEqual(project.get(panel._ids['outputs']['decimated']).metadata['sample_rate_hz'],1024)

    def halfband(self,panel,project,records):
        self.assertEqual(panel.system.b[15],.5)
        self.assertEqual(panel.system.b[13],0)

    def oscillator(self,panel,project,records):
        assert_allclose(panel.trajectory.states[-1,0],.5+.5*np.exp(-4),atol=2e-11)
        self.assertTrue(panel.tabs.isTabVisible(panel.plots[0][1]))

    def quadrature(self,panel,project,records):
        result=next(project.get(row['id']) for row in records if row['kind']=='calculation')
        value=result['result']['value']
        assert_allclose(complex(value['real'],value['imag']) if isinstance(value,dict) else value,2,atol=1e-12)

    def least_squares(self,panel,project,records):
        result=next(project.get(row['id']) for row in records if row['kind']=='calculation')
        values=result['study']['arrays']['solution']['values']
        assert_allclose([complex(*item) for item in values],[5/6,1.5],atol=1e-12)

    def harmonic(self,panel,project,records):
        x,y=np.meshgrid(np.linspace(0,1,21),np.linspace(0,1,21))
        assert_allclose(panel.field.values, x*x-y*y,atol=1e-12)

    def left_sequence(self,panel,project,records):
        result,=[project.get(row['id']) for row in records if row['kind']=='signal']
        assert_allclose(result.values,[-8,-4,-2,0,0,0,0],atol=2e-11)
        self.assertEqual(result.origin,-3)

    @staticmethod
    def payload(project,records,field,kind=None):
        return next(value for row in records if row['kind']=='calculation'
                    and isinstance(value:=project.get(row['id']),dict) and field in value
                    and (kind is None or value.get('kind')==kind))

    def bandpass_margin(self,panel,project,records):
        result=panel.bandpass_result
        assert_allclose(result['m'],[1,2,3,4,5])
        assert_allclose(result['lower'],[200,100,200/3,50,40])
        assert_allclose(result['upper'],[np.inf,160,80,160/3,40])
        self.assertEqual(result['status'],'Admisible con margen espectral')
        self.assertTrue(panel.use_rate_button.isEnabled())

    def periodic_power(self,panel,project,records):
        weights,=[project.get(row['id']) for row in records if row['kind']=='signal' and 'Pesos de líneas' in row['title']]
        assert_allclose(weights.axis,[-np.pi,0,np.pi]);assert_allclose(weights.values,[np.pi/2,2*np.pi,np.pi/2])
        self.assertAlmostEqual(weights.values.real.sum()/(2*np.pi),1.5)
        self.assertIn('Potencia de los armónicos disponibles: 1.5',panel.report.toPlainText())

    def ideal_lowpass(self,panel,project,records):
        import sympy as sp
        from signallab_pc.symbolic import N,parse
        self.assertIsNotNone(panel.impulse_key)
        inverse=project.get(panel.impulse_key)['result']
        self.assertTrue(inverse['evaluated'])
        formula=parse(inverse['result'])
        for n in range(-4,5):
            exact=sp.Rational(1,2) if n==0 else sp.sin(sp.pi*n/2)/(sp.pi*n)
            self.assertEqual(sp.simplify(formula.subs(N,n)-exact),0)
        impulse=panel.results[1]
        assert_allclose(impulse.values,.5*np.sinc(impulse.axis/2),atol=6e-4)

    def complex_plane(self,panel,project,records):
        result=self.payload(project,records,'result','numerical-transform')['result']
        assert_allclose([complex(*pair) for pair in result['values']['values']],[1,(2-1j)/5],atol=1e-13)
        self.assertEqual(result['inside_roc']['values'],[True,True])

    def right_exponential(self,panel,project,records):
        signal,=[project.get(row['id']) for row in records if row['kind']=='signal']
        assert_allclose(signal.axis,[.25,.5,.75,1.]);assert_allclose(signal.values,np.exp(-2*signal.axis),rtol=1e-8,atol=1e-10)

    def linear_interpolation(self,panel,project,records):
        from signallab_pc.symbolic import parse
        result=self.payload(project,records,'result','numerical-method')['result']
        formula=parse(result['result']);x,=formula.free_symbols
        self.assertEqual([complex(formula.subs(x,value)) for value in (0,1,2)],[1,3,5])
        self.assertTrue(panel.cas.isEnabled())

    def brent_root(self,panel,project,records):
        result=self.payload(project,records,'result','numerical-method')['result']
        self.assertTrue(result['converged']);root,=result['estimate']['values']
        self.assertAlmostEqual(root,np.sqrt(2),places=10);self.assertAlmostEqual(root*root-2,0,places=9)

    def bounded_minimum(self,panel,project,records):
        result=self.payload(project,records,'result','numerical-method')['result']
        self.assertTrue(result['converged']);self.assertTrue(result['feasible'])
        self.assertAlmostEqual(result['point']['values'][0],1/3,places=6);self.assertLess(result['objective'],1e-12)

    def wiener_model(self,panel,project,records):
        system,=[project.get(row['id']) for row in records if row['kind']=='system']
        assert_allclose(system.b,[.5,0],atol=1e-14)
        report=self.payload(project,records,'theoretical_mse')
        self.assertAlmostEqual(report['theoretical_mse']['value'],.5)

    def wiener_records(self,panel,project,records):
        system,=[project.get(row['id']) for row in records if row['kind']=='system']
        assert_allclose(system.b,[2],atol=1e-13)
        report=self.payload(project,records,'training_mse')
        self.assertLess(report['training_mse']['value'],1e-25);self.assertLess(report['validation_mse']['value'],1e-25)

    def kalman_scalar(self,panel,project,records):
        correction=panel.results[0][1][1];variance=panel.results[1][0][1]
        assert_allclose(correction.values,[1,4/3],atol=1e-13);assert_allclose(variance.values,[.5,1/3],atol=1e-13)
        self.assertEqual(correction.metadata['sample_rate_hz'],1)

    def quality_labels(self,panel,project,records):
        report=self.payload(project,records,'ber')
        self.assertEqual((report['ber']['errors'],report['ber']['evaluated']),(1,8))
        self.assertEqual((report['ser']['errors'],report['ser']['evaluated']),(1,4))
        self.assertAlmostEqual(report['evm']['rms'],1/np.sqrt(2))
        row=next(row for row in records if row['kind']=='calculation' and project.get(row['id'])==report)
        self.assertEqual(len(row['parents']),4)
        symbols=[project.get(key) for key in row['parents'][:2]]
        from signallab_pc.communications_storage import decode_symbols
        assert_allclose(decode_symbols(symbols[0]).labels,[0,1,2,3]);assert_allclose(decode_symbols(symbols[1]).labels,[0,1,3,3])

    def multirate_hold(self,panel,project,records):
        outputs=[project.get(row['id']) for row in records if row['kind']=='signal' and row['title'].startswith('y1 · etapa')]
        self.assertEqual(len(outputs),2)
        first,second=outputs
        assert_allclose(first.values,[0,1,2]);assert_allclose(second.values,[0,0,2,2,4])
        self.assertEqual((first.metadata['sample_rate_hz'],second.metadata['sample_rate_hz']),(10,20))
        self.assertEqual(second.metadata['time_start_s'],0);self.assertEqual(second.metadata['amplitude_units'],'V')
        self.assertTrue(panel.cas.isEnabled());self.assertTrue(panel.reuse.isEnabled())
        key=next(row['id'] for row in records if row['kind']=='calculation' and project.get(row['id']).get('kind')=='multirate-cascade')
        panel.load_run(key)
        self.assertEqual(panel.rows[1].up.text(),'2');self.assertEqual(panel.rows[1].down.text(),'1')
        self.assertTrue(all(row.key is not None for row in panel.rows))

    def deterministic_campaign(self,panel,project,records):
        from signallab_pc.monte_carlo import load_campaign
        result=panel.campaign
        assert_allclose(result.replicas,[[0,1]]*4)
        self.assertEqual(result.report['status'],'max_replicas')
        self.assertAlmostEqual(result.report['differences'][0]['value'],1)
        recovered=load_campaign(result.folder)
        self.assertEqual(recovered.fingerprint,result.fingerprint);self.assertEqual(recovered.replicas,result.replicas)
        self.assertTrue(panel.export_button.isEnabled());self.assertFalse(panel.resume_button.isEnabled())

    def noiseless_sweep(self,panel,project,records):
        from signallab_pc.communications_sweep import load_sweep
        result=panel.campaign;self.assertTrue(result.complete);self.assertEqual(result.planned,2)
        self.assertEqual([row['parameters']['symbol_count'] for row in result.runs],[4,8])
        for row,count in zip(result.runs,(4,8),strict=True):
            metrics=row['metrics'];self.assertEqual((metrics['ser']['errors'],metrics['ser']['evaluated']),(0,count))
            self.assertEqual((metrics['ber']['errors'],metrics['ber']['evaluated']),(0,2*count))
            self.assertLess(metrics['evm']['rms'],1e-12)
        recovered=load_sweep(result.directory);self.assertEqual(recovered.runs,result.runs)
        self.assertTrue(panel.import_run.isEnabled());self.assertEqual(panel.run_choice.count(),2)
