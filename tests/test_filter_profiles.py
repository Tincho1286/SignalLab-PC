"""Independent checks for complementary filters and SOS conditioning."""

import unittest

import numpy as np

from signallab_pc.dsp_application import MedianRequest, SavitzkyGolayRequest, apply_median, design_fir
from signallab_pc.filter_profiles import condition_iir_design, condition_sos, median_filter, savitzky_golay, selective_profile
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.resources import ResourceLimitError


class FilterProfileTests(unittest.TestCase):
    def test_comb_peak_and_notch_are_complementary_at_their_extrema(self):
        omega = np.arange(9)*np.pi/8
        for method in ('comb_peak','comb_notch'):
            model = selective_profile(method,np.pi/4,4,sample_period_s=.01)
            basis = np.exp(-1j*np.outer(omega,np.arange(9)))
            gain = abs((basis@model.b)/(basis@model.a))
            # Both profiles reject DC. With the default pass_zero=False, the
            # resonant comb is shifted by half a tooth relative to the notch comb.
            expected = np.arange(9)%2
            np.testing.assert_allclose(gain,expected,atol=1e-13)
            self.assertEqual(model.sample_period_s,.01)
            self.assertLess(max(abs(np.roots(model.a))),1)

    def test_selective_filters_reject_unrepresentable_or_unstable_designs(self):
        for method,omega,q in (('unknown',1,2),('notch',np.pi,4),('resonator',1,0),
                               ('notch',1,np.inf),('comb_peak',np.pi/2,.5),
                               ('notch',1,1e-320),('resonator',1,.1),
                               ('notch',1e-10,4),('notch',1,1e300),('comb_peak',1.5,2)):
            with self.subTest(method=method,omega=omega,q=q), self.assertRaises(ValueError):
                selective_profile(method,omega,q)
        for omega in (2*np.pi/129,1e-320):
            with self.assertRaisesRegex(ResourceLimitError,'128'):
                selective_profile('comb_peak',omega,4)

    def test_third_derivative_uses_the_sample_clock_and_checks_scaling(self):
        h = savitzky_golay(9,4,3,sample_period_s=.25)
        t = np.arange(-16,17)*.25
        np.testing.assert_allclose(np.convolve(t**3+2*t,h.b,mode='valid'),6,atol=1e-12)
        for taps,degree,derivative,period in ((4,2,0,1),(5,5,0,1),(5,2,3,1),
                                               (5,2,1,0),(5,2,2,1e200),(5,2,2,1e-200),
                                               (5,2,2,1e-155)):
            with self.assertRaises(ValueError):
                savitzky_golay(taps,degree,derivative,sample_period_s=period)

    def test_median_edges_and_input_budget(self):
        source = Signal([3,2,1],metadata={'amplitude_units':'V'})
        for boundary,expected in (('zero',[2,2,1]),('symmetric',[3,2,1])):
            result = median_filter(source,3,boundary=boundary)
            np.testing.assert_array_equal(result.values,expected)
            self.assertEqual(result.metadata['amplitude_units'],'V')
        for invalid in (Signal([1j,2]),Signal([1,2],domain='continuous',step=.1,units='s')):
            with self.assertRaisesRegex(ValueError,'reales discretas'):
                median_filter(invalid,3)
        with self.assertRaises(ValueError):
            median_filter(source,2)
        with self.assertRaises(ValueError):
            median_filter(source,3,boundary='unknown')
        with self.assertRaises(ResourceLimitError):
            median_filter(Signal(np.zeros(33000)),513)

    def test_sos_uses_the_selected_order_and_keeps_the_other_filters(self):
        sections = np.array([[.1,0,0,1,-.8,0],[3,0,0,1,-.2,0]])
        cascade = Transfer([1],[1],sos=sections,roc={'mode':'radius','radius':1.})
        direct = Transfer([1,1],[1])
        bundle = {'systems':[direct,cascade], 'report':'Diseño'}
        for order,expected in (('keep',[1,2]),('radius',[2,1]),('peak',[1,2])):
            result = condition_iir_design(bundle,order=order,scaling='keep')
            self.assertIs(result['systems'][0],direct)
            conditioned = result['systems'][1]
            self.assertEqual(conditioned.roc,cascade.roc)
            self.assertEqual(result['sos_conditioning'][0]['section_order'],expected)
            np.testing.assert_array_equal(conditioned.sos,sections[np.array(expected)-1])
            self.assertIn('Pico interno',result['report'])
        np.testing.assert_array_equal(cascade.sos,sections)
        self.assertEqual(bundle['report'],'Diseño')

    def test_sos_rejects_anticausal_regions_and_invalid_sections(self):
        row = [1,0,0,1,-.5,0]
        for roc in ({'mode':'left'},{'mode':'radius','radius':.25}):
            with self.assertRaisesRegex(ValueError,'anticausal'):
                condition_sos(Transfer([1],[1],sos=[row],roc=roc))
        with self.assertRaisesRegex(ValueError,'SOS causal'):
            condition_sos(Transfer([1],[1]))
        for options in ({'order':'other'},{'scaling':'other'}):
            with self.assertRaises(ValueError):
                condition_sos(Transfer.from_sos([row]),**options)
        for section in ([0,0,0,1,-.5,0],[1,0,0,1,-1,0]):
            with self.assertRaisesRegex(ValueError,'ganancia'):
                condition_sos(Transfer.from_sos([section]))
        with self.assertRaises(ResourceLimitError):
            condition_sos(Transfer.from_sos([row]*33))

    def test_sos_rejects_gain_overflow_and_keeps_the_original_cascade(self):
        sections = [[1e-320,0,0,1,0,0],[1e308,0,0,1,0,0]]
        cascade = Transfer.from_sos(sections)
        with self.assertRaisesRegex(ValueError,'escalado'):
            condition_sos(cascade)
        np.testing.assert_array_equal(cascade.sos,sections)

        # The product is unity, but sorting by pole radius puts the two
        # largest gains first and overflows the intermediate signal.
        sections = [[gain,0,0,1,-pole,0] for gain,pole in
                    ((1e200,.1),(1e-200,.8),(1e200,.2),(1e-200,.9))]
        cascade = Transfer.from_sos(sections)
        with self.assertRaisesRegex(FloatingPointError,'acumulada'):
            condition_sos(cascade,order='radius',scaling='keep')
        result = condition_sos(cascade,order='radius',scaling='balanced')
        self.assertLess(result.report['max_response_delta_over_scale'],1e-10)
        np.testing.assert_array_equal(cascade.sos,sections)

    def test_fir_comparison_measures_coefficient_sensitivity_in_a_common_format(self):
        from signallab_pc.fir_comparison import compare_methods

        result=compare_methods([.28*np.pi],[.46*np.pi],.1,.05,19,fractional_bits=3)
        self.assertEqual(len(result['systems']),3)
        omega=np.linspace(0,np.pi,4097)
        for system,entry in zip(result['systems'],result['fir_comparison']['rows'],strict=True):
            values=np.rint(system.b.real*8)/8
            matrix=np.cos(np.outer(omega,np.arange(19)-9))
            target=np.max(abs(abs(matrix@values)-abs(matrix@system.b.real)))
            self.assertAlmostEqual(entry['coefficient_precision']['absolute_magnitude_change'],target,places=13)
            self.assertEqual(entry['estimated_multiplications'],19)
        self.assertIn('Variación máxima de |H|',result['report'])

    def test_notch_resonance_and_comb_locations_are_confirmed_by_polynomial_sum(self):
        omega=np.array([0.,np.pi/3,2*np.pi/3])
        for method,expected in [('notch',0),('resonator',1),('comb_notch',0)]:
            h=selective_profile(method,np.pi/3,5.)
            b=np.exp(-1j*np.outer(omega,np.arange(len(h.b))))@h.b
            a=np.exp(-1j*np.outer(omega,np.arange(len(h.a))))@h.a
            self.assertAlmostEqual(abs(b[1]/a[1]),expected,places=13)
            if method=='comb_notch':
                self.assertLess(abs(b[2]/a[2]),1e-13)
        with self.assertRaisesRegex(ValueError,'2π/P'):
            selective_profile('comb_peak',.47,3)

    def test_savitzky_golay_preserves_sampled_polynomials_and_derivative_sign(self):
        t=np.arange(-100,101,dtype=float)*.1
        samples=1+2*t+.5*t**2
        for derivative,expected in [(0,samples),(1,2+t),(2,np.ones(len(t)))]:
            system=design_fir(SavitzkyGolayRequest(31,4,derivative,.1)).transfer
            h=system.b.real
            filtered=np.convolve(samples,h,mode='valid')
            np.testing.assert_allclose(filtered,expected[15:-15],rtol=0,atol=2e-12)

    def test_median_has_no_transfer_and_preserves_timing(self):
        source=Signal([2,0,2],origin=-4,metadata={'sample_rate_hz':2,'time_start_s':.3})
        out=apply_median(MedianRequest(source,3))
        np.testing.assert_array_equal(out.values.real,[2,2,2])
        self.assertFalse(out.metadata['linear'])
        self.assertEqual(out.origin,-4)
        self.assertEqual(out.metadata['time_start_s'],.3)
        a=median_filter(Signal([2,0,0]),3)
        b=median_filter(Signal([0,0,2]),3)
        self.assertNotEqual((a.values+b.values).tolist(),out.values.tolist())

    def test_sos_preserves_response_poles_and_reduces_internal_peak(self):
        initial=np.array([[100,-30,0,1,-.25,0],[.01,.003,0,1,.45,0]])
        system=Transfer.from_sos(initial,sample_period_s=.01)
        result=condition_sos(system,order='least_growth',scaling='balanced')
        omega=np.linspace(0,np.pi,93)
        basis=np.exp(-1j*np.outer(omega,np.arange(3)))
        reference=np.prod((basis@initial[:,:3].T)/(basis@initial[:,3:].T),axis=1)
        actual=np.prod((basis@result.transfer.sos[:,:3].T)/(basis@result.transfer.sos[:,3:].T),axis=1)
        np.testing.assert_allclose(actual,reference,rtol=1e-13,atol=1e-14)
        self.assertEqual(result.report['section_order'],[2,1])
        self.assertLess(result.report['internal_peak_after'],result.report['internal_peak_before']/20)
        np.testing.assert_array_equal(result.transfer.sos[:,3:],initial[::-1,3:])
        self.assertEqual(result.transfer.sample_period_s,.01)
