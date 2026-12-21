"""Compare the streaming resampler with a zero-insertion convolution oracle."""
from dataclasses import replace
import json
from threading import Event
import unittest

import numpy as np

from signallab_pc.cic import CICPlan
from signallab_pc.execution import ExecutionContext, ResourcePool
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.multirate_application import CICStage, RatePipelineRequest, process_rates, store_rates
from signallab_pc.multirate_stream import PolyphasePlan, PolyphaseState, filter_block
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError


class PhaseBatchTests(unittest.TestCase):
    def test_rate_document_contract_and_zero_response(self):
        fir={'kind':'polyphase','up':3,'down':2,'phase':1,'beta':0,'half_width':4}
        doc={'schema':1,'stages':[fir],'block_size':16,'flush_fir':False}
        plan=RatePipelineRequest.from_document(doc)
        self.assertEqual(plan.stages[0],PolyphasePlan.antialias(3,2,phase=1,beta=0,half_width=4))
        cic=CICStage(CICPlan('decimate',2,1)).document()
        for stage in ({**fir,'beta':True},{**cic,'plan':{}},{**cic,'normalize':1},
                      {'kind':'polyphase','up':1,'down':2,'phase':0,'taps':[[True,0]]}):
            with self.subTest(stage=stage),self.assertRaises(ValueError):
                RatePipelineRequest.from_document({**doc,'stages':[stage]})
        with self.assertRaises(ValueError):RatePipelineRequest.from_document({**doc,'schema':True})
        with self.assertRaises(ValueError):RatePipelineRequest(())
        with self.assertRaises(ValueError):RatePipelineRequest(plan.stages,block_size=True)
        with self.assertRaises(ResourceLimitError):plan.stages[0].start([1]*100)
        source=Signal([1,2,3],metadata={'sample_rate_hz':120})
        result=process_rates(source,RatePipelineRequest((PolyphasePlan(2,1,(0,)),)))
        np.testing.assert_array_equal(result.output.values,np.zeros(5))
        profile=result.report['stages'][0]['spectral_profile']
        self.assertEqual(profile['gain_at_dc'],0.)
        self.assertIsNone(profile['passband_minimum_relative_to_dc'])
        self.assertIsNone(profile['image_peak_db_relative_to_dc'])
        project=Project()
        with self.assertRaisesRegex(ValueError,'origen'):
            store_rates(project,source,result,source_parents=('unavailable',))
        self.assertFalse(list(project.records()))
        source_key=project.add(source)
        self.assertEqual(store_rates(project,source,result,source_id=source_key)['source_id'],source_key)

    def test_preflight_rejects_empty_stage_invalid_domains_and_budget_exhaustion(self):
        request=RatePipelineRequest((PolyphasePlan(1,8,(1,),phase=7),))
        with self.assertRaisesRegex(ValueError,'fase'):
            process_rates(Signal([1,2]),request)
        with self.assertRaisesRegex(ValueError,'discreta'):
            process_rates(Signal([1,2],domain='continuous'),request)
        with self.assertRaisesRegex(ValueError,'real'):
            process_rates(Signal([1,2j],metadata={'sample_rate_hz':4}),
                          RatePipelineRequest((CICStage(CICPlan('decimate',2,1)),)))
        with self.assertRaises(ResourceLimitError):
            process_rates(Signal(np.zeros(262145)),request)
        with self.assertRaises(ResourceLimitError):
            process_rates(Signal(np.ones(512)),RatePipelineRequest((PolyphasePlan(1024,1,(1,)),)))

    def test_project_parent_must_be_the_same_causal_fir_on_the_intermediate_clock(self):
        source=Signal([1,2,3],metadata={'sample_rate_hz':48000})
        plan=PolyphasePlan(2,3,(1.,.2))
        result=process_rates(source,RatePipelineRequest((plan,)))
        project=Project()
        for model in (Transfer(plan.taps,[1],domain='analog'),Transfer(plan.taps,[1],advance=1),
                      Transfer(plan.taps,[1,-.3]),Transfer(plan.taps,[1],sample_period_s=1/48000)):
            key=project.add(model)
            previous=project.document()
            with self.assertRaisesRegex(ValueError,'FIR'):
                store_rates(project,source,result,filter_source_id=key)
            self.assertEqual(project.document(),previous)
        correct=project.add(Transfer(plan.taps,[1],sample_period_s=1/96000))
        ids=store_rates(project,source,result,filter_source_id=correct)
        np.testing.assert_array_equal(project.get(ids['result_id']).values,result.output.values)

    def test_audio_ratios_cross_batch_boundaries_and_restore_state(self):
        samples=np.arange(2048)+1j*np.linspace(-2,1,2048)
        for up,down in [(160,147),(147,160)]:
            plan=PolyphasePlan.antialias(up,down,phase=down-1)
            full=filter_block(plan,samples,final=True)
            # Direct summation at selected intermediate ticks, including the tail.
            for k in (0,1,389,390,391,len(full.values)-2,len(full.values)-1):
                tick=plan.phase+k*down
                reference=sum(x*plan.taps[tick-j*up] for j,x in enumerate(samples)
                              if 0<=tick-j*up<len(plan.taps))
                self.assertAlmostEqual(abs(full.values[k]-reference),0.,places=10)
            start=filter_block(plan,samples[:431])
            saved=PolyphaseState.from_document(json.loads(json.dumps(start.state.document())))
            end=filter_block(plan,samples[431:],saved,final=True)
            np.testing.assert_array_equal(np.r_[start.values,end.values],full.values)
            self.assertEqual(start.products+end.products,full.products)

    def test_joint_phase_history_flush_and_product_accounting(self):
        rng=np.random.default_rng(105)
        for trial in range(700):
            up,down,n,length=map(int,rng.integers(1,[17,18,46,63]))
            phase=int(rng.integers(down))
            x=rng.normal(size=n)+1j*rng.normal(size=n)
            h=rng.normal(size=length)+1j*rng.normal(size=length)
            plan=PolyphasePlan(up,down,h,phase)
            history=rng.normal(size=int(rng.integers(plan.history_limit+1)))
            with self.subTest(trial=trial,up=up,down=down,phase=phase,length=length,n=n):
                state=plan.start(history)
                full=filter_block(plan,x,state,final=True)
                expanded=np.zeros((n+len(history)-1)*up+1,complex)
                expanded[::up]=np.r_[history,x]
                start=len(history)*up+phase
                expected=np.convolve(expanded,h)[start::down]
                np.testing.assert_allclose(full.values,expected,rtol=1e-12,atol=1e-13)
                expanded[::up]=1
                cost=np.convolve(expanded.real,np.ones(length))[start::down]
                self.assertEqual(full.products,int(cost.sum()))
                parts=[]
                total=0
                for chunk in np.array_split(x,5):
                    block=filter_block(plan,chunk,state)
                    parts.append(block.values)
                    total+=block.products
                    state=block.state
                tail=filter_block(plan,[],state,final=True)
                self.assertEqual(total+tail.products,full.products)
                np.testing.assert_array_equal(np.concatenate([*parts,tail.values]),full.values)
                self.assertEqual(tail.state,full.state)

    def test_cancel_after_first_batch_recovers_from_same_history(self):
        plan=PolyphasePlan(1,1,(.5,1,.5))
        original=plan.start([0,1])
        x=np.ones(32768)
        pool=ResourcePool(16*1024**2)
        cancel=Event()
        class Observer(ExecutionContext):
            def checkpoint(self,percentage=None):
                # Interrupt the second native batch after the first produced data.
                if len(visits)==2:cancel.set()
                visits.append(percentage)
                super().checkpoint(percentage)
        visits=[]
        with self.assertRaises(OperationCancelled):
            filter_block(plan,x,original,context=Observer(cancel=cancel,pool=pool))
        self.assertEqual(original,plan.start([0,1]))
        with pool.reserve(16*1024**2):
            self.assertTrue(cancel.is_set())
        recovered=filter_block(plan,x,original,context=ExecutionContext(pool=pool))
        np.testing.assert_array_equal(recovered.values,np.r_[1.5,np.full(len(x)-1,2.)])
        self.assertFalse(recovered.values.flags.writeable)

    def test_absolute_indices_and_overflow_cancellation(self):
        plan=PolyphasePlan(1,1,(2,-2,1))
        state=plan.start([1+2j,1e308+1e308j])
        state=replace(state,consumed=2**63-2,next_tick=2**63-2)
        result=filter_block(plan,[1e308+1e308j],state)
        self.assertEqual(result.first_output,2**63-2)
        self.assertEqual(result.values[0],1+2j)
        mixed=PolyphasePlan(12,1,(2,)+(0,)*11+(-2,)+(0,)*11+(1,))
        result_mixed=filter_block(mixed,[1e308+1e308j],mixed.start([1+2j,1e308+1e308j]))
        self.assertEqual(result_mixed.values[0],1+2j)
        with self.assertRaises(ResourceLimitError):
            filter_block(plan,[0],result.state)

    def test_invalid_states_do_not_silently_change_phase_or_history(self):
        plan=PolyphasePlan(3,4,[1,2,3,4,5],1)
        initial=plan.start([1j])
        for change in ({'history':[[True,0]]},{'history':[[1,np.inf]]},
                       {'history':[[10**500,0]]},{'consumed':-1},{'next_tick':False},
                       {'finalized':0},{'plan_sha256':None}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                PolyphaseState.from_document({**initial.document(),**change})
        with self.assertRaisesRegex(ValueError,'fase'):
            filter_block(plan,[2],replace(initial,next_tick=5))
        with self.assertRaises(ValueError):filter_block(plan,np.array(1))
        with self.assertRaises(ValueError):plan.start(np.array(1))

    def test_all_stage_clocks_and_legacy_decimal_metadata(self):
        chain=RatePipelineRequest((PolyphasePlan(2,3,[1],1),))
        result=process_rates(Signal([1,2,3],metadata={
            'sample_rate_hz':'1e3','time_start_s':'-0.03'}),chain)
        self.assertAlmostEqual(result.output.metadata['time_start_s'],-.0295)
        self.assertEqual(result.output.metadata['sample_rate_hz'],2000/3)
        for metadata in ({'sample_rate_hz':True},{'sample_rate_hz':100,'irregular_time_grid':True},
                         {'time_start_s':0.},{'sample_rate_hz':1e7,'time_start_s':1e15}):
            with self.subTest(metadata=metadata),self.assertRaises(ValueError):
                process_rates(Signal([1,2,3],metadata=metadata),chain)
        # The final clock alone would be representable, but not the intermediate one.
        chain=RatePipelineRequest((PolyphasePlan(8,1,[1]),PolyphasePlan(1,8,[1])))
        with self.assertRaises(ValueError):
            process_rates(Signal([1,2,3],metadata={'sample_rate_hz':1,'time_start_s':2**51}),chain)
        result=process_rates(Signal([1,2,3],metadata={'sample_rate_hz':1e308}),
                             RatePipelineRequest((PolyphasePlan(1,1,(.5,1,.5)),)))
        stage=result.report['stages'][0]
        self.assertEqual(stage['group_delay_seconds'],1e-308)
        self.assertAlmostEqual(stage['spectral_profile']['reference_band_hz']/1e308,.4)
        json.dumps(result.report,allow_nan=False)
