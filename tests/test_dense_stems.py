"""Render dense discrete traces with gaps and inspect the original values."""
from unittest import TestCase
from unittest.mock import patch
from io import BytesIO

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from signallab_pc import signal_plot
from signallab_pc.model import Signal
from signallab_pc.probe_data import collect


class DenseStems(TestCase):
    def test_original_index_and_phase_component_survive_redraw(self):
        figure = Figure()
        axis = figure.subplots()
        source = Signal([1,1j,-1],origin=-1)
        stems = signal_plot.plot_samples(axis,source.axis,source.values.real,discrete=True,
                                         source=source,component='real',label='x')
        signal_plot.configure_signal_axis(axis,source)
        signal_plot.update_sample_component(stems,source,'imag',source.values.imag)
        self.assertEqual(collect(figure)[0].point(0),(0,1))
        self.assertEqual(axis.format_coord(0,0),'n = 0 · x = 1')
        self.assertEqual(axis.format_coord(np.nan,0),'')
        self.assertIn('sin muestra',axis.format_coord(2,0))
        axis.bar([0],[2])
        self.assertEqual(axis.format_coord(0,0),'n = 0 · x = 1')

    def test_dense_component_changes_and_removal_keep_exact_readings(self):
        figure = Figure()
        axis = figure.subplots()
        x = np.arange(10000)
        source = Signal(np.exp(1j*x/37))
        stems = signal_plot.plot_samples(axis,x,source.values.real,discrete=True,
                                         source=source,component='real',label='x')
        signal_plot.configure_signal_axis(axis,source)
        signal_plot.update_sample_component(stems,source,'imag',source.values.imag)
        self.assertEqual(collect(figure)[0].point(7777),(7777,source.values[7777].imag))
        self.assertIn(f'{source.values[7777].imag:.7g}',axis.format_coord(7777,0))
        self.assertIn('sin muestra',axis.format_coord(10000,0))
        axis.set_xlim(7770,7780)
        np.testing.assert_array_equal(stems.markerline.get_ydata(),source.values.imag[stems.markerline.get_xdata().astype(int)])
        stems.remove()
        axis.set_xlim(0,10)
        self.assertFalse(collect(figure))

    def test_dense_hold_keeps_every_transition_and_never_anticipates(self):
        figure = Figure()
        axis = figure.subplots()
        x = np.arange(6000)
        source = Signal(x%3,domain='continuous',step=.01,units='s',
                        metadata={'operation':'reconstruction','method':'zoh'})
        line, = signal_plot.plot_samples(axis,source.axis,source.values.real,source=source,component='real')
        self.assertEqual(len(line.get_xdata()),len(x))
        trace, = collect(figure)
        self.assertEqual(trace.point(54.999)[:2],(54.999,5499%3))
        self.assertEqual(trace.point(55)[:2],(55,5500%3))

    def test_frequency_overlay_checks_units_and_expands_single_bin(self):
        figure = Figure()
        axis = figure.subplots()
        spectrum = Signal([4],origin=1200,step=20,units='Hz',domain='frequency')
        signal_plot.validate_overlay([])
        signal_plot.configure_frequency_overlay([axis],[spectrum])
        self.assertEqual(axis.get_xlim(),(1190,1210))
        with self.assertRaisesRegex(ValueError,'mismo dominio'):
            signal_plot.configure_frequency_overlay([axis],[spectrum,Signal([4])])
        for group in ([],[Signal([4])]):
            with self.assertRaisesRegex(ValueError,'frecuencia'):
                signal_plot.configure_frequency_overlay([axis],group)
        self.assertEqual(axis.get_xlim(),(1190,1210))
        signal_plot.plot_impulse_areas(axis,[],'vacía')
        self.assertEqual(len(axis.containers),0)

    def test_index_overlay_refuses_unrepresentable_separation(self):
        axis = Figure().subplots()
        signal_plot.plot_samples(axis,[0,1],[1,2],discrete=True)
        with self.assertRaisesRegex(ValueError,'orígenes'):
            signal_plot.plot_samples(axis,[2**53,2**53+1],[1,2],discrete=True)
        axis = Figure().subplots()
        signal_plot.plot_samples(axis,[2**53,2**53+1],[1,2],discrete=True)
        with self.assertRaisesRegex(ValueError,'rango conjunto'):
            signal_plot.plot_samples(axis,[0,1],[1,2],discrete=True)
        self.assertEqual(len(axis.containers),1)
        self.assertEqual(collect(axis.figure)[0].point(1),(2**53+1,2))

    def test_interleaved_extrema_keep_ties_and_partial_buckets_in_traversal_order(self):
        signal=np.zeros(400019,dtype=complex)
        signal[3::81]=2-3j
        signal[4::81]=-5+4j
        signal[-5]=30-50j
        for view in (signal.real,signal.imag,signal.real[::-1],signal.imag[::-1]):
            selected=signal_plot._envelope_indices(view,2,len(view)-1,2410)
            expected=signal_plot._envelope_indices(view.copy(),2,len(view)-1,2410)
            np.testing.assert_array_equal(selected,expected)
            self.assertIn(np.argmax(np.abs(view)),selected)
            self.assertTrue(np.all(np.diff(selected)>0))

    def build(self,size):
        fig=Figure(figsize=(6,3),dpi=100)
        FigureCanvasAgg(fig)
        axis=fig.add_subplot()
        x=np.arange(size)
        y=np.sin(x/71)
        y[408],y[409]=4,-5
        stems=signal_plot.plot_samples(axis,x,y,discrete=True,color='#12adeb',
                                        label='Test',source=Signal(y),component='real')
        axis.legend()
        fig.canvas.draw()
        return fig,axis,stems,y

    def test_fractional_probe_and_zoom_do_not_promote_full_integer_axis(self):
        fig,axis,stems,y=self.build(250000)
        trace=collect(fig)[0]
        search=np.searchsorted
        def bounded(data,value,*args,**kwargs):
            if isinstance(data,np.ndarray) and data.size==len(y) and data.dtype.kind in 'iu':
                self.assertNotEqual(np.asarray(value).dtype.kind,'f')
            return search(data,value,*args,**kwargs)
        with patch.object(np,'searchsorted',bounded):
            axis.set_xlim(407.9,409.1)
            np.testing.assert_array_equal(stems.markerline.get_xdata(),[407,408,409,410])
            for x,i in [(408.4,408),(408.6,409),(249998.9,249999)]:
                self.assertEqual(trace.point(x),(i,y[i]))

    def check_gaps(self,stems):
        paths=stems.stemlines.get_paths()
        self.assertEqual(len(paths),1)
        self.assertFalse(paths[0].should_simplify)
        vertices=paths[0].vertices
        x,y=stems.markerline.get_data()
        np.testing.assert_array_equal(vertices[0::3,0],x)
        np.testing.assert_array_equal(vertices[1::3,0],x)
        np.testing.assert_array_equal(vertices[0::3,1],0.)
        np.testing.assert_array_equal(vertices[1::3,1],y)
        self.assertTrue(np.isnan(vertices[2::3]).all())

    def test_dense_curve_and_legend_keep_samples_separate(self):
        fig,axis,stems,y=self.build(1000)
        self.check_gaps(stems)
        np.testing.assert_array_equal(stems.markerline.get_ydata(),y)
        self.assertEqual([t.get_text() for t in axis.legend_.get_texts()],['Test'])
        self.assertLess(axis.get_ylim()[0],-5)
        self.assertGreater(axis.get_ylim()[1],4)
        buffer=BytesIO()
        fig.savefig(buffer,format='svg')
        self.assertIn(b'<svg',buffer.getvalue())

    def test_screen_envelope_preserves_sign_peaks_and_gaps_without_rasterizing_export(self):
        # Desktop theme changes persist in matplotlib's process-wide defaults.
        # Pin each reference palette and check that the gaps reveal it exactly.
        for color,expected in [('#ffffff',(255,255,255)),('#121b2d',(18,27,45))]:
            with self.subTest(facecolor=color):
                self.check_screen_envelope(color,expected)

    def check_screen_envelope(self,color,background):
        fig=Figure(figsize=(6,3),dpi=100,facecolor=color)
        FigureCanvasAgg(fig)
        axis=fig.add_axes([0,0,1,1])
        axis.set_axis_off()
        x=np.r_[0:20000,40000:60000]
        y=np.where(x<20000,1.,-1.)
        y[10000:10002]=[2.,-2.]
        stems=signal_plot.plot_samples(axis,x,y,discrete=True,color='#ff0000',channel_panel=True)
        stems.markerline.set_visible(False)
        axis.set_xlim(0,60000)
        axis.set_ylim(-3,3)
        renderer=fig.canvas.get_renderer()
        def pixel(col,row):
            return tuple(np.asarray(fig.canvas.buffer_rgba())[299-row,col,:3])
        red=(255,0,0)
        with patch.object(renderer,'draw_image',wraps=renderer.draw_image) as draw_image:
            fig.canvas.draw()
            draw_image.assert_called_once()
            self.assertEqual(pixel(50,175),red)
            self.assertEqual(pixel(50,125),background)
            self.assertEqual(pixel(450,125),red)
            self.assertEqual(pixel(450,175),background)
            for row in (75,225):
                self.assertEqual(pixel(100,row),red)
            for row in (125,175):
                self.assertEqual(pixel(300,row),background)
            axis.invert_yaxis()
            fig.canvas.draw()
            self.assertEqual(pixel(50,125),red)
            self.assertEqual(pixel(450,175),red)
            axis.set_xlim(9990,10010)
            fig.canvas.draw()
            self.assertEqual(draw_image.call_count,2)
            self.assertEqual(pixel(300,75),red)
            self.assertEqual(pixel(315,75),background)
        axis.set_xlim(0,60000)
        buffer=BytesIO()
        fig.savefig(buffer,format='svg')
        self.assertNotIn(b'<image',buffer.getvalue())
        self.check_gaps(stems)

    def test_pixel_budget_keeps_adjacent_extrema_and_exact_readout(self):
        fig,axis,stems,y=self.build(10000)
        self.check_gaps(stems)
        shown=stems.markerline.get_xdata()
        self.assertLess(len(shown),3000)
        self.assertTrue({0,408,409,9999}.issubset(set(shown)))
        missing=next(n for n in range(len(y)) if n not in shown)
        trace=collect(fig)[0]
        self.assertEqual(trace.point(missing+.01),(missing,y[missing]))
        axis.set_xlim(415,400)
        self.check_gaps(stems)
        self.assertTrue(set(range(400,416)).issubset(set(stems.markerline.get_xdata())))
        with patch.object(signal_plot,'_envelope_indices',side_effect=AssertionError('duplicate scan')):
            axis.set_xlim(400,415)
        axis.set_xlim(20000,21000)
        self.assertFalse(stems.stemlines.get_paths())
        axis.set_xlim(9999,10001)
        self.assertIn(9999,stems.markerline.get_xdata())
        axis.set_xlim(-20,-10)
        self.assertFalse(stems.stemlines.get_paths())
        axis.set_xlim(-10,0)
        self.assertIn(0,stems.markerline.get_xdata())
        axis.set_xlim(-1,10000)
        self.check_gaps(stems)
        self.assertEqual(trace.point(409.1),(409,-5.))
