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
    def test_symbolic_calculus_checks_shapes_variables_and_finite_coefficients(self):
        import sympy as sp
        from signallab_pc import cas_calculus as cas

        x, y = sp.symbols('x y')
        matrix = sp.Matrix([[2, 1], [0, 3]])
        self.assertEqual(cas.jacobian(sp.Matrix([2*x+y, 3*y]), [x, y]), matrix)
        self.assertEqual(cas.compare(matrix, matrix), sp.true)
        self.assertEqual(cas.compare(matrix, matrix[:, :1]), sp.false)
        self.assertEqual(cas.matrix_rank_condition(matrix, (0, 1)), sp.true)
        self.assertEqual(cas.matrix_rank_condition(sp.diag(x, 1), (0, 1)), sp.Ne(x, 0))
        for operation, args in (
                (cas.gradient, (x, [])), (cas.gradient, (matrix, [x])), (cas.hessian, (matrix, [x])),
                (cas.jacobian, (matrix, [x])), (cas.jacobian, ([matrix], [x])),
                (cas.characteristic, (matrix, 0)), (cas.characteristic, (matrix[:, :1], x)),
                (cas.eigenvectors, (matrix[:, :1],)), (cas.eigenvectors, (sp.diag(sp.oo, 1),)),
                (cas.linear_solve, (matrix, [sp.nan, 0])), (cas.compare, (matrix, x))):
            with self.subTest(name=operation.__name__), self.assertRaises(ValueError):
                operation(*args)

    def test_frequency_bin_boundaries_and_large_integer_phase(self):
        import math
        from signallab_pc import fourier_phase as phase

        for length in (7, 19, 257):
            for k in range(-length, length+1):
                w = phase.bin_frequency(k, length)
                self.assertEqual(phase.bin_range(w, w, length), (k, k))
                self.assertEqual(phase.bin_range(math.nextafter(w, math.inf), w, length), (k+1, k))
                self.assertEqual(phase.bin_range(w, math.nextafter(w, -math.inf), length), (k, k-1))
        with self.assertRaises(ValueError):
            phase.bin_range(0, 2**52, 16)
        length, origin = 2**34+1, 2**62+17
        indices = np.array([-1, 0, 1, length-1], dtype=np.int64)
        expected = [np.exp(-2j*np.pi*((int(k)*origin) % length)/length) for k in indices]
        np.testing.assert_allclose(phase.dft_origin_phase(indices, length, origin), expected, atol=1e-14)
        for angle in (np.pi, .125, 10001.):
            values = phase.periodic_phase(angle, 8, 3, 6)
            np.testing.assert_allclose(values, np.exp(1j*angle*np.arange(3, 9)), atol=1e-11)
        grid = np.array([-.1, 0, .1])
        local, shift = phase.dtft_angles(grid, grid[0], grid[-1], 2**40)
        self.assertEqual(shift[1], 1.)
        np.testing.assert_allclose(abs(shift), 1.)
        np.testing.assert_allclose(np.exp(1j*local), np.exp(1j*grid))

    def test_finite_formula_never_reuses_stale_samples(self):
        from signallab_pc import finite_formula as formulas

        signal = Signal(np.arange(formulas.MAX_EXPANDED_LAGS+1), origin=-2)
        model = formulas.sequence_formula(signal)
        self.assertIsNone(model['source'])
        signal.metadata.update(operation='sum', calculated_formula=model)
        self.assertEqual(len(formulas.sections(signal)), 2)
        signal = Signal([1, 2, 3], 0., .5, 's', domain='continuous')
        signal.metadata.update(operation='sum', calculated_formula={'source': 't'})
        signal.metadata['calculated_formula']['shape'] = [0, 1, len(signal.values)]
        self.assertIsNone(formulas.stored(signal))
        signal.metadata['calculated_formula'].update(shape=None, fingerprint='bad')
        self.assertIsNone(formulas.stored(signal))

    def test_signal_union_preserves_isolated_samples_and_rejects_unrepresentable_grids(self):
        from signallab_pc.signal_combinations import sum_signals

        x = Signal([1, 2, 3], 0., .5, 's', domain='continuous')
        point = Signal([4], 1/3, .5, 's', domain='continuous')
        result = sum_signals(x, point)
        np.testing.assert_allclose(result.axis, [0, 1/3, 2/3, 1])
        np.testing.assert_allclose(result.values, [1, 5+2/3, 2+1/3, 3])
        for other in (Signal([1]), Signal([1], units='ms', domain='continuous'),
                      point.copy_with(step=-1), point.copy_with(origin=np.sqrt(2)/2)):
            with self.assertRaises(ValueError):
                sum_signals(x, other)

    def test_frequency_filter_validates_axes_periods_and_clocks(self):
        from signallab_pc import frequency_filter, system_clock

        response = Signal([1, 1, 1, 1], 0., np.pi/2, 'rad/muestra', domain='frequency')
        settings = dict(domain='discrete', start=0, count=4, step=1)
        for change in (dict(domain='continuous'), dict(start=.25), dict(step=0),
                       dict(start=2**63-2), dict(count=1), dict(count=2.5),
                       dict(source=Signal([1], units='s', domain='continuous'))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                frequency_filter.analyze(response, **(settings | change))
        for bad in (response.copy_with(step=-1), response.copy_with(step=1),
                    response.copy_with(values=[1]), response.copy_with(metadata={'input_clock': []})):
            with self.assertRaises(ValueError):
                frequency_filter.analyze(bad, **settings)
        for period, domain in ((True, 'digital'), (1, 'analog')):
            with self.assertRaises(ValueError):
                system_clock.validate_period(period, domain)
        for rate in (0, np.inf):
            with self.assertRaises(ValueError):
                system_clock.input_period_clock(None, {'sample_rate_hz': rate}, 4)
        with self.assertRaises(ValueError):
            system_clock.input_period_clock(1e-310, {}, 4)
        with self.assertRaises(ValueError):
            system_clock.input_period_metadata(1, Signal([1], units='s', domain='continuous'))

    def test_domain_transfer_distinguishes_integer_and_continuous_lower_limits(self):
        import sympy as sp
        from signallab_pc.cas_engine import encode
        from signallab_pc.temporal_domain import lower_bound, record_condition

        n, t = sp.symbols('n t')
        self.assertEqual(record_condition(None), (None, None))
        for axis, condition, expected in (
                ('n', sp.Lt(-2, n), -1), ('n', sp.Ge(n, sp.Rational(1, 2)), 1),
                ('n', sp.Contains(n, sp.Range(3, sp.oo)), 3),
                ('t', sp.Contains(t, sp.Interval(2, sp.oo)), 2),
                ('t', sp.Contains(t, sp.S.Reals), None),
                ('t', sp.Gt(t, 2), None), ('t', sp.Ge(t, sp.pi), None)):
            with self.subTest(condition=condition):
                self.assertEqual(lower_bound(axis, encode(condition)), expected)

    def test_working_set_admission_and_nested_linux_limits(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from signallab_pc import resources

        for count, options in ((False, {}), (-1, {}), (2, dict(live_arrays=0)),
                               (2, dict(fraction_of_available=.81)), (3, dict(bytes_per_sample=0))):
            with self.assertRaises(ValueError):
                resources.ensure_working_set(count, **options)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            scope = root/'cgroup'
            for text in ('1:cpu:/', '0::relative', '0::/../outside'):
                scope.write_text(text, encoding='ascii')
                self.assertIsNone(resources._linux_memory_headroom(scope, root))
            scope.write_text('0::/group/child', encoding='ascii')
            child = root/'group'/'child'
            child.mkdir(parents=True)
            for path, cap, used in ((child, 'max', 0), (child.parent, '1000', 800), (root, '5000', 1200)):
                (path/'memory.max').write_text(cap, encoding='ascii')
                (path/'memory.current').write_text(str(used), encoding='ascii')
            self.assertEqual(resources._linux_memory_headroom(scope, root), 200)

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
