"""Index-domain operations retain the distinction between observations and a uniform clock."""
import unittest

import numpy as np

from signallab_pc import course_tools, fourier, operations, record_measurements, signal_segment
from signallab_pc.model import Signal
from signallab_pc.statistical_spectra import lomb_periodogram
from signallab_pc.system_clock import input_period_metadata, inverse_spectrum_clock


class ObservationClockTests(unittest.TestCase):
    def test_overlapping_and_adjacent_segments_require_a_consistent_time_order(self):
        from signallab_pc.system_clock import combined_clock, indexed_clock

        def section(start, times):
            return Signal(np.ones(len(times)), start, metadata={
                'irregular_time_grid': True, 'observation_times_s': times})

        left = section(-1, [0., .5, 1.1])
        right = section(1, [1.1, 1.75, 2.])
        result = operations.add_sequences(left, right)
        self.assertEqual(result.metadata['observation_times_s'], [0., .5, 1.1, 1.75, 2.])
        np.testing.assert_array_equal(result.values, [1, 1, 2, 1, 1])
        with self.assertRaisesRegex(ValueError, 'crecientes'):
            operations.add_sequences(left, section(2, [1.1, 2.]))
        with self.assertRaisesRegex(ValueError, 'difieren'):
            operations.add_sequences(left, section(1, [1.2, 1.75]))
        self.assertNotIn('observation_times_s', operations.add_sequences(left, section(3, [2.])).metadata)
        with self.assertRaises(ValueError):
            indexed_clock({'observation_times_s': 'bad'}, 0, 1)
        nominal = {'sample_rate_hz': 8, 'clock_is_nominal': True, 'observation_times_s': [0., .1]}
        padded = indexed_clock(nominal, 0, 4)
        self.assertNotIn('observation_times_s', padded)
        self.assertTrue(padded['clock_is_nominal'])
        a = Signal([1, 2, 3], 2, metadata={'sample_rate_hz': 4, 'time_start_s': 2.})
        b = Signal([1, 2, 3], 4, metadata={'sample_rate_hz': 4, 'time_start_s': 3.})
        clock = combined_clock(a, b, -3, 3, mode='periodic_correlation')
        self.assertEqual(clock['time_start_s'], -.5)

    def setUp(self):
        t = np.arange(32)/16 + .012*np.sin(np.arange(32))
        self.times = t.tolist()
        self.source = Signal(np.cos(6*np.pi*t), -8, metadata={
            'irregular_time_grid': True, 'observation_times_s': self.times})

    def check_record(self, signal, start, stop):
        self.assertTrue(signal.metadata['irregular_time_grid'])
        self.assertNotIn('sample_rate_hz', signal.metadata)
        self.assertEqual(signal.metadata['observation_times_s'], self.times[start:stop])
        self.assertIsNot(signal.metadata['observation_times_s'], self.times)
        np.testing.assert_allclose(signal.values,self.source.values[start:stop],atol=1e-14)
        with self.assertRaisesRegex(ValueError, 'uniforme'):
            fourier.spectral_density(signal,16,method='periodogram')
        self.assertFalse(np.any(signal.values.imag))
        detected = lomb_periodogram(signal,low=2,high=4,points=41)
        self.assertAlmostEqual(detected.axis[np.argmax(detected.values.real)],3.)

    def test_segment_selection_and_series_preserve_actual_instants(self):
        for select in (signal_segment.extract,record_measurements.select):
            segment = select(self.source,'-4','11')
            self.check_record(segment,4,20)
            rebuilt = fourier.synthesize_discrete(fourier.discrete_series(segment))
            self.assertEqual(rebuilt.origin,-4)
            self.check_record(rebuilt,4,20)
        dtft = fourier.dtft(self.source,count=65)
        self.assertEqual(inverse_spectrum_clock(dtft,-4,16)['observation_times_s'],self.times[4:20])
        self.assertNotIn('observation_times_s', inverse_spectrum_clock(dtft,-9,16))

    def test_dft_uses_indices_and_padding_never_assigns_synthetic_timestamps(self):
        for n in (19,32,40):
            for centered,reference in ((True,'sample_indices'),(False,'record_offset')):
                with self.subTest(n=n,reference=reference):
                    spectrum = operations.dft(self.source,n,centered=centered,phase_reference=reference)
                    first = -8 if centered else 0
                    samples = self.source.values[:n]
                    k = np.arange(n) - (n//2 if centered else 0)
                    oracle = np.exp(-2j*np.pi*np.outer(k,np.arange(len(samples))+first)/n) @ samples
                    np.testing.assert_allclose(spectrum.values,oracle,atol=2e-13)
                    result = operations.idft(spectrum,restore_origin=True)
                    self.assertEqual(result.origin,-8)
                    if n<=32:
                        self.check_record(result,0,n)
                    else:
                        self.assertTrue(result.metadata['irregular_time_grid'])
                        self.assertNotIn('observation_times_s',result.metadata)
                        np.testing.assert_allclose(result.values[32:],0,atol=1e-14)
                        with self.assertRaisesRegex(ValueError,'uniforme'):
                            input_period_metadata(1/16,result)

    def test_windowed_bins_and_centered_spectrum_share_the_same_clock(self):
        centered,_,windowed,_,_,bins = course_tools.window_fft(self.source,16,16,'boxcar',0,33)['signals']
        for signal in (windowed,operations.idft(centered),operations.idft(bins)):
            self.check_record(signal,0,16)
        self.source.metadata['observation_times_s'] = self.times[:-1]
        with self.assertRaisesRegex(ValueError,'observación'):
            operations.dft(self.source)

    def test_nominal_jitter_keeps_both_clocks_after_cropping(self):
        source = self.source.copy_with(metadata={'sample_rate_hz':16,'time_start_s':0.,
            'clock_is_nominal':True,'observation_times_s':self.times})
        segment = signal_segment.extract(source,'0','7')
        restored = operations.idft(operations.dft(segment))
        self.assertTrue(restored.metadata['clock_is_nominal'])
        self.assertEqual(restored.metadata['time_start_s'],.5)
        self.assertEqual(restored.metadata['observation_times_s'],self.times[8:16])
        self.assertNotEqual(restored.metadata['observation_times_s'][0],.5)

    def test_sum_and_mask_check_overlap_and_do_not_interpolate_missing_times(self):
        from signallab_pc.windowing import multiply_signals
        left = signal_segment.extract(self.source,'-8','9')
        right = signal_segment.extract(self.source,'3','23')
        combined = operations.add_sequences(right,left)
        self.assertEqual(combined.metadata['observation_times_s'],self.times)
        np.testing.assert_array_equal(combined.values[11:18],2*self.source.values[11:18])
        mask = Signal(np.ones(5),-8)
        self.check_record(multiply_signals(left,mask,repeat_window=True),0,18)
        right.metadata['observation_times_s'][0] += .01
        for operation in (operations.add_sequences,multiply_signals):
            with self.assertRaisesRegex(ValueError,'mismo índice'):
                operation(left,right)
        gap = signal_segment.extract(self.source,'12','23')
        output = operations.add_sequences(left,gap)
        self.assertTrue(output.metadata['irregular_time_grid'])
        self.assertNotIn('observation_times_s',output.metadata)
        with self.assertRaisesRegex(ValueError,'rejilla común'):
            operations.add_sequences(left,Signal([0,1],metadata={'sample_rate_hz':16}))
        conv = operations.linear_convolution(left,mask)
        self.assertTrue(conv.metadata['irregular_time_grid'])
        self.assertNotIn('observation_times_s',conv.metadata)

    def test_real_origin_does_not_erase_quadrature_after_edits(self):
        for forward,inverse in ((operations.dft,operations.idft),
                                (fourier.discrete_series,fourier.synthesize_discrete)):
            spectrum = forward(self.source)
            edited = spectrum.values.copy()
            edited[0] += 1j*1e-8
            restored = inverse(spectrum.copy_with(values=edited))
            expected = 1e-8/32 if inverse == operations.idft else 1e-8
            np.testing.assert_allclose(restored.values.imag, expected, atol=1e-14)
        tiny = Signal([1+1e-24j]*9)
        np.testing.assert_allclose(operations.idft(operations.dft(tiny)).values.imag,1e-24,atol=0)
        shifted = operations.dft(self.source).copy_with(origin=1)
        self.assertGreater(np.max(np.abs(operations.idft(shifted).values.imag)),.1)
