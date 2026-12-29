"""Vertical display policy must preserve observations and horizontal zoom."""
import unittest

from matplotlib.figure import Figure
import numpy as np

from signallab_pc.plot_scale import apply_stable_scale, set_vertical_detail, set_vertical_range


class PlotScaleContracts(unittest.TestCase):
    def test_invalid_ranges_never_change_the_current_view(self):
        axis = Figure().subplots()
        axis.set_yscale('log')
        axis.set_ylim(1, 10)
        for mode, bounds in [('bad', None), ('manual', None), ('manual', (1, 1)),
                             ('manual', (0, 2)), ('manual', (1, np.inf))]:
            with self.assertRaises(ValueError):
                set_vertical_range(axis, mode, bounds)
            self.assertEqual(tuple(axis.get_ylim()), (1, 10))

    def test_detail_respects_manual_shared_limits_and_horizontal_zoom(self):
        figure = Figure()
        first, second = figure.subplots(2, sharey=True)
        first.plot([1., 4., 10.])
        second.plot([-1., 3., 2.])
        first.set_xlim(.5, 1.5)
        set_vertical_range(first, 'manual', (-2, 5), remember=False)
        set_vertical_detail(figure, True)
        self.assertEqual(apply_stable_scale(figure), [])
        for axis in (first, second):
            self.assertEqual(tuple(axis.get_ylim()), (-2, 5))
        set_vertical_range(second, 'auto', remember=False)
        self.assertGreater(first.get_ylim()[1], 10.)
        self.assertEqual(tuple(first.get_xlim()), (.5, 1.5))

    def test_precomputed_ranges_switch_without_modifying_samples(self):
        figure = Figure()
        axis = figure.subplots()
        samples = [-180, -10, 0]
        line, = axis.plot(samples)
        axis._signallab_auto_y = (-60, 3)
        axis._signallab_full_y = (-190, 3)
        for detail, low in ((True, -190), (False, -60)):
            set_vertical_detail(figure, detail)
            self.assertEqual(tuple(axis.get_ylim()), (low, 3))
            np.testing.assert_array_equal(line.get_ydata(), samples)

    def test_decibel_focus_only_for_isolated_deep_nulls(self):
        figure = Figure()
        axis = figure.subplots()
        axis.set_title('Magnitud (dB)')
        axis.plot([np.nan])
        axis.scatter([0, 1], [-50, 0])
        self.assertEqual(apply_stable_scale(figure), [])
        line, = axis.plot(np.linspace(-50, 0, 100))
        self.assertEqual(apply_stable_scale(figure), [])
        line.set_ydata(np.r_[-240, np.linspace(-50, 0, 99)])
        axis.relim()
        self.assertEqual(apply_stable_scale(figure), [axis])
        self.assertGreater(axis.get_ylim()[0], -100)
        line.set_ydata(np.linspace(-50, 0, 100))
        axis.relim()
        self.assertEqual(apply_stable_scale(figure), [])
        self.assertLess(axis.get_ylim()[0], -50)
        self.assertIsNone(axis._signallab_stable_y)
