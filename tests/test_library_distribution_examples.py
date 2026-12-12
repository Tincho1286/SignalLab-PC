"""Validate the examples launched by the probability and noise guides."""

from math import e, exp, pi, sqrt
import unittest

import numpy as np

from signallab_pc.library_actions import apply_example
from signallab_pc.library_catalog import guided_example_records
from signallab_pc.operation_guides import operation_guides, panel_guide
from test_desktop_session import DesktopSessionFixture


ROUTE = ('random', 'generate')


class DistributionExamples(DesktopSessionFixture):
    def setUp(self):
        super().setUp()
        self.examples = {
            row['id'].removeprefix('modelo-'):row for row in guided_example_records()
            if row['id'].startswith('modelo-') and tuple(row['tool']) == ROUTE
        }
        self.example_window = self.window()

    def calculate(self, identifier):
        window = self.example_window
        apply_example(window, self.examples[identifier])
        panel = window.pages[window.current_operation].panel
        self.assertEqual(panel_guide(ROUTE, panel).key, identifier)
        window.calculate_active()
        self.wait_for_calculation(window)
        report = dict(line.split(': ', 1) for line in panel.report.toPlainText().split('\n\n') if ': ' in line)
        return panel, report

    def test_scalar_distribution_examples(self):
        population = {
            'bernoulli': (1/4, 3/16), 'binomial': (1, 3/4), 'negative-binomial': (2, 4),
            'poisson': (3, 3), 'geometric': (4, 12), 'hypergeometric': (.8, 32/75),
            'discrete-uniform': (0, 2), 'categorical': (1, .5), 'uniform': (1, 4), 'gaussian': (-1, 4),
            'exponential': (2, 4), 'gamma': (6, 12), 'beta': (.4, .04), 'rayleigh': (sqrt(2*pi), 8-2*pi),
            'rician': (sqrt(pi/2), 2-pi/2), 'nakagami': (sqrt(pi)/2, 1-pi/4), 'weibull': (2, 4),
            'lognormal': (sqrt(e), e*(e-1)), 'chi-square': (4, 8), 'student-t': (0, 2),
            'f': (1.5, 4.5), 'laplace': (2, 18),
        }
        for family,(mean,variance) in population.items():
            with self.subTest(family=family):
                _,report = self.calculate(family+'-poblacion')
                self.assertAlmostEqual(float(report['Media']),mean,places=10)
                self.assertAlmostEqual(float(report['Varianza']),variance,places=10)
        _,report = self.calculate('cauchy-poblacion')
        self.assertEqual(report['Media'], 'Indefinido')
        self.assertEqual(report['Varianza'], 'Indefinido')

        for operation, expected in {'masa-densidad':.5, 'cdf':.75, 'ccdf':.25, 'cuantil':1.,
                                    'intervalo':.75,'momento':1.5}.items():
            with self.subTest(operation=operation):
                _,report = self.calculate(operation)
                self.assertAlmostEqual(float(report['Valor']),expected)

        panel,_ = self.calculate('realizacion')
        self.assertEqual(len(panel._samples),2)
        for record in panel._samples:
            np.testing.assert_array_equal(record.values,np.ones(8))
            np.testing.assert_array_equal(record.axis,np.arange(-3,5))
            self.assertEqual(record.metadata['sample_rate_hz'],8.)
        self.warning.assert_not_called()

    def test_process_examples_match_their_model_and_clock(self):
        processes = {
            'random-walk': ([2,2.5,3,3.5], None, [2,4], [3,4], [2,4], 2),
            'wiener': ([2,2.5,3,3.5], 4., [2,4], [3,4], [.5,1], .5),
            'poisson-process': ([3]*4, 4., [2,4], [5,7], [2,4], 2),
            'ornstein-uhlenbeck': (1+2*np.exp(-np.arange(4)/4), 4., [0,2], [1,1], [1,1], exp(-1)),
            'telegraph': ([-1]*4, 4., [0,2], [.5,.5], [2.25,2.25], 2.25*exp(-1)),
            'markov': ([0,1,0,1], None, [0,2], [.5,.5], [.25,.25], 1/16),
        }
        for family,(samples,rate,offsets,means,variances,covariance) in processes.items():
            with self.subTest(family=family):
                panel,_ = self.calculate(family+'-trayectoria')
                record, = panel._samples
                np.testing.assert_allclose(record.values, samples)
                np.testing.assert_array_equal(record.axis, np.arange(4))
                self.assertEqual(record.metadata.get('sample_rate_hz'),rate)

                _,report = self.calculate(family+'-momentos')
                for offset,mean,variance in zip(offsets,means,variances,strict=True):
                    self.assertAlmostEqual(float(report[f'Media en {offset}']), mean)
                    self.assertAlmostEqual(float(report[f'Varianza en {offset}']), variance)
                self.assertAlmostEqual(float(report['Covarianza entre ambas posiciones']), covariance)
        self.warning.assert_not_called()

    def test_noise_examples_preserve_psd_and_variance(self):
        axis = np.arange(-4,4)
        pink = np.array([0,1/3,1/2,1,0,1,1/2,1/3])
        noise = {
            'white-noise': (2, np.full(8,2/8)),
            'colored-noise': (4, 4*pink/sum(pink)),
            'impulsive-noise': (3, np.full(8,3/8)),
            'specified-noise': (2, np.full(8,.25)),
            'fir-noise': (.5, (1+np.cos(2*pi*axis/8))/16),
        }
        for family,(variance,density) in noise.items():
            with self.subTest(family=family):
                panel,_ = self.calculate(family+'-realizar')
                record, = panel._samples
                self.assertEqual(record.metadata.get('sample_rate_hz'),8.)
                self.assertAlmostEqual(record.metadata['theoretical_variance'],variance)
                self.assertEqual(len(record.values),8)
                self.assertTrue(np.all(np.isfinite(record.values)))

                panel,_ = self.calculate(family+'-psd')
                result = panel.output.result
                self.assertEqual(result.units,'Hz')
                self.assertEqual(result.metadata['sidedness'],'two-sided')
                np.testing.assert_array_equal(result.axis,axis)
                np.testing.assert_allclose(result.values,density,atol=1e-14)
                self.assertAlmostEqual(float(np.sum(result.values.real)*result.step),variance)
        self.warning.assert_not_called()

    def test_joint_distribution_examples_keep_components_aligned(self):
        joint = {
            'normal-vector': (2, 'Densidad conjunta', 1/(4*pi), [0,1], [[1,0],[0,4]]),
            'complex-vector': (1, 'Densidad conjunta', 1/(2*pi), [0], [[2]]),
            'multinomial': (2, 'Masa conjunta', 3/8, [.5,1.5], [[.375,-.375],[-.375,.375]]),
        }
        for family,(channels,label,expected,mean,covariance) in joint.items():
            with self.subTest(family=family):
                panel,_ = self.calculate(family+'-realizar')
                self.assertEqual(len(panel._samples),channels)
                for signal in panel._samples:
                    np.testing.assert_array_equal(signal.axis,np.arange(6))
                    self.assertEqual(signal.metadata.get('sample_rate_hz'),8.)
                if family == 'multinomial':
                    np.testing.assert_array_equal(sum(record.values for record in panel._samples),np.full(6,2))
                _,report = self.calculate(family+'-poblacion')
                for name,values in (('Media',mean),('Covarianza',covariance)):
                    displayed = report[name].replace('[',' ').replace(']',' ').split()
                    np.testing.assert_allclose([complex(value.strip('()')) for value in displayed],np.ravel(values))
                _,report = self.calculate(family+'-punto')
                self.assertAlmostEqual(float(report[label]),expected)
        self.warning.assert_not_called()

    def test_documented_model_variants_have_loadable_cases(self):
        self.assertEqual(self.examples.keys(), {guide.key for guide in operation_guides()[ROUTE]})


if __name__ == '__main__':
    unittest.main()
