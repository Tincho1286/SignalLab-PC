"""Real detached channel figures, zoom, colour references and export."""
from io import BytesIO
from unittest import TestCase

import numpy as np
from PySide6.QtWidgets import QApplication,QWidget

from signallab_pc.channel_plot import ChannelPlot
from signallab_pc.model import Signal
from signallab_pc.plot_view import hide_plot
from signallab_pc.probe_data import collect,figure_revision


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

    def test_component_change_keeps_zoom_and_refreshes_exact_samples_and_bounds(self):
        plot=self.make_plot(False)
        values=np.full(100000,3+4j)
        values[15]=3-70j
        values[58001]=5+12j
        data=[({'title':'A','color':'#6688bb'},Signal(values)),
              ({'title':'B','color':'#bb8866'},Signal([1+80j,2-3j]))]
        plot.present(data,'linked',shared=True)
        self.render(plot)
        first,second=plot.figure.axes
        first.set_xlim(57990,58010)
        revision=figure_revision(plot.figure)
        plot.component.setCurrentIndex(1)
        self.render(plot)
        self.assertEqual(plot.figure.axes,[first,second])
        self.assertNotEqual(figure_revision(plot.figure),revision)
        self.assertEqual(first.get_xlim(),(57990,58010))
        self.assertLessEqual(first.get_ylim()[0],-70)
        self.assertGreaterEqual(first.get_ylim()[1],80)
        self.assertEqual(first.get_ylim(),second.get_ylim())
        self.assertEqual(collect(plot.figure)[0].point(58001.1),(58001,12))
        np.testing.assert_array_equal(second.containers[0].stemlines.get_segments()[1],[[1,0],[1,-3]])
        first.set_ylim(-1,14)
        plot.component.setCurrentIndex(2)
        self.render(plot)
        self.assertEqual(first.get_ylim(),(-1,14))
        self.assertEqual(collect(plot.figure)[0].point(58001.1),(58001,13))

    def test_overlay_component_updates_existing_lines_and_combines_amplitudes(self):
        plot=self.make_plot(False)
        data=[({'title':str(i),'color':'#6688bb'},Signal(np.full(600,1+v*1j)))
              for i,v in enumerate((-12,5))]
        plot.present(data,'overlay')
        axis=plot.figure.axes[0]
        plot.component.setCurrentIndex(1)
        self.render(plot)
        self.assertIs(axis,plot.figure.axes[0])
        self.assertLessEqual(axis.get_ylim()[0],-12)
        self.assertGreaterEqual(axis.get_ylim()[1],5)
        self.assertEqual([trace.point(32)[1] for trace in collect(plot.figure)],[-12,5])
        self.assertEqual(axis.containers[0].stemlines.get_paths()[0].vertices[1,1],-12)

    def test_two_real_tones_survive_storage_focus_and_render_in_one_time_column(self):
        from signallab_pc.channels import prepare_batch,load_maps
        from signallab_pc.project import Project
        from signallab_pc.stft_storage import restore
        project=Project()
        time=np.arange(16384)/48000
        values=sum(np.sin(2*np.pi*f*time) for f in (852,1209))
        keys=[project.add(Signal(values*g,metadata={'sample_rate_hz':48000.})) for g in (1.,.5)]
        stored=prepare_batch(project,keys,'stft',profile='dtmf').commit(project)
        self.assertEqual(restore(project,stored[0])['metadata']['analysis_profile'],'dtmf')
        maps=load_maps(project,stored)
        plot=self.make_plot(True)
        plot.present(maps,'dtmf')
        self.render(plot)
        self.check_layout(plot,2)
        axis=plot.figure.axes[0]
        low, high = axis.get_ylim()
        self.assertLess(low,852.)
        self.assertGreater(high,1209.)
        self.assertLess(high,2400.)
        self.assertEqual(len(collect(plot.figure)),2)
        rgba=np.asarray(plot.canvas.buffer_rgba())
        def brightness(f):
            x,y=axis.transData.transform((.16,f))
            row=rgba.shape[0]-round(y)
            return int(rgba[row-2:row+3,round(x),:3].max())
        self.assertGreater(brightness(852),brightness(1050)+100)
        self.assertGreater(brightness(1209),brightness(1050)+100)
        image=axis.images[0]
        self.assertAlmostEqual(np.diff(image.get_clim())[0],60)
        plot.component.setCurrentIndex(1)
        self.assertAlmostEqual(image.norm.vmax-plot.figure.axes[1].images[0].norm.vmax,20*np.log10(2))
        from signallab_pc.plot_scale import set_vertical_range
        set_vertical_range(axis, 'full')
        self.render(plot)
        self.assertGreater(plot.figure.axes[0].get_ylim()[1],23999)

    def test_frequency_auto_range_keeps_transients_and_broadband_records(self):
        from signallab_pc.plot_scale import set_vertical_range

        frequencies = np.arange(-100, 101) * 10.
        times = np.arange(8) * .01
        signal = np.full((frequencies.size, times.size), -100.)
        signal[80, 2] = 0.
        signal[128, 6] = -48.
        noise = np.random.default_rng(7).uniform(-66., -53., signal.shape)
        plot = self.make_plot(True)
        plot.present([(label, times, frequencies, grid, 's', 'Hz', .01)
                      for label, grid in [('Ráfagas', signal), ('Ruido', noise)]])
        self.render(plot)
        burst, broadband = plot.figure.axes[:2]
        low, high = burst.get_ylim()
        self.assertTrue(-400 < low < -200 < 280 < high < 500)
        self.assertEqual(broadband.get_ylim(), (-1005., 1005.))
        set_vertical_range(burst, 'full')
        self.assertEqual(burst.get_ylim(), broadband.get_ylim())
        set_vertical_range(burst, 'auto')
        self.assertEqual(burst.get_ylim(), (low, high))
        self.assertIs(burst.images[0]._signallab_scientific_grid, signal)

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
