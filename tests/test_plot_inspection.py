"""Full curve data, sampled extrema, cursor editing and stable report scrolling."""
import os,time,json,csv,tempfile,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from numpy.testing import assert_allclose
from matplotlib.figure import Figure
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout
from signallab_pc.model import Signal
from signallab_pc.filters import Transfer
from signallab_pc.signal_plot import plot_samples,configure_signal_axis
from signallab_pc.probe_data import collect
from signallab_pc import plot_inspection as inspection


class Samples(unittest.TestCase):
    def test_hold_does_not_anticipate_the_next_sample(self):
        source=Signal([2,9,-4],0,domain='continuous',step=1,
                      metadata={'operation':'reconstruction','method':'zoh'})
        trace=self.trace(source.axis,source.values.real,source,'real')
        self.assertEqual(trace.point(.99)[:2],(.99,2))
        self.assertEqual(trace.point(1)[:2],(1,9))
        self.assertIsNone(trace.point(-.01))

    def test_step_readings_follow_the_drawn_plateau_in_both_directions(self):
        for order in (1,-1):
            for style,expected in [('mid',3),('post',3 if order==1 else 7),
                                   ('pre',7 if order==1 else 3)]:
                figure=Figure()
                axis=figure.subplots()
                axis.step([1,100][::order],[3,7][::order],where=style,label='PSD')
                axis.set_xscale('log')
                trace=collect(figure)[0]
                self.assertEqual(trace.point(30)[:2],(30,expected))
                self.assertEqual(trace.point(100)[1],7)

    def test_delay_reads_the_nearest_original_frequency_on_log_axes(self):
        from signallab_pc.signal_figure import draw_delay
        source=Signal(np.exp(-.2j*np.arange(5)),1,step=9,domain='continuous')
        figure=Figure()
        axis=figure.subplots()
        draw_delay(axis,source.axis[::2],slice(None,None,2),source)
        axis.set_xscale('log')
        trace=collect(figure)[0]
        self.assertEqual(trace.point(4)[0],10)
        self.assertAlmostEqual(trace.point(4)[1],.2/9)
        self.assertTrue(np.isnan(trace.point(1)[1]))

    def trace(self,x,y,source=None,component='real'):
        figure=Figure();axis=figure.add_subplot(111);plot_samples(axis,x,y,discrete=source is not None and source.domain=='discrete',source=source,component=component,label='x')
        return collect(figure)[0]
    def test_sample_reading_preserves_large_indices_and_respects_support(self):
        origin = 2**53 + 1
        source = Signal([1, 7, 3], origin)
        trace = self.trace(source.axis[::2], source.values.real[::2], source)
        configure_signal_axis(trace.axis, source)
        self.assertEqual(trace.point(1), (origin + 1, 7))
        self.assertIsNone(trace.point(-0.01))
        self.assertIsNone(trace.point(2.01))
        formatter = trace.axis.xaxis.get_major_formatter()
        self.assertEqual(formatter(1), '1')
        self.assertEqual(formatter.get_offset(), f'+{origin}')

    def test_adaptive_plot_restores_exact_samples_when_zoomed(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from signallab_pc.probe_data import collect
        from signallab_pc.plot_inspection import values
        figure=Figure(figsize=(6,3));FigureCanvasAgg(figure);axis=figure.add_subplot(111)
        x=np.arange(50000);y=np.sin(x/13.);y[12345]=98.;y[23456]=-99.
        signal=Signal(y,0)
        stems=plot_samples(axis,x,y,discrete=True,label='full',source=signal,component='real')
        shown=stems.markerline.get_xdata()
        self.assertLess(len(shown),10000)
        self.assertIn(12345,shown);self.assertIn(23456,shown)
        trace=collect(figure)[0]
        full_x,full_y,complete=values(trace)
        self.assertTrue(complete);np.testing.assert_array_equal(full_x,x);np.testing.assert_array_equal(full_y,y)
        self.assertEqual(trace.point(12345.2),(12345,98.))
        axis.set_xlim(12340,12350)
        self.assertTrue(np.all(np.isin(np.arange(12340,12351),stems.markerline.get_xdata())))
        axis.set_xlim(0,49999)
        self.assertLess(len(stems.markerline.get_xdata()),10000)

    def test_vectorized_plot_preview_retains_the_original_extrema_selection(self):
        from signallab_pc.signal_plot import plot_indices
        rng=np.random.default_rng(71);z=rng.normal(size=10007)+1j*rng.normal(size=10007)
        budget=1000;blocks=max(1,(budget-2)//6);width=(len(z)+blocks-1)//blocks
        selected=[0,len(z)-1]
        for start in range(0,len(z),width):
            chunk=z[start:start+width]
            for component in (chunk.real,chunk.imag,abs(chunk)):
                selected.extend((start+np.argmin(component),start+np.argmax(component)))
        np.testing.assert_array_equal(plot_indices(z,budget),np.unique(selected))

    def test_full_source_extrema_are_not_the_decimated_visible_subset(self):
        source=Signal([0,2,0,9,0,1,0],-3,expression='sin(n)');trace=self.trace(source.axis[::2],source.values.real[::2],source)
        result=inspection.extrema(trace,local=True);self.assertTrue(result['complete']);self.assertEqual(result['rows'][0]['x'],0);self.assertEqual(result['rows'][0]['y'],9);self.assertTrue(any(r['x']==-2 for r in result['rows']))
    def test_nonfinite_gaps_and_plateaus_are_not_bridged(self):
        trace=self.trace(np.arange(9),[0,2,2,0,np.nan,3,2,4,0]);rows=inspection.extrema(trace,local=True)['rows'];self.assertTrue(any(r['plateau']==2 for r in rows));self.assertFalse(any(r['index']==5 for r in rows if r['kind']=='Máximo local'))
        with self.assertRaises(ValueError):inspection.extrema(trace,low=20)
        with self.assertRaises(ValueError):inspection.extrema(SimpleNamespace(spatial=True))
    def test_large_integer_indices_and_adjacent_navigation_remain_exact(self):
        origin=2**60;source=Signal([1,3,0,2],origin);trace=self.trace(source.axis,source.values.real,source)
        self.assertEqual(inspection.extrema(trace)['rows'][0]['x'],origin+1);self.assertEqual(inspection.nearest(trace,origin+2)[1],origin+2);self.assertEqual(inspection.adjacent(trace,origin+2,1),origin+3)
        inspection.stored_curve(trace.artist,source.axis,source.values.real,source,'real');self.assertEqual(trace.point(2.1)[0],origin+2)
    def test_principal_phase_jump_does_not_invent_an_interior_peak(self):
        phase=np.array([0,1,2,3,-3,-2,-1]);source=Signal(np.exp(1j*phase),0,1,'rad/muestra','X','frequency');trace=self.trace(source.axis,phase,source,'phase');rows=inspection.extrema(trace,local=True)['rows'];self.assertEqual(len(rows),2)
    def test_editing_values_invalidates_old_formula_but_copying_does_not(self):
        source=Signal([0,1,2],expression='n');self.assertEqual(source.copy_with(name='renamed').expression,'n');self.assertEqual(source.copy_with(values=source.values.copy()).expression,'n');self.assertEqual(source.copy_with(values=[1,2,3]).expression,'');self.assertEqual(source.copy_with(values=[1,2,3],expression='n+1').expression,'n+1')
        self.assertEqual(source.copy_with(origin=10).expression,'')
        changed=source.copy_with(values=[1,2,3]);self.assertIn('no una fórmula',inspection.definition(self.trace(changed.axis,changed.values.real,changed)).plain_text())
    def test_transfer_definitions_cover_both_domains_and_extra_advance(self):
        for domain in ('digital','analog'):
            system=Transfer([1],[1,.5],domain=domain);trace=self.trace([0,1],[1,.5]);inspection.system_curve(trace.artist,system,'delay',advance=2 if domain=='digital' else 0);text=inspection.definition(trace).plain_text()
            self.assertIn('H(z)' if domain=='digital' else 'H(s)',text);self.assertIn('tau(w)',text);self.assertNotIn('diff(F(w),w)',text)
            if domain=='digital':self.assertIn('exp(i*w*(2))',text)
    def test_stored_formula_component_and_conditions_are_explicit(self):
        source=Signal([1,2],0,1,'rad/muestra','F','frequency','1/(1+w)',{'source_frequency_condition':'w != -1'});trace=self.trace(source.axis,source.values.real,source);text=inspection.definition(trace).plain_text();self.assertIn('1/(1+w)',text.replace(' ',''));self.assertIn('y(w) = 1/(w + 1)',text);self.assertNotIn('re(f(w))',text);self.assertIn('w != -1',text)

    def test_temporal_inverse_and_window_formulas_are_used_only_for_matching_data(self):
        from signallab_pc.temporal_formula import attach_temporal_formula
        from signallab_pc.window_signals import generate_window
        source=Signal([1,.5,.25],metadata={'operation':'inverse_dtft_expression_samples'});attach_temporal_formula(source,dict(evaluated=True,result='(1/2)^n',scope='n>=0'));text=inspection.definition(self.trace(source.axis,source.values.real,source)).plain_text();self.assertIn('(1/2)^n',text)
        window=generate_window('hann',9,-4);text=inspection.definition(self.trace(window.axis,window.values.real,window)).plain_text();self.assertIn('w[n]',text);self.assertIn('cos',text)
        changed=window.copy_with(values=np.ones(9));text=inspection.definition(self.trace(changed.axis,changed.values.real,changed)).plain_text();self.assertIn('no una fórmula',text)

    def test_sampled_continuous_formula_retains_the_time_mapping(self):
        from signallab_pc.sampling import sample_expression
        source=sample_expression('cos(2*pi*t)',.25,8,8);text=inspection.definition(self.trace(source.axis,source.values.real,source)).plain_text();self.assertIn('g(t)',text);self.assertIn('f[n]',text);self.assertIn('cos(2 * pi * t)',text);self.assertIn('(0.25)',text);self.assertIn('(8.0)',text)


class Interaction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        from signallab_pc.plot_probe import PlotProbe
        self.widget=QWidget();layout=QVBoxLayout(self.widget);self.figure=Figure();self.canvas=FigureCanvasQTAgg(self.figure);layout.addWidget(self.canvas);self.toolbar=NavigationToolbar2QT(self.canvas,self.widget);self.axis=self.figure.add_subplot(111);self.source=Signal([0,1,0,-1,0],-2,expression='-sin(pi*n/2)');plot_samples(self.axis,self.source.axis,self.source.values.real,discrete=True,source=self.source,component='real',label='x');configure_signal_axis(self.axis,self.source);self.probe=PlotProbe(self.canvas,self.toolbar,layout);self.canvas._signallab_window=self.widget;self.widget.resize(900,650);self.widget.show();self.canvas.draw();self.app.processEvents();self.trace=self.probe.traces[0]
    def tearDown(self):
        if self.probe.inspector is not None:self.probe.inspector.close()
        self.widget.close();self.widget.deleteLater();self.app.processEvents()

    def test_live_frame_changes_keep_pinned_frequency_and_refresh_ordinate(self):
        self.axis.clear()
        self.canvas._signallab_live=True
        line,=self.axis.plot([-2.,-1.,0.,1.,2.],[1.,2.,3.,4.,5.],label='FFT')
        self.canvas.draw();key=id(line)
        self.probe.live={key:(-1.,2.)};self.probe.live_key=key;self.probe.pin('a')
        self.probe.live={key:(1.,4.)};self.probe.live_key=key;self.probe.pin('b')
        marker=self.probe.markers[key][0]
        line.set_ydata([10.,20.,30.,40.,50.]);self.canvas.draw()
        self.assertEqual(self.probe.a[key],(-1.,20.));self.assertEqual(self.probe.b[key],(1.,40.))
        self.assertIs(self.probe.markers[key][0],marker)
        self.assertTrue(self.probe.markers[key][0].get_visible());self.assertTrue(self.probe.markers[key][1].get_visible())

    def test_live_waterfall_cursor_updates_the_cell_reading(self):
        self.axis.clear();self.canvas._signallab_live=True
        image=self.axis.imshow([[1.,2.],[3.,4.]],origin='lower')
        self.canvas.draw();key=id(image)
        self.probe.live={key:(0.,1.,3.)};self.probe.live_key=key;self.probe.pin('a')
        image.set_data([[5.,6.],[7.,8.]]);self.canvas.draw()
        self.assertEqual(self.probe.a[key],(0.,1.,7.))

    def test_iq_live_limits_are_symmetric_and_grow_with_the_signal(self):
        from signallab_pc.sdr_view import SdrView
        from signallab_pc.sdr_acquisition import DisplayFrame
        from signallab_pc.experimental_signal import ExperimentalContext,ExperimentalClock
        view=SdrView();view.mode.setCurrentIndex(view.mode.findData('iq'))
        context=ExperimentalContext(ExperimentalClock(1000.))
        empty=np.empty(0)
        def frame(values):return DisplayFrame(0,np.asarray(values),context,empty,empty,empty,empty,(),{})
        try:
            view.update_frame(frame([1j*.01,1+.01j,-1+.01j]));view.canvas.draw()
            self.assertEqual(view.axes.get_xlim(),view.axes.get_ylim())
            view.update_frame(frame([10+1j,-10-1j]));view.canvas.draw()
            self.assertGreater(view.axes.get_xlim()[1],10)
            self.assertEqual(view.axes.get_xlim(),view.axes.get_ylim())
            view.axes.set_xlim(-2,2);view.axes.set_ylim(-2,2)
            view.update_frame(frame([100+1j,-100-1j]))
            self.assertEqual(view.axes.get_xlim(),(-2.,2.))
        finally:view.close();view.deleteLater()

    def test_live_rf_ticks_and_overview_zoom_preserve_frequency_and_cursor_values(self):
        from signallab_pc.sdr_view import SdrView
        from signallab_pc.sdr_acquisition import DisplayFrame
        from signallab_pc.experimental_signal import ExperimentalContext,ExperimentalClock
        from signallab_pc.sdr_spectrum_navigation import FrequencyTicks,overview_samples

        formatter = FrequencyTicks()
        formatter.set_locs([102_700_000.,102_700_001.])
        self.assertEqual(formatter(102_700_000.), '102.7 MHz')
        self.assertNotEqual(formatter(102_700_000.), formatter(102_700_001.))
        self.assertEqual(formatter.get_offset(), '')
        x = np.arange(65536.)
        y = np.zeros(len(x));y[30123]=123.;y[53212]=-55.
        reduced_x,reduced_y=overview_samples(x,y)
        self.assertLess(len(reduced_x),1600)
        self.assertEqual((reduced_y.min(),reduced_y.max()),(-55.,123.))

        view=SdrView()
        view.frequency.setCurrentIndex(view.frequency.findData('absolute'))
        context=ExperimentalContext(ExperimentalClock(10e6),center_hz=102.7e6)
        frequencies=np.fft.fftshift(np.fft.fftfreq(1024))*10e6
        spectrum=np.ones(1024,dtype=complex);spectrum[650]=100.
        def frame(scale=1):
            fft=spectrum*scale
            density=np.abs(fft)**2
            return DisplayFrame(0,np.ones(256,dtype=complex),context,frequencies,fft,
                                density,np.stack([density,density]),(0,1024),{})
        try:
            view.resize(950,650);view.show()
            view.update_frame(frame());view.canvas.draw();self.app.processEvents()
            full=(97.7e6,107.7e6)
            self.assertEqual(view.axes.get_xlim(),full)
            self.assertEqual(view.overview.get_xlim(),full)
            self.assertEqual(view.radio_waterfall.get_xlim(),full)
            self.assertEqual(view.axes.xaxis.get_major_formatter().get_offset(),'')
            self.assertIn('MHz',view.overview.xaxis.get_major_formatter()(102.7e6))
            def gesture(name,frequency,**kwargs):
                px,py=view.overview.transData.transform((frequency,np.mean(view.overview.get_ylim())))
                event=MouseEvent(name,view.canvas,px,py,**kwargs)
                view.canvas.callbacks.process(name,event)
            gesture('button_press_event',101e6,button=1)
            gesture('motion_notify_event',103e6,button=1)
            gesture('button_release_event',103e6,button=1)
            selected=view.axes.get_xlim()
            np.testing.assert_allclose(selected,(101e6,103e6),atol=45000,rtol=0)
            self.assertEqual(view.radio_waterfall.get_xlim(),selected)
            view.update_frame(frame(2));view.canvas.draw()
            self.assertEqual(view.axes.get_xlim(),selected)
            self.assertEqual(view.overview.get_xlim(),full)
            self.assertEqual(view.navigator.region.get_x(),selected[0])
            self.assertAlmostEqual(view.navigator.region.get_width(),selected[1]-selected[0])
            self.assertNotIn(view.overview,[curve.axis for curve in collect(view.figure)])
            self.assertEqual(view._artists[0].get_xdata()[650],context.center_hz+frequencies[650])
            gesture('scroll_event',102e6,step=1,button='up')
            self.assertLess(view.axes.get_xlim()[1]-view.axes.get_xlim()[0],selected[1]-selected[0])
            gesture('button_press_event',102e6,button=1,dblclick=True)
            self.assertEqual(view.axes.get_xlim(),full)
            view.mode.setCurrentIndex(view.mode.findData('fft'));view.canvas.draw()
            self.assertEqual(view.overview.get_xlim(),full)
            view.frequency.setCurrentIndex(view.frequency.findData('offset'));view.canvas.draw()
            self.assertEqual(view.overview.get_xlim(),(-5e6,5e6))
        finally:view.close();view.deleteLater()

    def test_live_db_autoscale_does_not_add_or_remove_a_readout_row(self):
        from signallab_pc.sdr_view import SdrView
        from signallab_pc.sdr_acquisition import DisplayFrame
        from signallab_pc.experimental_signal import ExperimentalContext,ExperimentalClock
        from signallab_pc.plot_view import install_enlarge

        view=SdrView();view.mode.setCurrentIndex(view.mode.findData('fft'))
        view.scale.setCurrentIndex(view.scale.findData('relative'))
        context=ExperimentalContext(ExperimentalClock(48000.),center_hz=100e6)
        frequency=np.fft.fftshift(np.fft.fftfreq(128))*48000
        density=np.ones(128)
        def make(values):
            return DisplayFrame(0,np.ones(64,dtype=complex),context,frequency,
                                values.astype(complex),density,np.empty((0,128)),(),{})
        install_enlarge(view.toolbar,standalone=True)
        window=view.canvas._signallab_window
        try:
            window.show();self.app.processEvents()
            view.update_frame(make(density));view.canvas.draw();self.app.processEvents()
            initial=view.canvas.size()
            for floor in (1e-15,1.,1e-15,1.):
                amplitudes=density.copy();amplitudes[0]=floor
                view.update_frame(make(amplitudes));view.canvas.draw();self.app.processEvents()
                self.assertEqual(view.canvas.size(),initial)
                self.assertFalse(hasattr(view.canvas,'_signallab_scale_note'))
                self.assertFalse(getattr(view.axes,'_signallab_db_focused',False))
        finally:
            window.close();view.close();view.deleteLater()

    def test_live_auto_follows_sustained_changes_without_manual_toggle(self):
        from unittest.mock import patch
        from signallab_pc.sdr_view import SdrView
        from signallab_pc.sdr_acquisition import DisplayFrame
        from signallab_pc.experimental_signal import ExperimentalContext,ExperimentalClock
        from signallab_pc.plot_limits_dialog import VerticalRangeDialog
        ctx=ExperimentalContext(ExperimentalClock(48000.),center_hz=100e6,full_scale=1.)
        freq=np.fft.fftshift(np.fft.fftfreq(128))*48000
        def frame(peak):
            values=np.linspace(.01,1,128)*peak
            psd=values**2/375
            return DisplayFrame(0,values.astype(complex),ctx,freq,values.astype(complex),
                                psd,np.tile(psd,(2,1)),(0,128),{'fft_enbw_hz':375.})
        view=SdrView()
        try:
            with patch('signallab_pc.live_plot_range.monotonic') as clock:
                for mode,scale in [('radio','full_scale'),('fft','linear'),('psd','linear'),('time','linear')]:
                    with self.subTest(mode=mode):
                        clock.return_value=0.
                        view.clear_frame()
                        view.mode.setCurrentIndex(view.mode.findData(mode))
                        view.scale.setCurrentIndex(view.scale.findData(scale))
                        view.update_frame(frame(1.))
                        before=view.axes.get_ylim()
                        line=view._artists[0]
                        for i in range(1,31):
                            clock.return_value=i/10
                            view.update_frame(frame(.5))
                        self.assertLess(view.axes.get_ylim()[1],before[1])
                        self.assertIs(view._artists[0],line)
                        self.assertEqual(view.vertical_mode.currentData(),'auto')
                dialog=VerticalRangeDialog(view.canvas)
                dialog.mode.setCurrentIndex(dialog.mode.findData('manual'))
                dialog.minimum.setText('-1')
                dialog.maximum.setText('1')
                dialog.apply()
                self.assertEqual(view.vertical_mode.currentData(),'manual')
                view.update_frame(frame(5.))
                self.assertEqual(view.axes.get_ylim(),(-1.,1.))
                dialog=VerticalRangeDialog(view.canvas)
                dialog.mode.setCurrentIndex(dialog.mode.findData('auto'))
                dialog.apply()
                self.assertEqual(view.vertical_mode.currentData(),'auto')
                self.assertGreater(view.axes.get_ylim()[1],5.)
        finally:
            view.close();view.deleteLater()

    def test_zoom_autoscales_from_visible_bins_and_holds_manual_range(self):
        from signallab_pc.sdr_view import SdrView
        from signallab_pc.sdr_acquisition import DisplayFrame
        from signallab_pc.experimental_signal import ExperimentalContext,ExperimentalClock
        view=SdrView()
        view.mode.setCurrentIndex(view.mode.findData('fft'))
        view.scale.setCurrentIndex(view.scale.findData('linear'))
        context=ExperimentalContext(ExperimentalClock(128.))
        frequencies=np.arange(-64.,64.)
        data=np.ones(128,dtype=complex)
        data[75]=100.
        frame=DisplayFrame(0,data,context,frequencies,data,np.abs(data)**2,np.empty((0,128)),(),{})
        try:
            view.update_frame(frame)
            self.assertGreater(view.axes.get_ylim()[1],100.)
            view.navigator.apply(-10,10)
            view.update_frame(frame)
            self.assertLess(view.axes.get_ylim()[1],2.)
            self.assertGreater(view.overview.get_ylim()[1],100.)
            view.vertical_mode.setCurrentIndex(view.vertical_mode.findData('manual'))
            manual=view.axes.get_ylim()
            view.navigator.apply(-64,64)
            view.update_frame(frame)
            np.testing.assert_allclose(view.axes.get_ylim(),manual)
            view.vertical_mode.setCurrentIndex(view.vertical_mode.findData('auto'))
            self.assertGreater(view.axes.get_ylim()[1],100.)
        finally:
            view.close();view.deleteLater()

    def test_live_range_ignores_small_jitter_and_tracks_level_shifts(self):
        from signallab_pc.live_plot_range import LiveRange
        policy=LiveRange()
        current=policy.limits((0,1),-80,-40,force=True,now=0.)
        for i in range(300):
            shift=2*np.sin(i)
            self.assertIsNone(policy.limits(current,-80+shift,-40+shift,now=i/30))
        updates=[]
        for i in range(90):
            change=policy.limits(current,-86,-46,now=10+i/30)
            if change is not None:
                updates.append(change)
                current=change
        self.assertEqual(updates,[(-94.,-34.)])

    def test_sdr_automatic_range_holds_transients_and_manual_ranges_follow_units(self):
        from signallab_pc.sdr_view import SdrView
        from signallab_pc.sdr_acquisition import DisplayFrame
        from signallab_pc.experimental_signal import ExperimentalContext,ExperimentalClock
        from signallab_pc.live_plot_range import LiveRange

        policy = LiveRange()
        initial = policy.limits((0,1),0,.1,force=True,nonnegative=True,now=0)
        expanded = policy.limits(initial,0,2,nonnegative=True,now=1)
        self.assertGreater(expanded[1],2)
        for moment in (1.1,1.2,2.,5.):
            self.assertIsNone(policy.limits(expanded,0,.1,nonnegative=True,now=moment))
        self.assertLess(policy.limits(expanded,0,.1,nonnegative=True,now=7)[1],1)

        context = ExperimentalContext(ExperimentalClock(48000.),center_hz=100e6,full_scale=1.)
        frequencies = np.fft.fftshift(np.fft.fftfreq(128))*48000
        def frame(peak):
            amplitude=np.full(128,.03)
            amplitude[45]=peak
            density=amplitude**2/375.
            return DisplayFrame(0,np.ones(32,dtype=complex),context,frequencies,
                                amplitude.astype(complex),density,np.tile(density,(4,1)),(0,64,128,192),
                                {'fft_enbw_hz':375.,'waterfall_paced':True,'waterfall_capacity':8})
        view=SdrView()
        view.scale.setCurrentIndex(view.scale.findData('linear'))
        try:
            view.update_frame(frame(.1));view.canvas.draw()
            line, = view._artists
            waterfall = view._radio_image
            view.update_frame(frame(2));limits=view.axes.get_ylim()
            for peak in (.1,2.,.1,1.9):
                view.update_frame(frame(peak))
                self.assertEqual(view.axes.get_ylim(),limits)
            view.vertical_mode.setCurrentIndex(view.vertical_mode.findData('manual'))
            view.vertical_min.setText('0')
            view.vertical_max.setText('0.25')
            view.vertical_max.editingFinished.emit()
            view.update_frame(frame(5))
            self.assertEqual(view.axes.get_ylim(),(0,.25))
            view.scale.setCurrentIndex(view.scale.findData('full_scale'))
            self.assertIs(view._artists[0],line)
            self.assertIs(view._radio_image,waterfall)
            self.assertEqual(view.vertical_mode.currentData(),'manual')
            np.testing.assert_allclose(view.axes.get_ylim(),(-300.,20*np.log10(.25)))
            view.scale.setCurrentIndex(view.scale.findData('relative'))
            np.testing.assert_allclose(view.axes.get_ylim(),(-300.,20*np.log10(.25/5)))
            view.scale.setCurrentIndex(view.scale.findData('linear'))
            self.assertEqual(view.axes.get_ylim(),(0,.25))
            for mode in ('fft','psd','waterfall','time','iq'):
                view.mode.setCurrentIndex(view.mode.findData(mode))
                self.assertTrue(view.display_form.isRowVisible(view.vertical_mode))
                view.vertical_mode.setCurrentIndex(view.vertical_mode.findData('manual'))
                view.vertical_min.setText('-1')
                view.vertical_max.setText('3')
                view.vertical_max.editingFinished.emit()
                view.update_frame(frame(5))
                self.assertEqual(view.axes.get_ylim(),(-1,3))
        finally:
            view.close();view.deleteLater()

    def test_live_spectrum_keeps_instantaneous_by_default_and_averages_in_power(self):
        from signallab_pc.sdr_view import SdrView
        from signallab_pc.sdr_acquisition import DisplayFrame
        from signallab_pc.experimental_signal import ExperimentalContext,ExperimentalClock

        view = SdrView()
        view.mode.setCurrentIndex(view.mode.findData('fft'))
        context = ExperimentalContext(ExperimentalClock(4000.), full_scale=1.)
        frequencies = np.array([-2000.,-1000.,0.,1000.])
        amplitudes = np.array([[.5,.1,.1,.1],[.1,.1,.1,.1]])
        enbw = 1500.
        power_density = amplitudes**2/enbw
        frame = DisplayFrame(0, np.ones(4), context, frequencies, amplitudes[-1].astype(complex),
                             power_density.mean(axis=0), power_density, (0,2), {'fft_enbw_hz':enbw})
        try:
            view.update_frame(frame)
            self.assertEqual(view.trace.currentData(), 'instant')
            self.assertEqual(view.axes.get_ylabel(), 'Amplitud (dBFS)')
            np.testing.assert_allclose(view._artists[0].get_ydata(), -20.)
            line = view._artists[0]
            view.trace.setCurrentIndex(view.trace.findData('average'))
            self.assertIs(view._artists[0], line)
            np.testing.assert_allclose(view._artists[0].get_ydata(), 10*np.log10((amplitudes**2).mean(axis=0)))
            view.trace.setCurrentIndex(view.trace.findData('peak'))
            np.testing.assert_allclose(view._artists[0].get_ydata(), 20*np.log10(amplitudes.max(axis=0)))
        finally:
            view.close();view.deleteLater()

    def test_hover_and_leave_do_not_resize_the_plot_when_readings_are_open(self):
        self.probe.table_toggle.setChecked(True)
        self.app.processEvents()
        self.canvas.draw()
        size = self.canvas.size()
        x, y = self.axis.transData.transform((-1, 1))

        for _ in range(3):
            self.probe.motion(MouseEvent('motion_notify_event', self.canvas, x, y), force=True)
            self.app.processEvents()
            self.assertGreater(self.probe.table.rowCount(), 0)
            self.assertEqual(self.canvas.size(), size)

            self.probe.leave_axis(SimpleNamespace(inaxes=self.axis))
            self.app.processEvents()
            self.assertEqual(self.probe.table.rowCount(), 0)
            self.assertTrue(self.probe.table.isVisible())
            self.assertEqual(self.canvas.size(), size)
    def test_precise_cursor_position_and_keyboard_keep_other_cursor(self):
        self.probe.focus(self.trace,-1,'a');self.probe.focus(self.trace,1,'b');saved=dict(self.probe.b);self.probe.focus(self.trace,0,'a');self.assertEqual(self.probe.b,saved);self.assertEqual(self.probe.a[self.trace.key][0],0);self.probe.key(SimpleNamespace(key='right'));self.assertEqual(self.probe.b[self.trace.key][0],2)
        self.probe.clear()
        with self.assertRaises(ValueError):self.probe.focus(self.trace,0,'b')

    def test_root_locus_probes_only_calculated_gains_and_preserves_pins(self):
        from signallab_pc.loop_study_panel import draw_locus
        from signallab_pc.root_locus import study

        self.figure.clear()
        axis = self.figure.add_subplot(111)
        result = study(Transfer([1], [1, 1, 1], domain='analog'), 0, 4, 5)
        draw_locus(axis, result)
        axis.set(xlim=(-3, 3), ylim=(-3, 3))
        self.canvas.draw()
        trace, = self.probe.traces
        index = len(result.gains) // 2
        pole = result.poles[index, 0]
        x, y = axis.transData.transform((pole.real, pole.imag))

        def motion(offset):
            self.probe.motion(MouseEvent('motion_notify_event', self.canvas, x + offset, y), force=True)
            return self.probe.live[trace.key]

        self.assertEqual(motion(4), (pole.real, pole.imag, index, 0))
        self.assertIn(f'K = {result.gains[index]:.10g}', self.probe.hint.text())
        self.assertIn('rad/s', self.probe.hint.text())
        self.assertTrue(self.probe.horizontal_guides[axis][0].get_visible())
        self.assertTrue(self.probe.related_poles[axis][0].get_visible())
        self.assertEqual(motion(11)[2:], (index, 0))
        self.assertEqual(len(motion(22)), 2)
        self.assertIn('Posición libre', self.probe.hint.text())
        self.assertEqual(len(motion(11)), 2)

        self.probe.press(MouseEvent('button_press_event', self.canvas, x, y, button=1))
        self.assertEqual(self.probe.a[trace.key][2:], (index, 0))
        self.probe.leave_axis(SimpleNamespace(inaxes=axis))
        self.assertEqual(self.probe.live, {})
        self.assertTrue(self.probe.guides[axis][0].get_visible())
        self.probe.clear()
        self.assertIsNone(self.probe.a)

    def test_discrete_locus_reports_modulus_without_continuous_dynamics(self):
        from signallab_pc.loop_study_panel import draw_locus
        from signallab_pc.root_locus import study

        self.figure.clear()
        axis = self.figure.add_subplot(111)
        result = study(Transfer([1], [1, -.2, .1]), 0, 2, 4)
        draw_locus(axis, result)
        self.canvas.draw()
        trace, = self.probe.traces
        pole = result.poles[-1, 0]
        point = trace.point(pole.real, pole.imag)
        description = trace.describe(point)
        self.assertIn('|z|', description)
        self.assertIn(f'K = {result.gains[-1]:.10g}', description)
        self.assertNotIn('rad/s', description)
    def test_live_measurements_do_not_open_a_table_until_requested_or_pinned(self):
        self.assertTrue(self.probe.table.isHidden())
        self.probe.focus(self.trace,-1)
        self.assertTrue(self.probe.table.isHidden())
        self.assertIn('= -1', self.probe.hint.text())
        self.probe.pin('a')
        self.assertFalse(self.probe.table.isHidden())
        self.probe.table_toggle.click()
        self.assertTrue(self.probe.table.isHidden())
        self.assertEqual(self.probe.a[self.trace.key][0], -1)
    def test_dragging_a_cursor_preserves_b_and_snaps_to_discrete_points(self):
        self.probe.focus(self.trace,-1,'a');self.probe.focus(self.trace,1,'b');saved=dict(self.probe.b);x,y=self.axis.transData.transform((-1,1));press=MouseEvent('button_press_event',self.canvas,x,y,button=1);self.probe.press(press);self.assertEqual(self.probe._dragging,'a')
        x,y=self.axis.transData.transform((.2,0));self.probe.motion(MouseEvent('motion_notify_event',self.canvas,x,y,button=1),force=True);self.probe.release(None);self.assertEqual(self.probe.a[self.trace.key][0],0);self.assertEqual(self.probe.b,saved)
        with patch.object(self.canvas,'blit') as repaint:
            self.canvas.draw();repaint.assert_not_called()

    def test_overlay_reference_snaps_other_traces_but_keeps_their_true_coordinates(self):
        self.figure.clear()
        axis, linked = self.figure.subplots(2, 1, sharex=True)
        axis.plot([0, .38, .71, 1.04, 1.5, 2, 3], [8]*7, label='DTFT')
        stems = plot_samples(axis, [0, 2], [2, 2], discrete=True, label='DFT')
        inspection.stored_curve(stems, np.array([0., 1., 2.]), np.array([2., 2., 2.]), None, None)
        linked.plot([0, .51, 1.07, 2.02, 3], [0]*5, label='Otro panel')
        self.canvas.draw()
        dtft, dft, other = self.probe.traces

        def at(x, y):
            px, py = axis.transData.transform((x, y))
            self.probe.motion(MouseEvent('motion_notify_event', self.canvas, px, py), force=True)

        at(.63, 8)
        self.assertEqual(self.probe.live_key, dtft.key)
        self.probe.curve_actions[dft.key].trigger()
        self.assertEqual(self.probe.live_key, dft.key)
        self.assertEqual(self.probe.live[dft.key], (1., 2.))
        self.assertEqual(self.probe.live[dtft.key][0], 1.04)
        self.assertEqual(self.probe.live[other.key][0], 1.07)
        self.assertEqual(list(self.probe.guides[linked][0].line.get_xdata()), [1., 1.])
        self.assertIn('DFT', self.probe.hint.text())
        self.probe.pin('a')
        self.probe.key(SimpleNamespace(key='right'))
        self.assertEqual(self.probe.a[dft.key][0], 2.)
        self.assertEqual(self.probe.a_key, dft.key)
        self.probe.clear()
        at(2.8, 8)
        self.assertFalse(self.probe.live)
        self.assertIn('Sin punto', self.probe.hint.text())

    def test_design_editor_clicks_are_not_taken_by_cursor_dragging(self):
        self.canvas._signallab_editable=True;self.probe.focus(self.trace,-1,'a');x,y=self.axis.transData.transform((-1,1));self.probe.press(MouseEvent('button_press_event',self.canvas,x,y,button=1));self.assertIsNone(self.probe._dragging)
    def test_inspector_search_pin_export_and_redraw_invalidation(self):
        self.probe.open_inspector();dialog=self.probe.inspector;dialog.scope.setCurrentIndex(1);dialog.find();self.assertEqual(dialog.model.rows[0]['x'],-1);dialog.table.selectRow(0);dialog.use_point('a');self.assertEqual(self.probe.a[self.trace.key][0],-1)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'extrema.csv'
            with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName',return_value=(str(path),'CSV')):dialog.save()
            with path.open(encoding='utf-8') as stream:meta=json.loads(stream.readline()[2:]);rows=list(csv.DictReader(stream))
            self.assertIn('puntos finitos',meta['scope']);self.assertEqual(float(rows[0]['y']),1)
        self.axis.clear();self.axis.plot([0,1],[2,3]);self.canvas.draw();self.assertIsNone(dialog.result);self.assertEqual(dialog.model.rows,[])
    def test_inspector_direct_reading_accepts_expressions_and_steps(self):
        self.probe.open_inspector();dialog=self.probe.inspector;dialog.coordinate.setText('2-3');dialog.locate();self.assertEqual(self.probe.live[self.trace.key][0],-1);dialog.step(1);self.assertEqual(self.probe.live[self.trace.key][0],0)

    def test_scientific_controls_wrap_without_losing_widgets_or_actions(self):
        from PySide6.QtWidgets import QComboBox
        from signallab_pc.figure_controls import ScientificControls
        combo=QComboBox();combo.addItems(['Módulo y fase','Parte real e imaginaria']);self.toolbar.addWidget(combo);controls=ScientificControls(self.toolbar,self.widget);self.widget.layout().insertWidget(0,controls);self.widget.resize(620,650);self.app.processEvents();combo.setCurrentIndex(1);self.assertEqual(combo.currentText(),'Parte real e imaginaria')
        self.assertNotIn(self.probe.inspect_action,self.toolbar.actions());self.assertTrue(any(action is self.probe.inspect_action and not widget.isHidden() for action,widget in controls.projected))
        for action,widget in controls.projected:
            if action.isVisible():self.assertGreaterEqual(widget.geometry().left(),0);self.assertLessEqual(widget.geometry().right(),controls.width())
        self.probe.action.setChecked(False);button=next(w for a,w in controls.projected if a is self.probe.action);self.assertFalse(button.isChecked());self.assertFalse(self.probe.enabled)


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def wait(self):
        end=time.monotonic()+.16
        while time.monotonic()<end:self.app.processEvents();time.sleep(.005)
    def report(self):
        from signallab_pc.transfer_report import TransferResultReport
        from signallab_pc.result_summary import Summary,Section,Formula
        report=TransferResultReport();report.resize(550,260);report.show();report.set_readable(Summary('Informe',[Section('Sección '+str(i),formulas=[Formula('H(z) = (1+2*z^(-1))/(1-0.5*z^(-1))','H')],paragraphs=['Explicación del sistema y sus condiciones. '*5]) for i in range(12)]));self.wait();self.addCleanup(report.close);return report
    def test_scrolling_does_not_regenerate_or_jump_the_report(self):
        report=self.report();revision=report._report_revision;bar=report.verticalScrollBar()
        for fraction in (.2,.5,.8,.95):
            target=round(bar.maximum()*fraction);bar.setValue(target);self.wait();self.assertEqual(report._report_revision,revision);self.assertLessEqual(abs(bar.value()-target),1)
    def test_resizing_preserves_visible_text_and_clear_does_not_revive_summary(self):
        from PySide6.QtCore import QPoint
        report=self.report();bar=report.verticalScrollBar();bar.setValue(bar.maximum()//2)
        for width in (700,430,800):
            cursor=report.cursorForPosition(QPoint(0,0));before=cursor.block().text();position=cursor.position()
            report.resize(width,260)
            self.assertEqual(report._resize_anchor['position'],position)
            self.wait();after=report.cursorForPosition(QPoint(0,0)).block().text();self.assertEqual(before,after)
        report.setPlainText('Sin resultado');report.resize(450,260);self.wait();self.assertEqual(report.toPlainText(),'Sin resultado');self.assertIsNone(report.summary)
    def test_frequency_tab_reopens_its_retained_canvas_after_alternatives(self):
        from signallab_pc.system_analysis_panel import SystemAnalysisPanel
        from test_workflow_contracts import Host
        host=Host();panel=SystemAnalysisPanel(host);self.addCleanup(panel.close);self.addCleanup(host.bar.close);panel.frequency_data=object()
        with patch('signallab_pc.plot_view.enlarge_plot') as show:
            panel._result_tab_changed(0);show.assert_not_called();panel._result_tab_changed(1);show.assert_called_once_with(panel.canvas,panel)


def _fractional_cursor_render(scale):
    """Run with a fresh QApplication, since Qt applies scale at startup."""
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtGui import QImage
    from signallab_pc.plot_probe import PlotProbe

    class ObservedPaint(QObject):
        def eventFilter(self, watched, event):
            if event.type() == QEvent.Type.Paint:
                self.last_paint = event.rect()
            return False

    def screen_pixels(canvas):
        pixmap=canvas.screen().grabWindow(int(canvas.winId()))
        if pixmap.isNull():
            raise AssertionError('The offscreen backing store cannot be captured.')
        image=pixmap.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        return np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.bytesPerLine())[:,:4*image.width()].copy()

    app=QApplication([])
    widget=QWidget();layout=QVBoxLayout(widget)
    figure=Figure(figsize=(9,5),facecolor='#080808')
    canvas=FigureCanvasQTAgg(figure);layout.addWidget(canvas)
    toolbar=NavigationToolbar2QT(canvas,widget)
    axes=figure.subplots(2,1,sharex=True)
    frequency=np.linspace(-np.pi,np.pi,1025)
    spectrum=1/(1-.5*np.exp(-1j*frequency))
    for axis,values in zip(axes,(np.abs(spectrum),np.angle(spectrum))):
        axis.set_facecolor('#080808')
        axis.plot(frequency,values,color='#a0caff',linewidth=1.35)
    probe=PlotProbe(canvas,toolbar,layout)
    observer = ObservedPaint(canvas)
    canvas.installEventFilter(observer)
    widget.resize(963,603);widget.show();canvas.winId()
    app.processEvents();canvas.draw();app.processEvents()
    if abs(canvas.device_pixel_ratio-scale)>1e-9:
        raise AssertionError(f'Expected DPR {scale}; got {canvas.device_pixel_ratio}')

    initial=np.asarray(canvas.get_renderer().buffer_rgba()).copy()
    draws=[]
    canvas.mpl_connect('draw_event',lambda _:draws.append(True))
    try:
        for coordinate in np.linspace(-2.9,2.9,35):
            x,y=axes[0].transData.transform((coordinate,abs(1/(1-.5*np.exp(-1j*coordinate)))))
            probe.motion(MouseEvent('motion_notify_event',canvas,x,y),force=True)
            app.processEvents()
        assert probe.live
        assert observer.last_paint != canvas.rect(), 'Cursor repaint reached the entire canvas.'
        before=screen_pixels(canvas)
        renderer=np.asarray(canvas.get_renderer().buffer_rgba()).copy()
        canvas.update();app.processEvents()
        np.testing.assert_array_equal(before,screen_pixels(canvas))
        np.testing.assert_array_equal(renderer,np.asarray(canvas.get_renderer().buffer_rgba()))
        probe.leave_axis(SimpleNamespace(inaxes=axes[0]))
        app.processEvents()
        np.testing.assert_array_equal(initial,np.asarray(canvas.get_renderer().buffer_rgba()))
        assert not draws, 'Cursor movements must not redraw the figure.'
    finally:
        widget.close()


class FractionalScale(unittest.TestCase):
    def test_cursor_repaint_matches_full_frame_at_fractional_and_integer_scales(self):
        import subprocess,sys
        root=Path(__file__).resolve().parents[1]
        for scale in (.85,1.25,1.):
            with self.subTest(scale=scale):
                env=os.environ.copy()
                env.update(QT_QPA_PLATFORM='offscreen',QT_SCALE_FACTOR=str(scale),
                           QT_SCALE_FACTOR_ROUNDING_POLICY='PassThrough',
                           PYTHONPATH=os.pathsep.join([str(root),str(root/'tests')]))
                env.pop('QT_SCREEN_SCALE_FACTORS',None)
                result=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),
                                       '--fractional-cursor',str(scale)],cwd=root,env=env,
                                      capture_output=True,text=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--fractional-cursor':
        _fractional_cursor_render(float(sys.argv[2]))
    else:
        unittest.main()
