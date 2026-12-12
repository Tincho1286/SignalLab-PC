"""Independent numerical references for sampling and Fourier."""

from cmath import exp
from fractions import Fraction
import math
import unittest

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from signallab_pc import fourier, sampling
from signallab_pc.model import Signal
from signallab_pc.operations import dft


def sinc(value):
    return math.sin(math.pi * value) / (math.pi * value) if value else 1


class FiniteFourierFormulaReferences(unittest.TestCase):
    def test_long_dtft_source_keeps_all_terms_and_can_cross_editor_dialects(self):
        from signallab_pc.engine import evaluate_expression
        from signallab_pc.expression_dialects import to_numeric
        from signallab_pc.finite_formula import stored

        values=np.arange(1,513)/512+0.125j
        x=Signal(values,-23)
        y=fourier.dtft(x,-1,1,9)
        model=stored(y)
        self.assertEqual(model['terms'],512)
        expected=np.array([np.dot(values,np.exp(-1j*w*x.axis)) for w in y.axis])
        assert_allclose(evaluate_expression(to_numeric(model['source']),y.axis),expected,atol=1e-11)
        assert_allclose(y.values,expected,atol=1e-11)

    def test_synthesis_definitions_use_the_global_harmonics_and_period(self):
        from signallab_pc.engine import evaluate_expression
        from signallab_pc.finite_formula import stored

        cs=Signal([2j,1,-2j],-1,units='k',metadata={'operation':'continuous_fourier_series','period_s':2})
        continuous=fourier.synthesize_continuous(cs,-.5,1.5,9)
        expected=1+4*np.sin(np.pi*continuous.axis)
        assert_allclose(evaluate_expression(stored(continuous)['source'],continuous.axis),expected,atol=1e-12)
        assert_allclose(continuous.values,expected,atol=1e-12)
        wave=Signal([1,3,-2,4],-7)
        discrete=fourier.synthesize_discrete(fourier.discrete_series(wave))
        axis=np.arange(-7,1)
        assert_allclose(evaluate_expression(stored(discrete)['source'],axis),np.tile(wave.values,2),atol=1e-12)
        self.assertEqual(discrete.origin,wave.origin)


