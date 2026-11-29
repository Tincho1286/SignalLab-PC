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
        }
        examples = guided_example_records()
        self.assertEqual(set(expected), {example['id'] for example in examples})
        window = self.window()
        for example in examples:
            with self.subTest(example=example['id']):
                original = {record['id'] for record in window.project.headers()}
                window.open_library_example(example)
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
