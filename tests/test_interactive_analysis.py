"""Scientific examples and real controls for the interactive analysis additions."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import csv,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from numpy.testing import assert_allclose
from signallab_pc.roc_regions import regions
from signallab_pc.recurrence_inspector import inspect_step
from signallab_pc.difference_equations import solve
from signallab_pc.fir_comparison import compare,export_csv


class InteractiveMath(unittest.TestCase):
    def test_filter_design_uses_the_correct_bands_and_meets_independent_response_bounds(self):
        from signallab_pc.amplitude_design import design,masks
        from scipy.signal import sosfreqz
        grid=np.linspace(0,np.pi,4097)
        edges=(.2,.6)
        for kind,wp,ws in (('highpass',[.6],[.2]),('bandpass',[.35,.65],[.15,.85])):
            wp=np.array(wp)*np.pi
            ws=np.array(ws)*np.pi
            passing,stop=masks(grid,wp,ws,kind)
            if kind=='highpass':
                expected_pass=grid>=edges[1]*np.pi
                expected_stop=grid<=edges[0]*np.pi
            else:
                expected_pass=(grid>=.35*np.pi)&(grid<=.65*np.pi)
                expected_stop=(grid<=.15*np.pi)|(grid>=.85*np.pi)
            np.testing.assert_equal(passing[0],expected_pass)
            np.testing.assert_equal(stop,expected_stop)
            result=design(wp,ws,.1,.1,'kaiser',window='hann',fixed_length=51)
            coeff=result['systems'][0].b
            amplitude=np.abs(np.exp(-1j*grid[:,None]*np.arange(51))@coeff)
            self.assertLess(np.max(abs(amplitude[expected_pass]-1)),.1)
            self.assertLess(np.max(amplitude[expected_stop]),.1)
        comparison=design([.2*np.pi],[.6*np.pi],.1,.1,'compare',amplitudes=(2,))
        self.assertEqual(len(comparison['systems']),4)
        for system in comparison['systems']:
            _,response=sosfreqz(system.sos,worN=grid)
            self.assertGreaterEqual(abs(response[0]),1.9-1e-10)
            self.assertLessEqual(np.max(abs(response[grid>=.6*np.pi])),.1+1e-10)
            self.assertEqual(system.roc,{'mode':'right'})
        for kind,wp,ws in (('lowpass',[1],[3]),('bandstop',[1,8],[2,4]),('bandpass',[2,4],[1,8])):
            amplitudes=(1,1) if kind=='bandstop' else (1,)
            result=design(wp,ws,.1,.1,'butter',analog=True,amplitudes=amplitudes)
            self.assertEqual(result['specifications']['kind'],kind)
            system=result['systems'][0]
            for frequency in wp+ws:
                s=1j*frequency
                value=abs(np.polyval(system.b,s)/np.polyval(system.a,s))
                if frequency in wp:self.assertGreaterEqual(value,.9-1e-9)
                else:self.assertLessEqual(value,.1+1e-9)

    def test_fir_search_reports_its_limit_and_rejects_ambiguous_lengths(self):
        from signallab_pc.amplitude_design import design
        arguments=([.2*np.pi],[.5*np.pi],.1,.1,'kaiser')
        for options in ({'window':'invalid'},{'fixed_length':True},{'fixed_length':0},{'taps':-1}):
            with self.subTest(options=options),self.assertRaises(ValueError):
                design(*arguments,**options)
        with self.assertRaisesRegex(ValueError,'límite indicado'):
            design(*arguments,search=2)
        with patch('signallab_pc.amplitude_design._AUTOMATIC_FIR_WORK',512):
            with self.assertRaisesRegex(ValueError,'límite automático'):
                design(*arguments)
        result=design(*arguments)
        self.assertTrue(result['specification_met'])
        self.assertGreater(len(result['systems'][0].b),2)

    def test_recurrence_nonzero_start_and_original_initial_condition(self):
        result=solve(dict(coefficients=['2','-1'],expression='1',start=10,count=3,rest=False,initial=['3']))
        assert_allclose(np.asarray(result['numeric_samples'])[:,0],[2,1.5,1.25])
        first=inspect_step(result,10);self.assertEqual(first['forcing'],.5)
        self.assertEqual(first['contributions'][0]['index'],9);self.assertEqual(first['contributions'][0]['value'],3)
        self.assertEqual(first['contributions'][0]['source'],'Condición inicial');self.assertEqual(first['reconstructed'],2)
        self.assertEqual(inspect_step(result,11)['contributions'][0]['source'],'Calculada')
        with self.assertRaises(ValueError):inspect_step(result,9)

    def test_recurrence_complex_and_memoryless(self):
        result=solve(dict(coefficients=['1','-i/2'],expression='0',start=-1,count=3,rest=False,initial=['1+i']))
        expected=[-.5+.5j,-.25-.25j,.125-.125j]
        for n,y in zip(range(-1,2),expected):self.assertAlmostEqual(inspect_step(result,n)['computed'],y)
        simple=solve(dict(coefficients=['2','0'],expression='n',start=-2,count=2,rest=True,initial=[]))
        self.assertEqual(inspect_step(simple,-2)['computed'],-1);self.assertEqual(inspect_step(simple,-2)['contributions'],[])

    def test_roc_selection_recovers_a_known_bilateral_sequence(self):
        expression='z/((z-1/2)*(z-2))';data=regions(dict(kind='z',expression=expression))
        self.assertEqual([v['mode'] for v in data['regions']],['left','radius','right'])
        from signallab_pc.symbolic import execute
        choice=data['regions'][1]
        result=execute(dict(operation='z_inverse_expression',expression=expression,roc=choice['mode'],radius=choice['value'],include_samples=True,start=-2,count=5))
        assert_allclose(np.asarray(result['numeric_samples'])[:,0],[-1/6,-1/3,-2/3,-1/3,-1/6],rtol=1e-12)
        json.dumps(data,allow_nan=False)

    def test_laplace_global_delay_and_equivalent_factoring(self):
        a=regions(dict(kind='laplace',expression='exp(-2*s)/((s+1)*(s-2))'))
        b=regions(dict(kind='laplace',expression='1/((s+1)*(s-2)*exp(2*s))'))
        self.assertEqual(a['boundaries'],b['boundaries']);self.assertEqual(len(a['regions']),3)
        self.assertEqual(a['regions'][1]['mode'],'line');self.assertEqual(float(a['regions'][1]['value']),.5)
        json.dumps(a,allow_nan=False)

    def test_cancelled_poles_origin_and_close_boundaries(self):
        result=regions(dict(kind='z',expression='(z-1/2)/((z-1/2)*(z-2))'))
        self.assertEqual(len(result['poles']),1);self.assertEqual(len(result['regions']),2)
        repeated=regions(dict(kind='z',expression='1/(z-1/2)^5'));self.assertEqual(len(repeated['poles']),1);self.assertEqual(len(repeated['regions']),2)
        origin=regions(dict(kind='z',expression='1/z'));self.assertEqual(origin['poles'],[[0.,0.]])
        constant=regions(dict(kind='z',expression='z/z'))
        from signallab_pc.roc_picker import region_at
        self.assertEqual(region_at(constant,0),0)
        near=regions(dict(kind='z',expression='1/((z-1)*(z-1-10^(-20)))'))
        self.assertEqual(len(near['regions']),3);self.assertFalse(near['plot_available'])

    def test_roc_does_not_invent_regions_for_general_functions(self):
        with self.assertRaisesRegex(ValueError,'racional'):regions(dict(kind='z',expression='log(z)'))
        with self.assertRaisesRegex(ValueError,'parámetros'):regions(dict(kind='z',expression='1/(z-a)'))

    def test_equal_length_matches_the_window_definition_and_type_ii(self):
        result=compare([.2*np.pi],[.6*np.pi],.2,.15,['hann','hamming'],mode='length',length=12)
        n=np.arange(12)-5.5;ideal=.4*np.sinc(.4*n)
        for system,window,row in zip(result['systems'],[np.hanning(12),np.hamming(12)],result['fir_comparison']['rows']):
            assert_allclose(system.b,ideal*window,atol=1e-15)
            self.assertEqual(row['length'],12);self.assertEqual(row['fir_type'],'II');self.assertEqual(row['delay'],5.5)
        self.assertEqual(len(result['systems']),2)

    def test_explicit_one_tap_is_preserved_in_both_design_paths(self):
        from signallab_pc.amplitude_design import design
        single=design([.2],[.8],.1,.1,'kaiser',taps=1)
        batch=compare([.2],[.8],.1,.1,['kaiser'],mode='length',length=1)
        self.assertEqual(len(single['systems'][0].b),1)
        assert_allclose(single['systems'][0].b,batch['systems'][0].b)

    def test_equal_tolerances_returns_compliant_windows(self):
        result=compare([.2*np.pi],[.65*np.pi],.2,.15,['kaiser','hann'],mode='tolerances')
        for system,row in zip(result['systems'],result['fir_comparison']['rows']):
            self.assertTrue(row['met']);self.assertIsNotNone(row['metrics'])
            w=np.linspace(0,np.pi,16001);h=abs(system.response(w))
            self.assertGreaterEqual(h[w<=.2*np.pi].min(),.8-1e-10)
            self.assertLessEqual(h[w<=.2*np.pi].max(),1.2+1e-10)
            self.assertLessEqual(h[w>=.65*np.pi].max(),.15+1e-10)

    def test_partial_failure_csv_and_forbidden_nyquist_parity(self):
        from signallab_pc.amplitude_design import design
        def candidate(*args,**kwargs):
            if kwargs['window']=='blackman':raise ValueError('Presupuesto agotado para esta ventana')
            return design(*args,**kwargs)
        with patch('signallab_pc.amplitude_design.design',side_effect=candidate):
            result=compare([.2*np.pi],[.6*np.pi],.2,.15,['hann','blackman'],mode='length',length=12)
        self.assertEqual(len(result['systems']),1);self.assertIsNone(result['fir_comparison']['rows'][1]['system_index'])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'table.csv';export_csv(result['fir_comparison'],path)
            with path.open(encoding='utf-8-sig',newline='') as source:rows=list(csv.reader(source,delimiter=';'))
            self.assertEqual(len(rows),3);self.assertIn('Presupuesto agotado',rows[2][-1])
        with self.assertRaisesRegex(ValueError,'impar'):compare([.7*np.pi],[.4*np.pi],.2,.15,['hann'],mode='length',length=12)


class InteractiveUi(unittest.TestCase):
    def test_fourier_editor_samples_compares_and_exports_the_displayed_spectrum(self):
        from PySide6.QtWidgets import QFileDialog
        from signallab_pc.fourier_panel import FourierPanel
        from signallab_pc.storage import load_json
        from signallab_pc.toolbox import LocalContext, LocalInput, ResultView

        source = LocalInput('Entrada')
        source.bind_project(self.host)
        output = ResultView()
        self.widgets.extend([source, output])
        owner = LocalContext(self.host, source, output)
        panel = FourierPanel(owner)
        self.widgets.append(panel)
        with self.assertRaisesRegex(ValueError, 'resultado'):
            panel.export(True)
        with self.assertRaisesRegex(ValueError, 'resultado'):
            panel.use_result()
        panel.expression.setText('cos(2*pi*t)')
        panel.nt.setText('16')
        panel.temporal()
        assert_allclose(panel.result.axis, np.arange(16) / 16)
        assert_allclose(panel.result.values, np.cos(2*np.pi*np.arange(16)/16), atol=1e-14)
        source.mode.setCurrentIndex(1)
        source.samples.setText('1, 2, 3, 4')
        source.origin.setText('0')
        panel.nw.setText('33')
        panel.compare()
        panel.plot_mode.setCurrentIndex(2)
        self.assertTrue(panel.figure.axes[0].get_legend())
        self.assertTrue(panel.figure.axes[1].get_legend())
        self.assertEqual(panel.result.values.size, 33)
        self.assertAlmostEqual(panel.result.values[16].real, 10)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'spectrum.json'
            with patch.object(QFileDialog, 'getSaveFileName', side_effect=[('', ''), (str(target), '')]):
                panel.export(True)
                self.assertFalse(target.exists())
                panel.export(True)
            assert_allclose(load_json(target).values, panel.result.values)
        panel.use_result()
        self.assertIs(owner.result, panel.result)
        self.assertEqual(self.warnings, [])

    def test_control_buttons_preserve_the_input_and_publish_both_system_domains(self):
        from PySide6.QtWidgets import QMessageBox, QPushButton
        from signallab_pc.systems_panel import SystemsPanel, parse_list
        from signallab_pc.toolbox import LocalContext, LocalInput, ResultView

        source = LocalInput('Entrada')
        source.mode.setCurrentIndex(1)
        source.samples.setText('1, 2, 3')
        output = ResultView()
        self.widgets.extend([source, output])
        context = LocalContext(self.host, source, output)
        context.ready = True
        context.tool_title = 'Control'
        panel = SystemsPanel(context)
        self.widgets.append(panel)
        actions = {button.text(): button for button in panel.findChildren(QPushButton)}
        panel.control_fields['points'].setText('25')
        panel.fields['count'].setText('5')
        panel.b.setText('1')
        panel.a.setText('1, -0.5')
        actions['Usar coeficientes b/a'].click()
        actions['Respuesta al impulso'].click()
        assert_allclose(context.result.values, [.5**n for n in range(5)])
        actions['Respuesta al escalón'].click()
        assert_allclose(context.result.values, [2 - .5**n for n in range(5)])
        actions['Filtrar señal de entrada'].click()
        assert_allclose(context.result.values, [1, 2.5, 4.25])
        panel.a.setText('1')
        panel.b.setText('1, 1')
        actions['Usar coeficientes b/a'].click()
        actions['Filtrar señal de entrada'].click()
        assert_allclose(context.result.values[:3], [1, 3, 5])
        panel.domain.setCurrentIndex(1)
        panel.b.setText('1')
        panel.a.setText('1, 1')
        actions['Usar coeficientes b/a'].click()
        panel.control_fields['gain'].setText('0.5')
        for polarity, expected in (('negativa', 1.5), ('positiva', .5)):
            actions['Realimentación unitaria ' + polarity].click()
            assert_allclose(panel.system.a, [1, expected])
            self.assertIn(polarity, panel.report.toPlainText())
            actions['Usar coeficientes b/a'].click()
        actions['Respuesta continua al escalón'].click()
        assert_allclose(context.result.values, 1 - np.exp(-context.result.axis), atol=1e-11)
        actions['Lugar de raíces (realimentación negativa)'].click()
        self.assertEqual(self.warnings, [])
        self.assertTrue(panel.figure.axes)
        self.assertTrue(panel.figure.axes[0].lines)
        actions['Aplicar bilineal H(s) → H(z)'].click()
        self.assertEqual(panel.system.domain, 'digital')
        self.assertEqual(panel.domain.currentIndex(), 1)
        actions['Usar coeficientes b/a'].click()
        panel.b.setText('1, 2')
        actions['Usar coeficientes b/a'].click()
        with patch.object(QMessageBox, 'information') as info:
            actions['Respuesta continua al impulso'].click()
            info.assert_called_once()
        self.assertEqual(context.result.metadata['dirac_at_zero'], [1., 0.])
        assert_allclose(context.result.values, np.exp(-context.result.axis), atol=1e-11)
        self.assertEqual(self.warnings, [])
        with self.assertRaisesRegex(ValueError, 'coeficiente'):
            parse_list('')
        panel.a.setText('0')
        actions['Usar coeficientes b/a'].click()
        self.assertEqual(len(self.warnings), 1)

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        from test_workflow_contracts import Host
        self.host=Host();self.widgets=[];self.warnings=[]
        self.warning=patch('PySide6.QtWidgets.QMessageBox.warning',side_effect=lambda *args:self.warnings.append(str(args[2])));self.warning.start()

    def tearDown(self):
        self.warning.stop()
        for widget in self.widgets:widget.close();widget.deleteLater()
        self.host.bar.close();self.host.bar.deleteLater();self.app.processEvents()

    def test_filter_editor_rejects_bad_cutoffs_and_exports_the_evaluated_response(self):
        from PySide6.QtWidgets import QFileDialog
        from signallab_pc.systems_panel import SystemsPanel
        from signallab_pc.filters import Transfer
        editor=SystemsPanel(self.host)
        self.widgets.append(editor)
        editor.kind.setCurrentIndex(2)
        editor.fields['f1'].setText('pi')
        with self.assertRaisesRegex(ValueError,'frecuencia'):
            editor.design_fir()
        editor.fields['f1'].setText('pi/2')
        editor.fields['f2'].setText('pi/4')
        with self.assertRaisesRegex(ValueError,'banda'):
            editor.design_fir()
        editor.fields['q'].setText('0')
        with self.assertRaisesRegex(ValueError,'Q'):
            editor.design_biquad()
        with self.assertRaisesRegex(ValueError,'respuesta'):
            editor.export_response()
        editor._accept_system(Transfer([1],[1,-.5]))
        editor.fields['wmin'].setText('0')
        editor.fields['wmax'].setText('pi')
        editor.fields['points'].setText('1')
        with self.assertRaisesRegex(ValueError,'puntos'):
            editor.analyze()
        editor.fields['points'].setText('9')
        editor.spacing.setCurrentIndex(1)
        with self.assertRaisesRegex(ValueError,'logarítmica'):
            editor.analyze()
        editor.spacing.setCurrentIndex(0)
        editor.analyze()
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'response.csv'
            model=Path(directory)/'model.json'
            with patch.object(QFileDialog,'getSaveFileName',return_value=('', '')) as save:
                editor.export_response()
                editor.save_system()
                self.assertFalse(list(Path(directory).iterdir()))
                save.return_value=(str(path),'')
                editor.export_response()
                save.return_value=(str(model),'')
                editor.save_system()
            omega,real,imag=np.loadtxt(path,delimiter=',').T
            assert_allclose(omega,np.linspace(0,np.pi,9))
            assert_allclose(real+1j*imag,1/(1-.5*np.exp(-1j*omega)))
            editor._accept_system(Transfer([3],[1]))
            with patch.object(QFileDialog,'getOpenFileName',return_value=('', '')) as choose:
                editor.open_system()
                assert_allclose(editor.system.b,[3])
                choose.return_value=(str(model),'')
                editor.open_system()
            assert_allclose(editor.system.a,[1,-.5])
            self.assertIsNone(editor.last_response)

    def test_pole_editor_preserves_sections_on_gain_change_and_drops_stale_roc_on_pole_change(self):
        from signallab_pc.systems_panel import SystemsPanel
        from signallab_pc.filters import Transfer
        editor=SystemsPanel(self.host)
        self.widgets.append(editor)
        system=Transfer.from_sos([[1,0,0,1,-.25,0]],sample_period_s=.05)
        system.roc={'mode':'right'}
        editor.load_root_design(system,None)
        editor.design_roots()
        self.assertEqual(editor.system.to_document(),system.to_document())
        editor.fields['gain'].setText('2')
        editor.design_roots()
        self.assertIsNotNone(editor.system.sos)
        self.assertEqual(editor.system.roc,system.roc)
        omega=np.linspace(0,np.pi,21)
        assert_allclose(editor.system.response(omega),2/(1-.25*np.exp(-1j*omega)))
        editor.fields['poles'].setText('.75')
        editor.fields['zeros'].clear()
        editor.design_roots()
        self.assertEqual(editor.system.sample_period_s,.05)
        self.assertIsNone(editor.system.roc)
        # With no finite zero the expression is 2/(z-0.75), with one sample of delay.
        assert_allclose(editor.system.response(omega),2/(np.exp(1j*omega)-.75))

    def test_contour_inverse_and_frequency_map_use_the_selected_operation_and_branch(self):
        from signallab_pc.course_tools_panel import CourseToolsPanel
        from signallab_pc.filters import Transfer
        contour=CourseToolsPanel(self.host,'inverse_z')
        self.widgets.append(contour)
        contour.set_system(Transfer([1],[1,-.5]))
        contour.fields['start'].setText('-2')
        contour.fields['count'].setText('5')
        contour.fields['points'].setText('512')
        contour.calculate()
        self.assertEqual(self.warnings,[])
        self.assertEqual(contour.tabs.currentIndex(),1)
        assert_allclose(contour.items[0].values,[0,0,1,.5,.25],atol=1e-10)
        self.assertEqual(contour.items[0].origin,-2)
        self.assertEqual(self.host.project.get(contour.records[0]).origin,-2)
        mapping=CourseToolsPanel(self.host,'mapping')
        self.widgets.append(mapping)
        mapping.fields['method'].setCurrentIndex(1)
        mapping.fields['direction'].setCurrentIndex(0)
        mapping.fields['omega'].setText('pi/2')
        mapping.fields['branch'].setText('1')
        mapping.fields['period'].setText('0.5')
        mapping.calculate()
        self.assertIn(f'{5*np.pi:.12g}',mapping.report.toPlainText())
        self.assertIn('Rama k: 1',mapping.report.toPlainText())
        mapping.fields['direction'].setCurrentIndex(1)
        mapping.fields['analog'].setText('pi')
        mapping.calculate()
        self.assertIn(f'{np.pi/2:.12g}',mapping.report.toPlainText())
        self.assertEqual(self.warnings,[])

    def test_bandpass_sampling_exports_only_calculated_intervals_and_checks_contact(self):
        from PySide6.QtWidgets import QFileDialog
        from signallab_pc.course_tools_panel import CourseToolsPanel
        panel=CourseToolsPanel(self.host,'bandpass_sampling')
        self.widgets.append(panel)
        panel.export_sampling_bands()
        panel.use_sampling_rate()
        panel.fields['low'].setText('9')
        panel.fields['high'].setText('11')
        panel.fields['candidate'].setText('11')
        panel.calculate()
        self.assertFalse(panel.use_rate_button.isEnabled())
        panel.use_sampling_rate()
        self.assertEqual(panel.tabs.currentIndex(),1)
        panel.fields['candidate'].setText('12')
        panel.calculate()
        self.assertTrue(panel.use_rate_button.isEnabled())
        self.assertIn('Admisible',panel.bandpass_result['status'])
        with tempfile.TemporaryDirectory() as directory:
            filename=Path(directory)/'bands.csv'
            with patch.object(QFileDialog,'getSaveFileName',return_value=('', '')) as save:
                panel.export_sampling_bands()
                self.assertFalse(filename.exists())
                save.return_value=(str(filename),'')
                panel.export_sampling_bands()
            self.assertIn('omega_low_rad_s',filename.read_text(encoding='utf8'))
        assert_allclose(panel.bandpass_result['lower'][:2],[22,11])
        self.assertEqual(self.warnings,[])

    def test_course_band_reports_energy_and_rejects_reversed_bounds(self):
        from signallab_pc.course_tools_panel import CourseToolsPanel
        from signallab_pc.model import Signal

        panel = CourseToolsPanel(self.host, 'band')
        self.widgets.append(panel)
        spectrum = Signal(np.ones(129), -np.pi, np.pi/64, 'rad/muestra', 'X', 'frequency')
        key = self.host.project.add(spectrum)
        panel.source.set_source(spectrum, key)
        panel.fields['low'].setText('-pi/2')
        panel.fields['high'].setText('pi/2')
        panel.calculate()
        self.assertEqual(self.warnings, [])
        self.assertEqual(self.host.project.dependencies()[panel.records[0]], (key,))
        assert_allclose(panel.items[0].values[[0, 64, -1]], [0, .5, 1], atol=1e-12)
        before = self.host.project.document()
        panel.fields['low'].setText('pi')
        panel.calculate()
        self.assertTrue(self.warnings)
        self.assertEqual(self.host.project.document(), before)

    def test_course_designs_preserve_bessel_edges_and_sos_conditioning(self):
        from signallab_pc.course_tools_panel import CourseToolsPanel
        from signallab_pc.filters import Transfer
        from scipy import signal

        analog = CourseToolsPanel(self.host, 'analog')
        digital = CourseToolsPanel(self.host, 'iir')
        self.widgets.extend([analog, digital])
        for field, value in (('method', 'bessel_prototype'), ('bessel_kind', 'bandpass'),
                             ('bessel_norm', 'mag')):
            control = analog.fields[field]
            control.setCurrentIndex(control.findData(value))
        analog.fields['bessel_low'].setText('2')
        analog.fields['bessel_high'].setText('5')
        analog.calculate()
        self.assertEqual(self.warnings, [])
        expected = signal.bessel(2, [2, 5], btype='bandpass', analog=True, norm='mag')
        omega = np.array([0., 2., 3., 5., 8.])
        assert_allclose(analog.items[0].response(omega), signal.freqs(*expected, worN=omega)[1],
                        atol=1e-12)
        digital.fields['method'].setCurrentIndex(digital.fields['method'].findData('butter'))
        digital.calculate()
        self.assertEqual(self.warnings, [])
        original = digital.items[0]
        scaling = digital.fields['sos_scaling']
        scaling.setCurrentIndex(scaling.findData('balanced'))
        digital.calculate()
        self.assertEqual(self.warnings, [])
        grid = np.linspace(0, np.pi, 33)
        assert_allclose(digital.items[0].response(grid), original.response(grid), atol=1e-11)
        self.assertIsNotNone(digital.items[0].sos)
        self.assertIsInstance(self.host.project.get(digital.records[0]), Transfer)

    def test_course_system_picker_respects_domain_and_reconstruction_mode(self):
        from signallab_pc.course_tools_panel import CourseToolsPanel
        from signallab_pc.filters import Transfer

        panel = CourseToolsPanel(self.host, 'phase')
        self.widgets.append(panel)
        mode = panel.fields['phase_mode']
        mode.setCurrentIndex(mode.findData('reconstruct'))
        panel.choose_system()
        self.assertEqual(mode.currentData(), 'reconstruct')
        panel.set_system(Transfer([1], [1, 1], 'analog'))
        self.assertEqual(mode.currentData(), 'reconstruct')
        self.assertIn('discreto', self.warnings.pop())
        key = self.host.project.add(Transfer([1, 2, 1], [1]))
        with patch.object(self.host, 'choose_record', return_value=key):
            panel.choose_system()
        self.assertEqual(panel.parent_id, key)
        self.assertEqual(mode.currentData(), 'factor')
        mode.setCurrentIndex(mode.findData('linear'))
        panel.calculate()
        self.assertEqual(self.warnings, [])
        self.assertIsNotNone(panel.phase_adjustment)
        with patch.object(self.host, 'send_system') as send:
            panel.send(9)
            self.assertEqual(send.call_args.args[1], panel.records[0])
            self.assertEqual(send.call_args.args[2][1:3], ('systems', 9))

    def test_filter_bands_draw_the_correct_rejection_regions_in_both_scales(self):
        from matplotlib.figure import Figure
        from signallab_pc.course_tools_panel import CourseToolsPanel
        panel=CourseToolsPanel(self.host,'fir')
        self.widgets.append(panel)
        for kind,wp,ws,stop in (('highpass',[2],[1],[(0,1)]),
                               ('bandpass',[1,2],[.5,2.75],[(0,.5),(2.75,np.pi)])):
            for linear in (True,False):
                axis=Figure().subplots()
                panel.draw_specifications(axis,dict(wp=wp,ws=ws,kind=kind,dp=.05,ds=.01),linear)
                expected=.01 if linear else -40
                lines=[line for line in axis.lines if list(line.get_ydata())==[expected,expected]]
                self.assertEqual([tuple(line.get_xdata()) for line in lines],stop)
                self.assertEqual(len(axis.patches),len(wp)+len(stop)+1)
        panel.export_compensation()

    def test_filter_table_selects_the_reused_system_and_clears_on_single_design(self):
        from signallab_pc.course_tools_panel import CourseToolsPanel
        panel=CourseToolsPanel(self.host,'fir');self.widgets.append(panel)
        panel.fields['comparison_mode'].setCurrentIndex(2);panel.fields['common_length'].setText('12')
        panel.band_edges.edits[0].setText('.2*pi');panel.band_edges.edits[1].setText('.6*pi')
        panel.fields['dp'].setText('.2');panel.fields['ds'].setText('.15');panel.fields['compare_kaiser'].setChecked(False)
        panel.calculate();self.assertEqual(self.warnings,[]);self.assertEqual(len(panel.items),2)
        panel.fir_comparison_view.table.setCurrentCell(1,0)
        self.assertEqual(panel.selector.currentIndex(),1)
        self.assertEqual(self.host.project.get(panel.records[1]).name,panel.items[1].name)
        panel.fields['comparison_mode'].setCurrentIndex(0);panel.fields['taps'].setText('12');panel.calculate()
        self.assertEqual(self.warnings,[]);self.assertIsNone(panel.fir_comparison_view.data)

    def test_roc_application_and_stale_definition_guard(self):
        from signallab_pc.transform_lab import TransformLab
        from signallab_pc.roc_picker import RocPicker
        panel=TransformLab(self.host,'laplace');self.widgets.append(panel);panel.mode.setCurrentIndex(1)
        panel.expression.setText('1/((s+1)*(s-2))');data=regions(dict(kind='laplace',expression=panel.expression.text()))
        picker=RocPicker(panel,data)
        from signallab_pc.plot_view import install_enlarge
        install_enlarge(picker.toolbar);self.assertIs(picker.canvas.parentWidget(),picker)
        picker.choice.setCurrentIndex(1);picker.apply(False)
        self.assertEqual(panel.interpretation.currentIndex(),1);self.assertEqual(panel.laplace_roc.currentIndex(),2)
        self.assertEqual(float(panel.sigma.text()),.5)
        picker=RocPicker(panel,data);picker.choice.setCurrentIndex(1);panel.expression.setText('1/(s+4)');picker.apply(False)
        self.assertIn('cambió',picker.status.text());picker.close()

    def test_real_inverse_button_process_and_selected_bilateral_result(self):
        from signallab_pc.transform_lab import TransformLab
        panel=TransformLab(self.host,'z');self.widgets.append(panel);panel.mode.setCurrentIndex(1)
        panel.expression.setText('z/((z-1/2)*(z-2))');panel.start.setText('-2');panel.count.setText('5')
        panel.roc_button.click();self.assertEqual(self.warnings,[])
        self.assertIsNotNone(panel.roc_picker);panel.roc_picker.choice.setCurrentIndex(1);panel.roc_picker.apply(True)
        self.assertEqual(self.warnings,[]);self.assertIsNotNone(panel.last)
        assert_allclose(np.asarray(panel.last['numeric_samples'])[:,0],[-1/6,-1/3,-2/3,-1/3,-1/6],rtol=1e-12)

    def test_difference_solution_switches_between_symbolic_and_numerical_reuse(self):
        from signallab_pc.difference_panel import DifferencePanel
        from signallab_pc.symbolic import execute
        panel=DifferencePanel(self.host)
        self.widgets.append(panel)
        panel.prepare_reuse()
        panel.prepare_cas()
        self.assertEqual(panel.use_menu.actions(),[])
        self.assertEqual(panel.cas_menu.actions(),[])
        panel.coefficients.setText('1,-1/2')
        panel.expression.setText('1')
        panel.count.setText('5')
        panel.start.setText('-2')
        expected=2-2.**(-np.arange(5))
        with patch('signallab_pc.difference_panel.run_request',side_effect=lambda request,**kw:execute(request)):
            panel.method.setCurrentIndex(0)
            panel.calculate()
            self.assertEqual(panel.tabs.currentIndex(),0)
            self.assertIsNotNone(panel.result_key)
            self.assertIsNotNone(panel.transfer_key)
            panel.prepare_reuse()
            panel.prepare_cas()
            self.assertIn('Solución y[n]',[a.text() for a in panel.cas_menu.actions()])
            self.assertIn('Usar señal y[n] en…',[a.text() for a in panel.use_menu.actions()])
            assert_allclose(panel.output.result.values,expected)
            panel.method.setCurrentIndex(1)
            panel.calculate()
            self.assertEqual(panel.tabs.currentIndex(),0)
            self.assertIsNone(panel.result_key)
            self.assertIsNone(panel.transfer_key)
            panel.prepare_cas()
            panel.prepare_reuse()
            self.assertEqual([a.text() for a in panel.cas_menu.actions()],['Muestras de y[n]'])
            self.assertTrue(panel.use_menu.actions())
            record=self.host.project.get(panel.numeric_key)
            self.assertEqual(record.origin,-2)
            assert_allclose(record.values,expected)
            self.assertEqual(record.metadata['calculation_status'],'approximate')

    def test_inspector_navigation_uses_last_computed_snapshot(self):
        from signallab_pc.difference_panel import DifferencePanel
        result=solve(dict(coefficients=['2','-1'],expression='1',start=10,count=3,rest=False,initial=['3']))
        panel=DifferencePanel(self.host);self.widgets.append(panel);panel.inspector.set_result(result)
        panel.expression.setText('100');panel.inspector.next.click()
        self.assertEqual(panel.inspector.index.text(),'11');self.assertIn('1.5',panel.inspector.report.toPlainText())
        self.assertIn('y[10]',panel.inspector.report.toPlainText())


if __name__=='__main__':unittest.main()
