"""Fourier coefficients, phase references and transitions between calculation modes."""
import math
import unittest
from unittest.mock import patch

import numpy as np
import sympy as sp

from signallab_pc import fourier, fourier_numerical, jobs
from signallab_pc.cas_engine import restore
from signallab_pc.model import Signal
from signallab_pc.series_algebra import K
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class ContinuousSeriesPhase(unittest.TestCase):
    def test_integral_fallback_retains_unevaluated_coefficients_and_rejects_divergence(self):
        from signallab_pc.series_algebra import _finite_integral, _integral
        from signallab_pc.symbolic import T

        zero, one = sp.S.Zero, sp.S.One
        with self.assertRaisesRegex(ValueError, 'finito'):
            _finite_integral(1 / T, zero, one)
        with patch('signallab_pc.cas_integrals.integrate', side_effect=NotImplementedError):
            self.assertEqual(_finite_integral(sp.sin(T), zero, one),
                             sp.Integral(sp.sin(T), (T, zero, one)))
        conditional = sp.Piecewise((1, sp.Symbol('a') > 0), (sp.oo, True))
        with patch('signallab_pc.cas_integrals.integrate', return_value=conditional):
            self.assertEqual(_finite_integral(sp.sin(T), zero, one),
                             sp.Integral(sp.sin(T), (T, zero, one)))
        self.assertEqual(_integral(zero, zero, one, sp.exp(-2 * sp.pi * sp.I * K * T)), zero)

    def test_piecewise_constant_cycle_preserves_the_dc_level_and_impulse_weight(self):
        from signallab_pc.series_algebra import _constant_cycle, analyze
        from signallab_pc.symbolic import T

        cycle = _constant_cycle([(sp.S.Zero, sp.S.Half, sp.Integer(2)),
                                 (sp.S.Half, sp.S.One, sp.S.Zero)], sp.S.One)
        self.assertEqual(cycle.subs(K, 0), 1)
        self.assertEqual(sp.simplify(cycle.subs(K, 1)), -2 * sp.I / sp.pi)
        self.assertIsNone(_constant_cycle([(sp.S.Zero, sp.S.One, sp.oo)], sp.S.One))
        self.assertIsNone(_constant_cycle([(sp.S.Zero, sp.S.One,
                                            sp.Piecewise((T, T < sp.S.Half), (1, True)))], sp.S.One))
        impulse = analyze('Dirac(t)', period=sp.S.One)
        self.assertEqual(impulse.coefficient, 1)

    def test_constant_cycle_distinguishes_isolated_samples_from_gaps(self):
        from signallab_pc.series_algebra import _constant_cycle, analyze
        from signallab_pc.symbolic import T

        def coefficient(piece):
            return _constant_cycle([(sp.S.Zero, sp.S.One, piece)], sp.S.One)

        isolated = sp.Piecewise((100, sp.Eq(T, sp.S.Half)), (2, True))
        self.assertEqual(coefficient(isolated).subs(K, 0), 2)
        self.assertEqual(coefficient(isolated).subs(K, 1), 0)
        self.assertIsNone(coefficient(sp.Piecewise((2, T < sp.S.Half))))
        self.assertIsNone(coefficient(sp.Piecewise((1, T < sp.Symbol('a')), (2, True))))
        with self.assertRaisesRegex(ValueError, 'período completo'):
            analyze('1', period=sp.S.One, condition=sp.sin(T) > 0)

    def test_exact_coefficients_survive_periods_outside_the_float_range(self):
        from signallab_pc.series_algebra import execute

        for period in ('10^500', '1/10^500'):
            with self.subTest(period=period):
                result = execute(dict(expression='1', period=period, harmonics='1'))
                self.assertTrue(result['evaluated'])
                self.assertIsNone(result['numeric_period'])
                self.assertIsNone(result['numeric_coefficients'])
                coefficient = restore(result['coefficient_encoded'])
                self.assertEqual([coefficient.subs(K, i) for i in (-1, 0, 1)], [0, 1, 0])

    def test_large_period_offsets_leave_the_dc_and_impulse_phases_intact(self):
        for start in (-10**13, 0, 10**13):
            with self.subTest(start=start):
                coeff = fourier.continuous_series(f'1+2*Dirac(t-({start}+.25))', start, 1, 64, 12)
                expected = [2*(-1j)**k + (k == 0) for k in range(-12, 13)]
                np.testing.assert_allclose(coeff.values, expected, atol=8e-15)
                self.assertEqual(coeff.metadata['period_start_s'], start)
                constant = fourier.continuous_series('1', start, 1, 64, 12)
                np.testing.assert_array_equal(constant.values, np.eye(1, 25, 12)[0])

    def test_midpoints_and_nonzero_origin_agree_with_direct_quadrature(self):
        start, period, cells, order = -1.375, 2.5, 23, 11
        coeff = fourier.continuous_series('t^2+i*t', start, period, cells, order)
        times = [start + (j+.5)*period/cells for j in range(cells)]
        expected = [sum((t*t+1j*t)*np.exp(-1j*math.tau*k*t/period) for t in times)/cells
                    for k in range(-order, order+1)]
        np.testing.assert_allclose(coeff.values, expected, atol=2e-14)
        self.assertEqual(coeff.metadata['cells'], cells)

    def test_alias_rejected_for_regular_part_but_impulses_need_no_quadrature(self):
        with self.assertRaisesRegex(ValueError, '17 celdas'):
            fourier.continuous_series('1', 0, 1, 8, 8)
        impulse = fourier.continuous_series('Dirac(t-.25)', 0, 1, 1, 8)
        np.testing.assert_allclose(impulse.values, [(-1j)**k for k in range(-8, 9)], atol=1e-14)
        with self.assertRaisesRegex(ValueError, 'centros de celda'):
            fourier.continuous_series('1', 10**18, 1, 1, 0)

    def test_synthesis_uses_integer_harmonics_and_preserves_amplitude_units(self):
        for first in (1, -3, 2**55+1, -2**55-1):
            with self.subTest(first=first):
                coeff = Signal([2, 1j], first, units='k', metadata={
                    'operation': 'continuous_fourier_series', 'period_s': 1, 'amplitude_units': 'V'})
                signal = fourier.synthesize_continuous(coeff, 10**13, 10**13+1, 5)
                expected = [2*1j**(j*first % 4) + 1j*1j**(j*(first+1) % 4) for j in range(5)]
                np.testing.assert_allclose(signal.values, expected, atol=2e-14)
                self.assertEqual(signal.metadata['amplitude_units'], 'V')
        with self.assertRaisesRegex(ValueError, 'período T'):
            fourier.synthesize_continuous(Signal([1], units='k', metadata={
                'operation': 'continuous_fourier_series'}), 0, 1, 5)

    def test_large_amplitude_normalized_before_restoring_scale_and_cancellation(self):
        coeff = fourier.continuous_series('1e307', 0, 1, 64, 2)
        np.testing.assert_allclose(coeff.values, [0, 0, 1e307, 0, 0], rtol=1e-14)
        from threading import Event

        cancelled = Event()
        cancelled.set()
        jobs.bind(cancelled, None)
        try:
            with self.assertRaises(jobs.OperationCancelled):
                fourier.continuous_series('cos(t)', 0, 1, 32, 3)
        finally:
            jobs.clear()

    def test_adaptive_quadrature_preserves_narrow_pulses_far_from_zero(self):
        for origin in (0, 10**13):
            with self.subTest(origin=origin):
                left = f'({origin}+1/4)'
                expression = f'where((t>={left}) & (t<{left}+1/10^12),2,0)'
                data = fourier_numerical.series(dict(
                    expression=expression, start=str(origin), period='1', harmonics='2'))
                values = np.array([complex(*pair) for pair in data['samples']])
                indices = np.arange(-2, 3)
                width = 1e-12
                expected = 2*width*np.sinc(indices*width)*np.exp(-1j*math.tau*indices*(.25+width/2))
                np.testing.assert_allclose(values, expected, atol=0, rtol=2e-14)

    def test_adaptive_quadrature_integrates_local_time_and_keeps_absolute_phase(self):
        for start in (-10**13, 10**10, 10**13):
            with self.subTest(start=start):
                request = dict(start=f'{start}+1/4', period='1', harmonics='3',
                               expression=f't-({start}+1/4)+2*Dirac(t-({start}+1/2))')
                data = fourier_numerical.series(request)
                values = np.array([complex(*pair) for pair in data['samples']])
                expected = [2*(-1)**k + ((-1j)**k * 1j/(math.tau*k) if k else .5)
                            for k in range(-3, 4)]
                np.testing.assert_allclose(values, expected, atol=2e-14)
                self.assertEqual(data['impulses'], [[start+.5, [2., 0.]]])


