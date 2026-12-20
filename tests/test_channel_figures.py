"""Real detached channel figures, zoom, colour references and export."""
from io import BytesIO
from unittest import TestCase

import numpy as np
from PySide6.QtWidgets import QApplication,QWidget

from signallab_pc.channel_plot import ChannelPlot
from signallab_pc.model import Signal
from signallab_pc.plot_view import hide_plot


class ChannelFigures(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def make_plot(self,maps):
        owner=QWidget()
        plot=ChannelPlot(owner,maps=maps)
        self.addCleanup(owner.deleteLater)
        self.addCleanup(hide_plot,plot.canvas)
        return plot

    def render(self,plot):
        plot.canvas._signallab_window.resize(650,560)
        self.app.processEvents()
        self.app.processEvents()
        plot.canvas.draw()

    def check_layout(self,plot,count):
        axes=plot.figure.axes
        renderer=plot.canvas.get_renderer()
        bounds=[a.get_tightbbox(renderer) for a in axes if a.get_visible()]
        for axis in axes[:count]:
            self.assertGreater(axis.bbox.height/plot.canvas.devicePixelRatioF(),70)
        for index,box in enumerate(bounds):
            self.assertGreaterEqual(box.x0,-1)
            self.assertLessEqual(box.x1,plot.figure.bbox.width+1)
            self.assertGreaterEqual(box.y0,-1)
            self.assertLessEqual(box.y1,plot.figure.bbox.height+1)
            self.assertFalse(any(box.overlaps(other) for other in bounds[index+1:]))

    def test_map_zoom_and_reference_survive_paging_color_and_export(self):
        x=np.arange(64)*.002
        y=np.arange(-16,16)*375.
        data=[('Medición de entrada · sensor '+str(i)+' W'*32,x,y,
               -8.*i-np.add.outer(np.abs(y),x),'s','Hz',.002) for i in range(13)]
        plot=self.make_plot(True)
        plot.present(data)
        self.render(plot)
        self.assertEqual(plot.page.count(),2)
        self.assertEqual(len(plot.figure.axes),24)
        self.check_layout(plot,12)
        plot.figure.axes[0].set_xlim(.03,.08)
        plot.component.setCurrentIndex(1)
        self.render(plot)
        self.check_layout(plot,12)
        for k,axis in enumerate(plot.figure.axes[:12]):
            self.assertEqual(axis.get_xlim(),(.03,.08))
            self.assertEqual(axis.images[0].get_clim(),(-8*k-80,-8*k))
            self.assertIs(axis.images[0]._signallab_scientific_grid,data[k][3])
        plot.page.setCurrentIndex(1)
        self.render(plot)
        axis=plot.figure.axes[0]
        self.assertEqual(len(plot.figure.axes),2)
        self.assertTrue(axis.get_title().startswith('13 · '))
        self.assertEqual(axis.images[0].get_clim(),(-176,-96))
        self.assertEqual(axis.get_xlim(),(.03,.08))
        plot.component.setCurrentIndex(0)
        self.render(plot)
        self.assertIs(plot.figure.axes[0],axis)
        self.assertEqual(axis.images[0].get_clim(),(-80,0))
        self.assertIs(axis.images[0]._signallab_scientific_grid,data[12][3])
        buf=BytesIO()
        plot.canvas.print_figure(buf,format='svg')
        self.assertIn(b'<image',buf.getvalue())
        hide_plot(plot.canvas)
        plot.present(data[:2])
        self.render(plot)
        self.assertEqual(plot.page.count(),0)
        self.assertEqual(len(plot.figure.axes),4)
        self.assertEqual(sum(a.get_visible() for a in plot.figure.axes[2:]),1)

    def test_long_titles_fit_and_export_with_shared_time_labels(self):
        plot=self.make_plot(False)
        data=[({'title':'Captura de tensión · '+'registro '*15+str(i),'color':'#6688bb'},
               Signal(np.sin(np.arange(8192)/13)*10**(i*4),metadata={'amplitude_units':'mV'}))
              for i in range(4)]
        plot.present(data,'linked')
        self.render(plot)
        self.check_layout(plot,4)
        axes=plot.figure.axes
        self.assertEqual([a.get_xlabel() for a in axes],['','','','n'])
        for i,axis in enumerate(axes):
            self.assertIn('…',axis.get_title())
            self.assertTrue(axis.get_title().endswith(str(i)))
            self.assertEqual(axis._channel_name,data[i][0]['title'])
        axes[1].set_xlim(104,128)
        self.render(plot)
        for axis in axes:
            self.assertEqual(axis.get_xlim(),(104,128))
        buf=BytesIO()
        plot.canvas.print_figure(buf,format='svg')
        self.assertIn(b'<svg',buf.getvalue())
        self.render(plot)
        self.check_layout(plot,4)
        plot.present(data,'independent')
        self.render(plot)
        self.assertEqual([a.get_xlabel() for a in plot.figure.axes],['n']*4)
        self.check_layout(plot,4)

    def test_temporal_panels_keep_independent_zoom_and_release_space(self):
        plot=self.make_plot(False)
        data=[({'title':'Entrada','color':'#6688bb'},Signal(np.exp(1j*np.arange(80)*i))) for i in range(13)]
        with self.assertRaisesRegex(ValueError,'canal'):
            plot.present([])
        plot.present(data,'linked')
        self.render(plot)
        plot.figure.axes[0].set_xlim(5,12)
        plot.page.setCurrentIndex(1)
        self.render(plot)
        self.assertEqual(plot.figure.axes[0].get_xlim(),(5,12))
        self.assertEqual(plot.figure.axes[0].get_title(),'Entrada (13)')
        plot.present(data[:8],'independent')
        self.render(plot)
        limits=[(i,i+10) for i in range(8)]
        for axis,limit in zip(plot.figure.axes,limits,strict=True):
            axis.set_xlim(limit)
        plot.component.setCurrentIndex(1)
        self.render(plot)
        self.assertEqual([a.get_xlim() for a in plot.figure.axes],limits)
        self.check_layout(plot,8)
        plot.present(data,'overlay')
        self.render(plot)
        self.assertEqual(plot.page.count(),0)
        self.assertEqual(plot.canvas.minimumHeight(),0)
        self.assertEqual(len(plot.figure.axes),1)
        self.assertEqual([t.get_text() for t in plot.figure.legends[0].texts],
                         [f'Entrada ({i})' for i in range(1,14)])
        plot.present(data[:2],'xy')
        plot.figure.axes[0].set_xlim(-30,-20)
        plot.component.setCurrentIndex(2)
        self.render(plot)
        self.assertGreater(plot.figure.axes[0].get_xlim()[1],0)
