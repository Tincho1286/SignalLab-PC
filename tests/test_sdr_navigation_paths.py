"""Spectral navigation and live measurements using synthetic data."""
from types import SimpleNamespace
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from test_desktop_session import DesktopSessionFixture
from signallab_pc.sdr_spectrum_navigation import FrequencyTicks, SpectrumNavigator, overview_samples
from signallab_pc.sdr_view import SdrView, spectrum_amplitude


class Navigation(unittest.TestCase):
    def test_short_live_axes_keep_the_full_scientific_label(self):
        from signallab_pc.plot_view import fit_axis_labels
        from signallab_pc.signal_plot import vertical_axis_name

        figure = Figure(figsize=(4.7, 2.1), layout='constrained')
        canvas = FigureCanvasAgg(figure)
        axis, _ = figure.subplots(2, 1, height_ratios=(5, 1.25))
        label = 'Amplitud relativa al pico (dB)'
        axis.set_ylabel(label)
        canvas.draw()
        fit_axis_labels(canvas, use_axis_height=True)
        canvas.draw()
        self.assertEqual(vertical_axis_name(axis), label)
        self.assertLessEqual(axis.yaxis.label.get_window_extent(canvas.get_renderer()).height, axis.bbox.height)
        figure.set_size_inches(8, 7)
        canvas.draw()
        fit_axis_labels(canvas, use_axis_height=True)
        self.assertEqual(axis.get_ylabel(), label)

    def setUp(self):
        fig=Figure()
        canvas=FigureCanvasAgg(fig)
        self.main,self.mini=fig.subplots(2)
        self.nav=SpectrumNavigator(canvas,None)
        self.nav.mount(self.main,self.mini,(0,100),.5)

    def event(self,x,**kwargs):
        px,py=self.mini.transData.transform((x,0))
        return SimpleNamespace(x=px,y=py,inaxes=self.mini,xdata=x,button=1,
                               key=kwargs.get('key'),dblclick=kwargs.get('double',False),
                               step=kwargs.get('step',0))

    def check(self,start,end):
        np.testing.assert_allclose(self.main.get_xlim(),[start,end])
        np.testing.assert_allclose([self.nav.region.get_x(),self.nav.region.get_width()],
                                   [start,end-start])

    def drag(self,x,y,**kwargs):
        self.nav.press(self.event(x,**kwargs))
        self.nav.release(self.event(y))

    def test_drag_resize_pan_and_reverse(self):
        self.drag(70,20)
        self.check(20,70)
        self.drag(20,30)
        self.check(30,70)
        self.drag(70,90)
        self.check(30,90)
        self.drag(55,110)
        self.check(40,100)
        self.drag(60,80,key='shift')
        self.check(60,80)
        self.drag(80,55)
        self.check(60,61)
        self.nav.press(self.event(15,double=True))
        self.check(0,100)

    def test_returning_to_start_reverts_preview(self):
        self.nav.apply(20,80)
        for x in (5,20,50,80):
            self.nav.press(self.event(x))
            self.nav.motion(self.event(x+10))
            self.assertNotEqual(self.main.get_xlim(),(20,80))
            self.nav.release(self.event(x))
            self.check(20,80)

    def test_wheel_and_external_zoom_follow_new_band(self):
        self.nav.scroll(self.event(25,step=1))
        self.check(5,85)
        self.main.set_xlim(60,40)
        self.check(40,60)
        self.nav.scroll(self.event(75,step=-1))
        self.check(62.5,87.5)
        self.assertEqual(self.nav.visible_slice(np.arange(101)),slice(62,89))
        self.nav.detach()
        self.main.set_xlim(0,10)
        self.assertEqual(self.nav.artists,())
        self.assertEqual(self.nav.visible_slice(np.arange(10)),slice(None))
        self.nav.update(np.arange(3),np.ones(3))
        self.nav.mount(self.main,self.mini,(100,300),1)
        self.check(225,275)
        self.nav.detach(reset=True)
        self.assertEqual(self.nav.fractions,(0,1))

    def test_overview_preserves_last_partial_block(self):
        x=np.arange(101)
        y=np.zeros(101)
        y[[0,20,98,99]]=[np.nan,10,-50,80]
        a,b=overview_samples(x,y,12)
        self.assertEqual((a[0],a[-1]),(0,100))
        np.testing.assert_equal(b,y[a])
        self.assertTrue({20,98,99}.issubset(a))
        self.nav.update(x,y)
        self.nav.update(x,y)
        lo,hi=self.mini.get_ylim()
        self.assertLessEqual(lo,-50)
        self.assertGreaterEqual(hi,80)
        self.nav.update(x,np.full(101,np.nan),reset_scale=True)
        self.assertTrue(np.isfinite(self.mini.get_ylim()).all())

    def test_ticks_preserve_sub_hertz_offsets(self):
        fmt=FrequencyTicks()
        fmt.set_locs([])
        self.assertEqual(fmt(-0.),'0 Hz')
        fmt.set_locs([-1000])
        self.assertEqual(fmt(-1000),'−1 kHz')
        fmt.set_locs([102700000,102700000.25])
        self.assertNotEqual(fmt(102700000),fmt(102700000.25))


