"""Independent finite sums and integrals for the numerical transform entry points."""
import math
import unittest

import numpy as np

from signallab_pc import fourier_numerical, transform_direct_numerical
from signallab_pc.model import Signal
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


def samples(result):
    return np.array([complex(*value) for value in result['samples']])


class NumericContourTests(unittest.TestCase):
    def test_large_integer_origins_retain_the_phase_on_the_unit_circle(self):
        for first in (2**53-1, -(2**53-1), 10**12+1):
            with self.subTest(first=first):
                request = dict(transform='z_finite', origin=first, samples=[[1, 0], [0, 2]],
                               grid=['-pi', 'pi', '5'], contour='1')
                result = transform_direct_numerical.calculate(request)
                expected = [1j**((-j*first) % 4) + 2j*1j**((-j*(first+1)) % 4)
                            for j in range(-2, 3)]
                np.testing.assert_allclose(samples(result), expected, atol=1e-14)
                self.assertIn(f'n={first} a {first+1}', result['scope'])

    def test_radial_factor_can_overflow_or_underflow_before_the_product(self):
        for index, value in ((-1100, 1e-300), (1200, 1e300), (-1024, 1e-300)):
            with self.subTest(index=index):
                request = dict(transform='z_finite', origin=index, samples=[[value, -value]],
                               grid=['-pi', 'pi', '5'], contour='2')
                expected = math.ldexp(value, -index)*(1-1j)
                np.testing.assert_allclose(samples(transform_direct_numerical.calculate(request)),
                                           np.full(5, expected), rtol=1e-14, atol=0)
        for index in (-1024, 1200):
            with self.assertRaisesRegex(ValueError, 'ponderación'):
                transform_direct_numerical.calculate(dict(transform='z_finite', origin=index,
                    samples=[[1, 0]], grid=['-pi', 'pi', '5'], contour='2'))

    def test_z_expression_on_a_nonunit_circle_and_zero_samples(self):
        request = dict(transform='z_expression', lower='-2', upper='2',
                       expression='n+i*n^2', grid=['-1', '1', '11'], contour='3/2')
        result = transform_direct_numerical.calculate(request)
        points = 1.5*np.exp(1j*np.linspace(-1, 1, 11))
        expected = sum((n+1j*n*n)*points**(-n) for n in range(-2, 3))
        np.testing.assert_allclose(samples(result), expected, atol=2e-14)
        zero = transform_direct_numerical.calculate(dict(request, lower='1000', upper='1002',
                                                          expression='0', contour='100'))
        np.testing.assert_array_equal(samples(zero), np.zeros(11))

    def test_invalid_contours_and_records_are_rejected_at_the_boundary(self):
        base = dict(transform='z_expression', lower='-1', upper='3', expression='n',
                    grid=['-pi', 'pi', '5'], contour='1')
        for changes, detail in [
            ({'contour': '0'}, 'radio'), ({'lower': '−oo'}, 'límites finitos'),
            ({'upper': '-2'}, 'ordenados'), ({'upper': str(2**53+1)}, 'representables'),
            ({'expression': 'a*n'}, 'parámetros'), ({'input_conditions': ['a>0']}, 'condiciones'),
            ({'transform': 'other'}, 'no admitida'), ({'origin': 2**53, 'samples': [[1, 0], [1, 0]]}, 'precisión'),
            ({'origin': '0.5', 'samples': [[1, 0]]}, 'entero'), ({'origin': 0, 'samples': []}, 'muestra'),
            ({'origin': 1, 'samples': [[1, float('inf')]]}, 'finita'),
        ]:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, detail):
                transform_direct_numerical.calculate(dict(base, **changes))

    def test_laplace_shifted_impulses_and_weighted_exponential(self):
        request = dict(transform='laplace', grid=['-1', '1', '5'], contour='2',
                       interpretation='unilateral', expression='exp(-t)+3*Dirac(t-1)+Dirac(t+1)')
        s = 2+1j*np.linspace(-1, 1, 5)
        expected = 1/(1+s)+3*np.exp(-s)
        result = transform_direct_numerical.calculate(request)
        np.testing.assert_allclose(samples(result), expected, atol=1e-9)
        with self.assertRaisesRegex(ValueError, 'tren de impulsos'):
            transform_direct_numerical.calculate(dict(request, expression='ImpulseTrain(t,2)'))


