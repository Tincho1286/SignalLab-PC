import unittest

import numpy as np
from matplotlib.figure import Figure

from signallab_pc.model import Signal
from signallab_pc.operations import dft
from signallab_pc.phase_display import display_phase
from signallab_pc.plot_inspection import values
from signallab_pc.probe_data import Trace
from signallab_pc.result_table import ResultRows
from signallab_pc.signal_figure import draw_signal_figure


class DFTPhaseDisplay(unittest.TestCase):
    def test_two_lines_and_roundoff_agree_across_views(self):
        n = np.arange(64)
        for scale in (1., 1e-180, 1e180):
            with self.subTest(scale=scale):
                source = dft(Signal(scale*np.cos(np.pi*n/4)), centered=True)
                raw = source.values.copy()
                fig = Figure()
                draw_signal_figure(fig, [source], polar=True, select_indices=lambda v: np.arange(len(v)))
                axis = fig.axes[1]
                artist = axis.containers[0].markerline
                xs, ys = artist.get_data()
                np.testing.assert_allclose(xs, [-np.pi/4,np.pi/4], atol=1e-14)
                np.testing.assert_allclose(ys, 0, atol=2e-14)
                trace = Trace(axis,artist,'phase',np.asarray(xs),np.asarray(ys))
                _, phases, _ = values(trace)
                np.testing.assert_array_equal(np.flatnonzero(np.isfinite(phases)), [24,40])
                rows = ResultRows()
                rows.set_source(source)
                for index in range(64):
                    phase = trace.sample_point(index)[1]
                    if index in (24,40):
                        self.assertAlmostEqual(phase,float(rows.value(index,4)),delta=1e-14)
                    else:
                        self.assertTrue(np.isnan(phase))
                        self.assertEqual(rows.value(index,4,exact=False),'N/D')
                        self.assertEqual(float(rows.value(index,3)),abs(raw[index]))
                np.testing.assert_array_equal(raw,source.values)

    def test_weak_tone_and_independent_display_subsets(self):
        n = np.arange(256)
        spectrum = dft(Signal(1 + 1e-11j*np.exp(2j*np.pi*7*n/256)))
        self.assertAlmostEqual(display_phase(spectrum,spectrum.values[[7]])[0],np.pi/2,delta=2e-5)
        self.assertTrue(np.isnan(display_phase(spectrum,np.array([1e-16j]))[0]))
        raw = Signal([1,1e-180j,0])
        np.testing.assert_allclose(display_phase(raw,raw.values),[0,np.pi/2,np.nan])
