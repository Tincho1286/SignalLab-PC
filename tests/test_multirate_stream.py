"""Independent convolution oracles for causal rate changes and block state."""

import unittest
from threading import Event

import numpy as np

from signallab_pc.cic import CICPlan, CICState, cic_block, compensator
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.multirate_application import CICStage, RatePipelineRequest, process_rates, store_rates
from signallab_pc.multirate_stream import PolyphasePlan, PolyphaseState, filter_block
from signallab_pc.project import Project


def expanded(source,factor,phase=0,*,full_ticks=False):
    size=len(source)*factor if full_ticks else (len(source)-1)*factor+phase+1
    output=np.zeros(size,dtype=np.asarray(source).dtype)
    output[phase::factor]=source
    return output


class MultirateStreamTests(unittest.TestCase):
    def test_pipeline_estimates_image_and_alias_bands_against_closed_form(self):
        from signallab_pc.filters import Transfer
        from signallab_pc.multirate_application import RatePipelineRequest,process_rates,store_rates
        from signallab_pc.project import Project

        # Boxcar of length two: |H(w)/H(0)| = |cos(w/2)|. A zero in
        # the centre of the image band does not imply zero worst-band leakage.
        taps=(.5,.5)
        source=Signal(np.arange(30),metadata={'sample_rate_hz':16000,'time_start_s':0})
        plan=PolyphasePlan(2,3,taps)
        result=process_rates(source,RatePipelineRequest((plan,),5,False))
        row=result.report['stages'][0]['spectral_profile']
        edge=.8*np.pi/3
        self.assertAlmostEqual(row['reference_band_hz'],edge*32000/(2*np.pi))
        self.assertAlmostEqual(row['passband_minimum_relative_to_dc'],np.cos(edge/2),places=3)
        for key,frequency in [('image_peak_db_relative_to_dc',np.pi),('alias_peak_db_relative_to_dc',2*np.pi/3)]:
            expected=20*np.log10(np.cos((frequency-edge)/2))
            self.assertAlmostEqual(row[key],expected,delta=.006)
        project=Project()
        original=project.add(Transfer(taps,[1],name='FIR del proyecto'))
        receipt=store_rates(project,source,result,filter_source_id=original)
        parents=next(row['parents'] for row in project.records('system') if row['id']==receipt['filter_ids'][0])
        self.assertEqual(tuple(parents),(original,))
        wrong=project.add(Transfer([.5,.25],[1]))
        baseline=project.document()
        with self.assertRaisesRegex(ValueError,'ya no coincide'):
            store_rates(project,source,result,filter_source_id=wrong)
        self.assertEqual(project.document(),baseline)

    def test_polyphase_matches_insert_convolve_decimate_with_arbitrary_boundaries(self):
        source=np.array([1+.5j,-2,3j,4,2,0,3,-1,5])
        cases=((3,2,1,[.5,-1,.75,1j,.2]), (5,2,0,[1.,-.4]), (2,9,8,[1,2,3,0,7,8,9,10]))
        for up,down,phase,taps in cases:
            plan=PolyphasePlan(up,down,tuple(taps),phase)
            reference=np.convolve(expanded(source,up),taps)[phase::down]
            complete=filter_block(plan,source,final=True)
            np.testing.assert_allclose(complete.values,reference,rtol=1e-14,atol=1e-14)
            for cuts in ((1,2,7),(2,3,5,8),tuple(range(1,len(source)))):
                state=plan.start()
                parts=[]
                products=0
                for batch in np.split(source,cuts):
                    block=filter_block(plan,batch,state)
                    self.assertEqual(block.first_output,sum(map(len,parts)))
                    parts.append(block.values)
                    products+=block.products
                    state=PolyphaseState.from_document(block.state.document())
                tail=filter_block(plan,[],state,final=True)
                np.testing.assert_array_equal(np.concatenate([*parts,tail.values]),complete.values)
                self.assertEqual(products+tail.products,complete.products)

    def test_polyphase_honors_prehistory_and_keeps_state_if_canceled(self):
        plan=PolyphasePlan(2,3,(1,.5,2,3,-1),1)
        prehistory=[2.,3.]
        full=np.convolve(expanded([*prehistory,4.,5.],2),plan.taps)
        start=2*len(prehistory)+1
        state=plan.start(prehistory)
        expected=full[start::3]
        stop=Event()
        stop.set()
        with self.assertRaises(OperationCancelled):
            filter_block(plan,[4.,5.],state,final=True,context=ExecutionContext(cancel=stop))
        self.assertEqual(state.consumed,0)
        output=filter_block(plan,[4.,5.],state,final=True)
        np.testing.assert_array_equal(output.values,expected)
        with self.assertRaises(ValueError):
            filter_block(plan,[6],output.state)

    def test_cic_decimator_matches_exact_cascade_and_modular_arithmetic(self):
        samples=np.array([3,-2,5,8,-1,4,0,10,-5,2,3,8]*3,dtype=np.int64)
        plan=CICPlan('decimate',3,3,2,phase=2)
        h=np.array([1],dtype=np.int64)
        for _ in range(plan.stages):
            h=np.convolve(h,np.ones(plan.rate*plan.differential_delay,dtype=np.int64))
        expected=np.convolve(samples,h)[:len(samples)][plan.phase::plan.rate]
        result=cic_block(plan,samples)
        np.testing.assert_array_equal(result.codes,expected)
        wrapped=CICPlan('decimate',3,3,2,phase=2,word_bits=8)
        state=wrapped.start()
        codes=[]
        wraps=0
        for batch in np.split(samples,[1,7,10,22]):
            block=cic_block(wrapped,batch,state)
            self.assertEqual(block.first_output,len(codes))
            codes.extend(block.codes)
            wraps+=block.wraps['integrators']
            state=CICState.from_document(block.state.document())
        self.assertGreater(wraps,0)
        self.assertEqual(codes,[((int(value)+128)%256)-128 for value in expected])
        self.assertEqual(plan.gain,216)
        self.assertEqual(plan.guard_bits,8)

    def test_cic_interpolator_matches_slow_convolution_and_phase(self):
        codes=[3,1,-1,0,1,4,3,2]
        plan=CICPlan('interpolate',4,2,1,phase=1)
        equivalent=np.convolve(np.ones(4,dtype=int),np.ones(4,dtype=int))
        expected=np.convolve(equivalent,expanded(codes,4,phase=1,full_ticks=True))[:len(codes)*4]
        a=cic_block(plan,codes[:3])
        b=cic_block(plan,codes[3:],a.state)
        np.testing.assert_array_equal(a.codes+b.codes,expected)
        self.assertEqual(plan.gain,4)
        self.assertEqual(a.integrator_additions+b.integrator_additions,len(codes)*4*2)
        self.assertEqual(a.comb_subtractions+b.comb_subtractions,len(codes)*2)

    def test_cic_compensator_reduces_droop_at_low_rate_in_the_passband(self):
        plan=CICPlan('decimate',8,3)
        fix=compensator(plan,85,.42*np.pi,.7*np.pi,rate_low=8000)
        omega=np.linspace(0,.34*np.pi,100)
        n=np.arange(len(fix.b))
        magnitude=abs(np.exp(-1j*np.outer(omega,n))@fix.b)
        original=plan.normalized_response(omega)
        self.assertLess(np.max(abs(original*magnitude-1)),np.max(abs(original-1))*.2)
        self.assertAlmostEqual(fix.sample_period_s,1/8000)

    def test_pipeline_preserves_stage_clock_and_matches_direct_multistage_calculation(self):
        raw=np.array([1.,2.,-2.,0.,3.,1.,2.])
        source=Signal(raw,origin=-8,metadata={'sample_rate_hz':24000,'time_start_s':.125,'amplitude_units':'V'})
        first=PolyphasePlan(2,3,(1.,.5,.5),phase=1)
        second=CICStage(CICPlan('decimate',2,2,phase=1),normalize=False)
        request=RatePipelineRequest((first,second),block_size=2)
        self.assertEqual(RatePipelineRequest.from_document(request.document()),request)
        result=process_rates(source,request)
        intermediate=np.convolve(expanded(raw,2),first.taps)[1::3].real
        integer=np.rint(intermediate).astype(int)
        expected=np.convolve(integer,[1,2,1])[:len(integer)][1::2]
        np.testing.assert_array_equal(result.output.values.real,expected)
        np.testing.assert_array_equal(result.output.values,process_rates(source,RatePipelineRequest((first,second),17)).output.values)
        self.assertEqual(result.output.origin,0)
        self.assertEqual(result.output.metadata['input_origin'],-8)
        self.assertEqual(result.output.metadata['sample_rate_hz'],8000)
        self.assertAlmostEqual(result.output.metadata['time_start_s'],.125+1/48000+1/16000)
        self.assertEqual(result.output.metadata['amplitude_units'],'V')
        project=Project()
        records=store_rates(project,source,result)
        self.assertEqual(project.get(records['report_id'])['stages'][1]['codes'],expected.tolist())
        self.assertAlmostEqual(project.get(records['filter_ids'][0]).sample_period_s,1/48000)
