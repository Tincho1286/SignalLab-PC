"""Independent regression sums, common-sample scores, clock and real panel actions."""
import os,math,tempfile,csv,json,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from unittest.mock import patch
import numpy as np
from numpy.testing import assert_allclose
from scipy import signal,stats
from signallab_pc.model import Signal
from signallab_pc import ar_estimation as ar


class Arithmetic(unittest.TestCase):
    def test_ill_conditioned_regression_and_unreliable_yule_walker_are_rejected(self):
        source = Signal([1, 2, 5, 2, 8, 4, 7, 3, 6, 2])
        with patch('numpy.linalg.lstsq', return_value=(np.array([1., 2.]), [], 2, np.array([1., 1e-11]))):
            with self.assertRaisesRegex(ValueError, 'condicionado'):
                ar.fit(source, 1)
        with patch('scipy.linalg.solve_toeplitz', return_value=np.array([2.])):
            with self.assertRaisesRegex(ValueError, 'precisión'):
                ar.fit(source, 1, method='yw')
        row = ar.fit(source, 1)
        with patch('signallab_pc.ar_estimation.signal.lfilter', return_value=np.array([1., np.inf])):
            report = ar.forecast(source, row, 2)
            self.assertEqual(len(report['signals']), 1)
            self.assertIn('sin intervalo', report['report'])

    def test_burg_second_order_against_scalar_errors(self):
        x=[-2.,0.,1.,5.,-4.]
        previous, following = x[:-1], x[1:]
        first = -2*sum(a*b for a,b in zip(previous, following)) / sum(a*a+b*b for a,b in zip(previous, following))
        f = [x[i]+first*x[i-1] for i in (2,3,4)]
        b = [x[i-2]+first*x[i-1] for i in (2,3,4)]
        second = -2*sum(a*c for a,c in zip(f,b)) / sum(a*a+c*c for a,c in zip(f,b))
        row = ar.fit(Signal(x),2,method='burg')
        assert_allclose(row['a'],[1.,first*(1+second),second],atol=2e-12)
        assert_allclose(row['reflection_coefficients'],[first,second],atol=2e-12)
        self.assertAlmostEqual(row['innovation_variance']['value'],sum(v*v for v in x)/len(x)*(1-first**2)*(1-second**2))
        self.assertIsNone(row['aic'])
        self.assertTrue(row['stationary'])

    def test_burg_recovers_known_ar_without_validation_leakage(self):
        generator = np.random.Generator(np.random.PCG64(2026112905))
        innovations = generator.standard_normal(2048+256)
        series = np.empty(len(innovations))
        previous = 0.
        for i,e in enumerate(innovations):
            previous = .6*previous+e
            series[i] = previous
        training = series[256:]
        first = ar.fit(Signal(np.r_[training,1,2]),1,method='burg',validation=2)
        second = ar.fit(Signal(np.r_[training,90,-89]),1,method='burg',validation=2)
        self.assertAlmostEqual(first['phi'][0],.6,delta=6*math.sqrt((1-.6**2)/len(training)))
        self.assertEqual(first['a'],second['a'])
        self.assertNotEqual(first['validation_mse'],second['validation_mse'])
        for x,order in [([2,2,2,2],1), ([1,-1,1,-1],1),([1,2,4],2)]:
            with self.assertRaises(ValueError):
                ar.fit(Signal(x),order,method='burg')
        prepared = ar.prepare(Signal([0.,2.,3.,1.,5.,2.]))
        with self.assertRaises(ValueError):
            ar.fit_prepared(prepared,1,'burg',hold_back=2)

    def test_partial_autocorrelation_matches_direct_toeplitz_by_order(self):
        from signallab_pc.random_models import analyze,model_pacf
        from signallab_pc.time_series_identification import partial_autocorrelation
        phi,theta = .6,-.3
        gamma = [1+(phi+theta)**2/(1-phi**2)] + [
            (phi+theta)*phi**(k-1) + (phi+theta)**2*phi**k/(1-phi**2) for k in range(1,9)]
        expected=[1.]
        for order in range(1,len(gamma)):
            toeplitz=np.asarray([[gamma[abs(i-j)] for j in range(order)] for i in range(order)])
            expected.append(np.linalg.solve(toeplitz,gamma[1:order+1])[-1])
        assert_allclose(partial_autocorrelation(gamma),expected,atol=2e-12)
        assert_allclose(model_pacf(analyze([1,theta],[1,-phi],max_lag=8,points=5)).values,expected,atol=2e-12)
        assert_allclose(partial_autocorrelation(gamma,max_lag=0),[1.])
        for covariance in ([0,0],[1,2],[1,1],[1,-1j],[] , [1,np.inf]):
            with self.assertRaises(ValueError):
                partial_autocorrelation(covariance)

    def test_ols_ar1_against_scalar_regression_and_gaussian_scores(self):
        x=np.array([2.,-1,4,1,3,2,6,-2,1,5]);source=Signal(x);row=ar.fit(source,1)
        previous=x[:-1];target=x[1:];phi=float(sum((previous-previous.mean())*(target-target.mean()))/sum((previous-previous.mean())**2));c=float(target.mean()-phi*previous.mean());errors=target-c-phi*previous
        assert_allclose(row['phi'],[phi],atol=1e-14);self.assertAlmostEqual(row['intercept'],c)
        mse=float(np.mean(errors**2));self.assertAlmostEqual(row['residual_mse']['value'],mse)
        deviance=len(errors)*(math.log(math.tau)+1+math.log(mse));self.assertAlmostEqual(row['aic'],deviance+6);self.assertAlmostEqual(row['bic'],deviance+3*math.log(len(errors)));self.assertAlmostEqual(row['aicc'],row['aic']+24/(len(errors)-4))

    def test_reserved_values_do_not_change_coefficients_but_do_change_validation(self):
        x=np.random.default_rng(12).normal(size=80);first=ar.fit(Signal(x),2,validation=12)
        x[-12:]+=100;second=ar.fit(Signal(x),2,validation=12)
        self.assertEqual(first['a'],second['a']);self.assertEqual(first['intercept'],second['intercept']);self.assertGreater(second['validation_mse']['value'],first['validation_mse']['value']*100)

    def test_order_comparison_uses_same_observations_and_keeps_failed_rows(self):
        source=Signal(np.random.default_rng(3).normal(size=120));result=ar.compare(source,5,validation=20)
        self.assertEqual({r['fit_start'] for r in result['rows']},{5});self.assertEqual({r['nfit'] for r in result['rows']},{95});self.assertEqual(result['selected'],min(range(6),key=lambda i:result['rows'][i]['bic']))
        flat=ar.compare(Signal(np.ones(50)),3);self.assertIsNone(flat['selected']);self.assertFalse(flat['rows'][0]['error']);self.assertTrue(all(r['error'] for r in flat['rows'][1:]));self.assertTrue(flat['rows'][0]['near_exact'])

    def test_ar_zero_and_small_sample_criteria_have_explicit_domains(self):
        source=Signal([0,1,-1]);row=ar.fit(source,0);self.assertEqual(row['a'],[1]);self.assertAlmostEqual(row['intercept'],0);self.assertIsNone(row['aicc']);self.assertIsNotNone(row['bic'])
        with self.assertRaises(ValueError):ar.compare(source,1)
        with self.assertRaises(ValueError):ar.compare(Signal(np.arange(30)),2,criterion='validation')
        with self.assertRaises(ValueError):ar.fit(source,1.5)
        with self.assertRaises(ValueError):ar.fit(source,10**1000)
        with self.assertRaises(ValueError):ar.fit(Signal([1,2j,3,4]),0)

    def test_yule_walker_matches_direct_toeplitz_without_holdout_leakage(self):
        from scipy.linalg import toeplitz
        x=signal.lfilter([1],[1,-.6,.2],np.random.default_rng(6).normal(size=100));row=ar.fit(Signal(x),2,method='yw',validation=20)
        centered=x[:80]-np.mean(x[:80]);cov=np.array([np.dot(centered[k:],centered[:80-k])/80 for k in range(3)]);expected=np.linalg.solve(toeplitz(cov[:2]),cov[1:])
        assert_allclose(row['phi'],expected,atol=1e-13);self.assertAlmostEqual(row['innovation_variance']['value'],cov[0]-expected@cov[1:]);self.assertIsNone(row['aic'])

    def test_residual_diagnostic_matches_direct_lag_sums_and_q(self):
        source=Signal(np.random.default_rng(11).normal(size=130),-7,metadata={'sample_rate_hz':20.,'time_start_s':3.});row=ar.fit(source,2,validation=20);data=ar.diagnostics(source,row,6)
        residual=data['signals'][1].values.real[:row['nfit']].copy();residual-=residual.mean();n=len(residual);rho=np.array([np.dot(residual[k:],residual[:n-k])/np.dot(residual,residual) for k in range(7)])
        q=n*(n+2)*sum(rho[1:]**2/(n-np.arange(1,7)))
        assert_allclose([r['correlation'] for r in data['rows']],rho[1:],atol=1e-13);self.assertAlmostEqual(data['rows'][-1]['Q'],q);self.assertAlmostEqual(data['rows'][-1]['p_value'],stats.chi2.sf(q,4));self.assertIsNone(data['rows'][1]['p_value']);self.assertAlmostEqual(data['signals'][0].metadata['time_start_s'],3.1)
        partial=next(value for value in data['signals'] if value.metadata['operation']=='ar_residual_pacf')
        self.assertAlmostEqual(partial.values[1].real,rho[1],delta=2e-12)
        self.assertEqual(partial.metadata['sample_rate_hz'],20.)

    def test_recursive_forecast_and_intervals_against_closed_ar1(self):
        from signallab_pc.spectral_measurements import quantity
        source=Signal([0,1,-1,2,-2,10],5,metadata={'sample_rate_hz':10.,'time_start_s':2.});row=ar.fit(source,0)
        row.update(order=1,phi=[.5],a=[1,-.5],center_scaled=0.,offset_scaled=0.,innovation_variance=quantity(math.log(2)),near_exact=False)
        result=ar.forecast(source,row,4);expected=10*.5**np.arange(1,5);width=stats.norm.isf(.025)*np.sqrt(2*np.cumsum(.25**np.arange(4)))
        assert_allclose(result['signals'][0].values,expected);assert_allclose(result['signals'][1].values,expected-width);assert_allclose(result['signals'][2].values,expected+width);self.assertEqual(result['signals'][0].origin,11);self.assertAlmostEqual(result['signals'][0].metadata['time_start_s'],2.6)

    def test_tiny_scale_is_not_silently_converted_to_zero_noise(self):
        source=Signal(1e-250*np.random.default_rng(19).normal(size=40));row=ar.fit(source,0)
        self.assertIsNone(row['residual_mse']['value']);self.assertIsNotNone(row['residual_mse']['log_value']);self.assertTrue(math.isfinite(row['aic']));result=ar.forecast(source,row,3);self.assertEqual(len(result['signals']),3);self.assertTrue(np.all(result['signals'][2].values.real>result['signals'][0].values.real))

    def test_nonstationary_or_degenerate_fit_is_not_misrepresented_as_stationary(self):
        source=Signal(1.2**np.arange(30));row=ar.fit(source,1);self.assertFalse(row['stationary']);self.assertTrue(row['near_exact']);self.assertIn('no es estable',ar.report(row))
        self.assertIsNone(row['aic']);self.assertEqual(len(ar.forecast(source,row,3)['signals']),1)

    def test_extreme_reserved_scale_cannot_erase_training_fit(self):
        training=1e-250*np.random.default_rng(2).normal(size=40);source=Signal(np.r_[training,1e250,1e250]);row=ar.fit(source,1,validation=2);reference=ar.fit(Signal(training),1)
        self.assertEqual(row['a'],reference['a']);self.assertIsNone(row['validation_mse']);self.assertIsNotNone(row['validation_notice']);json.dumps(row,allow_nan=False)
        diagnostic=ar.diagnostics(source,row,5);self.assertEqual(len(diagnostic['signals'][0].values),39);self.assertEqual(len(diagnostic['rows']),5)


    def test_fitting_rejects_ambiguous_training_and_order_requests(self):
        source=Signal([0,3,1,5,2,3,6,4])
        for invalid in (Signal([1.,2j,5.]),Signal([1.,2.,5.],domain='continuous')):
            with self.assertRaisesRegex(ValueError,'discretas reales'):
                ar.fit(invalid,0)
        for method,hold_back,message in (('yw',3,'Yule'),('burg',3,'Burg'),('otra',None,'Método')):
            with self.subTest(method=method),self.assertRaisesRegex(ValueError,message):
                ar.fit(source,1,method=method,hold_back=hold_back)
        for options,message in (({'order':True},'entero'),({'order':0,'validation':7},'reserva'),
                                ({'order':4},'más filas'),({'order':1,'hold_back':0},'más filas')):
            with self.subTest(options=options),self.assertRaisesRegex(ValueError,message):
                ar.fit(source,**options)
        for method,message in (('ols','dependientes'),('yw','constante')):
            with self.assertRaisesRegex(ValueError,message):
                ar.fit(Signal(np.ones(12)),1,method=method)

    def test_order_comparison_rejects_incommensurate_scores_and_reports_failed_candidates(self):
        source=Signal([0,3,1,5,2,3,6,4])
        for options,message in (({'maximum':0,'minimum':1},'mínimo'),({'maximum':4},'entrenamiento'),
                                ({'maximum':1,'criterion':'rms'},'Criterio'),
                                ({'maximum':1,'criterion':'validation'},'Reservá')):
            with self.subTest(options=options),self.assertRaisesRegex(ValueError,message):
                ar.compare(source,**options)
        result=ar.compare(Signal(np.ones(12)),2)
        self.assertIsNone(result['selected'])
        self.assertTrue(result['rows'][0]['near_exact'])
        self.assertTrue(all('dependientes' in row['error'] for row in result['rows'][1:]))

    def test_forecast_rejects_unrepresentable_amplitude_and_keeps_narrow_interval_explanation(self):
        source=Signal([1e307,2e307,4e307,8e307])
        adjusted=ar.fit(source,1)
        self.assertAlmostEqual(ar.forecast(source,adjusted,1)['signals'][0].values[0].real/1e308,1.6)
        with self.assertRaisesRegex(ValueError,'amplitud predicha'):
            ar.forecast(source,adjusted,2)
        source=Signal([2,5,1,3,7,2,3,5])
        adjusted=ar.fit(source,0)
        with self.assertRaisesRegex(ValueError,'cobertura'):
            ar.forecast(source,adjusted,1,coverage=100)
        narrow=ar.forecast(source,adjusted,1,coverage=1e-300)
        self.assertEqual(len(narrow['signals']),1)
        self.assertIn('intervalo fiable',narrow['report'])


