"""Independent references for RF experiments through the public request boundary."""

import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.rf_application import RFRequest, run_rf


class RFSweepRequests(unittest.TestCase):
    def test_matching_sweep_preserves_the_design_and_load_in_the_request(self):
        frequency = 100e6
        loads = np.array([80., 100., 120.])
        request = RFRequest('matching_sweep', {
            'design': {'method': 'quarter_wave', 'frequency_hz': frequency,
                       'source_ohm': 50, 'load_ohm_pairs': [100, 0]},
            'parameter': 'resistance_ohm', 'values': loads.tolist(),
            'frequencies_hz': [frequency, 2*frequency],
        })
        result = run_rf(RFRequest.from_document(request.document()))
        # A quarter-wave section inverts the load. At twice the design
        # frequency it is a half-wave section and repeats the load.
        expected = np.column_stack(((100-loads)/(100+loads), (loads-50)/(loads+50)))
        assert_allclose(result.data.reflection, expected, atol=1e-14)
        assert_allclose(result.data.delivered_power_fraction, 1-expected**2, atol=1e-14)
        self.assertEqual(result.document(vectors=True)['request'], request.document())
        with self.assertRaises(ValueError):
            run_rf(RFRequest('matching_sweep', {**request.parameters, 'solution': 1}))

    def test_noise_sweep_applies_the_prior_gain_to_the_second_stage(self):
        figures = [3, 6, 12]
        request = RFRequest('noise_sweep', {
            'stages': [{'name': 'LNA', 'gain_db': 10, 'noise_figure_db': 2},
                       {'name': 'Mixer', 'gain_db': -4}],
            'stage_index': 1, 'figures_db': figures, 'bandwidth_hz': 1000,
            'source_temperature_k': 30, 'required_snr_db': 7,
        })
        result = run_rf(request).data
        self.assertEqual(result['stage'], 'Mixer')
        temperature = 30 + 290*(10**0.2-1) + 29*(10**(np.array(figures)/10)-1)
        expected = 10*np.log10(1.380649e-23*temperature*1e6) + 7
        assert_allclose([row.sensitivity_dbm for row in result['noise']], expected, atol=1e-12, rtol=0)

    def test_bessel_sensitivity_uses_angular_frequency_in_the_rf_request(self):
        omega = np.array([0., 2., 4., 8.])
        request = RFRequest('bessel_sensitivity', {
            'order': 1, 'characteristic_rad_s': 4, 'perturbation': 1e-5,
            'omega_rad_s': omega.tolist(), 'normalization': 'delay',
        })
        result = run_rf(request).data
        # Differentiate H(jω) = a / (a + jω) with respect to a.
        assert_allclose(result['derivative'], 1j*omega/(4+1j*omega)**2, atol=1e-10, rtol=0)
