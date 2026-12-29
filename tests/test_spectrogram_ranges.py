"""Reference tones and automatic frequency bounds for transient spectra."""
import unittest

import numpy as np
from matplotlib.figure import Figure

from signallab_pc.spectrogram_image import SpectrogramImage, configure_frequency_range


class SpectrogramRanges(unittest.TestCase):
    def image(self, grid):
        axis = Figure(figsize=(6, 8)).subplots()
        frequencies = np.arange(len(grid))*10.
        return SpectrogramImage(axis, grid, (np.arange(grid.shape[1]), frequencies),
                                (-.5, grid.shape[1]-.5, -5., frequencies[-1]+5.), (0., 1.))

    def test_silence_broadband_and_nyquist_peak(self):
        for grid, expected in ((np.zeros((101, 3)), (-5, 1005)),
                               (np.ones((101, 3)), (-5, 1005)),
                               (np.eye(101, 3, k=-100), (975, 1005))):
            image = self.image(grid)
            configure_frequency_range(image.axes, image, scale='amplitude')
            self.assertEqual(tuple(image.axes.get_ylim()), expected)

    def test_transient_and_weak_peak_survive_in_each_unit(self):
        db = np.full((101, 4), -100.)
        db[12, 1] = 0
        db[86, 3] = -55
        for scale, matrix in [('amplitude_db', db), ('amplitude', 10**(db/20)), ('power', 10**(db/10))]:
            original = matrix.copy()
            image = self.image(matrix)
            configure_frequency_range(image.axes, image, scale=scale)
            self.assertEqual(tuple(image.axes.get_ylim()), (75, 905))
            np.testing.assert_array_equal(matrix, original)

    def test_reference_lines_stop_at_nyquist_and_ticks_follow_zoom(self):
        image = self.image(np.ones((101, 3)))
        axis = image.axes
        configure_frequency_range(axis, image, scale='power', dtmf=True)
        tones = [697, 770, 852, 941]
        self.assertEqual([line.get_ydata()[0] for line in axis.lines], tones)
        axis.set_ylim(650, 950)
        np.testing.assert_array_equal(axis.get_yticks(), tones)
        axis.set_ylim(715, 680)
        ticks = axis.get_yticks()
        self.assertGreaterEqual(len(ticks), 2)
        self.assertEqual((ticks[0], ticks[-1]), (680, 715))