class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        from test_workflow_contracts import Host
        from signallab_pc.ar_estimation_panel import ARFitPanel
        self.host=Host();self.panel=ARFitPanel(self.host);self.errors=[];self.warning=patch('PySide6.QtWidgets.QMessageBox.warning',side_effect=lambda *a:self.errors.append(str(a[2])));self.warning.start()
        self.panel.source.set_source(Signal(np.random.default_rng(30).normal(size=120),metadata={'sample_rate_hz':100.,'time_start_s':2.}))
    def tearDown(self):
        self.warning.stop();self.panel.close();self.panel.deleteLater();self.host.bar.deleteLater();self.app.processEvents()
    def test_arma_model_has_independent_innovation_and_validation_statistics(self):
        panel = self.panel
        panel.family.setCurrentIndex(panel.family.findData('arma'))
        panel.order.setText('0')
        panel.ma_order.setText('0')
        panel.reserve.setText('2')
        panel.lag.setText('3')
        panel.horizon.setText('4')
        panel.points.setText('17')
        panel.count.setText('16')
        panel.generate.setChecked(True)
        series = np.array([3, 4, 2, 5, 6, 3, 8, 9, 7, 8, 7, 4, 20, 30])
        panel.source.set_source(Signal(series, origin=-4, metadata={'sample_rate_hz': 8}))
        panel.calculate()
        self.assertFalse(self.errors)
        fit = panel.result['fit']
        self.assertAlmostEqual(fit['mean_differenced'], series[:-2].mean())
        self.assertAlmostEqual(fit['innovation_variance']['value'], series[:-2].var())
        self.assertIn('BIC', panel.report.toPlainText())
        self.assertTrue(panel.diagnostic_rows.rows)
        outputs = panel.result['signals']
        prediction = next(s for s in outputs if s.metadata.get('operation') == 'arma_forecast')
        assert_allclose(prediction.values, np.full(4, series[:-2].mean()))
        generated = next(s for s in outputs if s.metadata.get('operation') == 'stationary_arma_realization')
        self.assertEqual(generated.metadata['sample_rate_hz'], 8)
        self.assertEqual(len(generated.values), 16)
        panel.generate.setChecked(False)
        panel.horizon.setText('0')
        panel.points.setText('2')
        panel.lag.setText('-1')
        panel.calculate()
        self.assertFalse(self.errors)
        self.assertFalse(panel.result['signals'])
        self.assertFalse(panel.diagnostic_rows.rows)
        self.assertIn('Puntos de la PSD', panel.report.toPlainText())
        self.assertIn('Retardos', panel.report.toPlainText())
        self.assertEqual(panel.result['fit']['mean_differenced'], fit['mean_differenced'])

    def test_burg_fit_through_existing_workflow(self):
        self.panel.method.setCurrentIndex(self.panel.method.findData('burg'))
        self.panel.calculate()
        self.assertFalse(self.errors)
        self.assertEqual(self.panel.result['fit']['method'],'burg')
        self.assertIn('coeficientes de reflexión',self.panel.report.toPlainText())
    def test_theoretical_partial_curve_uses_existing_model_results(self):
        from signallab_pc.random_model_panel import RandomModelPanel
        view=RandomModelPanel(self.host,'model')
        try:
            view.generate.setChecked(False)
            view.partial.setChecked(True)
            view.lag.setText('5')
            view.calculate()
            self.assertFalse(self.errors)
            curve=next(value for value in view.signals if value.metadata['operation']=='model_pacf')
            assert_allclose(curve.values,[1,.8,0,0,0,0],atol=2e-12)
        finally:
            view.close()
            view.deleteLater()
    def test_manual_model_state_and_warmup_are_visible_and_published(self):
        from signallab_pc.random_model_panel import RandomModelPanel
        view=RandomModelPanel(self.host,'model')
        try:
            view.a.setText('1, -0.5')
            view.std.setText('0')
            view.count.setText('3')
            view.origin.setText('-4')
            view.initialization.setCurrentIndex(view.initialization.findData('manual'))
            view.initial_state.setText('2^3')
            view.warm_up.setText('2')
            view.calculate()
            self.assertFalse(self.errors)
            curve=self.host.project.get(view.records[0])
            assert_allclose(curve.values,[2.,1.,.5])
            self.assertEqual(curve.origin,-4)
            self.assertEqual(curve.metadata['warm_up_samples'],2)
            self.assertIn('Estado manual de x−media',view.report.toPlainText())
            self.assertIn('Muestras descartadas',view.report.toPlainText())
        finally:
            view.close()
            view.deleteLater()
    def test_model_sensitivity_publishes_each_psd_and_overlays_valid_variants(self):
        from signallab_pc.random_model_panel import RandomModelPanel
        view=RandomModelPanel(self.host,'model')
        try:
            view.generate.setChecked(False)
            view.sensitivity.setCurrentIndex(view.sensitivity.findData('a'))
            view.sensitivity_values.setText('-1/4, -1, -3/4')
            view.calculate()
            self.assertFalse(self.errors)
            self.assertIn('polos dentro del círculo unidad',view.report.toPlainText())
            self.assertEqual(len(view.comparison),3)
            view.tabs.setCurrentIndex(1)
            view.selector.setCurrentIndex(view.selector.count()-1)
            values=tuple(self.host.project.get(key) for key in view.output.result_ids)
            self.assertEqual([value.metadata.get('sensitivity_value') for value in values],[None,-.25,-.75])
            self.assertTrue(all(value.units=='rad/muestra' for value in values))
        finally:
            view.close()
            view.deleteLater()
    def test_comparison_selection_cas_payload_and_edited_form_snapshot(self):
        from signallab_pc.cas_transfer import payload
        from signallab_pc.cas_import import import_result
        self.panel.mode.setCurrentIndex(1);self.panel.maximum.setText('4');self.panel.reserve.setText('20');self.panel.calculate();self.assertFalse(self.errors)
        self.assertEqual(len(self.panel.order_rows.rows),5);self.assertIsNotNone(self.panel.result);self.assertEqual(self.panel.curves[0][0].name,'x');self.assertEqual(len(self.panel.keys[0]),2)
        record=self.host.project.get(self.panel.view.result_ids[0]);converted=payload(record,self.host);self.assertTrue(import_result(dict(payload=converted,cell=1))['encoded_value'])
        self.panel.source.expression.setText('123');self.panel.horizon.setText('99');self.panel.choose_order(3);self.assertFalse(self.errors);self.assertEqual(self.panel.result['fit']['order'],3)
        forecast=next(s for s in self.panel.result['signals'] if s.metadata.get('operation')=='ar_forecast');self.assertEqual(len(forecast.values),16);self.assertIn('anterior',self.panel.state.text())
    def test_optional_plot_and_forecast_inputs_do_not_erase_primary_fit(self):
        self.panel.method.setCurrentIndex(1);self.panel.points.setText('mal');self.panel.horizon.setText('mal');self.panel.lag.setText('mal');self.panel.calculate()
        self.assertFalse(self.errors);self.assertIsNotNone(self.panel.result['system']);self.assertEqual(self.panel.result['signals'],[]);self.assertIn('conserva',self.panel.result['report'])
    def test_failed_order_clears_previous_actions_and_csv_has_interpretation(self):
        self.panel.source.set_source(Signal(np.ones(50)));self.panel.mode.setCurrentIndex(1);self.panel.maximum.setText('3');self.panel.calculate();self.assertFalse(self.errors);self.assertIsNone(self.panel.result)
        self.panel.choose_order(0);self.assertIsNotNone(self.panel.actions.system);self.panel.choose_order(1);self.assertIsNone(self.panel.actions.system);self.assertIsNone(self.panel.output.result)
        self.assertFalse(self.panel.tabs.isHidden());self.panel.choose_order(0);self.assertIsNotNone(self.panel.actions.system)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'orders.csv'
            with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName',return_value=(str(path),'CSV')):self.panel.export('orders')
            with path.open(encoding='utf-8') as stream:meta=json.loads(stream.readline()[2:]);rows=list(csv.DictReader(stream))
            self.assertIn('mismas respuestas',meta['scope']);self.assertEqual(len(rows),4);self.assertTrue(rows[1]['error'])

    def test_stationary_generation_is_preserved_and_reproducible(self):
        self.panel.order.setText('0');self.panel.generate.setChecked(True);self.panel.count.setText('12');self.panel.calculate();self.assertFalse(self.errors)
        first=next(s for s in self.panel.result['signals'] if s.metadata.get('operation')=='stationary_arma_realization');self.assertEqual(first.metadata['sample_rate_hz'],100)
        self.panel.calculate();self.assertFalse(self.errors);second=next(s for s in self.panel.result['signals'] if s.metadata.get('operation')=='stationary_arma_realization');assert_allclose(first.values,second.values)


if __name__=='__main__':unittest.main()
