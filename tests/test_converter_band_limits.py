"""Independent finite DFT, Parseval and folding checks for converter studies."""
import cmath
from fractions import Fraction
import json
import math
from threading import Event
import unittest

import numpy as np

from signallab_pc.converter_application import run_converter, store_converter
from signallab_pc.converter_spectrum import ConverterSpectrumRequest, analyze_converter
from signallab_pc.execution import ExecutionContext, ResourcePool
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.oversampling import OversamplingRequest, study_oversampling
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError


class ConverterBandTests(unittest.TestCase):
    def test_exact_zero_is_not_a_positive_power_below_machine_range(self):
        request=OversamplingRequest(sample_rate_hz=1e-100)
        exact=study_oversampling(Signal(np.full(16,.5)),request)
        self.assertEqual(exact.data['total_error_power'],0.)
        self.assertIsNone(exact.data['total_to_baseband_ratio_db'])
        with self.assertRaisesRegex(FloatingPointError,'pequeña'):
            study_oversampling(Signal(np.full(16,1e-180)),request)

    def test_inclusive_band_matches_direct_fourier_sum_independent_of_clock(self):
        for n,osr in ((88,4),(28,7),(31,3),(17,1),(18,1),(21,128)):
            with self.subTest(n=n,osr=osr):
                values=[.0002*math.cos(math.pi*i/osr) for i in range(n)]
                # Every sample rounds to zero. The quantization error is -x.
                window=[math.sin(math.pi*i/(n-1))**2 for i in range(n)]
                modes=[k for k in range(-(n//2),(n+1)//2) if abs(Fraction(k,n))<=Fraction(1,2*osr)]
                power=sum(abs(sum(-x*w*cmath.exp(-2j*math.pi*k*i/n)
                                  for i,(x,w) in enumerate(zip(values,window))))**2
                          for k in modes)/(n*sum(w*w for w in window))
                for rate in (48000,44100,.1):
                    result=study_oversampling(Signal(values),OversamplingRequest(osr=osr,sample_rate_hz=rate))
                    self.assertEqual(result.data['inband_bins'],len(modes))
                    self.assertAlmostEqual(result.data['inband_error_power']/power,1.,places=12)
                    if osr==1:self.assertEqual(result.data['total_to_baseband_ratio_db'],0.)

    def test_parseval_when_unweighted_sum_of_density_overflows(self):
        # A bipolar stream on zero input has constant squared error.
        with np.errstate(over='raise'):
            req=OversamplingRequest('sigma_delta',sample_rate_hz=1,full_scale=4e153)
            result=study_oversampling(Signal(np.zeros(16)),req)
        self.assertAlmostEqual(result.data['total_error_power']/1.6e307,1.,places=13)
        with self.assertRaisesRegex(FloatingPointError,'integrada'):
            study_oversampling(Signal(np.zeros(16)),OversamplingRequest(
                'sigma_delta',sample_rate_hz=1e6,full_scale=2e154))

    def test_measured_harmonic_at_upper_and_lower_edge(self):
        for tone,low,high,edge in ((8000,0,16000,16000),(20000,8000,24000,8000)):
            t=np.arange(90 if tone==8000 else 180)/48000
            x=Signal(np.sin(2*np.pi*tone*t)+.1*np.sin(4*np.pi*tone*t))
            def measure(a,b):
                return analyze_converter(x,ConverterSpectrumRequest(tone,48000,'boxcar',2,a,b))
            result=measure(low,high)
            self.assertEqual(result.data['harmonics'][0]['status'],'measured')
            self.assertEqual(result.frequency_hz[result.data['harmonics'][0]['bins'][0]],edge)
            self.assertAlmostEqual(result.data['thd']['db'],-20.,places=10)
            outside=measure(math.nextafter(low,math.inf),math.nextafter(high,0.))
            self.assertEqual(outside.data['harmonics'][0]['status'],'outside_measurement_band')

    def test_odd_length_nyquist_and_large_clock(self):
        result=analyze_converter(Signal(np.cos(np.arange(33)*np.pi/2)),
                                 ConverterSpectrumRequest(33,132,'boxcar',2))
        self.assertEqual(result.data['harmonics'][0]['bins'],[16])
        self.assertFalse(result.data['coherent_tone'])
        result=analyze_converter(Signal(np.cos(np.arange(32)*np.pi/4)),
                                 ConverterSpectrumRequest(1.25e307,1e308,'boxcar',2))
        self.assertEqual(result.data['enbw_hz'],1e308/32)
        json.dumps(result.data,allow_nan=False)

    def test_study_validation_and_recovery(self):
        for kwargs in (dict(osr=True),dict(osr=129),dict(seed=-1),dict(mode='other'),dict(encoding=None),
                       dict(subtractive=1),dict(mode='sigma_delta',distribution='uniform'),
                       dict(full_scale=True),dict(sample_rate_hz='8000'),dict(full_scale=10**400)):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                OversamplingRequest(**kwargs)
        for kwargs in (dict(noise_low_hz=-1),dict(noise_high_hz=True),dict(full_scale_peak=np.nan)):
            with self.assertRaises(ValueError):ConverterSpectrumRequest(100,**kwargs)
        with self.assertRaises(ValueError):OversamplingRequest.from_document({})
        req=OversamplingRequest('sigma_delta',sample_rate_hz=8000,full_scale=Fraction(1,2))
        self.assertEqual(OversamplingRequest.from_document(req.document()),req)
        for bad in (None,Signal([1]*15),Signal([1j]*16),Signal([9]*16),
                    Signal([0]*16,metadata={'sample_rate_hz':16000})):
            with self.assertRaises(ValueError):study_oversampling(bad,req)
        with self.assertRaises(ResourceLimitError):study_oversampling(Signal(np.zeros(131073)),req)
        source=Signal(np.zeros(128))
        stop=Event()
        pool=ResourcePool(2**24)
        ctx=ExecutionContext(cancel=stop,pool=pool,progress=lambda _:stop.set())
        with self.assertRaises(OperationCancelled):study_oversampling(source,req,context=ctx)
        with pool.reserve(2**24):
            self.assertTrue(stop.is_set())
        stop.clear()
        run=run_converter(source,req,context=ExecutionContext(pool=pool))
        project=Project()
        stop.set()
        with self.assertRaises(OperationCancelled):store_converter(project,source,run,context=ctx)
        self.assertFalse(list(project.records()))
        with pool.reserve(2**24):
            receipt=store_converter(project,source,run)
        self.assertAlmostEqual(project.get(receipt['report_id'])['total_error_power'],.25,places=14)

    def test_triangular_subtraction_reconstructs_analog_disturbance(self):
        req=OversamplingRequest(distribution='triangular',subtractive=True,seed=211,sample_rate_hz=48000)
        signal=Signal(np.zeros(257))
        result=study_oversampling(signal,req)
        step=2**-10
        disturbance=np.array(result.data['codes'])*step-result.output.values.real
        reference=(np.random.default_rng(211).random((2,257))-.5).sum(axis=0)*step
        np.testing.assert_array_equal(disturbance,reference)
        self.assertAlmostEqual(result.data['dither_rms_measured'],math.sqrt(reference@reference/257))

    def test_unresolved_or_partial_lines_do_not_produce_spurious_ratios(self):
        x=Signal(np.cos(np.arange(96)*2*np.pi/8),metadata={'sample_rate_hz':96})
        for order,high,status in ((8,48,'folded_to_dc'),(2,24,'straddles_measurement_band')):
            data=analyze_converter(x,ConverterSpectrumRequest(12,harmonic_order=order,noise_high_hz=high)).data
            self.assertEqual(data['harmonics'][-1]['status'],status)
            self.assertIsNone(data['thd']['db'])
            self.assertIsNone(data['snr']['db'])
        with self.assertRaisesRegex(ValueError,'lóbulo'):
            analyze_converter(x,ConverterSpectrumRequest(12,noise_high_hz=12.5))
        with self.assertRaisesRegex(ValueError,'ruido'):
            analyze_converter(x,ConverterSpectrumRequest(12,noise_low_hz=11,noise_high_hz=13))
        with self.assertRaisesRegex(ValueError,'registrada'):
            analyze_converter(x,ConverterSpectrumRequest(12,100))
        with self.assertRaisesRegex(ValueError,'muestreo'):
            analyze_converter(Signal(x.values),ConverterSpectrumRequest(12))
        with self.assertRaises(ResourceLimitError):
            analyze_converter(Signal(np.zeros(262145)),ConverterSpectrumRequest(12,96))