class NumericContourWorkspace(DesktopSessionFixture):
    def test_finite_z_inherits_record_clock_and_preserves_the_original_input(self):
        window = self.window()
        route = ROUTES['transform_lab', 'z']
        source = Signal([1, 0], -1100, metadata={'sample_rate_hz': 48000, 'time_start_s': .25,
                                                  'amplitude_units': 'mV'})
        original = window.publish(source, operation='Entrada')
        window.send_signal(source, original, route)
        panel = window.pages[route].panel
        panel.method.setCurrentText('Numérico')
        panel.direct_start.setText('-pi')
        panel.direct_stop.setText('pi')
        panel.direct_count.setText('5')
        panel.direct_contour.setText('1')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        key = panel.output.result_ids[0]
        signal = window.project.get(key)
        np.testing.assert_allclose(signal.values, np.ones(5), atol=1e-14)
        self.assertEqual(signal.metadata['input_origin'], -1100)
        self.assertEqual(signal.metadata['input_clock'], {'sample_rate_hz': 48000., 'time_start_s': .25})
        self.assertEqual(signal.metadata['amplitude_units'], 'mV')
        self.assertEqual(signal.metadata['input_length'], 2)
        self.assertEqual(window.project.dependencies()[key], (original,))
        self.assertEqual(window.project.get(original).metadata, source.metadata)


class NumericalFourierTests(unittest.TestCase):
    def test_inverse_dtft_distinguishes_a_centered_grid_from_its_nearest_float(self):
        import mpmath as mp
        from signallab_pc.inverse_dtft import inverse_dtft

        start = 2**52 - 11
        centered = -math.pi + math.pi/7
        for origin in (centered, math.nextafter(centered, math.inf)):
            with self.subTest(origin=origin), mp.workdps(75):
                spectrum = Signal([7, 0, 0, 0, 0, 0, 0], origin, math.tau/7,
                                  'rad/muestra', 'X', 'frequency')
                angle = -6*mp.pi/7 if origin == centered else mp.mpf(origin)
                expected = [complex(mp.exp(1j*angle*(start+k))) for k in range(3)]
                result = inverse_dtft(spectrum, start, 3)
                np.testing.assert_allclose(result.values, expected, atol=2e-14, rtol=0)

    def test_bilateral_finite_dtft_and_rejection_of_unassigned_or_unbounded_inputs(self):
        request = dict(transform='dtft_expression', expression='n^2+i*n', lower='-2',
                       upper='3', grid=['-pi', 'pi', '9'])
        omega = np.linspace(-math.pi, math.pi, 9)
        expected = sum((n*n+1j*n)*np.exp(-1j*n*omega) for n in range(-2, 4))
        np.testing.assert_allclose(samples(fourier_numerical.calculate(request)), expected, atol=1e-13)
        for changes, detail in [
            ({'lower': '-oo'}, 'finitos'), ({'upper': 'oo'}, 'finitos'),
            ({'lower': '4'}, 'ordenados'), ({'lower': '0.1'}, 'entero'),
            ({'expression': 'a*n'}, 'numérica'), ({'grid': ['i', '1', '9']}, 'real'),
            ({'input_conditions': ['n>=0']}, 'condiciones'),
        ]:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, detail):
                fourier_numerical.calculate(dict(request, **changes))

    def test_inverse_dtft_rejects_invalid_grid_and_respects_periodic_phase(self):
        request = dict(transform='inverse_dtft_expression', expression='exp(-2*i*w)',
                       grid=['-1', '5'], period_origin='pi/3')
        result = fourier_numerical.calculate(request)
        np.testing.assert_allclose(samples(result), [0, 0, 0, 1, 0], atol=2e-14)
        self.assertEqual((result['origin'], result['step']), (-1, 1))
        for changes, detail in [
            ({'grid': ['0', '0']}, 'muestra'), ({'grid': [str(2**53), '2']}, 'representables'),
            ({'period_origin': 'i'}, 'real'), ({'input_frequency_condition': 'w>pi'}, 'intervalo'),
        ]:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, detail):
                fourier_numerical.calculate(dict(request, **changes))

    def test_continuous_transform_retains_impulse_area_and_rejects_infinite_comb(self):
        request = dict(transform='ctft_expression', expression='2*Dirac(t-1)+exp(-abs(t))',
                       grid=['-2', '2', '5'])
        omega = np.arange(-2, 3)
        expected = 2*np.exp(-1j*omega) + 2/(1+omega**2)
        np.testing.assert_allclose(samples(fourier_numerical.calculate(request)), expected, atol=1e-9)
        with self.assertRaisesRegex(ValueError, 'tren infinito'):
            fourier_numerical.calculate(dict(request, expression='ImpulseTrain(t,2)'))

    def test_invalid_series_intervals_are_diagnosed_before_quadrature(self):
        request = dict(expression='1', start='0', period='1', harmonics='3')
        for changes, detail in [
            ({'period': '0'}, 'positivo'), ({'start': 'i'}, 'real'), ({'harmonics': '-1'}, 'no negativo'),
            ({'start': '10^20'}, 'extremos'), ({'expression': '1e400+Dirac(t)'}, 'rango'),
        ]:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, detail):
                fourier_numerical.series(dict(request, **changes))