class SamplingReferences(unittest.TestCase):
    def test_alias_preserves_complex_samples_and_initial_phase(self):
        rate, start, frequency = 8, 1/32, 13
        signal = sampling.sample_expression('exp(26*pi*i*t)', start, rate, 9)
        alias = sampling.alias_frequency(frequency, rate)
        self.assertEqual(alias['signed_alias_hz'], -3)
        self.assertEqual(alias['real_sinusoid_alias_hz'], 3)
        self.assertFalse(alias['strict_nyquist'])
        expected = [exp(1j*math.tau*(frequency*start - 3*j/rate)) for j in range(9)]
        assert_allclose(signal.values, expected, rtol=0, atol=2e-14)
        self.assertEqual(signal.metadata['time_start_s'], start)
        self.assertEqual(signal.metadata['sample_rate_hz'], rate)

    def test_alias_is_half_open_at_nyquist(self):
        below, above = math.nextafter(4, 0), math.nextafter(4, math.inf)
        cases = ((-12, -4), (-4, -4), (4, -4), (12, -4), (below, below), (above, above-8))
        for frequency, wrapped in cases:
            with self.subTest(frequency=frequency):
                report = sampling.alias_frequency(frequency, 8)
                self.assertEqual(report['signed_alias_hz'], wrapped)
                self.assertEqual(report['at_nyquist'], abs(frequency) == 4)
                self.assertEqual(report['strict_nyquist'], abs(frequency) < 4)
        for multiples in (-3, -1, 1, 3):
            report = sampling.alias_angular_frequency(multiples * math.pi, 1)
            self.assertAlmostEqual(report['digital_alias_rad_sample'], -math.pi)
            self.assertTrue(report['alias_at_nyquist'])

    def test_interpolation_values_and_physical_clock_by_method(self):
        x = Signal([1+2j, -3j, 2], -3, metadata={'sample_rate_hz': 8, 'time_start_s': -.25})
        expected = {
            'expand': [1+2j, 0, -3j, 0, 2],
            'zoh': [1+2j, 1+2j, -3j, -3j, 2],
            'linear': [1+2j, .5-.5j, -3j, 1-1.5j, 2],
            'sinc': [sum(value*sinc(j/2-k) for k,value in enumerate(x.values))
                     for j in range(5)],
        }
        for method, values in expected.items():
            with self.subTest(method=method):
                y = sampling.resample(x, 2, method)
                assert_allclose(y.values, values, rtol=0, atol=2e-15)
                assert_array_equal(y.axis, [-6, -5, -4, -3, -2])
                self.assertEqual(y.metadata['sample_rate_hz'], 16)
                self.assertEqual(y.metadata['time_start_s'], -.25)
                if method != 'expand':
                    z = sampling.reconstruct(x, None, None, 2, method)
                    assert_allclose(z.values, values, rtol=0, atol=2e-15)
                    assert_array_equal(z.axis, [-.25, -.1875, -.125, -.0625, 0])
                    self.assertEqual(z.units, 's')

    def test_decimation_phase_sets_first_time_only_with_rate_known(self):
        values = [1, 2j, 4, -3, 8j, 5]
        for rate in (12, None):
            with self.subTest(rate=rate):
                clock = {'time_start_s': -.5}
                if rate is not None:
                    clock['sample_rate_hz'] = rate
                x = Signal(values, -7, metadata=clock)
                out = sampling.resample(x, 3, 'decimate', phase=2)
                assert_array_equal(out.values, [4, 5])
                assert_array_equal(out.axis, [0, 1])
                self.assertFalse(out.metadata['antialias_filter'])
                if rate is None:
                    self.assertNotIn('time_start_s', out.metadata)
                else:
                    self.assertEqual(out.metadata['sample_rate_hz'], 4)
                    self.assertAlmostEqual(out.metadata['time_start_s'], -1/3)

    def test_rational_conversion_matches_direct_centered_fir_sum(self):
        source = Signal([1+2j, 2, 3-1j, -2+1j], -4,
                        metadata={'sample_rate_hz': 12, 'time_start_s': -.125})
        # Beta zero is a rectangular Kaiser window. Reduced factors are 2/3.
        ideal = {n: sinc(n/3) for n in range(-6, 7)}
        gain = sum(ideal.values())
        taps = {n: 2 * value/gain for n,value in ideal.items()}
        for boundary in ('zero', 'line'):
            with self.subTest(boundary=boundary):
                def value(j):
                    if 0 <= j < len(source.values):
                        return source.values[j]
                    if boundary == 'line':
                        return source.values[0] + j*(source.values[-1]-source.values[0])/3
                    return 0
                expected = [sum(taps[3*m-2*j]*value(j) for j in range(-4, 8)
                                if 3*m-2*j in taps) for m in range(3)]
                signal, fir, reason = sampling.resample_rational(
                    source, 4, 6, half_width=2, beta=0, boundary=boundary, return_filter=True)
                assert_allclose(signal.values, expected, rtol=0, atol=2e-15)
                assert_allclose(fir.b, list(taps.values()), rtol=0, atol=2e-15)
                self.assertIsNone(reason)
                self.assertEqual(fir.sample_period_s, 1/24)
                self.assertEqual(signal.metadata['sample_rate_hz'], 8)
                self.assertEqual(signal.metadata['time_start_s'], -.125)

    def test_real_interpolation_filters_keep_independent_iq_components(self):
        samples = Signal([0, 1e290+1e-200j, 0], -7,
                         metadata={'sample_rate_hz': 8, 'time_start_s': -.125})
        interpolated = sampling.resample(samples, 2, 'sinc')
        expected = [sinc(j/2-1) for j in range(5)]
        assert_allclose(interpolated.values.real/1e290, expected, rtol=0, atol=2e-15)
        assert_allclose(interpolated.values.imag/1e-200, expected, rtol=0, atol=2e-15)
        self.assertEqual(interpolated.metadata['time_start_s'], -.125)
        assert_array_equal(interpolated.axis, [-14, -13, -12, -11, -10])

        converted, kernel, note = sampling.resample_rational(
            samples, 2, 1, half_width=2, beta=0, return_filter=True)
        # A shifted impulse produces the corresponding segment of the centered
        # FIR, whose rectangular-window coefficients are normalized sinc values.
        unscaled_taps = [sinc(n/2) for n in range(-4, 5)]
        gain = 2/sum(unscaled_taps)
        expected = [gain*sinc((j-2)/2) for j in range(6)]
        assert_allclose(converted.values.real/1e290, expected, rtol=0, atol=2e-15)
        assert_allclose(converted.values.imag/1e-200, expected, rtol=0, atol=2e-15)
        self.assertEqual(kernel.sample_period_s, 1/16)
        self.assertEqual(converted.metadata['sample_rate_hz'], 16)
        self.assertEqual(converted.metadata['time_start_s'], -.125)
        self.assertIsNone(note)

    def test_linear_subnormal_weights_round_after_summing_in_all_routes(self):
        from signallab_pc.reconstruction_studies import analyze, inspect

        unit = float(np.nextafter(0., 1.))
        samples = Signal([complex(3*unit, 7*unit), complex(7*unit, 3*unit)], -7,
                         metadata={'sample_rate_hz': 2, 'time_start_s': -.125})
        # Halfway, both components are exactly five of the smallest float64 unit.
        expected = complex(5*unit, 5*unit)
        record = analyze(samples, None, None, 2)
        self.assertEqual(sampling.resample(samples, 2, 'linear').values[1], expected)
        self.assertEqual(sampling.reconstruct(samples, None, None, 2, 'linear').values[1], expected)
        self.assertEqual(record['signals']['linear'].values[1], expected)
        detail = inspect(record, .125, 'linear')
        self.assertEqual(detail['value'], expected)
        self.assertIsNone(detail['contributions'])
        self.assertEqual([row['contribution'] for row in detail['rows']], [None, None])
        tie = analyze(Signal([6*unit, 3*unit]), 1, 0, 6)
        time = tie['signals']['linear'].axis[1]
        self.assertEqual(inspect(tie, time, 'linear')['stored'], 6*unit)
        self.assertEqual(inspect(tie, time, 'linear')['value'], 6*unit)

    def test_interpolation_reports_an_unrepresentable_scaling_within_one_component(self):
        samples = Signal([1e308, np.nextafter(0., 1.)])
        for calculate in (lambda: sampling.resample(samples, 2, 'sinc'),
                          lambda: sampling.resample_rational(samples, 2, 1, rate=8)):
            with self.assertRaisesRegex(FloatingPointError, 'perdería muestras'):
                calculate()

    def test_quantization_levels_residual_and_selected_snr(self):
        samples = [-3, -1.5, -1.25, 0, .25, 1.75, 2]
        for method, expected in (
                ('round', [-2, -1, -1, 0, 0, 1, 1]),
                ('floor', [-2, -2, -2, 0, 0, 1, 1])):
            with self.subTest(method=method):
                result = sampling.quantize(Signal(samples, -2), 2, -1.5, 1.5, method,
                                           align_zero=True, first=1, last=4)
                errors = [y-x for x,y in zip(samples, expected)]
                assert_array_equal(result.signal.values, expected)
                assert_array_equal(result.error.values, errors)
                self.assertEqual((result.levels, result.clipped_samples, result.selected_samples), (4, 3, 4))
                expected_snr = 10*math.log10(sum(x*x for x in samples[1:5])/sum(e*e for e in errors[1:5]))
                self.assertAlmostEqual(result.snr_db, expected_snr)

    def test_rounding_distinguishes_values_on_both_sides_of_a_midpoint(self):
        cases = ((2, 0., 3., 0., 1.), (2, -2., 1., -1., 0.),
                 (1, 1e-300, 1., 1e-300, 1.), (1, -1., 1e-300, -1., 1e-300),
                 (1, 8.5e307, 1.7e308, 8.5e307, 1.7e308))
        for bits, low, high, lower_level, upper_level in cases:
            with self.subTest(low=low, high=high):
                threshold = (Fraction(lower_level)+Fraction(upper_level))/2
                midpoint = float(threshold)
                samples = [math.nextafter(midpoint, -math.inf), midpoint, math.nextafter(midpoint, math.inf)]
                expected = [upper_level if Fraction(x)>=threshold else lower_level for x in samples]
                result = sampling.quantize(Signal(samples), bits, low, high)
                assert_array_equal(result.signal.values, expected)

    def test_large_range_quantization_keeps_intermediate_levels_representable(self):
        result = sampling.quantize(Signal([-1e308, -3e307, 0, 3e307, 1e308]), 2, -1e308, 1e308)
        assert_allclose(result.signal.values.real/1e308, [-1, -1/3, 1/3, 1/3, 1], atol=5e-16)
        self.assertTrue(math.isfinite(result.snr_db))

    def test_quantizer_report_keeps_distinct_effective_levels_in_a_narrow_range(self):
        from signallab_pc.result_summary import quantization_summary

        low=1.0
        high=1.0+2.0**-42
        result=sampling.quantize(Signal([low,high]),2,low,high)
        rows=dict(quantization_summary(result).sections[0].rows)
        self.assertEqual(tuple(map(float,rows['Rango efectivo'].split(' a '))),(low,high))
        self.assertEqual(float(rows['Paso Δ']),(high-low)/3)

    def test_signed_fixed_point_rounding_and_saturation_with_exact_errors(self):
        cases = (('0.375', 'round', '1/2', '0010', '-1/8', '0'),
                 ('-0.375', 'round', '-1/2', '1110', '1/8', '0'),
                 ('-0.375', 'truncate', '-1/4', '1111', '-1/8', '0'),
                 ('2.5', 'round', '7/4', '0111', '3/4', '3/4'),
                 ('-3', 'truncate', '-2', '1000', '-1', '-1'))
        for value, method, shown, bits, error, saturation in cases:
            with self.subTest(value=value, method=method):
                result = sampling.fixed_point(value, 2, 2, method)
                self.assertEqual(result['represented_exact'], shown)
                self.assertEqual(result['binary_twos_complement'], bits)
                self.assertEqual(result['total_error_exact'], error)
                self.assertEqual(result['saturation_error_exact'], saturation)

    def test_nonphysical_sampling_and_clock_reinterpretation(self):
        with self.assertRaisesRegex(ValueError, 'Dirac'):
            sampling.sample_expression('Dirac(t)', 0, 8, 9)
        with self.assertRaisesRegex(ValueError, 'float64'):
            sampling.sample_expression('1', 2**54, 2, 3)
        source = Signal([1, 3], metadata={'sample_rate_hz': 8, 'time_start_s': -.125})
        with self.assertRaisesRegex(ValueError, 'Fs difiere'):
            sampling.reconstruct(source, 4, -.125, 2, 'linear')
        changed = sampling.reconstruct(source, 4, 0, 2, 'linear', override_clock=True)
        assert_array_equal(changed.values, [1, 2, 3])
        assert_array_equal(changed.axis, [0, .125, .25])


