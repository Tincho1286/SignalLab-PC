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
