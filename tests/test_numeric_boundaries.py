"""Check invalid input and sample alignment before numerical processing."""
from fractions import Fraction
import unittest
from unittest.mock import patch

import numpy as np

from signallab_pc import fixed_quantization as fixed, operations, windowing
from signallab_pc.filter_arithmetic import Arithmetic, simulate
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.phase_reconstruction import reconstruct
from signallab_pc.precision import Encoding
from signallab_pc.project import Project
from signallab_pc.random_signals import generate


class NumericBoundaries(unittest.TestCase):
    def test_random_generation_rejects_undefined_moments_and_impossible_probabilities(self):
        options = dict(kind='gaussian', count=8, seed=1, mean=0., std=1., probability=.5)
        for bad in (dict(count=0), dict(seed=-1), dict(std=-1), dict(mean=np.inf),
                    dict(std=1e200), dict(kind='bernoulli', probability=np.nan),
                    dict(kind='bernoulli', probability=1.01)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                generate(**(options | bad))
        for p in (0., 1.):
            record = generate(**(options | dict(kind='bernoulli', probability=p)))
            np.testing.assert_array_equal(record.values, np.full(8, p))
            self.assertEqual(record.metadata['theoretical_variance'], 0.)

    def test_fir_window_delay_and_clock_follow_the_selected_interval(self):
        h = Signal([1, 2, 3, 4], -1, metadata={'sample_rate_hz': 8, 'time_start_s': .5})
        design = windowing.window_impulse(h, 'boxcar', length=3, start=1)
        np.testing.assert_array_equal(design.system.b, [0, 3, 4, 0])
        self.assertEqual(design.system.sample_period_s, .125)
        self.assertEqual(design.impulse.metadata['time_start_s'], .75)
        source = Signal([1, 2, 3, 4], -1)
        window = Signal([1, -1], 0)
        result = windowing.multiply_signals(source, window, repeat_window=True)
        np.testing.assert_array_equal(result.values, [-1, 2, -3, 4])
        continuous = Signal([1, 2], units='s', domain='continuous')
        for change in (dict(length=0), dict(start=.5), dict(window='bad'), dict(custom=continuous),
                       dict(window='kaiser', beta=-1), dict(window='kaiser', beta=np.inf)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                windowing.window_impulse(h, **change)
        for other in (continuous, Signal([1, 2], units='s')):
            with self.assertRaises(ValueError):
                windowing.multiply_signals(source, other)
        with self.assertRaises(ValueError):
            windowing.window_impulse(continuous)
        with self.assertRaises(ValueError):
            windowing.window_frequency_response(h, length=2, start=0)
        with self.assertRaises(ValueError):
            windowing.multiply_signals(continuous, continuous, repeat_window=True)
        with self.assertRaises(ValueError):
            windowing.multiply_signals(continuous, continuous.copy_with(step=-1))

    def test_phase_reconstruction_rejects_inconsistent_periods_and_offsets(self):
        def spectrum(data):
            return Signal(data, 0., 2*np.pi/(len(data)-1), 'rad/muestra', domain='frequency')
        unit = spectrum([1, 1, 1, 1, 1])
        for change in (dict(kind='bad'), dict(delay=True), dict(delay=1.5), dict(delay=2**63)):
            with self.assertRaises(ValueError):
                reconstruct(unit, **change)
        for bad in (Signal([1]), spectrum([1, 1j, 1]), spectrum([1, -1, 1]), spectrum([1, 2, 3]),
                    unit.copy_with(step=-1), unit.copy_with(values=[1, 1])):
            with self.assertRaises(ValueError):
                reconstruct(bad)
        for data in ([0, np.pi, 0], [0, 1, 0, 1, 1]):
            with self.assertRaises(ValueError):
                reconstruct(spectrum(data), 'phase')
        for data in ([.2, .2, .2], [0, 0, 1], [0, 1j, 0]):
            half = spectrum(data).copy_with(step=np.pi/2)
            with self.assertRaises(ValueError):
                reconstruct(half, 'phase', real_half_period=True)
        result = reconstruct(unit, delay=1)
        np.testing.assert_allclose(result['signals'][0].values, np.exp(-1j*result['signals'][0].axis), atol=1e-14)

    def test_discrete_operations_reject_mismatched_grids_and_corrupt_clock_metadata(self):
        x = Signal([1, 2, 3], -1)
        for factor, offset in ((np.inf, 1), (1, np.nan)):
            with self.assertRaises(ValueError):
                operations.scale_amplitude(x, factor, offset=offset)
        with self.assertRaises(ValueError):
            operations.add_sequences(x, Signal([1, 2, 3], units='s'))
        with self.assertRaises(ValueError):
            operations.dft(x, phase_reference='unknown')
        for change in (dict(input_origin=1.5), dict(input_clock=[]), dict(N=5)):
            transform = operations.dft(x)
            transform.metadata.update(change)
            with self.assertRaises(ValueError):
                operations.idft(transform)
        for options in (dict(normalization='wrong'), dict(circular=True)):
            with self.assertRaises(ValueError):
                operations.correlation(x, Signal([1]), **options)
        with self.assertRaises(ValueError):
            operations.correlation(Signal([0, 0]), normalization='energy')

    def test_fixed_point_configuration_and_source_validation_are_atomic(self):
        encoding = Encoding('fixed', 1, 2, 'nearest_even')
        source = Signal([1, 2])
        system = Transfer([1], [1])
        for change in (dict(overflow='invalid'), dict(guard_bits=True), dict(guard_bits=-1),
                       dict(guard_bits=.5), dict(tail=True), dict(tail=-1), dict(tail=1.5)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                simulate(system, source, encoding, **change)
        for bad in (Transfer([1], [1], 'analog'), Transfer([1], [1], advance=1)):
            with self.assertRaises(ValueError):
                simulate(bad, source, encoding)
        with self.assertRaises(ValueError):
            simulate(system, source.copy_with(origin=2**63-2), encoding, tail=2)
        with self.assertRaises(ValueError):
            Arithmetic(encoding).value(complex(1, np.inf))
        for options in (dict(overflow='bad'), dict(reference_float='bad'), dict(amplitude=1.),
                        dict(amplitude=Fraction(2**256))):
            with self.assertRaises(ValueError):
                fixed.QuantizationSpec(encoding, **options)
        profile = fixed.QuantizationSpec(encoding)
        self.assertEqual(fixed.QuantizationSpec.from_document(profile.document()), profile)
        with self.assertRaises(ValueError):
            fixed.QuantizationSpec.from_document({})
        for profiles in ([], [None], None):
            with self.assertRaises(ValueError):
                fixed.quantify(source, profiles)
        with self.assertRaises(ValueError):
            fixed.quantify(Signal([1j]), [profile])
        with patch.object(fixed, 'MAX_SAMPLES', 1), self.assertRaises(fixed.ResourceLimitError):
            fixed.quantify(source, [profile])
        project = Project()
        with self.assertRaises(ValueError):
            fixed.store_quantization(project, source, [])
        result = fixed.quantify(source, [profile], distributions=False)
        with self.assertRaises(ValueError):
            fixed.store_quantization(project, source, result, source_parents=['missing'])
        self.assertFalse(project.headers())
