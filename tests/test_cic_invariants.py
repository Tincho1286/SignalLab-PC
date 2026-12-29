"""CIC gain, timing and integer contracts against direct rectangular sections."""
from fractions import Fraction
import json
import math
import unittest

import numpy as np

from signallab_pc.cic import CICPlan,CICState,cic_block,compensator
from signallab_pc.execution import ExecutionContext
from signallab_pc.fixed_point import cast
from signallab_pc.model import Signal
from signallab_pc.multirate_application import CICStage,RatePipelineRequest,_cic_input,process_rates
from signallab_pc.precision import Encoding,FIXED_ROUNDING


class CICInvariants(unittest.TestCase):
    def test_explicit_delay_history_is_frozen_and_checked_before_processing(self):
        plan = CICPlan('decimate', 2, 2, 2, word_bits=8)
        delay = [[1, 2], [3, 4]]
        state = plan.start(integrators=[5, 6], combs=delay)
        delay[0][0] = 100
        self.assertEqual(state.combs, ((1, 2), (3, 4)))
        self.assertEqual(state.integrators, (5, 6))
        with self.assertRaisesRegex(ValueError, 'estado CIC'):
            plan.start(combs=[[1], [3, 4]])
        with self.assertRaisesRegex(ValueError, 'acumulación'):
            plan.start(combs=[[128, 2], [3, 4]])

    def test_fixed_input_matches_exact_rational_cast_including_half_step_neighbours(self):
        for signed in (True,False):
            for q in (0,14,51,52,126):
                boundaries=np.ldexp(np.arange(-12,13,dtype=float)+.5,-q)
                values=np.r_[np.nextafter(boundaries,-np.inf),boundaries,
                             np.nextafter(boundaries,np.inf),-1e308,-2.,0.,1.,2.,4.,1e308]
                for mode in FIXED_ROUNDING:
                    with self.subTest(signed=signed,q=q,mode=mode):
                        fmt=Encoding('fixed',2,q,mode,signed)
                        expected=[cast(Fraction.from_float(float(v)),fmt) for v in values]
                        codes,clipped=_cic_input(values,fmt,ExecutionContext())
                        self.assertEqual(codes,[r.word.code for r in expected])
                        self.assertEqual(clipped,sum(r.overflow for r in expected))

    def test_normalization_preserves_constant_and_phase_sets_the_correct_clock(self):
        for direction in ('decimate','interpolate'):
            for normalized in (False,True):
                for phase in (0,1,3):
                    plan=CICPlan(direction,4,3,2,phase)
                    stage=CICStage(plan,Encoding('fixed',2,14,'nearest_even'),normalized)
                    request=RatePipelineRequest((stage,),block_size=7)
                    source=Signal(np.full(100,.5),origin=-6,metadata={'sample_rate_hz':16000,'time_start_s':.125})
                    result=process_rates(source,request)
                    row=result.report['stages'][0]
                    decimating=direction=='decimate'
                    high_rate=16000 if decimating else 64000
                    gain=512 if decimating else 128
                    expected=1 if normalized else gain
                    self.assertEqual(row['gain'],gain)
                    self.assertEqual(row['spectral_profile']['gain_at_dc'],expected)
                    np.testing.assert_array_equal(result.output.values[-6:],np.full(6,expected*.5))
                    self.assertEqual(result.output.metadata['time_start_s'],.125+(phase/high_rate if decimating else 0))
                    self.assertEqual(row['group_delay_seconds'],10.5/high_rate)
                    impulse=source.copy_with(values=np.r_[1.,np.zeros(99)])
                    out=process_rates(impulse,request).output.values.real
                    kernel=np.convolve(np.convolve(np.ones(8),np.ones(8)),np.ones(8))
                    reference=kernel[phase::4] if decimating else np.r_[np.zeros(phase),kernel]
                    np.testing.assert_array_equal(out[:len(reference)],reference/(gain if normalized else 1))
                    if not decimating:
                        centroid=np.arange(len(out))@out/out.sum()
                        self.assertAlmostEqual(row['signal_delay_seconds']*high_rate,centroid)

    def test_baseband_response_and_exact_zeros(self):
        for rate,stages,delay in ((4,1,2),(5,2,5),(3,4,16)):
            plan=CICPlan('decimate',rate,stages,delay)
            omega=np.linspace(-np.pi,np.pi,99)
            direct=np.exp(-1j*np.outer(omega/rate,np.arange(rate*delay))).mean(axis=1)
            np.testing.assert_allclose(plan.normalized_response(omega),abs(direct)**stages,atol=2e-15)
            self.assertEqual(plan.normalized_response(0.),1.)
            root=math.tau/delay
            self.assertEqual(plan.normalized_response(root),0.)
            self.assertGreater(plan.normalized_response(math.nextafter(root,0.)),0.)
            with self.assertRaises(ValueError):compensator(plan,51,root,np.pi*.95)
            with self.assertRaises(ValueError):compensator(plan,51,math.ulp(0.),np.pi*.95)

    def test_resumed_modular_stream_matches_exact_fir_reduced_once(self):
        raw=[123,-128,700,-400,300,1000,2049,-513]*9
        for direction in ('interpolate','decimate'):
            plan=CICPlan(direction,3,3,2,phase=2,word_bits=8)
            kernel=np.convolve(np.convolve([1]*6,[1]*6),[1]*6)
            if direction=='decimate':
                linear=np.convolve(raw,kernel)[:len(raw)][2::3]
            else:
                data=np.zeros(3*len(raw),dtype=int)
                data[2::3]=raw
                linear=np.convolve(data,kernel)[:len(data)]
            first=cic_block(plan,raw[:17])
            state=CICState.from_document(json.loads(json.dumps(first.state.document())))
            last=cic_block(plan,raw[17:],state)
            np.testing.assert_array_equal(first.codes+last.codes,(linear+128)%256-128)
            self.assertGreater(first.wraps['input'],0)
            self.assertEqual(last.first_output,len(first.codes))
            for bad in ({'consumed':True},{'produced':-1},{'combs':[[0],[0,0],[0]]},
                        {'integrators':[0,1.5,0]},{'integrators':[0,0,1<<1024]}):
                with self.assertRaises(ValueError):CICState.from_document({**state.document(),**bad})
            with self.assertRaises(ValueError):cic_block(plan,np.array(2))
