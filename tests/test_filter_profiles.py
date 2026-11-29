"""Independent checks for complementary filters and SOS conditioning."""

import unittest

import numpy as np

from signallab_pc.dsp_application import MedianRequest, SavitzkyGolayRequest, apply_median, design_fir
from signallab_pc.filter_profiles import condition_sos, median_filter, selective_profile
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal


class FilterProfileTests(unittest.TestCase):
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
