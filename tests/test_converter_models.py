"""Hand-computed converter characteristic, aperture, and spectral references."""

import math
import unittest

import numpy as np

from signallab_pc.converter_application import read_converter_request, run_converter, store_converter
from signallab_pc.converter_spectrum import ConverterSpectrumRequest, analyze_converter
from signallab_pc.converters import ADCModel, ADCRequest, ConverterScale, DACModel, DACRequest, hold_dac, sample_adc
from signallab_pc.model import Signal
from signallab_pc.oversampling import OversamplingRequest, study_oversampling
from signallab_pc.precision import Encoding
from signallab_pc.project import Project


class ConverterTests(unittest.TestCase):
    def test_adc_does_not_clip_nonfinite_noise_into_a_valid_code(self):
        model = ADCModel(ConverterScale(3, -1, 1), noise_rms=1e308, seed=1)
        source = Signal([1e308]*4)
        with self.assertRaisesRegex(FloatingPointError, 'ruido'):
            sample_adc(source, ADCRequest(model))
        np.testing.assert_array_equal(source.values, [1e308]*4)

    def test_converter_rejects_collapsed_levels_and_unrepresentable_sampling_instants(self):
        from unittest.mock import patch
        from signallab_pc.converters import adc_characteristic, dac_characteristic
        from signallab_pc.resources import ResourceLimitError

        with self.assertRaisesRegex(ValueError, 'niveles consecutivos'):
            ConverterScale(8, 1., math.nextafter(1., 2.))
        with self.assertRaisesRegex(ValueError, 'modelo ADC'):
            ADCRequest(None)
        scale = ConverterScale(2, 0., 1., gain=math.ulp(0.))
        with self.assertRaisesRegex(ValueError, 'LSB'):
            adc_characteristic(ADCModel(scale, (0., 0., 0.)))
        with self.assertRaisesRegex(ValueError, 'niveles finitos'):
            dac_characteristic(DACModel(ConverterScale(2, 0., 1.), (0., 0., 0., -4.)))
        model = ADCModel(ConverterScale(8, -10., 10.), aperture_s=.5)
        source = Signal([0, 1, 4, 9], 0, 1, 's', 'x', 'continuous')
        result = sample_adc(source, ADCRequest(model, times_s=(.5, 1.5)))
        np.testing.assert_allclose(result.observed, [.5, 2.5])
        with self.assertRaisesRegex(ValueError, 'resolución'):
            tiny = ADCModel(model.scale, aperture_s=1e-19)
            sample_adc(source, ADCRequest(tiny, times_s=(1.,)))
        with self.assertRaisesRegex(ValueError, 'segundos'):
            sample_adc(Signal(source.values, 0, 1, 'ms', 'x', 'continuous'), ADCRequest(model, times_s=(1.,)))
        with patch('signallab_pc.converters.MAX_ANALOG_POINTS', 3), self.assertRaises(ResourceLimitError):
            sample_adc(source, ADCRequest(model, times_s=(1.,)))
        with self.assertRaisesRegex(ValueError, 'jitter'):
            jitter = ADCModel(model.scale, jitter_rms_s=1., seed=0)
            sample_adc(source, ADCRequest(jitter, times_s=(1., 1.01)))

    def test_adc_threshold_inclusion_clipping_and_missing_code(self):
        model=ADCModel(ConverterScale(2,0.,4.),(1.,0.,0.))
        source=Signal([-1,0,1.99,2,3,4],origin=-4,metadata={'sample_rate_hz':1000,'time_start_s':.2})
        run=sample_adc(source,ADCRequest(model))
        np.testing.assert_array_equal(run.codes.values.real,[0,0,0,2,3,3])
        np.testing.assert_array_equal(run.signal.values.real,[.5,.5,.5,2.5,3.5,3.5])
        self.assertEqual(run.report['missing_codes'],[1])
        self.assertEqual(run.report['dnl_endpoint_lsb'],[1,-1,0,0])
        self.assertEqual(run.report['inl_endpoint_lsb'],[0,1,0,0,0])
        self.assertEqual((run.report['clipping_low'],run.report['clipping_high']),(1,1))
        self.assertEqual(run.signal.origin,-4)
        self.assertEqual(run.codes.metadata['time_start_s'],.2)

    def test_aperture_integrates_linear_pieces_on_an_explicit_irregular_grid(self):
        source=Signal([0,1,4,9],0,1,'s','x','continuous')
        model=ADCModel(ConverterScale(8,-10.,10.),aperture_s=.5)
        request=ADCRequest(model,times_s=(.75,1.125,2.5))
        observed=sample_adc(source,request)
        # Around 1.125, integrate x=t on [.875,1] and x=3t−2 on [1,1.375].
        reference=(.125*(.875+1)/2+.375*(1+2.125)/2)/.5
        np.testing.assert_allclose(observed.observed,[.75,reference,6.5],rtol=0,atol=2e-15)
        self.assertEqual(observed.report['actual_times_s'],[.75,1.125,2.5])
        self.assertNotIn('sample_rate_hz',observed.signal.metadata)
        self.assertTrue(observed.signal.metadata['irregular_time_grid'])
        with self.assertRaisesRegex(ValueError,'salen del intervalo'):
            sample_adc(source,ADCRequest(model,times_s=(0.,)))

    def test_adc_jitter_has_seeded_actual_times_and_input_gain_and_offset(self):
        source=Signal(np.arange(101)/100,0,.01,'s','rampa','continuous')
        model=ADCModel(ConverterScale(2,0.,1.,2.,-.125),jitter_rms_s=.001,seed=34)
        run=sample_adc(source,ADCRequest(model,10,.2,5))
        independent=.2+np.arange(5)/10+np.random.default_rng(34).normal(0,.001,5)
        np.testing.assert_allclose(run.report['actual_times_s'],independent,rtol=0,atol=1e-16)
        np.testing.assert_allclose(run.observed,independent,rtol=0,atol=1e-16)
        self.assertEqual(run.report['transitions'],[-.125,.375,.875,1.375,1.875])
        self.assertTrue(run.codes.metadata['clock_is_nominal'])

    def test_dac_reconstructs_codes_and_preserves_clock_and_nonmonotonic_flag(self):
        scale=ConverterScale(2,-2.,2.)
        source=Signal([0,2,1,3],origin=-1,metadata={'sample_rate_hz':8,'time_start_s':.25})
        model=DACModel(scale,(0.,1.5,-.5,0.))
        run=hold_dac(source,DACRequest(model,factor=2,method='zoh'))
        np.testing.assert_array_equal(run.levels.values.real,[-1.5,0,1,1.5])
        np.testing.assert_array_equal(run.waveform.values.real,[-1.5,-1.5,0,0,1,1,1.5])
        self.assertEqual(run.waveform.origin,.25)
        self.assertEqual(run.waveform.step,1/16)
        self.assertEqual(run.report['non_monotonic_steps'],[1])

    def test_fft_measures_tone_harmonic_and_spur_against_known_amplitudes(self):
        count=1024
        n=np.arange(count)
        record=np.cos(2*np.pi*73*n/count)+.02*np.cos(2*np.pi*146*n/count)+.01*np.cos(2*np.pi*204*n/count)+.4
        source=Signal(record,metadata={'sample_rate_hz':1024})
        for window,enbw in [('boxcar',1),('hann',1.5)]:
            spec=ConverterSpectrumRequest(73,window=window,harmonic_order=3,full_scale_peak=1)
            result=analyze_converter(source,spec)
            data=result.data
            self.assertAlmostEqual(data['snr']['db'],40.,places=8)
            self.assertAlmostEqual(data['sinad']['db'],10*math.log10(1/(.02**2+.01**2)),places=8)
            self.assertAlmostEqual(data['thd']['db'],20*math.log10(.02),places=8)
            self.assertAlmostEqual(data['sfdr']['db'],-20*math.log10(.02),places=8)
            self.assertEqual(data['spur_frequency_hz'],146)
            self.assertAlmostEqual(data['enbw_bins'],enbw,places=13)
            self.assertGreater(data['enob_bits'],5)

    def test_folded_harmonic_on_fundamental_is_flagged_without_double_counting(self):
        source=Signal(np.cos(2*np.pi*np.arange(96)/4),metadata={'sample_rate_hz':96})
        spec=ConverterSpectrumRequest(24,window='boxcar',harmonic_order=3)
        result=analyze_converter(source,spec)
        self.assertEqual(result.data['harmonics'][-1]['status'],'overlaps_fundamental')
        self.assertIsNone(result.data['thd']['db'])
        self.assertIsNone(result.data['enob_bits'])

    def test_converter_service_reuses_adc_code_record_for_dac(self):
        source=Signal([.7,1.7,2.7,3.7],metadata={'sample_rate_hz':16,'time_start_s':.2})
        spec=ADCRequest(ADCModel(ConverterScale(2,0.,4.)))
        rebuilt=read_converter_request({'schema':1,'operation':'adc','request':spec.document()})
        self.assertEqual(rebuilt,spec)
        first=run_converter(source,rebuilt)
        project=Project()
        receipt=store_converter(project,source,first)
        key=receipt['outputs']['codes']
        codes=project.get(key)
        second=run_converter(codes,DACRequest(DACModel(spec.model.scale),factor=2))
        output=store_converter(project,codes,second,source_id=key)
        np.testing.assert_array_equal(project.get(output['outputs']['waveform']).values.real,[.5,.5,1.5,1.5,2.5,2.5,3.5])

    def test_subtractive_uniform_dither_and_seed_match_known_zero_input_case(self):
        signal=Signal(np.zeros(256),metadata={'sample_rate_hz':1024})
        request=OversamplingRequest(osr=4,encoding=Encoding('fixed',2,2,'nearest_even'),
                                    distribution='uniform',subtractive=True,seed=124)
        expected=-np.random.default_rng(124).uniform(-.125,.125,256)
        result=study_oversampling(signal,request)
        np.testing.assert_array_equal(result.output.values.real,expected)
        np.testing.assert_array_equal(result.error.values.real,expected)
        self.assertEqual(result.data['codes'],[0]*256)
        self.assertGreater(result.data['total_error_power'],result.data['inband_error_power'])
        # Independently integrate the weighted periodogram using the DC-to-Nyquist clock.
        window=np.hanning(256)
        weighted=np.sum((expected*window)**2)/np.sum(window**2)
        self.assertAlmostEqual(result.data['total_error_power'],weighted,places=15)

    def test_sigma_delta_preserves_dc_and_matches_linearized_error_difference_identity(self):
        signal=Signal(np.full(512,.25),origin=-8,metadata={'sample_rate_hz':8192,'time_start_s':.2})
        request=OversamplingRequest('sigma_delta',osr=8,decimate=True)
        output=study_oversampling(signal,request)
        y=output.output.values.real
        self.assertEqual(set(y),{-1.,1.})
        self.assertAlmostEqual(y.mean(),.25)
        self.assertEqual(output.data['overloads'],0)
        integrator=np.cumsum(.25-np.r_[0,y[:-1]])
        q_error=y-integrator
        np.testing.assert_array_equal(y-.25,np.diff(np.r_[0,q_error]))
        self.assertEqual(output.data['linearized_ntf_samples'][0],0)
        self.assertEqual(output.data['linearized_ntf_samples'][-1],2)
        self.assertEqual(output.decimated.metadata['sample_rate_hz'],1024)
