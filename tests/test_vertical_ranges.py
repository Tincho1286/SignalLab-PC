import unittest

from matplotlib.figure import Figure
from numpy.testing import assert_allclose

from signallab_pc.plot_scale import set_vertical_range
from signallab_pc.vertical_ranges import Ordinate, ordinate, restore_ranges


class VerticalRangeTests(unittest.TestCase):
    def test_reference_changes_and_unrepresentable_bounds(self):
        linear = Ordinate('magnitude')
        db = Ordinate('magnitude', db=True)
        relative = Ordinate('magnitude', db=True, reference=10)
        assert_allclose(db.convert((-40, 0), relative), (-60, -20))
        assert_allclose(relative.convert((-20, 0), linear), (1, 10))
        assert_allclose(linear.convert((0, 1e-18), db), (-420, -360))
        self.assertIsNone(linear.convert((-3, 0), db))
        self.assertIsNone(db.convert((0, 10000), linear))
        self.assertIsNone(db.convert((-10000, -9999), linear))
        self.assertIsNone(db.convert((-20, 0), Ordinate('magnitude', factor=10)))

    def test_labels_preserve_quantity_and_power_convention(self):
        axis = Figure().subplots()
        axis.set_title('Temperatura')
        for label, expected in (
            ('', Ordinate('Temperatura')),
            ('Fase (rad)', Ordinate('fase (rad)')),
            ('Magnitud relativa (dB)', Ordinate('relative_magnitude', db=True)),
            ('|H|', Ordinate('magnitude')),
            ('Potencia en dB', Ordinate('potencia', db=True, factor=10)),
            ('Densidad · dB', Ordinate('densidad', db=True, factor=10)),
            ('Energía', Ordinate('energía', factor=10)),
        ):
            with self.subTest(label=label):
                axis.set_ylabel(label)
                self.assertEqual(ordinate(axis), expected)

    def test_two_panels_survive_rebuild_without_overwriting_zoom(self):
        figure = Figure()
        first, second = figure.subplots(2)
        for axis in (first, second):
            axis.set_ylabel('Magnitud')
        set_vertical_range(first, 'manual', (.1, 10))
        set_vertical_range(second, 'manual', (1, 100))
        figure.clear()
        first, second = figure.subplots(2)
        for axis in (first, second):
            axis.set_ylabel('Magnitud (dB)')
        restore_ranges(figure)
        assert_allclose(first.get_ylim(), (-20, 20))
        assert_allclose(second.get_ylim(), (0, 40))
        first.set_ylim(-5, 5)
        restore_ranges(figure)
        self.assertEqual(first.get_ylim(), (-5, 5))
        set_vertical_range(first, 'auto')
        set_vertical_range(second, 'full')
        figure.clear()
        first, second = figure.subplots(2)
        for axis in (first, second):
            axis.set_ylabel('Magnitud')
            axis._signallab_auto_y = (0, 1)
            axis._signallab_full_y = (0, 50)
        restore_ranges(figure)
        self.assertTrue(first.get_autoscaley_on())
        self.assertEqual(second.get_ylim(), (0, 50))

    def test_frequency_units_and_colorbar_do_not_shift_panel_index(self):
        figure = Figure()
        image = figure.add_subplot(211).imshow([[0, 1]])
        colorbar = figure.colorbar(image)
        colorbar.ax._signallab_ordinate = Ordinate('frequency')
        axis = figure.add_subplot(212)
        axis._signallab_ordinate = Ordinate('frequency')
        set_vertical_range(axis, 'manual', (500, 1500))
        figure.clear()
        axis = figure.subplots()
        axis._signallab_ordinate = Ordinate('frequency', multiplier=.001)
        restore_ranges(figure)
        assert_allclose(axis.get_ylim(), (.5, 1.5))

    def test_negative_range_is_retained_across_unavailable_db_view(self):
        figure = Figure()
        axis = figure.subplots()
        axis.set_ylabel('Amplitud')
        set_vertical_range(axis, 'manual', (-2, -1))
        figure.clear()
        axis = figure.subplots()
        axis.set_ylabel('Amplitud en dB')
        restore_ranges(figure)
        self.assertTrue(axis.get_autoscaley_on())
        axis.set_ylabel('Amplitud')
        restore_ranges(figure)
        self.assertEqual(axis.get_ylim(), (-2, -1))