class SeriesWorkspace(DesktopSessionFixture):
    def series(self, index):
        window = self.window()
        route = ROUTES['fourier', index]
        window.open_tool(route)
        page = window.pages[route]
        return window, page, page.panel

    def compute(self, window):
        window.calculate_active()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()

    def test_switch_to_symbolic_then_back_to_numeric_clears_old_plot_and_records(self):
        window, page, panel = self.series(5)
        entry = page.context.source
        entry.series_length.field.setText('4')
        entry.expression.setText('cos(pi*n/2)')
        panel.series_method.setCurrentText('Numérico')
        self.compute(window)
        old_key = page.output.result_ids[0]
        tabs, index, _ = page.output.record_tab
        self.assertTrue(tabs.isTabVisible(index))
        entry.expression.setText('a*cos(pi*n/2)')
        panel.series_method.setCurrentText('Algebraico')
        self.compute(window)
        self.assertIsNone(panel.result)
        self.assertFalse(tabs.isTabVisible(index))
        self.assertFalse(panel.figure.axes)
        self.assertFalse(getattr(panel.canvas, '_signallab_has_plot_result', False))
        key = dict(page.output.formula_keys)['Coeficientes a[k]']
        self.assertNotIn(old_key, window.project.dependencies()[key])
        self.assertEqual(str(restore(window.project.get(key)['result']['cas_encoded']).subs(K, 1)), 'a/2')
        entry.expression.setText('sin(pi*n/2)')
        panel.series_method.setCurrentText('Numérico')
        self.compute(window)
        self.assertTrue(tabs.isTabVisible(index))
        self.assertEqual(page.output.formula_keys, [])
        np.testing.assert_allclose(panel.result.values, [0, -.5j, 0, .5j], atol=1e-14)

    def test_continuous_symbolic_amplitude_has_no_numerical_plot(self):
        window, page, panel = self.series(4)
        panel.expression.setText('a*cos(2*pi*t)')
        panel.period.setText('1')
        panel.harmonics.setText('2')
        panel.series_method.setCurrentText('Algebraico')
        self.compute(window)
        self.assertIsNone(panel.result)
        self.assertIn('doble precisión', panel.report.toPlainText())
        key = dict(page.output.formula_keys)['Coeficientes c[k]']
        self.assertEqual(str(restore(window.project.get(key)['result']['cas_encoded']).subs(K, -1)), 'a/2')

    def test_discrete_loaded_samples_keep_global_phase_and_registered_parent(self):
        window, page, panel = self.series(5)
        source = Signal([1, 0, 0, 0], -1, metadata={'amplitude_units': 'V'})
        original = window.publish(source, operation='Entrada')
        page.context.source.set_source(source, original)
        panel.series_method.setCurrentText('Algebraico')
        self.compute(window)
        key = dict(page.output.formula_keys)['Coeficientes a[k]']
        exact = restore(window.project.get(key)['result']['cas_encoded'])
        self.assertEqual(sp.simplify(exact.subs(K, 1)), sp.I/4)
        np.testing.assert_allclose(panel.result.values, np.array([1, 1j, -1, -1j])/4, atol=1e-14)
        numeric = page.output.result_ids[0]
        self.assertEqual(window.project.dependencies()[numeric], (original,))
        self.assertEqual(window.project.dependencies()[key], (numeric,))
        self.assertEqual(panel.result.metadata['amplitude_units'], 'V')

    def test_continuous_reconstruction_reads_recorded_and_explicit_periods(self):
        window, page, panel = self.series(4)
        page.series_operation.setCurrentIndex(1)
        coeff = Signal([1], 1, units='k', metadata={'operation': 'continuous_fourier_series', 'period_s': 2})
        page.context.source.set_source(coeff)
        panel.t0.setText('0')
        panel.t1.setText('1')
        panel.nt.setText('5')
        for override, period in (('', 2), ('1', 1)):
            panel.synthesis_period.setText(override)
            self.compute(window)
            expected = np.exp(1j*math.tau*np.arange(5)/(4*period))
            np.testing.assert_allclose(panel.result.values, expected, atol=1e-14)
        self.assertEqual(coeff.metadata['period_s'], 2)

    def test_discrete_synthesis_manual_and_recorded_origin(self):
        window, page, panel = self.series(5)
        page.series_operation.setCurrentIndex(1)
        entry = page.context.source
        entry.mode.setCurrentIndex(1)
        entry.samples.setText('0,1,0,0')
        entry.origin.setText('0')
        self.compute(window)
        np.testing.assert_allclose(panel.result.values, [1, 1j, -1, -1j], atol=1e-14)
        entry.origin.setText('1')
        with self.assertRaisesRegex(ValueError, 'inicio 0'):
            panel.discrete_synthesis()
        original = Signal([1, 2, 3], -7, metadata={'amplitude_units': 'mV'})
        entry.set_source(fourier.discrete_series(original))
        self.compute(window)
        self.assertEqual(panel.result.origin, -7)
        np.testing.assert_allclose(panel.result.values, original.values)
        self.assertEqual(panel.result.metadata['amplitude_units'], 'mV')
