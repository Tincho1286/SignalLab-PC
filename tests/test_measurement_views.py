"""Mathematical and real-control contracts for comparison and map readings."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import csv,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from numpy.testing import assert_allclose
from matplotlib.figure import Figure
from signallab_pc.grid_probe import grid_trace
from signallab_pc.probe_data import collect,readings
from signallab_pc.result_comparison import compare,errors
from signallab_pc.comparison_trace import capture,export_csv
from signallab_pc.model import Signal
from signallab_pc.visible_curve import VisibleCurve, visible_indices


class MeasurementMath(unittest.TestCase):
    def test_image_orientation_extent_and_original_cell(self):
        for origin,value in [('lower',3),('upper',1)]:
            figure=Figure();axis=figure.add_subplot();artist=axis.imshow([[1,2],[3,4]],extent=(0,2,0,2),origin=origin)
            trace=grid_trace(axis,artist)
            self.assertEqual(trace.point(.1,1.9),(.5,1.5,value))
            self.assertIsNone(trace.point(2.1,1));self.assertIsNone(trace.point(1,-.1))
        artist=axis.imshow([[1,2],[3,4]],extent=(2,0,0,2),origin='lower')
        self.assertEqual(grid_trace(axis,artist).point(1.8,.2),(1.5,.5,1))

    def test_nonuniform_mesh_mask_and_unsupported_color_images(self):
        figure=Figure();axis=figure.add_subplot()
        values=np.ma.array([[1,2],[3,4]],mask=[[0,1],[0,0]])
        mesh=axis.pcolormesh([0,1,4],[3,2,-2],values,shading='flat')
        trace=grid_trace(axis,mesh)
        self.assertEqual(trace.point(.2,2.8),(.5,2.5,1))
        self.assertTrue(np.isnan(trace.point(2,2.8)[2]));self.assertEqual(trace.point(2,-1),(2.5,0,4))
        self.assertIsNone(grid_trace(axis,axis.imshow(np.ones((2,2,3)))))
        warped=axis.pcolormesh([[0,1,2],[.1,1.1,2.1],[.2,1.2,2.2]],[[0,0,0],[1,1,1],[2,2,2]],np.ones((2,2)))
        self.assertIsNone(grid_trace(axis,warped))

    def test_error_metrics_keep_small_differences_beside_huge_equal_values(self):
        m=errors(np.array([1e308,1e-300]),np.array([1e308,2e-300]))
        self.assertAlmostEqual(m['absolute_max']/1e-300,1);self.assertAlmostEqual(m['rms']/(1e-300/np.sqrt(2)),1)
        self.assertIsNone(m['relative_max'])
        tiny=errors(np.array([1e-320]),np.array([2e-320]));self.assertGreater(tiny['absolute_max'],0);self.assertAlmostEqual(tiny['relative_max'],.5)
        huge=errors(np.array([1e308]),np.array([-1e308]));self.assertIsNone(huge['absolute_max']);self.assertAlmostEqual(huge['relative_max'],2)

    def test_comparison_snapshot_and_csv_preserve_large_integer_indices(self):
        start=2**53+1;a=Signal([1+1j,2,3],start);b=Signal([5,7],start+1)
        data=compare(a,b);trace=data['trace']
        assert_allclose(trace['error'],[3,4]);self.assertEqual(trace['coordinates'].tolist(),[start+1,start+2])
        a.values[:]=0;b.values[:]=0;self.assertEqual(data['signals'][0].values[1],2)
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'comparison.csv';export_csv(path,trace)
            with path.open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.reader(stream,delimiter=';'))
            self.assertEqual(rows[1][0],str(start+1));self.assertEqual(rows[1][5],'3')

    def test_physical_common_times_and_absent_overlap_are_explicit(self):
        a=Signal([1,2,3],8,metadata={'sample_rate_hz':2.,'time_start_s':0.})
        b=Signal([10,20],20,metadata={'sample_rate_hz':1.,'time_start_s':0.})
        data=compare(a,b,alignment='physical');assert_allclose(data['trace']['coordinates'],[0,1]);assert_allclose(data['trace']['error'],[9,17]);self.assertEqual(data['trace']['units'],'s')
        empty=compare(Signal([1],-2),Signal([1],3));self.assertEqual(empty['metrics']['count'],0);self.assertEqual(len(empty['trace']['error']),0)
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError,'No hay coordenadas'):export_csv(Path(temp)/'empty.csv',empty['trace'])

    def test_system_difference_matches_an_independent_frequency_response(self):
        from scipy.signal import freqz
        from signallab_pc.filters import Transfer
        a=Transfer([1],[1,-.5]);b=Transfer([1],[1,-.25]);data=compare(a,b,-np.pi,np.pi,101)
        expected=freqz([1],[1,-.25],worN=data['omega'])[1]-freqz([1],[1,-.5],worN=data['omega'])[1]
        assert_allclose(data['trace']['error'],expected,atol=1e-14);self.assertEqual(data['trace']['units'],'rad/muestra')

    def test_csv_distinguishes_overflow_and_undefined_values(self):
        trace=capture([0.,1.],[1e308,np.nan],[-1e308,2],units='s',label='t')
        self.assertEqual(trace['overflow_count'],1);self.assertEqual(trace['undefined_count'],1)
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'range.csv';export_csv(path,trace)
            with path.open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.reader(stream,delimiter=';'))
            self.assertEqual(rows[1][-1],'fuera de rango float64');self.assertEqual(rows[2][-1],'entrada no definida')
            self.assertEqual(rows[1][5:7],['',''])

    def test_dirac_weights_are_separate_from_zero_ordinary_parts(self):
        a=Signal([0,0],0,.5,'s','A','continuous',metadata={'dirac_at_zero':[2.,0.]})
        b=Signal([0,0],0,.5,'s','B','continuous',metadata={'dirac_at_zero':[5.,0.],'dirac_terms':[[.5,[0.,4.]]]})
        data=compare(a,b);self.assertEqual(data['metrics']['absolute_max'],0)
        trace=data['impulse_trace'];assert_allclose(trace['error'],[3,4j]);self.assertEqual(data['impulses']['metrics']['absolute_max'],4)
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'impulses.csv';export_csv(path,data['trace'],trace)
            with path.open(encoding='utf-8-sig',newline='') as stream:rows=list(csv.DictReader(stream,delimiter=';'))
            impulses=[row for row in rows if row['parte']=='peso de Dirac']
            self.assertEqual(len(impulses),2);self.assertEqual(impulses[1]['B-A imaginaria'],'4')

    def test_zoom_recovers_every_original_point_and_reduction_retains_extrema(self):
        x=np.linspace(0,1,100001);y=np.zeros(len(x));y[43210]=1;y[43211]=-7;y[80000]=np.nan
        ids=visible_indices(x,y,0,1,budget=1000)
        self.assertIn(43210,ids);self.assertIn(43211,ids);self.assertIn(80000,ids)
        close=visible_indices(x,y,x[43200],x[43220],budget=1000)
        self.assertEqual(close.tolist(),list(range(43199,43222)))

    def test_finite_curve_reduction_keeps_original_extrema_and_ties(self):
        x = np.arange(33)
        y = np.array([2, 0, 0, 4, 4, 2, 2, 1, 1, 3, 3] * 3, dtype=float)
        expected = set()
        for first in range(0, 33, 9):
            part = y[first:first+9]
            expected.update((first, first+len(part)-1, first+part.argmin(), first+part.argmax()))
        self.assertEqual(visible_indices(x,y,x[0],x[-1],budget=16).tolist(), sorted(expected))

    def test_adaptive_curves_start_at_the_source_limits_and_follow_zoom(self):
        figure = Figure()
        axis = figure.add_subplot()
        frequencies = np.linspace(5e8, 1.5e9, 10001)
        values = np.linspace(-20, -10, len(frequencies))
        line = VisibleCurve(axis, frequencies, values).line
        assert_allclose(line.get_xdata()[[0, -1]], frequencies[[0, -1]])
        self.assertLessEqual(axis.get_ylim()[0], -20)
        axis.set_xlim(frequencies[5000], frequencies[5010])
        assert_allclose(line.get_xdata(), frequencies[4999:5012])

        single_axis = figure.add_subplot(212)
        single = VisibleCurve(single_axis, [2e9], [1]).line
        self.assertEqual(single.get_marker(), 'o')
        assert_allclose(single.get_data(), ([2e9], [1]))

    def test_theme_does_not_replace_colors_from_a_scalar_map(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.colors import ListedColormap
        from signallab_pc.plot_view import prepare_figure
        figure=Figure();FigureCanvasAgg(figure);axis=figure.add_subplot()
        mesh=axis.pcolormesh([[0,1]],cmap=ListedColormap(['#68c7b4','#8b9cfa']));figure.canvas.draw();before=mesh.get_facecolors().copy()
        prepare_figure(figure);assert_allclose(mesh.get_facecolors(),before)


class MeasurementUi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):self.widgets=[]
    def tearDown(self):
        for widget in self.widgets:widget.close();widget.deleteLater()
        self.app.processEvents()

    def probe(self,figure):
        from PySide6.QtWidgets import QWidget,QVBoxLayout
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
        from signallab_pc.plot_probe import PlotProbe
        widget=QWidget();self.widgets.append(widget);layout=QVBoxLayout(widget);canvas=FigureCanvasQTAgg(figure);toolbar=NavigationToolbar2QT(canvas,widget)
        layout.addWidget(toolbar);layout.addWidget(canvas);probe=PlotProbe(canvas,toolbar,layout);canvas.draw();return probe

    def test_grid_cursor_values_deltas_copy_and_legacy_lines(self):
        from PySide6.QtWidgets import QApplication
        figure=Figure();axis=figure.add_subplot();image=axis.imshow([[1,2],[3,9]],extent=(0,2,0,2),origin='lower');figure.colorbar(image,ax=axis,label='dB relativos')
        probe=self.probe(figure)
        probe.motion(SimpleNamespace(inaxes=axis,xdata=.2,ydata=.2),force=True);probe.pin('a')
        probe.motion(SimpleNamespace(inaxes=axis,xdata=1.8,ydata=1.8),force=True);probe.pin('b')
        self.assertEqual(probe.table.columnCount(),4);self.assertEqual(probe.table.item(2,1).text(),'1');self.assertEqual(probe.table.item(2,3).text(),'8')
        probe.copy_values();self.assertIn('B−A',QApplication.clipboard().text());self.assertIn('dB relativos',QApplication.clipboard().text())
        figure.clear();axis=figure.add_subplot();axis.plot([0,1],[2,3]);probe.canvas.draw()
        probe.motion(SimpleNamespace(inaxes=axis,xdata=0,ydata=2),force=True);self.assertEqual(probe.table.columnCount(),7)

    def test_cursor_coalesces_motion_and_repaints_only_overlay_pixels(self):
        from matplotlib.backend_bases import MouseButton, MouseEvent
        from unittest.mock import patch

        figure=Figure(figsize=(8,5))
        axis=figure.add_subplot()
        line,=axis.plot(np.arange(4096),np.zeros(4096))
        probe=self.probe(figure)
        frame=np.asarray(probe.canvas.get_renderer().buffer_rgba())
        background=frame.copy()
        events=[SimpleNamespace(inaxes=axis,xdata=float(i),ydata=0.) for i in (400,800,1200,1600)]
        with patch.object(probe,'build_readings_table',wraps=probe.build_readings_table) as table:
            for event in events:probe.motion(event)
            self.assertEqual(probe.live[id(line)],(400.,0.))
            probe.flush_motion()
            self.assertEqual(probe.live[id(line)],(1600.,0.))
            table.assert_not_called()
        self.assertLess(int(np.any(frame!=background,axis=2).sum()),frame.shape[0]*frame.shape[1]//30)
        probe.pin('a')
        probe._dragging='a'
        pixel=axis.transData.transform((2000,0))
        event=MouseEvent('motion_notify_event',probe.canvas,*pixel,buttons={MouseButton.LEFT})
        probe.motion(event,force=True)
        self.assertEqual(probe.a[id(line)],(2000.,0.))
        self.assertEqual(probe._dragging,'a')
        probe.clear()
        probe.live={};probe.update()
        np.testing.assert_array_equal(frame,background)

    def test_spatial_cursor_index_tracks_zoom_and_original_sample_order(self):
        rng=np.random.default_rng(23)
        figure=Figure()
        axis=figure.add_subplot()
        samples=rng.normal(size=(10003,2))
        scatter=axis.scatter(*samples.T)
        probe=self.probe(figure)
        trace=probe.trace_by_key[id(scatter)]
        for limits in [(-4,4),(-.4,.4)]:
            axis.set_ylim(*limits)
            points=axis.transData.transform(samples)
            for pos in ((-.2,.05),(.1,.03),(.25,-.2)):
                target=axis.transData.transform(pos)
                expected=samples[np.argmin(np.sum((points-target)**2,axis=1))]
                self.assertEqual(trace.point(*pos),tuple(expected))

    def test_auto_aim_switches_to_a_closer_point_and_never_captures_outside_the_view(self):
        figure=Figure()
        axis=figure.add_subplot()
        axis.set(xlim=(0,1),ylim=(0,1))
        points=axis.scatter([.4,.41,-.001,.016],[.5,.5,.5,.5],label='Muestras')
        another=axis.scatter([.42],[.5],label='Referencia')
        probe=self.probe(figure)
        def hover(x):
            probe.motion(SimpleNamespace(inaxes=axis,xdata=x,ydata=.5),force=True)
            return probe.live_key,probe.live[probe.live_key]

        self.assertEqual(hover(.4),(id(points),(.4,.5,0)))
        self.assertEqual(hover(.41),(id(points),(.41,.5,1)))
        self.assertEqual(hover(.42),(id(another),(.42,.5,0)))
        self.assertEqual(hover(.0001),(id(points),(.016,.5,3)))

    def test_automatic_log_axis_and_warped_cell_centers_report_the_original_coordinates(self):
        figure=Figure()
        line_panel,grid_panel=figure.subplots(1,2)
        line_panel.set_xscale('log')
        line,=line_panel.plot([1,10],[1,2])
        xs=np.array([0.,1.,10.]);ys=np.array([0.,2.,5.]);values=np.arange(9).reshape(3,3)
        grid=grid_panel.pcolormesh(xs,ys,values,shading='auto')
        grid._signallab_cell_centers=(xs,ys)
        probe=self.probe(figure)
        probe.motion(SimpleNamespace(inaxes=line_panel,xdata=4.,ydata=1.5),force=True)
        self.assertEqual(probe.live[id(line)],(10.,2.))
        probe.motion(SimpleNamespace(inaxes=grid_panel,xdata=2.,ydata=2.5),force=True)
        self.assertEqual(probe.live[id(grid)],(1.,2.,4.))

    def test_wireframe_cursor_retains_its_scientific_point_after_rotation(self):
        from signallab_pc.probe_data import attach_wireframe
        from mpl_toolkits.mplot3d.proj3d import proj_transform

        figure=Figure();axis=figure.add_subplot(projection='3d')
        x,y=np.meshgrid([0.,1.,2.],[0.,3.,4.]);z=2*x+y
        axis.plot_wireframe(x,y,z,rstride=1,cstride=1)
        attach_wireframe(axis,x,y,z,1)
        axis.set(xlabel='Re(s)',ylabel='Im(s)',zlabel='Altura')
        probe=self.probe(figure)
        trace,=probe.traces
        def project():
            a,b,_=proj_transform(1.,3.,5.,axis.M)
            return a,b
        a,b=project()
        probe.motion(SimpleNamespace(inaxes=axis,xdata=a,ydata=b),force=True)
        probe.pin('a')
        self.assertEqual(trace.measurement(probe.a[trace.key]),(1.,3.,5.))
        self.assertIn('Altura = 5',probe.hint.text())
        axis.view_init(elev=54,azim=24);probe.canvas.draw()
        self.assertEqual(trace.measurement(probe.a[trace.key]),(1.,3.,5.))
        assert_allclose(probe.a[trace.key][:2],project(),rtol=0,atol=1e-15)

    def test_constellation_cursor_releases_and_reacquires_original_sample_with_guides(self):
        from signallab_pc.communications_figures import constellation_figure

        figure=Figure()
        constellation_figure(figure,np.array([-1-1j,1+1j]),np.array([.4+.3j,-.5+.2j]))
        axis=figure.axes[0]
        probe=self.probe(figure)
        exact=(.4,.3)
        def move(dx,dy):
            px,py=axis.transData.transform(exact)
            ratio=figure.canvas.device_pixel_ratio
            x,y=axis.transData.inverted().transform((px+ratio*dx,py+ratio*dy))
            probe.motion(SimpleNamespace(inaxes=axis,xdata=x,ydata=y),force=True)
            return x,y

        move(0,0)
        trace=probe.trace_by_key[probe.live_key]
        self.assertEqual(probe.live[trace.key],(*exact,0))
        self.assertIn('Posición del símbolo observado 0',probe.hint.text())
        self.assertTrue(probe.horizontal_guides[axis][0].get_visible())
        move(11,0)
        self.assertEqual(probe.live[trace.key],(*exact,0))
        free=move(32,-18)
        self.assertEqual(probe.live[probe.live_key],free)
        self.assertIn('Posición libre',probe.hint.text())
        probe.pin('a')
        before=probe.a.copy()
        axis.set_ylim(-.95,1.1)
        probe.canvas.draw()
        self.assertEqual(probe.a,before)
        move(1,1)
        self.assertEqual(probe.live[trace.key],(*exact,0))

    def test_histogram_cursor_reports_exact_interval_density_and_count(self):
        from signallab_pc.random_panel import _statistical_plot
        from signallab_pc.random_signals import statistics

        source = Signal([0,1,2,3,4,4])
        result = statistics(source,'real',2)
        self.assertEqual(result['histogram_edges'],[0.,2.,4.])
        self.assertEqual(result['histogram_counts'],[2,4])
        figure=Figure()
        axis=figure.add_subplot()
        _statistical_plot(axis,'histogram',{**result,'descriptive':{'component':'real'}})
        probe=self.probe(figure)
        for x,expected,legend in ((1,(1,1/6),'Intervalo [0, 2) · Recuento = 2'),
                                  (2,(3,1/3),'Intervalo [2, 4] · Recuento = 4'),
                                  (4,(3,1/3),'Intervalo [2, 4] · Recuento = 4')):
            with self.subTest(x=x):
                probe.motion(SimpleNamespace(inaxes=axis,xdata=x,ydata=.1),force=True)
                self.assertEqual(probe.live[probe.live_key][:2],expected)
                self.assertIn(legend,probe.hint.text())

    def test_eye_cursor_keeps_the_same_trajectory_in_i_and_q(self):
        from signallab_pc.communications_figures import eye_figure

        figure=Figure()
        indices=np.arange(21)
        source=Signal(indices-2j*indices,-2)
        eye_figure(figure,source,3,4,4)
        i_panel,q_panel=figure.axes
        probe=self.probe(figure)
        probe.motion(SimpleNamespace(inaxes=i_panel,xdata=0,ydata=10),force=True)
        self.assertIn('Traza 3 · Decisión n = 8 · Muestra n = 8',probe.hint.text())
        q_trace=next(trace for trace in probe.traces
                     if trace.axis is q_panel and trace.key in probe.live)
        self.assertEqual(probe.live[q_trace.key][:2],(0,-20))
        self.assertEqual(len(probe.traces),4)

    def test_cursor_keeps_infinite_rf_value_separate_from_its_visible_marker(self):
        figure=Figure()
        axis=figure.add_subplot()
        axis.set_ylabel('Módulo (dB)')
        VisibleCurve(axis,[1,2,3],[-120,-3,-6],scientific_y=[-np.inf,-3,-6])
        probe=self.probe(figure)
        probe.motion(SimpleNamespace(inaxes=axis,xdata=1,ydata=-120),force=True)
        self.assertIn('−∞',probe.hint.text())
        self.assertIn('límite de la escala',probe.hint.text())
        self.assertNotIn('−120',probe.hint.text())
        probe.pin('a')
        probe.motion(SimpleNamespace(inaxes=axis,xdata=2,ydata=-3),force=True)
        probe.pin('b')
        probe.build_readings_table()
        self.assertEqual(probe.table.item(0,2).text(),'−∞')
        self.assertNotIn('117',probe.table.item(0,6).text())

    def test_empirical_cdf_cursor_preserves_the_step_at_intermediate_coordinates(self):
        for x, y in (([0,1,2],[.2,.6,1]), ([2,1,0],[1,.6,.2])):
            figure=Figure()
            axis=figure.add_subplot()
            axis.step(x,y,where='post')
            trace,=collect(figure)
            self.assertEqual(trace.point(.9)[0],.9)
            self.assertEqual(trace.point(.9)[1],.2 if x[0]==0 else .6)
            self.assertEqual(trace.point(1)[1],.6)
            self.assertIsNone(trace.point(3))

    def test_new_map_data_resets_pins_and_cells_do_not_link_to_another_y_axis(self):
        figure=Figure();a,b=figure.subplots(2,1,sharex=True)
        image=a.imshow([[1,2],[3,4]],extent=(0,2,0,2),origin='lower');b.plot([0,1],[100,200])
        traces=collect(figure);values=readings(traces,b,1,200)
        self.assertNotIn(id(image),values)
        probe=self.probe(figure);probe.motion(SimpleNamespace(inaxes=a,xdata=.2,ydata=.2),force=True);probe.pin('a')
        image.set_data([[8,7],[6,5]]);probe.canvas.draw();self.assertIsNone(probe.a)

    def test_window_zoom_preserves_pins_and_controls_travel_with_figure(self):
        from signallab_pc.window_spectrum_view import WindowSpectrumView
        from signallab_pc.plot_view import install_enlarge
        widget=WindowSpectrumView();self.widgets.append(widget)
        x=np.linspace(0,np.pi,100001);magnitude=np.linspace(1,.001,len(x))
        widget.set_data(dict(frequency=x,magnitude=magnitude,metrics={'normalizable':True,'half_power_frequency':None}))
        install_enlarge(widget.toolbar);widget.canvas.draw();probe=widget.canvas._signallab_probe;axis=widget.figure.axes[0]
        self.assertIs(widget.scale.window(),widget.canvas._signallab_window)
        probe.motion(SimpleNamespace(inaxes=axis,xdata=x[12345],ydata=0),force=True);probe.pin('a');saved=dict(probe.a)
        axis.set_xlim(x[60000],x[60020]);widget.canvas.draw()
        self.assertEqual(probe.a,saved);self.assertEqual(len(widget.curve.line.get_xdata()),23)
        point=next(trace for trace in probe.traces if trace.key==id(widget.curve.line)).point(x[60007])
        self.assertEqual(point[0],x[60007]);self.assertAlmostEqual(point[1],20*np.log10(magnitude[60007]))

    def test_comparison_controls_export_the_last_result_without_duplicating_inputs(self):
        from PySide6.QtWidgets import QMainWindow
        from signallab_pc.project import Project
        from signallab_pc.result_journal import ResultJournal
        from signallab_pc.result_comparison import ComparisonDialog
        window=QMainWindow();self.widgets.append(window);window.project=Project();window.pages={};window.current_operation=None;window.refresh_project=lambda:None
        def publish(value,**options):
            journal=getattr(window,'_result_journal',None)
            if journal:value=journal.enrich(value)
            key=window.project.add(value,**options)
            if journal:journal.published(key,value)
            return key
        window.publish=publish;window._run_operation=lambda title,compute,accept:ResultJournal(window,title).accept(compute(),accept)
        publish(Signal([1,2,3],-1));publish(Signal([1,4,6],-1))
        dialog=ComparisonDialog(window);self.widgets.append(dialog);dialog.refresh();dialog.calculate_button.click()
        self.assertIsNotNone(dialog.data);self.assertEqual(len(window.project.headers('signal')),2);self.assertTrue(dialog.frequency_label.isHidden())
        data = dialog.data
        dialog.trace_mode.setCurrentIndex(2)
        self.assertEqual(len(dialog.figure.axes), 4)
        left, right = dialog.figure.axes[:2]
        self.assertTrue(left.get_shared_x_axes().joined(left, right))
        self.assertTrue(left.get_legend_handles_labels()[1][0].startswith('A ·'))
        self.assertTrue(right.get_legend_handles_labels()[1][0].startswith('B ·'))
        self.assertEqual((left.get_title(loc='left'), right.get_title(loc='left')), ('A', 'B'))
        self.assertNotEqual(left.lines[0].get_color(), right.lines[0].get_color())
        self.assertIs(dialog.data, data)
        self.assertEqual(len(window.project.headers('calculation')), 1)
        dialog.trace_mode.setCurrentIndex(0)
        selector = dialog.canvas._signallab_window.representation
        selector.rebuild()
        sections = {item.text():item.menu() for item in selector.menu().actions()}
        self.assertNotIn('Parte',sections)
        next(item for item in sections['Trazas'].actions() if item.text()=='Diferencia B−A').trigger()
        self.assertEqual(dialog.figure.axes[0].get_ylabel(),'Parte real')
        self.assertTrue(dialog.mode.isHidden())
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'difference.csv'
            with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName',return_value=(str(path),'')):dialog.export_button.click()
            self.assertTrue(path.exists());self.assertIn('B-A real',path.read_text(encoding='utf-8-sig'))
        record=window.project.get(window.project.headers('calculation')[-1]['id']);self.assertIn('source_ids',record['calculated_data'])
        ka=publish(Signal([0,0],0,.5,'s','Impulso A','continuous',metadata={'dirac_at_zero':[2.,0.]}))
        kb=publish(Signal([0,0],0,.5,'s','Impulso B','continuous',metadata={'dirac_at_zero':[5.,0.]}))
        dialog.refresh();dialog.a.setCurrentIndex(dialog.a.findData(ka));dialog.b.setCurrentIndex(dialog.b.findData(kb));dialog.calculate_button.click()
        selector.rebuild()
        parts = next(item.menu() for item in selector.menu().actions() if item.text()=='Parte')
        next(item for item in parts.actions() if item.text()=='Pesos de Dirac').trigger()
        self.assertEqual(dialog.figure.axes[0].get_ylabel(),'Peso real')



if __name__=='__main__':unittest.main()
