"""Exercise the actual library forms against independent numerical references."""

import numpy as np
from scipy import signal as scipy_signal

from signallab_pc.calculation_mode import METHOD_GUIDANCE
from signallab_pc.communications_storage import decode_symbols
from signallab_pc.guide_context import configured_guide, field_in_focus
from signallab_pc.library_actions import apply_example
from signallab_pc.library_catalog import guided_example_records, sections
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class LibraryReferenceExamples(DesktopSessionFixture):
    def setUp(self):
        super().setUp()
        self.examples = {row['id']: row for row in guided_example_records()}
        self.desktop = self.window()

    def calculate(self, identifier):
        example = self.examples[identifier]
        route = ROUTES[tuple(example['tool'])]
        before = {row['id'] for row in self.desktop.project.headers()}
        apply_example(self.desktop, example)
        page = self.desktop.pages[route]
        self.assertEqual(configured_guide(route, page).operation.key, example['guide'])
        self.assertEqual({row['id'] for row in self.desktop.project.headers()}, before)
        self.desktop.calculate_active()
        self.wait_for_calculation(self.desktop)
        self.warning.assert_not_called()
        published = {row['title']: self.desktop.project.get(row['id'])
                     for row in self.desktop.project.headers() if row['id'] not in before}
        self.assertTrue(published)
        return page.panel, published

    def test_every_tool_variant_links_to_an_example(self):
        for article in sections():
            links = article.get('examples_by_operation', {})
            missing = [guide.key for guide in article.get('operations', ()) if not links.get(guide.key)]
            self.assertFalse(missing, (article['title'], missing))

    def test_bands_and_laplace_reports_reproduce_the_analytic_integrals(self):
        panel, _ = self.calculate('referencia-bandas-energia')
        band, = panel.result['bands']
        self.assertAlmostEqual(band['measure']['value'], .5)
        self.assertAlmostEqual(band['fraction'], .5)
        self.assertAlmostEqual(panel.result['total']['value'], 1.)
        route = ROUTES['course_tools', 'band']
        page = self.desktop.pages[route]
        operation = configured_guide(route, page).operation
        field = panel.source.frequency_units
        self.assertEqual(field_in_focus(page, field, operation), operation.field_labels['source_frequency_units'])
        self.assertIn('Hz', field.toolTip())
        _, published = self.calculate('referencia-invertir-plano')
        inverse = published['Laplace inversa numérica']
        np.testing.assert_allclose(inverse.axis, [.5, 1., 1.5])
        np.testing.assert_allclose(inverse.values, np.exp(-inverse.axis), atol=1e-9)

    def test_numerical_transform_examples_explain_and_evaluate_the_requested_grid(self):
        for identifier, names, axis, values, units in (
            ('referencia-z-contorno-numerico',
             ('direct_contour', 'direct_start', 'direct_stop', 'direct_count'),
             [0., np.pi/2, np.pi], [2, 1-1j, 0], 'rad/muestra'),
            ('referencia-laplace-linea-numerica',
             ('direct_contour', 'direct_start', 'direct_stop', 'direct_count'),
             [-1., 0., 1.], [.4+.2j, .5, .4-.2j], 'rad/s'),
            ('referencia-laplace-izquierda-numerica',
             ('numeric_start', 'numeric_stop', 'numeric_count'),
             [-2., -1.5, -1.], -np.exp([-2., -1.5, -1.]), 's'),
            ('referencia-edo-trayectoria', ('final_time', 'points'),
             np.linspace(0, 2, 5), np.linspace(0, 2, 5)*np.exp(-np.linspace(0, 2, 5)), 's'),
        ):
            with self.subTest(example=identifier):
                panel, published = self.calculate(identifier)
                result, = (value for value in published.values()
                           if getattr(value, 'metadata', {}).get('calculation_status') == 'approximate')
                self.assertEqual(result.units, units)
                np.testing.assert_allclose(result.axis, axis)
                np.testing.assert_allclose(result.values, values, atol=1e-10, rtol=1e-6)

                route = ROUTES[tuple(self.examples[identifier]['tool'])]
                page = self.desktop.pages[route]
                guide = configured_guide(route, page).operation
                for name in ('method', *names):
                    field = getattr(panel, name)
                    self.assertEqual(field_in_focus(page, field, guide), guide.field_labels[name])
                    self.assertIn(guide.fields[name], field.toolTip())
                for _, explanation in METHOD_GUIDANCE:
                    self.assertIn(explanation, guide.fields['method'])

    def test_filter_examples_follow_the_specification_and_conventions(self):
        omega = np.r_[np.linspace(0, np.pi/4, 501), np.linspace(np.pi/2, np.pi, 501)]
        q = np.exp(-1j*omega)
        for identifier, count in {
            'fir-single': 1, 'fir-tolerances': 3, 'fir-length': 3, 'fir-methods': 3,
            'iir-butter': 1, 'iir-cheby1': 1, 'iir-cheby2': 1, 'iir-ellip': 1,
            'iir-bilinear': 1, 'iir-impulse': 1, 'iir-compare': 4,
        }.items():
            with self.subTest(example=identifier):
                panel, _ = self.calculate('referencia-'+identifier)
                systems = [system for system in panel.items if system.domain == 'digital']
                self.assertEqual(len(systems), count)
                for system in systems:
                    if identifier.startswith('fir-'):
                        np.testing.assert_allclose(system.b, system.b[::-1], rtol=1e-10, atol=1e-12)
                        if identifier in ('fir-length', 'fir-methods'):
                            self.assertEqual(len(system.b), 31)
                            continue
                    else:
                        self.assertLess(np.abs(np.roots(system.a)).max(), 1.)
                    if identifier == 'iir-impulse':
                        analog, = [system for system in panel.items if system.domain == 'analog']
                        _, expected = scipy_signal.impulse((analog.b, analog.a), T=np.arange(16)*.1)
                        source = np.r_[1., np.zeros(15)]
                        np.testing.assert_allclose(scipy_signal.lfilter(system.b, system.a, source),
                                                   .1*expected, rtol=1e-8, atol=1e-10)
                        continue
                    amplitude = np.abs(np.polynomial.polynomial.polyval(q, system.b)/
                                       np.polynomial.polynomial.polyval(q, system.a))
                    self.assertGreaterEqual(amplitude[:501].min(), .9-1e-7)
                    self.assertLessEqual(amplitude[:501].max(), 1.1+1e-7)
                    self.assertLessEqual(amplitude[501:].max(), .1+1e-7)

    def test_random_model_examples_reproduce_covariance_and_predictions(self):
        for kind, reference in enumerate(([4/3, 2/3], [2, 1], [1, 0])):
            with self.subTest(kind=kind):
                _, published = self.calculate(f'referencia-modelo-{kind}')
                covariance = published['Autocovarianza teórica']
                np.testing.assert_allclose(covariance.values[covariance.axis >= 0][:2], reference, atol=1e-12)
        for family in ('ar', 'ma', 'arma', 'arima'):
            with self.subTest(family=family):
                panel, published = self.calculate(f'referencia-ajuste-{family}')
                mean = 0. if family == 'arima' else 3.
                estimate = panel.comparison['rows'][0]
                self.assertAlmostEqual(estimate['innovation_variance']['value'], 1.)
                forecast = published['Predicción recursiva AR' if family == 'ar' else 'Pronóstico de niveles']
                np.testing.assert_allclose(forecast.values, [mean, mean], atol=1e-12)

    def test_communications_examples_preserve_clocks_and_known_outputs(self):
        expected = {
            'modulate-etiquetas': ('Símbolos I/Q', [1, -1, -1, 1], 4_000.),
            'pulse-pulso': ('Respuesta del pulso', [.5]*4, 16_000.),
            'carrier-portadora': ('Salida con cambio de frecuencia y fase', np.exp(1j*np.pi*np.arange(16)/4), 8_000.),
            'impairments-reloj': ('Salida con error de reloj', np.arange(8), 8_000.),
            'impairments-fase': ('Salida con ruido de fase', np.ones(16), 8_000.),
            'impairments-iq': ('Salida con desequilibrio I/Q', [1.5+2j,-.5+2j,-.5-2j,1.5-2j], 8_000.),
            'interference-interferente': ('Salida con interferencia', np.full(16,1.5), 8_000.),
            'propagation-gain': ('Salida de propagación', np.full(16,.1), 8_000.),
            'propagation-free-space': ('Salida de propagación', np.full(16,299_792_458/(4*np.pi*1e9)), 8_000.),
            'propagation-log-distance': ('Salida de propagación', np.full(16,.01), 8_000.),
            'channel-pipeline-etapas': ('Salida con cambio de frecuencia y fase', np.full(16,.1*np.exp(.5j)), 8_000.),
            **{'receive-'+mode: ('Símbolos recibidos I/Q', [1,-1,1,-1], 4_000.)
               for mode in ('ideal','assisted','estimated')},
        }
        for identifier, (title, reference, rate) in expected.items():
            with self.subTest(example=identifier):
                _, published = self.calculate('referencia-com-'+identifier)
                np.testing.assert_allclose(published[title].values, reference, atol=1e-12)
                self.assertEqual(published[title].metadata['sample_rate_hz'], rate)
                if identifier.startswith('receive-'):
                    self.assertEqual(published['Sincronización']['sample_offset'], 2)
        _, published = self.calculate('referencia-com-awgn-relacion')
        noise = published['I/Q con AWGN'].values-1
        self.assertLess(abs(np.mean(np.abs(noise)**2)-.01), .003)
        for mode in ('iid', 'clarke'):
            _, published = self.calculate('referencia-com-fading-'+mode)
            coefficients = published['Coeficientes de fading 1'].values
            np.testing.assert_allclose(published['Salida con fading'].values, coefficients)
            if mode == 'iid':
                self.assertLess(abs(np.mean(np.abs(coefficients)**2)-1), .2)
            else:
                np.testing.assert_array_equal(coefficients, np.full(256,coefficients[0]))
        _, published = self.calculate('referencia-com-decide-distancia')
        np.testing.assert_array_equal(decode_symbols(published['Etiquetas recibidas']).labels, [0,1,1,0])
