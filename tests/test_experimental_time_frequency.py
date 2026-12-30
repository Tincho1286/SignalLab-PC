"""Independent STFT integrals, Haar arithmetic and wavelet localization."""

import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import unittest

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_generation import GeneratorPlan, generate_signal
from signallab_pc.experimental_time_frequency import reconstruct_stft, spectrogram
from signallab_pc.experimental_wavelets import analyze_cwt, decompose_wavelet, denoise_wavelet, reconstruct_wavelet
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.resources import ResourceLimitError


class ExperimentalStftTests(unittest.TestCase):
    def test_one_sided_density_integrates_window_power_for_odd_and_even_fft(self):
        source = Signal([1, 2, 3, -1, -2, 0, 0], -5, metadata={'sample_rate_hz': 20, 'time_start_s': 1.25})
        for fft_size in (7, 8):
            with self.subTest(fft_size=fft_size):
                result = spectrogram(source, length=7, overlap=0, nfft=fft_size, window='boxcar', boundary='tail', sides='one-sided')
                frequency = np.arange(fft_size//2+1)*20/fft_size
                np.testing.assert_allclose(result.frequencies, frequency)
                expected = np.array([abs(sum(value*np.exp(-2j*np.pi*k*np.arange(7)[j]/fft_size)
                                                 for j, value in enumerate(source.values)))**2/(20*7)
                                     for k in range(len(frequency))])
                expected[1:-1 if fft_size % 2 == 0 else None] *= 2
                np.testing.assert_allclose(result.magnitude[:, 0], expected, atol=1e-13)
                self.assertAlmostEqual(sum(result.magnitude[:, 0])*20/fft_size, 19/7)
                self.assertEqual(result.coordinates.tolist(), [1.25+3/20])
                self.assertTrue(result.metadata['cola'])
                self.assertTrue(result.metadata['nola'])
                self.assertEqual(result.metadata['zero_padding_fft'], fft_size-7)

    def test_frequency_center_amplitude_and_time_reconstruction(self):
        source = generate_signal(GeneratorPlan('tone', 128, 64, first_index=-5, start_s=1.25, frequency_hz=-24, units='V'))
        result = spectrogram(source, length=16, overlap=8, nfft=32, scale='amplitude')
        self.assertEqual(result.frequencies[np.argmax(result.magnitude[:, 3])], -24)
        self.assertAlmostEqual(float(result.magnitude[:, 3].max()), 1.)
        self.assertAlmostEqual(result.metadata['equivalent_noise_bandwidth'], 12.)
        reconstructed = reconstruct_stft(result)
        np.testing.assert_allclose(reconstructed.values, source.values, atol=5e-15)
        self.assertEqual(reconstructed.origin, source.origin)
        self.assertEqual(reconstructed.metadata['experimental'], source.metadata['experimental'])
        self.assertEqual(reconstructed.metadata['time_start_s'], 1.25)
        with self.assertRaisesRegex(ValueError, 'requiere muestras reales'):
            spectrogram(source, length=16, overlap=8, nfft=32, sides='one-sided')

    def test_angular_density_conversion_power_and_unrecoverable_boundary(self):
        source = Signal(np.ones(16), metadata={'sample_rate_hz': 20})
        kw = dict(length=8, overlap=0, nfft=8, boundary='tail', sides='two-sided')
        hz = spectrogram(source, window='boxcar', **kw)
        angular = spectrogram(source, window='boxcar', frequency_unit='rad', **kw)
        power = spectrogram(source, window='boxcar', scale='power', **kw)
        np.testing.assert_allclose(angular.frequencies, hz.frequencies*math.tau)
        np.testing.assert_allclose(angular.magnitude, hz.magnitude/math.tau)
        np.testing.assert_allclose(power.magnitude.sum(axis=0), [1, 1])
        self.assertEqual(angular.metadata['frequency_units'], 'rad/s')
        zeros = spectrogram(Signal(np.zeros(16), metadata={'sample_rate_hz': 20}), scale='density_db', **kw)
        self.assertTrue(np.isneginf(zeros.magnitude).all())
        failed = spectrogram(source, **kw)
        self.assertFalse(failed.metadata['nola'])
        with self.assertRaisesRegex(ValueError, 'no conserva información suficiente'):
            reconstruct_stft(failed)

    def test_stft_rejects_ambiguous_units_excess_size_and_invalid_options(self):
        source = Signal([1, 2, 3, 4])
        defaults = dict(length=2, overlap=1, nfft=4, frequency_unit='rad')
        for key, val in (('length', 1), ('overlap', 2), ('nfft', 1), ('scale', 'bad'), ('sides', 'bad'), ('frequency_unit', 'hz')):
            with self.subTest(key=key), self.assertRaises(ValueError):
                spectrogram(source, **dict(defaults, **{key: val}))
        with self.assertRaises(ResourceLimitError):
            spectrogram(source, **dict(defaults, nfft=2**25))
        with self.assertRaises(TypeError):
            reconstruct_stft(None)
        stop = Event()
        stop.set()
        with self.assertRaises(OperationCancelled):
            spectrogram(source, **defaults, execution=ExecutionContext(cancel=stop))

    def test_angular_bandwidth_uses_the_window_scale_before_unit_conversion(self):
        from signallab_pc.experimental_time_frequency import stft_frame_signal

        rate = 4e307
        source = Signal(np.ones(16), metadata={'sample_rate_hz': rate})
        result = spectrogram(source, length=8, overlap=4, nfft=8, window='hann',
                             frequency_unit='rad', scale='density_db')
        self.assertAlmostEqual(result.metadata['equivalent_noise_bandwidth']/rate, 1.5*math.tau/8)
        self.assertAlmostEqual(result.metadata['bin_spacing']/rate, math.tau/8)
        self.assertTrue(np.isfinite(result.frequencies).all())
        large = Signal(np.full(16, 2e154), metadata={'sample_rate_hz': 8})
        result = spectrogram(large, length=8, overlap=4, nfft=8, scale='density_db')
        with self.assertRaisesRegex(ValueError, 'densidad por Hz'):
            stft_frame_signal(result.transform, 1, physical=True, hz=True, density=True)

    def test_unclocked_stft_and_extreme_density_scale(self):
        source = Signal(np.full(16, 1e180), -4)
        options = dict(length=8, overlap=4, nfft=8, boundary='centered', frequency_unit='rad')
        result = spectrogram(source, scale='density_db', **options)
        self.assertEqual(result.metadata['frequency_units'], 'rad/muestra')
        self.assertTrue(np.isfinite(result.magnitude[4, 1]))
        with self.assertRaises(FloatingPointError):
            spectrogram(source, scale='density', **options)


class ExperimentalWaveletTests(unittest.TestCase):
    def test_cwt_rejects_a_clock_with_unrepresentable_equivalent_frequencies(self):
        source = Signal([1, 2, 3], 0., 1e-310, 's', domain='continuous')
        with np.errstate(over='raise'), self.assertRaisesRegex(ValueError, 'frecuencias equivalentes'):
            analyze_cwt(source, [8.])

    def test_wavelet_uses_log_power_when_linear_power_overflows(self):
        from dataclasses import replace

        source = Signal(np.full(64, 1e180))
        result = analyze_cwt(source, [4, 8])
        self.assertTrue(np.isfinite(result.power(db=True)).all())
        with self.assertRaisesRegex(FloatingPointError, 'escala en dB'):
            result.power()
        large = Signal(np.full(64, 1.7e308))
        with self.assertRaisesRegex(FloatingPointError, 'coeficientes wavelet'):
            decompose_wavelet(large, wavelet='haar', level=1)
        tone = Signal(1.7e308*np.cos(np.arange(128)*np.pi/4))
        with self.assertRaisesRegex(FloatingPointError, 'CWT'):
            analyze_cwt(tone, [4, 8], wavelet='morl')
        decomposition = decompose_wavelet(Signal(np.ones(64)), wavelet='haar', level=1)
        band = np.full(32, 1.7e308)
        with self.assertRaisesRegex(FloatingPointError, 'síntesis'):
            reconstruct_wavelet(replace(decomposition, approximation=band, details=(band,)))

    def test_wavelet_rejects_oversized_input_before_allocating_coefficients(self):
        from unittest.mock import patch
        from signallab_pc.experimental_wavelets import wavelet_level

        with patch('signallab_pc.experimental_wavelets.MAX_WAVELET_SAMPLES', 32):
            with self.assertRaises(ResourceLimitError):
                analyze_cwt(Signal(np.ones(64)), [4, 8])
            with self.assertRaises(ResourceLimitError):
                wavelet_level(64, 'haar')

    def test_cli_scalogram_has_exact_arrays_and_no_qt_dependency(self):
        from signallab_pc.operation_provenance import content_digest
        from signallab_pc.storage import save_json

        source = Signal(np.cos(2*np.pi*np.arange(128)/8), -4,
                        metadata={'sample_rate_hz': 512., 'time_start_s': -.125})
        script = ("import sys; from signallab_pc.experimental_cli import main; code = main(sys.argv[1:]); "
                  "assert not any(m.startswith('PySide6') for m in sys.modules); sys.exit(code)")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            save_json(source, path/'source.json')
            base = [sys.executable, '-B', '-X', 'utf8', '-c', script, 'wavelet-cwt',
                    '--signal', str(path/'source.json'), '--output', str(path/'cwt.npz'),
                    '--min-scale', '4', '--max-scale', '16', '--scales', '3']
            process = subprocess.run(base, capture_output=True, text=True, encoding='utf-8', timeout=20)
            self.assertEqual(process.returncode, 0, process.stderr)
            self.assertEqual(json.loads(process.stdout)['frequency_units'], 'Hz')
            with np.load(path/'cwt.npz', allow_pickle=False) as archive:
                np.testing.assert_allclose(archive['frequencies'], [128, 64, 32])
                np.testing.assert_allclose(archive['time'], -.125 + np.arange(128)/512.)
                np.testing.assert_array_equal(archive['edge_samples'], [32, 64, 128])
                np.testing.assert_allclose(archive['coefficients'], analyze_cwt(source, [4,8,16]).coefficients)
                self.assertEqual(json.loads(archive['metadata'].item())['source_sha256'], content_digest(source, lambda: None))
            before = (path/'cwt.npz').read_bytes()
            process = subprocess.run([*base, '--max-work-bytes', '1'], capture_output=True, text=True,
                                     encoding='utf-8', timeout=20)
            self.assertEqual(process.returncode, 1, process.stderr)
            self.assertEqual((path/'cwt.npz').read_bytes(), before)

    def test_haar_matches_pair_averages_differences_and_multiresolution_sum(self):
        source = Signal([1, 3, 2, 6, -2, 2, 0, 0], -7, metadata={'sample_rate_hz': 8, 'time_start_s': 1.})
        result = decompose_wavelet(source, wavelet='haar', level=2, extension='periodization')
        s = math.sqrt(2)
        np.testing.assert_allclose(result.details[0], [-2/s, -4/s, -4/s, 0], atol=1e-14)
        np.testing.assert_allclose(result.details[1], [-2, 0], atol=1e-14)
        np.testing.assert_allclose(result.approximation, [6, 0], atol=1e-14)
        restored = reconstruct_wavelet(result)
        np.testing.assert_allclose(restored.values, source.values, atol=1e-14)
        self.assertEqual(restored.origin, source.origin)
        self.assertEqual(restored.metadata['time_start_s'], 1.)
        coarse = reconstruct_wavelet(result, levels=[])
        fine = reconstruct_wavelet(result, approximation=False)
        np.testing.assert_allclose(coarse.values+fine.values, source.values, atol=1e-14)

    def test_complex_odd_length_reconstruction_for_all_supported_extensions(self):
        source = Signal(np.cos(np.arange(129)) + 2j*np.sin(.5*np.arange(129)), 19)
        for extension in ('zero', 'reflect', 'symmetric', 'periodization'):
            with self.subTest(extension=extension):
                result = decompose_wavelet(source, wavelet='db4', extension=extension)
                self.assertGreater(result.level, 1)
                np.testing.assert_allclose(reconstruct_wavelet(result).values, source.values, atol=5e-15)

    def test_scalogram_tone_peak_at_equivalent_frequency_and_edge_exclusion(self):
        source = generate_signal(GeneratorPlan('tone', 256, 1024, frequency_hz=32, start_s=.125))
        result = analyze_cwt(source, [4, 6, 8, 12, 16])
        np.testing.assert_allclose(result.frequencies, 256/np.array([4, 6, 8, 12, 16]))
        self.assertEqual(result.coordinates[0], .125)
        self.assertEqual(result.metadata['frequency_units'], 'Hz')
        self.assertFalse(result.metadata['calibrated_psd'])
        self.assertEqual(result.edge_samples.tolist(), [32, 48, 64, 96, 128])
        power = result.power()
        self.assertEqual(int(np.argmax(power[:, 256:-256].mean(axis=1))), 2)
        self.assertAlmostEqual(result.power(db=True)[2, 512], 10*math.log10(power[2, 512]))
        chirp = generate_signal(GeneratorPlan('chirp_linear', 256, 1024, frequency_hz=16, end_frequency_hz=64))
        swept = analyze_cwt(chirp, [4, 5, 6, 7, 8, 9, 10, 12, 16])
        expected = np.array([28, 52])
        ridges = swept.frequencies[np.argmax(swept.power()[:, [256, 768]], axis=0)]
        np.testing.assert_allclose(ridges, expected, rtol=.12)

    def test_denoising_has_lower_mse_on_seeded_noisy_steps_and_known_soft_shrinkage(self):
        clean = np.repeat([0., 2., -1., 1.], 128)
        noisy = clean + .25*np.random.default_rng(17).normal(size=clean.size)
        source = Signal(noisy)
        result = decompose_wavelet(source, wavelet='haar', level=5)
        for mode in ('hard', 'soft'):
            filtered = denoise_wavelet(result, mode=mode)
            self.assertLess(np.mean(abs(filtered.values-clean)**2), np.mean((noisy-clean)**2)/3)
            self.assertGreater(filtered.metadata['wavelet_analysis']['threshold'], 0)
        pair = Signal([0, 2j])
        bands = decompose_wavelet(pair, wavelet='haar', level=1)
        shrink = denoise_wavelet(bands, mode='soft', threshold=1/math.sqrt(2))
        np.testing.assert_allclose(shrink.values, [.5j, 1.5j], atol=1e-14)
        np.testing.assert_allclose(denoise_wavelet(bands, threshold=0).values, pair.values, atol=1e-14)

    def test_wavelet_validation_bounds_and_cancel(self):
        source = Signal(np.ones(64))
        for scales in ([], [1], [4, 4], [float('nan')], [4, 200e3], [True], [[4, 6]]):
            with self.subTest(scales=scales), self.assertRaises(ValueError):
                analyze_cwt(source, scales)
        with self.assertRaises(ValueError):
            analyze_cwt(source, [4], wavelet='bad')
        with self.assertRaises(ValueError):
            decompose_wavelet(source, level=100)
        with self.assertRaises(ValueError):
            decompose_wavelet(source, extension='guess')
        result = decompose_wavelet(source)
        for method, options in ((reconstruct_wavelet, {'levels': [0]}), (denoise_wavelet, {'levels': [0]}),
                                (denoise_wavelet, {'mode': 'guess'}), (denoise_wavelet, {'threshold': -1})):
            with self.assertRaises(ValueError):
                method(result, **options)
        cancel = Event()
        cancel.set()
        with self.assertRaises(OperationCancelled):
            analyze_cwt(source, [4], execution=ExecutionContext(cancel=cancel))
        with self.assertRaises(ResourceLimitError):
            analyze_cwt(source, [4], execution=ExecutionContext(max_work_bytes=1))

    def test_cwt_localizes_a_pulse_and_respects_continuous_or_sample_coordinates(self):
        samples = np.zeros(101)
        samples[40] = 1
        source = Signal(samples, 2.0, .01, units='s', domain='continuous')
        result = analyze_cwt(source, [4., 6.], wavelet='mexh')
        strongest_index = np.argmax(result.power()[0])
        self.assertAlmostEqual(result.coordinates[strongest_index], 2.4, delta=.02)
        self.assertEqual(result.metadata['frequency_units'], 'ciclos/s')
        discrete = analyze_cwt(Signal(samples, -50), [4., 6.], wavelet='mexh')
        self.assertEqual(discrete.metadata['frequency_units'], 'ciclos/muestra')
        self.assertAlmostEqual(discrete.coordinates[strongest_index], -10, delta=2)
        np.testing.assert_allclose(result.frequencies, 100 * discrete.frequencies)
        with self.assertRaises(ValueError):
            analyze_cwt(Signal(samples, .5, -.01, domain='continuous'), [4.])
        with self.assertRaises(ValueError):
            analyze_cwt(Signal(samples), np.array(['4', '8']))
        with self.assertRaises(ResourceLimitError):
            analyze_cwt(Signal(np.ones(8200)), np.linspace(4., 500., 512))

    def test_dwt_cannot_be_changed_through_input_and_denoises_selected_levels(self):
        source = Signal([0., 2., 1., 1.], metadata={'sample_rate_hz': 2.})
        result = decompose_wavelet(source, wavelet='haar', level=2)
        source.values[:] = 17
        source.metadata['sample_rate_hz'] = 3.
        with self.assertRaises(ValueError):
            result.details[0][0] = 0
        restored = reconstruct_wavelet(result)
        np.testing.assert_allclose(restored.values, [0, 2, 1, 1], atol=1e-14)
        self.assertEqual(restored.metadata['sample_rate_hz'], 2.)
        filtered = denoise_wavelet(result, threshold=2, levels=[1], mode='hard')
        np.testing.assert_allclose(filtered.values, [1, 1, 1, 1], atol=1e-14)
        with self.assertRaises(TypeError):
            reconstruct_wavelet(None)
