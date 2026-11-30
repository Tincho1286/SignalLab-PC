"""Run the library's guided examples through the same desktop forms as user data."""

import numpy as np
from numpy.testing import assert_allclose
from PySide6.QtWidgets import QMessageBox

from signallab_pc.library_catalog import guided_example_records
from signallab_pc.rf_storage import load_network
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class GuidedExampleTests(DesktopSessionFixture):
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
        }
        examples = guided_example_records()
        self.assertEqual(set(expected), {example['id'] for example in examples})
        window = self.window()
        for example in examples:
            with self.subTest(example=example['id']):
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
                window.calculate_active()
                self.wait_for_calculation(window)
                records = [record for record in window.project.headers() if record['id'] not in original]
                self.assertTrue(records)
                expected[example['id']](window.pages[route].panel, window.project, records)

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
        assert_allclose(project.get(panel._ids['outputs']['codes']).values,[0,1,2,3])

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