class Monitor(DesktopSessionFixture):
    def setUp(self):
        super().setUp()
        self.view=SdrView(embedded=True)
        self.addCleanup(self.view.deleteLater)

    def frame(self, size=64, **measurements):
        from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext
        from signallab_pc.sdr_acquisition import DisplayFrame

        context = ExperimentalContext(ExperimentalClock(64000.), center_hz=100e6,
                                      amplitude_units='V', full_scale=2.)
        freq = np.fft.fftshift(np.fft.fftfreq(size, 1/64000))
        values = np.linspace(.1, 1., size).astype(complex)
        density = abs(values)**2 / 1000
        return DisplayFrame(0, values, context, freq, values, density,
                            np.stack([density, density]), (0, 64), measurements)

    def test_waterfall_switches_between_clock_and_update_history(self):
        view = self.view
        view.configure_monitor('waterfall')
        frame = self.frame()
        view.update_frame(frame)
        image = view._artists[0]
        np.testing.assert_allclose(image._signallab_cell_centers[1], [-.001, 0])
        view._vertical_from_dialog('manual', (-.001, 0))
        paced = replace(frame, measurements={'waterfall_paced': True, 'waterfall_capacity': 4})
        view.update_frame(paced)
        self.assertEqual(view.axes.get_ylabel(), 'Actualizaciones anteriores')
        self.assertEqual(view.vertical_mode.currentData(), 'auto')
        image = view._artists[0]
        np.testing.assert_equal(image._signallab_cell_centers[1], [-3, -2, -1, 0])
        self.assertTrue(np.isnan(image._signallab_scientific_grid[:2]).all())
        view.update_frame(replace(paced, measurements={'waterfall_paced': True, 'waterfall_capacity': 2}))
        self.assertEqual(tuple(image.get_extent()[2:]), (-1.5, .5))
        view.update_frame(frame)
        self.assertIn('(s)', view.axes.get_ylabel())
        np.testing.assert_allclose(view.axes.get_ylim(), [-.001, 0])

    def test_receiver_caption_and_padded_history_keep_physical_values(self):
        view = self.view
        view.mode.setCurrentIndex(view.mode.findData('radio'))
        frame = self.frame(fft_bin_spacing_hz=1000, fft_window='hann',
                           sampled_spectrum=True, waterfall_paced=True,
                           median_density_dbfs_hz=-91.5, waterfall_capacity=2)
        config = {'driver_iq_format': 'CF32', 'effective': {'channel': 1, 'antenna': 'A'},
                  'rx_route': {'mode': 'RX'}}
        receiver = replace(frame.context, bandwidth_hz=32000, configuration_json=json.dumps(config))
        view.update_frame(replace(frame, receiver_context=receiver))
        for label in ('RX2 (RX)', 'Puerto · A', 'CF32', '0.032 MHz', 'FFT en ventanas espaciadas',
                      'Mediana PSD · -91.5 dBFS/Hz', 'potencia media por actualización'):
            self.assertIn(label, view.spectral_span.full_text)
        np.testing.assert_allclose(view._radio_image._signallab_scientific_grid,
                                   10*np.log10(frame.waterfall), rtol=1e-6)
        view.update_frame(replace(frame, measurements={'waterfall_paced': True, 'waterfall_capacity': 5}))
        self.assertEqual(len(view.radio_waterfall.images), 1)
        self.assertTrue(np.isnan(view._radio_image._signallab_scientific_grid[:3]).all())
        self.assertNotIn('RX2', view.spectral_span.full_text)
        view.update_frame(replace(frame, measurements={'waterfall_capacity': 5}))
        self.assertEqual(view.radio_waterfall.get_ylabel(), 'Ventanas anteriores')

    def test_manual_time_bounds_validate_and_convert_to_peak_and_full_scale(self):
        view = self.view
        view.configure_monitor('time')
        view._vertical_changed()
        frame = self.frame(rms=.2, power=.04)
        view.update_frame(frame)
        self.assertIn('RMS acumulado', view.spectral_span.full_text)
        view.vertical_mode.setCurrentIndex(view.vertical_mode.findData('manual'))
        initial = view.axes.get_ylim()
        for low, high in [('2', '1'), ('invalid', '1')]:
            view.vertical_min.setText(low)
            view.vertical_max.setText(high)
            view._vertical_changed()
            self.assertEqual(view.axes.get_ylim(), initial)
        view.vertical_min.setText('.1')
        view.vertical_max.setText('1')
        view._vertical_changed()
        view.scale.setCurrentIndex(view.scale.findData('relative'))
        np.testing.assert_allclose(view.axes.get_ylim(), [-20, 0])
        view.scale.setCurrentIndex(view.scale.findData('full_scale'))
        np.testing.assert_allclose(view.axes.get_ylim(), 20*np.log10([.05, .5]))
        view.update_frame(replace(frame, context=replace(frame.context, full_scale=None)))
        self.assertEqual(view.scale.currentData(), 'auto')
        np.testing.assert_allclose(view.axes.get_ylim(), [.1, 1])
        view.vertical_mode.setCurrentIndex(view.vertical_mode.findData('auto'))
        self.assertTrue(view.axes.get_autoscaley_on())

    def test_missing_fft_keeps_last_trace_and_dense_zoom_retains_peak(self):
        view = self.view
        view.configure_monitor('fft')
        frame = self.frame(16384)
        empty = replace(frame, frequencies_hz=np.empty(0), fft=np.empty(0))
        view.update_frame(empty)
        self.assertIn('Esperando', view.spectral_span.full_text)
        frame.fft[8192] = 10
        view.scale.setCurrentIndex(view.scale.findData('linear'))
        view.update_frame(frame)
        line = view._artists[0]
        view._refresh_spectrum_curves()
        self.assertLess(len(line.get_xdata()), len(frame.fft))
        self.assertEqual(max(line.get_ydata()), 10)
        view.update_frame(empty)
        self.assertIs(view._artists[0], line)
        self.assertEqual(max(line.get_ydata()), 10)

    def test_waterfall_holds_short_dips_and_recovers(self):
        view=self.view
        view.configure_monitor('waterfall')
        self.assertEqual(view.mode.currentData(),'waterfall')
        for value,span in [('401',90),('120',120)]:
            view.range_db.setText(value)
            self.assertEqual(view.waterfall_span(),span)
        self.assertEqual(view._waterfall_top(np.array([np.nan])),0)
        with patch('signallab_pc.sdr_view.monotonic',side_effect=[0,1,4,5,6,11,12]):
            self.assertEqual([view._waterfall_top(np.array([p],dtype=float)) for p in
                              [-33,-60,-60,-34,-62,-62,-17,np.nan]],
                             [-30,-30,-30,-30,-30,-60,-15,-15])

    def test_time_and_real_amplitude(self):
        view=self.view
        view.configure_monitor('time')
        view.time_axis.setCurrentIndex(view.time_axis.findData('auto'))
        for rate,unit in [(1e7,'µs'),(1e4,'ms'),(10,'s')]:
            x,label=view.temporal_axis(11,rate)
            self.assertIn('('+unit+')',label)
            self.assertAlmostEqual(x[-1],1.)
        ctx=SimpleNamespace(representation='real',full_scale=2.,amplitude_units='V')
        ys,names,label=view.temporal_values(np.array([-1.,0.]),ctx)
        self.assertEqual(names,('x',))
        self.assertIn('V',label)
        np.testing.assert_equal(ys[0],[-1.,0.])

    def test_dft_modes_and_power_average(self):
        self.view.enable_dft_views()
        self.view.configure_monitor('dft')
        self.assertEqual(self.view.mode.count(),2)
        frame=SimpleNamespace(measurements={'fft_enbw_hz':4.,'trace_windows':5},
                              fft=np.array([3+4j]),waterfall=np.array([[1.],[9.]]),
                              trace_peak=None,trace_average=None)
        for trace,expected,count in [('instant',5,1),('peak',6,2),('average',np.sqrt(20),2)]:
            data,n=spectrum_amplitude(frame,trace)
            self.assertEqual(n,count)
            self.assertAlmostEqual(data[0],expected)
        frame.trace_average=np.array([16.])
        data,n=spectrum_amplitude(frame,'average')
        self.assertEqual((data[0],n),(8,5))
