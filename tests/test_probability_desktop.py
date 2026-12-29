"""Exercise the original Workbench realization route with the expanded engine."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

import numpy as np

from signallab_pc.jobs import checkpoint
from signallab_pc.model import Signal
from signallab_pc.probability import Distribution, generate_realizations
from signallab_pc.session import load
from signallab_pc.session_fields import field_values
from signallab_pc.statistical_inference import fit_distribution, infer_record
from signallab_pc.stochastic_covariance import covariance_matrix, ensemble_moments, estimate_correlation
from signallab_pc.stochastic_noise import Noise, generate_noise, noise_spectrum
from signallab_pc.stochastic_processes import Process, generate_process, process_transition
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class ProbabilityWorkbenchTests(DesktopSessionFixture):
    def test_correlation_picker_filters_non_temporal_and_archived_inputs(self):
        from unittest.mock import patch
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QDialog, QListWidget

        window = self.window()
        route = ROUTES['random_correlation', 0]
        window.open_tool(route)
        panel = window.pages[route].panel
        keys = [window.publish(Signal([1, 2], name=f'Canal {n}')) for n in range(5)]
        for key in keys[-2:]:
            window.project.organize(key, archived=True)
        window.publish(Signal([1, 2], 0, .1, 's', domain='continuous'))
        panel.select_records([keys[-2]])

        def choose(dialog):
            items = dialog.findChild(QListWidget)
            available = [items.item(i).data(Qt.ItemDataRole.UserRole) for i in range(items.count())]
            self.assertEqual(available, keys[:4])
            self.assertTrue(items.item(3).isSelected())
            items.selectAll()
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Rejected):
            panel._select_records()
            self.assertEqual(panel._selection, (keys[-2],))
        with patch.object(QDialog, 'exec', choose):
            panel._select_records()
        self.assertEqual(panel._selection, tuple(keys[:4]))
        self.assertIn('4 registros', panel.selection.text())
        panel.select_records([])
        self.assertIn('Elegí', panel.selection.text())

    def open_generators(self):
        window = self.window()
        route = ROUTES['random', 'generate']
        window.open_tool(route)
        return window, window.pages[route].panel

    def test_poisson_replicas_share_python_results_and_preserve_session(self):
        window, panel = self.open_generators()
        self.assertEqual([panel.distribution.itemData(i) for i in range(3)],
                         ['gaussian', 'uniform', 'bernoulli'])
        panel.distribution.setCurrentIndex(panel.distribution.findData('poisson'))
        self.assertTrue(panel.replicas.isHidden())
        panel.advanced.setChecked(True)
        self.assertFalse(panel.replicas.isHidden())
        panel.fields['poisson.rate'].setText('3/2')
        panel.count.setText('24')
        panel.replicas.setText('2')
        panel.seed.setText('19')
        panel.origin.setText('-7')
        panel.sample_rate.setText('600')
        window.calculate_active()
        self.wait_for_calculation(window)
        expected = generate_realizations(Distribution('poisson', {'rate': 1.5}),
                                         24, 19, replicas=2, origin=-7, rate=600)
        outputs = {window.project.get(row['id']).metadata['substream'][0]: row
                   for row in window.project.headers() if row['operation'] == 'Generar realización'}
        self.assertEqual(len(outputs), 2)
        for index, signal in enumerate(expected):
            row = outputs[index]
            actual = window.project.get(row['id'])
            np.testing.assert_array_equal(actual.values, signal.values)
            self.assertEqual(actual.metadata, signal.metadata)
            self.assertEqual(actual.origin, -7)
            parent, = row['parents']
            self.assertEqual(window.project.get(parent)['parameters'], {'rate': 1.5})
        self.assertEqual(panel.sample_choice.count(), 2)
        panel.sample_choice.setCurrentIndex(1)
        self.assertIn('600', panel.report.toPlainText())
        self.assertEqual(field_values(panel, set())['fields.poisson.rate'], '3/2')

        with TemporaryDirectory() as folder:
            path = Path(folder) / 'probability.slproj'
            window.project.save(path)
            recovered, _ = load(path)
            np.testing.assert_array_equal(recovered.get(outputs[1]['id']).values, expected[1].values)

        panel.method.setCurrentIndex(panel.method.findData('cdf'))
        panel.argument.setText('1')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertIn('Probabilidad acumulada', panel.report.toPlainText())
        self.assertTrue(panel.replicas.isHidden())

    def test_distribution_dispatch_uses_correct_observation_and_probability_model(self):
        window,panel=self.open_generators()
        def choose(box,value):
            index=box.findData(value)
            self.assertGreaterEqual(index,0)
            box.setCurrentIndex(index)

        def calculate(method):
            choose(panel.method,method)
            panel._calculate_distribution()
            self.wait_for_calculation(window)
            return panel.report.toPlainText()

        choose(panel.distribution,'uniform')
        panel.mean.setText('0')
        panel.std.setText('1/sqrt(3)')
        panel.argument.setText('0')
        panel.upper.setText('1')
        self.assertIn('0.5',calculate('interval'))
        panel.order.setText('2')
        self.assertIn('0.33333',calculate('moment'))
        self.assertIn('0.5',calculate('cdf'))
        panel.std.setText('0')
        with self.assertRaisesRegex(ValueError,'positiva'):
            panel._calculate_distribution()
        choose(panel.distribution,'normal_vector')
        self.assertEqual(panel.method.currentData(),'generate')
        panel.observation.setText('0,0')
        self.assertIn('0.15915',calculate('density'))
        self.assertIn('Covarianza',calculate('population'))
        choose(panel.distribution,'multinomial')
        panel.fields['multinomial.trials'].setText('2')
        panel.fields['multinomial.probabilities'].setText('1/2,1/2')
        panel.observation.setText('1,1')
        self.assertIn('0.5',calculate('density'))
        for value in ('1.5,.5','1+i,1'):
            panel.observation.setText(value)
            with self.assertRaisesRegex(ValueError,'entero'):
                panel._calculate_distribution()
        panel.fields['multinomial.probabilities'].setText('1,i')
        with self.assertRaisesRegex(ValueError,'reales'):
            panel._calculate_distribution()

    def test_markov_initial_vector_and_invalid_complex_probabilities(self):
        window,panel=self.open_generators()
        panel.distribution.setCurrentIndex(panel.distribution.findData('markov'))
        panel.fields['markov.transition'].setText('0,1;1,0')
        panel.fields['markov.initial'].setText('1,0')
        panel.count.setText('6')
        panel._calculate_distribution()
        self.wait_for_calculation(window)
        row=next(row for row in window.project.headers() if row['kind']=='signal')
        np.testing.assert_array_equal(window.project.get(row['id']).values,[0,1,0,1,0,1])
        before=window.project.document()
        panel.fields['markov.initial'].setText('1,i')
        with self.assertRaisesRegex(ValueError,'iniciales'):
            panel._calculate_distribution()
        panel.fields['markov.initial'].setText('1,0')
        panel.fields['markov.transition'].setText('0,i;1,0')
        with self.assertRaisesRegex(ValueError,'transición'):
            panel._calculate_distribution()
        self.assertEqual(window.project.document(),before)

    def test_cancel_generated_batch_leaves_the_project_untouched(self):
        window, panel = self.open_generators()
        panel.distribution.setCurrentIndex(panel.distribution.findData('poisson'))
        before = window.project.headers()
        started = Event()

        def interrupted(*_, **__):
            started.set()
            deadline = monotonic() + 4
            while monotonic() < deadline:
                checkpoint()
                sleep(.005)
            raise AssertionError('El cálculo de prueba no recibió cancelación.')

        with patch('signallab_pc.random_panel.generate_realizations', interrupted):
            window.calculate_active()
            deadline = monotonic() + 4
            while not started.is_set() and monotonic() < deadline:
                self.app.processEvents()
                sleep(.005)
            self.assertTrue(started.is_set())
            window._cancel_operations()
            self.wait_for_calculation(window)

        self.assertEqual(window.project.headers(), before)
        self.assertEqual(panel.sample_choice.count(), 0)

    def test_descriptive_figures_follow_the_same_saved_calculation(self):
        window = self.window()
        route = ROUTES['random', 'statistics']
        source = Signal([1, 1, 2, 3, 100], name='Registro de prueba')
        origin = window.publish(source, operation='Entrada')
        window.send_signal(source, origin, route)
        panel = window.pages[route].panel
        panel.diagnostics.setChecked(True)
        panel.reference_normal.setChecked(True)
        window.calculate_active()
        self.wait_for_calculation(window)
        row = next(record for record in window.project.headers()
                   if record['operation'] == 'Estadísticas de registro')
        report = window.project.get(row['id'])['descriptive']
        self.assertEqual(report['boxplot']['outliers'], 1)
        self.assertIn('Mediana: 2', panel.report.toPlainText())
        for key in ('cdf','survival','boxplot','qq'):
            panel.plot_kind.setCurrentIndex(panel.plot_kind.findData(key))
            self.assertEqual(len(panel.figure.axes), 1)
        qq = panel.figure.axes[0].collections[0].get_offsets()
        self.assertEqual(len(qq), len(source.values))
        self.assertEqual(report['reference']['family'],'normal')

        panel.reference_family.setCurrentIndex(panel.reference_family.findData('poisson'))
        panel.fields['rate'].setText('2')
        self.assertFalse(panel.fields['rate'].isHidden())
        self.assertTrue(panel.reference_mean.isHidden())
        window.calculate_active()
        self.wait_for_calculation(window)
        rows=[row for row in window.project.headers() if row['operation']=='Estadísticas de registro']
        fitted=window.project.get(rows[-1]['id'])['descriptive']
        self.assertEqual(fitted['reference']['parameters'],{'rate':2.})
        self.assertAlmostEqual(fitted['empirical']['reference_cdf'][0]['value'],3*np.exp(-2))
        panel.plot_kind.setCurrentIndex(panel.plot_kind.findData('cdf'))
        reference=panel.figure.axes[0].lines[1]
        self.assertEqual(reference.get_label(),'Poisson de referencia')
        self.assertEqual(reference.get_linestyle(),'None')

    def test_two_sample_inference_and_fit_share_api_results(self):
        window = self.window()
        route = ROUTES['random', 'statistics']
        first, second = Signal([1,2,3], origin=-1), Signal([-1,0,1], origin=2)
        first_id, second_id = [window.publish(source, operation='Entrada') for source in (first,second)]
        window.send_signal(first, first_id, route)
        panel = window.pages[route].panel
        self.assertTrue(panel.second_source.isHidden())
        panel.analysis.setCurrentIndex(panel.analysis.findData('infer'))
        panel.inference_method.setCurrentIndex(panel.inference_method.findData('welch'))
        self.assertFalse(panel.second_source.isHidden())
        panel.second_source.set_source(window.project.get(second_id), second_id)
        panel.iid.setChecked(True)
        panel.null_value.setText('0')
        window.calculate_active()
        self.wait_for_calculation(window)
        row = window.project.headers()[-1]
        self.assertEqual(row['parents'], [first_id, second_id])
        self.assertEqual(window.project.get(row['id']), infer_record(first, 'welch', iid=True, null=0, second=second))
        self.assertIn('Intervalo bilateral', panel.report.toPlainText())
        self.assertFalse(panel.tabs.isTabEnabled(2))
        panel.analysis.setCurrentIndex(panel.analysis.findData('fit'))
        self.assertTrue(panel.second_source.isHidden())
        panel.fit_interval.setChecked(True)
        window.calculate_active()
        self.wait_for_calculation(window)
        row = window.project.headers()[-1]
        self.assertEqual(window.project.get(row['id']), fit_distribution(first, 'normal', level=.95, iid=True))
        self.assertEqual(row['parents'], [first_id])
        self.assertIn('Intervalos bilaterales', panel.report.toPlainText())
        panel.analysis.setCurrentIndex(panel.analysis.findData('describe'))
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertTrue(panel.tabs.isTabEnabled(2))
        self.assertEqual(panel.plot_kind.currentData(), 'histogram')

    def test_processes_extend_the_generator_and_expose_transition_theory(self):
        window, panel = self.open_generators()
        panel.distribution.setCurrentIndex(panel.distribution.findData('markov'))
        panel.count.setText('17')
        panel.advanced.setChecked(True)
        panel.replicas.setText('2')
        panel.seed.setText('23')
        panel.fields['markov.transition'].setText('0,1;1,0')
        panel.fields['markov.initial'].setText('1')
        window.calculate_active()
        self.wait_for_calculation(window)
        model = Process('markov', {'transition': [[0,1],[1,0]], 'initial': 1})
        headers = window.project.headers()
        parent = next(row for row in headers if row['operation'] == 'Modelo de proceso estocástico')
        samples = [row for row in headers if row['parents'] == [parent['id']]]
        self.assertEqual(len(samples), 2)
        for record, expected in zip(samples, generate_process(model,17,23,replicas=2), strict=True):
            np.testing.assert_array_equal(window.project.get(record['id']).values, expected.values)
        panel.method.setCurrentIndex(panel.method.findData('population'))
        panel.theory_second.setText('3')
        window.calculate_active()
        self.wait_for_calculation(window)
        row = window.project.headers()[-1]
        self.assertEqual(window.project.get(row['id'])['transition'], process_transition(model,3))
        self.assertIn('Matriz de transición', panel.report.toPlainText())

    def test_noise_modes_share_the_generator_and_offer_a_reusable_psd(self):
        window, panel = self.open_generators()
        panel.distribution.setCurrentIndex(panel.distribution.findData('colored_noise'))
        panel.count.setText('16')
        panel.sample_rate.setText('64')
        panel.fields['colored_noise.low_hz'].setText('4')
        panel.fields['colored_noise.high_hz'].setText('32')
        window.calculate_active()
        self.wait_for_calculation(window)
        model = Noise('colored_noise', dict(color='pink',variance=1,low_hz=4,high_hz=32,complex=False))
        samples = [row for row in window.project.headers() if row['operation'] == 'Generar realización']
        record = window.project.get(samples[-1]['id'])
        np.testing.assert_array_equal(record.values,generate_noise(model,16,12345,rate=64)[0].values)
        panel.method.setCurrentIndex(panel.method.findData('population'))
        window.calculate_active()
        self.wait_for_calculation(window)
        row = window.project.headers()[-1]
        self.assertEqual(row['operation'], 'PSD teórica de ruido')
        theory = window.project.get(row['id'])
        self.assertEqual(theory.data_kind, 'density')
        np.testing.assert_array_equal(theory.values, noise_spectrum(model,16,rate=64).values)
        self.assertIn('bilateral', panel.report.toPlainText())

    def test_correlation_tool_uses_the_same_covariance_and_ensemble_reports(self):
        window = self.window()
        route = ROUTES['random_correlation', 0]
        sources = [Signal([base, 2*base], name=f'Canal {base}') for base in (1, 2, 4)]
        keys = [window.publish(value, operation='Entrada de prueba') for value in sources]
        window.send_signal(sources[0], keys[0], route)
        panel = window.pages[route].panel
        before = window.project.headers()
        for form in (dict(mode='auto', records=[]), dict(mode='matrix', records=[]),
                     dict(mode='ensemble', records=[dict(values=[1], units='s', domain='continuous')])):
            with self.assertRaises(ValueError):
                panel.load_example_form(form)
        self.assertEqual(window.project.headers(), before)
        panel.lag.setText('1')
        panel.method.setCurrentIndex(panel.method.findData('direct'))
        window.calculate_active()
        self.wait_for_calculation(window)
        row = window.project.headers()[-1]
        np.testing.assert_array_equal(window.project.get(row['id']).values,
                                      estimate_correlation(sources[0], max_lag=1, method='direct').values)
        self.assertIn('Suma directa', panel.output.text.toPlainText())
        panel.mode.setCurrentIndex(panel.mode.findData('matrix'))
        panel.select_records(keys)
        window.calculate_active()
        self.wait_for_calculation(window)
        row = window.project.headers()[-1]
        self.assertEqual(row['parents'], keys)
        self.assertEqual(window.project.get(row['id']), covariance_matrix(sources))
        self.assertIn('Pseudocovarianza', panel.output.text.toPlainText())
        panel.mode.setCurrentIndex(panel.mode.findData('ensemble'))
        panel.independent.setChecked(True)
        window.calculate_active()
        self.wait_for_calculation(window)
        row = window.project.headers()[-1]
        self.assertEqual(window.project.get(row['id']), ensemble_moments(sources,0,1))
        self.assertIn('Varianza del incremento', panel.output.text.toPlainText())
