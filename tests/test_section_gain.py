import unittest

import numpy as np

from signallab_pc.amplitude_design import with_section_gain
from signallab_pc.filters import Transfer


class SectionGainTests(unittest.TestCase):
    def test_delay_and_extreme_ratio_preserve_support(self):
        for initial, target in ((1e-250, -1e250), (-1e250, 1e-250), (2., 0.)):
            with self.subTest(initial=initial, target=target):
                h = Transfer.from_sos([[0, initial, initial / 2, 1, -.25, 0]])
                result = with_section_gain(h, target)
                np.testing.assert_allclose(result.sos[0, :3], [0, target, target/2],
                                           rtol=1e-15, atol=0)
                self.assertEqual(h.sos[0, 1], initial)

    def test_bad_gain_or_lost_coefficient_cannot_be_published(self):
        for h, gain in ((Transfer([1], [1]), 1),
                        (Transfer.from_sos([[0, 0, 0, 1, 0, 0]]), 1),
                        (Transfer.from_sos([[1, 0, 0, 1, 0, 0]]), 1j),
                        (Transfer.from_sos([[1, 1e-200, 0, 1, 0, 0]]), 1e-200),
                        (Transfer.from_sos([[1, 1e200, 0, 1, 0, 0]]), 1e200)):
            with self.subTest(gain=gain), self.assertRaises(ValueError):
                with_section_gain(h, gain)
