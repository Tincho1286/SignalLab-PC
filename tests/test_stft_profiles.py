"""Independent checks of the plan against discrete sums, clocks and actual transforms."""
from unittest import TestCase

import numpy as np
from scipy.signal import check_NOLA, check_COLA

from signallab_pc.experimental_time_frequency import analyze_stft, synthesize_stft
from signallab_pc.model import Signal
from signallab_pc.resources import ResourceLimitError
from signallab_pc.stft_profiles import PROFILES, plan_stft


class Plans(TestCase):
    def test_dtmf_tone_and_noise_bandwidth(self):
        plan=plan_stft(543743,rate=48000,profile='dtmf')
        self.assertEqual((plan.length,plan.hop,plan.nfft,plan.frames),(4096,480,4096,1134))
        self.assertEqual(plan.bin_spacing,11.71875)
        self.assertAlmostEqual(plan.noise_bandwidth,17.578125)
        self.assertTrue(plan.nola)
        self.assertFalse(plan.cola)
        self.assertIn('0.085333 s',plan.describe())
        self.assertEqual(plan_stft(8000,rate=8000,profile='dtmf').hop,80)
        self.assertEqual(plan_stft(8192,rate=48000,profile='dtmf',overlap=0).hop,4096)
        self.assertIn('1633 Hz',plan_stft(256,rate=3200,profile='dtmf').describe())
        self.assertIn('Sin Fs',plan_stft(256,profile='dtmf').describe())
        self.assertIn('73 Hz',plan_stft(256,rate=48000,profile='dtmf').describe())

    def test_profiles_predict_shapes_and_inverse_for_odd_record(self):
        x=Signal(np.cos(.73*np.arange(4111)),metadata={'sample_rate_hz':48000.})
        for profile in PROFILES:
            with self.subTest(profile=profile):
                p=plan_stft(len(x.values),rate=48000,profile=profile)
                transform=analyze_stft(x,p.length,p.overlap,p.nfft,'hann')
                self.assertEqual(transform['values'].shape,(p.nfft,p.frames))
                self.assertEqual(p.nola,check_NOLA(transform['weights'],p.length,p.overlap))
                self.assertEqual(p.cola,check_COLA(transform['weights'],p.length,p.overlap))
                np.testing.assert_allclose(synthesize_stft(transform).values,x.values,atol=5e-13)

    def test_zero_padding_does_not_change_support_or_enbw(self):
        short=plan_stft(600,length=51,nfft=51,overlap=23,window='boxcar')
        padded=plan_stft(600,length=51,nfft=204,overlap=23,window='boxcar')
        self.assertEqual(short.frames,padded.frames)
        self.assertAlmostEqual(short.noise_bandwidth,2*np.pi/51)
        self.assertEqual(short.noise_bandwidth,padded.noise_bandwidth)
        self.assertEqual(short.bin_spacing,4*padded.bin_spacing)
        self.assertIn('ceros',padded.describe())
        self.assertIn('primera muestra',plan_stft(128,boundary='tail').describe())
        self.assertFalse(plan_stft(128,length=8,overlap=0).nola)

    def test_memory_admission_and_explicit_choices(self):
        options=dict(count=48000,rate=48000,profile='voice',available_bytes=70_000_000)
        single=plan_stft(**options)
        self.assertEqual(single.overlap,single.length//2)
        self.assertIn('redujo',single.describe())
        with self.assertRaises(ResourceLimitError):
            plan_stft(**options,overlap=768)
        with self.assertRaises(ResourceLimitError):
            plan_stft(**options,channels=2)
        with self.assertRaises(ResourceLimitError):
            plan_stft(10**7,profile='iq')
        self.assertEqual(plan_stft(500,nfft=16).length,16)
        self.assertGreater(plan_stft(500,overlap=70).length,70)
        self.assertEqual(plan_stft(48000,rate=48000,available_bytes=55_000_000).overlap,512)
        for kwargs in (dict(profile='unknown'),dict(rate=0),dict(nfft=1),dict(channels=0),
                       dict(window='kaiser',beta=-1),dict(length=501)):
            with self.assertRaises(ValueError):plan_stft(500,**kwargs)