class FourierReferences(unittest.TestCase):
    def test_dtft_rotates_scaled_sum_before_checking_float_range(self):
        amplitude = 1.2e308
        phase = math.pi/4
        signal = Signal([amplitude, amplitude*exp(1j*phase)], 1)
        result = fourier.dtft(signal, phase-.001, phase+.001, 3)
        expected = [exp(-1j*w)+exp(1j*(phase-2*w)) for w in result.axis]
        assert_allclose(result.values.real/amplitude, np.real(expected), rtol=2e-15)
        assert_allclose(result.values.imag/amplitude, np.imag(expected), rtol=2e-15)
        with self.assertRaisesRegex(FloatingPointError, 'rango numérico'):
            fourier.dtft(Signal([amplitude, amplitude], 1), 0, .001, 3)

    def test_numeric_expression_and_record_dtft_share_exact_grid_phase(self):
        from signallab_pc.fourier_numerical import calculate

        first = 2**53-3
        values = (1, 1+1j)
        spectrum = fourier.dtft(Signal(values, first), -math.pi/2, math.pi/2, 5)
        expression = calculate(dict(transform='dtft_expression', expression=f'1+i*(n-{first})',
                                    lower=str(first), upper=str(first+1), grid=['-pi/2','pi/2','5']))
        expected = [sum(value*exp(-1j*math.pi*((k*(first+j)) % 8)/4)
                        for j, value in enumerate(values)) for k in range(-2, 3)]
        parts = np.asarray(expression['samples'])
        assert_allclose(parts[:,0]+1j*parts[:,1], expected, rtol=0, atol=2e-15)
        assert_allclose(spectrum.values, expected, rtol=0, atol=2e-15)

    def test_continuous_coefficients_and_synthesis_are_independent_of_cycle_start(self):
        expected = [0, -1.5j, 1, 1, 1, 1.5j, 0]
        for start in (-.25, .125):
            with self.subTest(start=start):
                coeff = fourier.continuous_series('1+2*cos(pi*t)-3*sin(2*pi*t)', start, 2, 32, 3)
                assert_array_equal(coeff.axis, range(-3, 4))
                assert_allclose(coeff.values, expected, rtol=0, atol=3e-15)
                synthesized = fourier.synthesize_continuous(coeff, -.75, 2.25, 13)
                formula = [1+2*math.cos(math.pi*t)-3*math.sin(math.tau*t) for t in synthesized.axis]
                assert_allclose(synthesized.values, formula, rtol=0, atol=9e-15)

    def test_continuous_series_counts_period_edge_impulses_once(self):
        coefficients = fourier.continuous_series('Dirac(t-0.5)+Dirac(t-2.5)', .5, 2, 16, 3)
        expected = [.5*exp(-1j*math.pi*k*.5) for k in range(-3, 4)]
        assert_allclose(coefficients.values, expected, rtol=0, atol=2e-15)
        self.assertEqual(coefficients.metadata['input_dirac_terms'], [[.5, [1.0, 0.0]]])

    def test_discrete_series_requires_a_complete_period_and_uses_explicit_harmonics(self):
        coefficient=Signal([1j,2,3],-1,units='k',metadata={
            'operation':'discrete_fourier_series','period_samples':3,'input_origin':-2,
            'amplitude_units':'V',
        })
        output=fourier.synthesize_discrete(coefficient)
        reference=[sum(v*exp(2j*math.pi*int(k)*int(n)/3) for k,v in zip(coefficient.axis,coefficient.values))
                   for n in output.axis]
        assert_allclose(output.values,reference,atol=2e-14)
        self.assertEqual(output.metadata['amplitude_units'],'V')
        with self.assertRaisesRegex(ValueError,'coeficientes completos'):
            fourier.synthesize_discrete(coefficient.copy_with(values=coefficient.values[:-1]))
        with self.assertRaisesRegex(ValueError,'serie discreta'):
            fourier.check_series_kind(coefficient,'continuous')
        with self.assertRaisesRegex(ValueError,'serie continua'):
            fourier.check_series_kind(coefficient.copy_with(metadata={'operation':'continuous_fourier_series'}),'discrete')

    def test_ctft_preserves_dirac_phase_and_complex_weight(self):
        origin, weight = .375, 2-3j
        impulse = Signal([0, 0, 0], -.25, .25, 's', 'h', 'continuous',
                         metadata={'dirac_terms': [[origin, [weight.real, weight.imag]]]})
        spectrum = fourier.ctft(impulse, -4, 4, 9)
        assert_allclose(spectrum.values, [weight*exp(-1j*w*origin) for w in range(-4, 5)],
                        rtol=0, atol=2e-15)
        self.assertEqual(spectrum.units, 'rad/s')
        self.assertIn('impulsos Dirac', fourier.energy_report(spectrum, source=impulse))

    def test_inverse_ctft_has_positive_exponent_and_half_weight_endpoints(self):
        spectrum = Signal([2+4j, -1j, 4-2j], -1, 1, 'rad/s', 'X', 'frequency')
        result = fourier.ictft(spectrum, 0, math.pi, 3)
        assert_allclose(result.values, np.asarray([3, 3, -3-2j])/math.tau, rtol=0, atol=3e-16)
        self.assertEqual(result.units, 's')

    def test_inverse_quadrature_preserves_an_endpoint_with_a_representable_contribution(self):
        from signallab_pc.frequency_filter import analyze

        smallest = math.ldexp(1.,-1074)
        step = 1e300
        samples = Signal([smallest,0],0.,step,'rad/s','H','frequency')
        expected = math.ldexp(step/(2*math.tau),-1074)
        inverse = fourier.ictft(samples,-1e-301,1e-301,3)
        outputs, _ = analyze(samples,'continuous',-1e-301,3,1e-301)
        assert_allclose(inverse.values,expected,rtol=1e-15,atol=0)
        assert_allclose(outputs[1].values,expected,rtol=1e-15,atol=0)
        assert_array_equal(samples.values,[smallest,0])

    def test_welch_with_overlap_matches_direct_sums_and_power(self):
        samples = [1j, 2, -1+1j, 3, 2j, 2-3j, -1, 4, 50]
        x = Signal(samples, -5, metadata={'sample_rate_hz': 16})
        for remove_mean in (False, True):
            with self.subTest(remove_mean=remove_mean):
                blocks = [samples[start:start+4] for start in (0, 2, 4)]
                if remove_mean:
                    blocks = [[v-sum(block)/4 for v in block] for block in blocks]
                coefficients = [[sum(v*exp(-1j*math.tau*k*m/4) for m,v in enumerate(block))
                                 for k in (-2, -1, 0, 1)] for block in blocks]
                expected = [sum(abs(row[k])**2 for row in coefficients)/(3*16*4) for k in range(4)]
                result = fourier.spectral_density(x, 16, segment=4, overlap=2, window='boxcar',
                                                  remove_mean=remove_mean)
                assert_array_equal(result.axis, [-8, -4, 0, 4])
                assert_allclose(result.values, expected, rtol=2e-15, atol=1e-16)
                self.assertAlmostEqual(4*sum(result.values.real),
                                       sum(abs(v)**2 for block in blocks for v in block)/12)
                self.assertEqual((result.metadata['segments_used'], result.metadata['unused_tail']), (3, 1))

    def test_bartlett_averages_large_block_power_before_converting_to_float64(self):
        options = dict(method='bartlett', segment=2, window='boxcar')
        result = fourier.spectral_density(Signal([1e154,1e154,0,0], 0), 1., **options)
        assert_array_equal(result.axis, [-.5, 0.])
        assert_allclose(result.values, [0.,1e308], rtol=4e-16)
        self.assertAlmostEqual((sum(result.values.real)*result.step)/5e307, 1.)
        with self.assertRaisesRegex(FloatingPointError, 'potencia espectral'):
            fourier.spectral_density(Signal([1e154]*4, 0), 1., **options)

    def test_energy_report_separates_full_parseval_and_displayed_band(self):
        signal = Signal([2-1j, 0, 0, 0], -2)
        for stop, integrated in ((0, 2.5), (math.pi, 5)):
            with self.subTest(stop=stop):
                report = fourier.energy_report(fourier.dtft(signal, -math.pi, stop, 17), signal)
                self.assertIn(f'Energía integrada en ese intervalo: {integrated:g}', report)
                self.assertIn('Suma |x[n]|² = 5', report)
        spectrum = dft(signal, centered=True, phase_reference='sample_indices')
        report = fourier.energy_report(spectrum, signal)
        self.assertIn('Energía integrada en ese intervalo: 3.75', report)
        self.assertIn('Suma |X[k]|²/N = 5', report)
        self.assertNotIn('Parseval de la DFT', fourier.energy_report(
            Signal([2-1j], 0, 1, 'rad/muestra', 'X', 'frequency')))

    def test_energy_scaling_avoids_intermediate_overflow(self):
        spectrum = Signal([1e154, 1e154], 0, .25, 'rad/s', 'X', 'frequency')
        source = Signal([1e155, 1e155], 0, 1e-10, 's', 'x', 'continuous')
        report = fourier.energy_report(spectrum, source)
        integrated = next(s for s in report.splitlines() if s.startswith('Energía integrada'))
        assert_allclose(float(integrated.split(': ')[1]), 1e308/(4*math.tau), rtol=2e-12)
        self.assertIn('Suma rectangular Δt·Σ|x(tk)|² = 2e+300', report)
