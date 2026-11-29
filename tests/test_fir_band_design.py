"""Independent time-coefficient and Fourier-sum checks of the FIR variants."""

import numpy as np
import unittest

from signallab_pc.dsp_application import design_fir, store_fir_design
from signallab_pc.execution import ExecutionContext
from signallab_pc.fir_band_design import FIRBand, FIRBandDesignRequest
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError


def fourier_sum(coefficients, omega, *, centered=True):
    index = np.arange(len(coefficients))
    if centered:
        index = index - (len(coefficients)-1)/2
    return np.exp(-1j*np.multiply.outer(omega,index))@coefficients


class FIRBandDesignTests(unittest.TestCase):
    def test_least_squares_coefficients_are_cosine_projection_of_a_linear_band(self):
        spec = FIRBandDesignRequest('least_squares', 3, (FIRBand(0, np.pi, 0, end_gain=1),), .01)
        design = design_fir(spec)
        # Integral of omega/pi against cos(omega), divided by pi, is -2/pi**2.
        expected = [-2/np.pi**2, .5, -2/np.pi**2]
        np.testing.assert_allclose(design.transfer.b, expected, rtol=0, atol=2e-15)
        self.assertEqual(design.transfer.sample_period_s, .01)
        project = Project()
        filter_id, report_id = store_fir_design(project, design)
        [header] = project.headers('calculation')
        self.assertEqual(header['parents'], [filter_id])
        self.assertAlmostEqual(project.get(report_id)['measurements']['delay_samples'],1)

    def test_multiband_ripple_matches_fourier_sum_and_separate_targets(self):
        bands = (FIRBand(0,.2*np.pi,1),FIRBand(.3*np.pi,.55*np.pi,0,4),FIRBand(.65*np.pi,np.pi,.5))
        design = design_fir(FIRBandDesignRequest('equiripple', 61, bands))
        h = design.transfer.b
        np.testing.assert_allclose(h, h[::-1], atol=2e-15)
        for band, measured in zip(bands, design.measurements['bands'], strict=True):
            omega = np.linspace(band.start,band.stop,4097)
            values = fourier_sum(h,omega)
            expected = np.max(abs(values-band.gain))
            self.assertAlmostEqual(measured['peak_error'],expected,places=13)
            self.assertLess(expected,.016)

    def test_antisymmetric_modes_follow_hilbert_sign_and_radian_derivative(self):
        band = FIRBand(.15*np.pi,.85*np.pi,1)
        omega = np.linspace(band.start,band.stop,91)
        for method,target in [('hilbert', -1j), ('differentiator',1j*omega)]:
            model = design_fir(FIRBandDesignRequest(method, 35, (band,))).transfer
            np.testing.assert_allclose(model.b,-model.b[::-1],atol=2e-15)
            np.testing.assert_allclose(fourier_sum(model.b,omega),target,atol=8e-3,rtol=0)
            self.assertEqual(model.b[17],0)

    def test_halfband_has_exact_zero_taps_and_complementary_zero_phase_response(self):
        request = FIRBandDesignRequest.halfband(31,.4*np.pi)
        model = design_fir(request).transfer
        center = 15
        self.assertEqual(model.b[center],.5)
        self.assertTrue(np.all(model.b[(np.arange(31)-center)%2==0][np.arange(15)!=7]==0))
        omega = np.linspace(0,np.pi,141)
        np.testing.assert_allclose(fourier_sum(model.b,omega)+fourier_sum(model.b,np.pi-omega),1,atol=2e-14,rtol=0)

    def test_forced_nyquist_zero_and_budget_are_admitted_before_solver(self):
        with self.assertRaisesRegex(ValueError,'fuerza un cero en π'):
            FIRBandDesignRequest('equiripple', 32, (FIRBand(.5*np.pi,np.pi,1),))
        request = FIRBandDesignRequest.halfband(31,.4*np.pi)
        with self.assertRaises(ResourceLimitError):
            design_fir(request,ExecutionContext(max_work_bytes=100))
