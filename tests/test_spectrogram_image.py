import unittest

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from signallab_pc.grid_probe import grid_trace
from signallab_pc.spectrogram_image import SpectrogramImage
from signallab_pc.stft_tools import logarithmic_magnitude


class SpectrogramRendering(unittest.TestCase):
    def test_real_map_matches_direct_dft_for_both_parities_including_nyquist(self):
        from signallab_pc.experimental_time_frequency import analyze_stft,stft_view_data
        from signallab_pc.model import Signal
        samples=np.array([2.,1.,-3.,4.,2.,-2.,1.,2.])
        for nfft in (8,9):
            result=analyze_stft(Signal(samples),8,0,nfft,'boxcar',boundary='tail')
            before=result['values'].copy()
            bins=np.arange(nfft//2+1)
            coeff=np.exp(-2j*np.pi*np.outer(bins,np.arange(8))/nfft)@samples/8
            weight=np.where((bins==0)|(2*bins==nfft),1,2)
            for mode,expected in [('amplitude',abs(coeff)*weight),('power',abs(coeff)**2*weight*8/nfft)]:
                view=stft_view_data(result,sides='one-sided',scale=mode,frequency_unit='rad')
                np.testing.assert_allclose(view.magnitude[:,0],expected,atol=1e-14)
                np.testing.assert_array_equal(result['values'],before)

    def test_zoom_reveals_neighbours_without_moving_or_changing_measurements(self):
        figure = Figure(figsize=(3, 2), dpi=100)
        canvas = FigureCanvasAgg(figure)
        axis = figure.subplots()
        values = np.full((500, 3000), -np.inf)
        values[411, 1551:1553] = [-93., 0.]
        image = SpectrogramImage(axis, values, (np.arange(3000), np.arange(500)),
                                 (-.5,2999.5,-.5,499.5), (-80.,0.))
        canvas.draw()
        tile = image.get_array()
        self.assertLessEqual(tile.size, 300*200)
        self.assertEqual(tile.max(), 0.)
        self.assertEqual(tile.min(), -80.)
        canvas.draw()
        self.assertIs(tile, image.get_array())
        trace = grid_trace(axis,image)
        self.assertEqual(trace.point(1551,411), (1551,411,-93.))
        self.assertEqual(trace.point(1552,411), (1552,411,0.))
        self.assertEqual(trace.point(1553,411)[2], -np.inf)
        axis.set_xlim(1553.5,1550.5)
        axis.set_ylim(410.5,411.5)
        image.set_clim(-100.,0.)
        canvas.draw()
        np.testing.assert_array_equal(image.get_array(), [[-93.,0.,-100.]])
        axis.set_xlim(-100,-50)
        canvas.draw()
        axis.set_xlim(-.5,2999.5)
        axis.set_ylim(-.5,499.5)
        figure.set_size_inches(5,3)
        canvas.draw()
        self.assertGreater(image.get_array().shape[1],tile.shape[1])
        self.assertEqual(image.get_array().max(),0.)
        self.assertIs(grid_trace(axis,image).values,values)

    def test_large_strided_complex_log_preserves_extreme_levels(self):
        maximum = np.finfo(float).max
        tiny = np.nextafter(0.,1.)
        source = np.tile([complex(maximum,maximum),0j,3+4j,complex(tiny,tiny)],(70000,1)).T
        expected = [np.log(maximum)+np.log(2)/2,-np.inf,np.log(5.),np.log(tiny)+np.log(2)/2]
        np.testing.assert_allclose(logarithmic_magnitude(source[:,::2]),np.tile(expected,(35000,1)).T)
