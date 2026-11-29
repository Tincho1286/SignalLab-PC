"""Negative and recovery cases for the new scientific and exchange contracts."""

from dataclasses import replace
from fractions import Fraction
import csv
from pathlib import Path
import tempfile
import unittest

import numpy as np

from signallab_pc.cic import CICPlan,CICState,cic_block,compensator
from signallab_pc.converter_application import read_converter_request
from signallab_pc.converter_spectrum import ConverterSpectrumRequest,analyze_converter
from signallab_pc.converters import ADCModel,ADCRequest,ConverterScale,DACModel,DACRequest,hold_dac,sample_adc
from signallab_pc.embedded_exchange import CodeVector,EmbeddedBundle,bundle_from_calculation,bundle_from_document,bundle_from_transfer,export_embedded,import_embedded
from signallab_pc.filters import Transfer
from signallab_pc.fixed_application import FixedRequest,run_fixed
from signallab_pc.fixed_filter import FilterFormats,FixedFilterRequest,execute_filter,store_fixed_filter_sweep,sweep_accumulator
from signallab_pc.fixed_point import FixedWord,cast,mac,operate,shift
from signallab_pc.model import Signal
from signallab_pc.multirate_stream import PolyphasePlan,PolyphaseState,filter_block
from signallab_pc.precision import Encoding
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError


class EngineeringBoundaries(unittest.TestCase):
    def test_exact_arithmetic_rejects_inconsistent_word_operands_and_policies(self):
        format_=Encoding('fixed',2,2)
        value=FixedWord(format_,3)
        checks=(
            lambda:FixedWord(Encoding('float16'),0),
            lambda:FixedWord(format_,8),
            lambda:FixedWord.from_pattern(format_,'0111'),
            lambda:cast(.125,format_),
            lambda:cast(Fraction(1,8),format_,'unchecked'),
            lambda:operate('multiply',.75,value,format_),
            lambda:operate('exponent',value,value,format_),
            lambda:shift(value,4097,format_),
            lambda:mac(value,value,Fraction(0)),
        )
        for check in checks:
            with self.assertRaises(ValueError):check()
        result=run_fixed(FixedRequest('shift',format_,(value,),bits=-1))
        self.assertEqual(result.output.word.code,2)
        reduced=run_fixed(FixedRequest('mac',format_,(value,value,value),product=format_))
        self.assertEqual(reduced.document()['product']['code'],'2')

    def test_filter_sweep_keeps_source_lineage_and_distinct_accumulator_overflows(self):
        q=Encoding('fixed',3,2)
        taps=Transfer([1.5,1.5],[1])
        source=Signal([1,1,1],origin=-9)
        spec=FixedFilterRequest(FilterFormats(q,q,q,q,accumulator=q),'direct_i')
        runs=sweep_accumulator(taps,source,spec,[4,5,4])
        self.assertEqual([r.request.formats.accumulator.width for r in runs],[4,5])
        self.assertEqual(runs[0].document()['output_codes'],[6,7,7])
        self.assertEqual(runs[1].document()['output_codes'],[6,12,12])
        project=Project()
        receipts=store_fixed_filter_sweep(project,taps,source,runs)
        self.assertEqual(receipts[0]['source_ids'],receipts[1]['source_ids'])
        with self.assertRaises(ValueError):sweep_accumulator(taps,source,spec,[2])
        with self.assertRaises(ValueError):sweep_accumulator(taps,source,replace(spec,formats=FilterFormats(q,q,q,q)),[5])
        with self.assertRaises(ValueError):sweep_accumulator(taps,source,spec,[5]*9)

    def test_realization_rejects_illegal_state_reference_clock_and_size(self):
        q=Encoding('fixed',2,2)
        formats=FilterFormats(q,q,q,q)
        spec=FixedFilterRequest(formats)
        for check in (
            lambda:FilterFormats(q,q,q,Encoding('float32')),
            lambda:FilterFormats.from_document({'input':q}),
            lambda:FixedFilterRequest(formats,structure='unknown'),
            lambda:FixedFilterRequest(formats,tail=-1),
            lambda:FixedFilterRequest(formats,keep_sections=0),
            lambda:FixedFilterRequest(formats,initial=(0.25,)),
            lambda:FixedFilterRequest.from_document({'structure':'direct_i'}),
            lambda:execute_filter(Transfer([1],[1],'analog'),Signal([1]),spec),
            lambda:execute_filter(Transfer([1],[1]),Signal([1],domain='continuous'),spec),
            lambda:execute_filter(Transfer([1],[1]),Signal([1j]),spec),
            lambda:execute_filter(Transfer([1],[1,-.5]),Signal([0]),replace(spec,initial=(Fraction(1,4),)*2)),
            lambda:execute_filter(Transfer([1],[1]),Signal([1],origin=2**63-1),replace(spec,tail=1)),
        ):
            with self.assertRaises(ValueError):check()
        with self.assertRaises(ResourceLimitError):execute_filter(Transfer([1]*66,[1]),Signal([0]),spec)
        with self.assertRaises(ResourceLimitError):execute_filter(Transfer([1],[1]),Signal([0]),replace(spec,tail=65536))
        period=Transfer([1],[1],sample_period_s=.125)
        with self.assertRaisesRegex(ValueError,'reloj|Fs|tasa'):
            execute_filter(period,Signal([0],metadata={'sample_rate_hz':16}),spec)

    def test_stream_rejects_invalid_phases_forged_states_and_workspace_overflow(self):
        plan=PolyphasePlan.antialias(1,1)
        for check in (
            lambda:PolyphasePlan(0,1,(1.,)),
            lambda:PolyphasePlan(1,2,(1.,),2),
            lambda:PolyphasePlan(1,2,()),
            lambda:PolyphasePlan(1,2,([1,2],)),
            lambda:PolyphasePlan.antialias(1,2,half_width=0),
            lambda:PolyphaseState.from_document({'schema':1}),
            lambda:filter_block(plan,[1],replace(plan.start(),next_tick=1)),
            lambda:filter_block(plan,[1],PolyphasePlan(1,2,(1.,)).start()),
        ):
            with self.assertRaises(ValueError):check()
        with self.assertRaises(ResourceLimitError):PolyphasePlan.antialias(1024,1024,half_width=20)
        with self.assertRaises(ResourceLimitError):filter_block(plan,iter([1.]))
        with self.assertRaises(ResourceLimitError):filter_block(PolyphasePlan(1024,1,(1.,)),[1.]*500)
        with self.assertRaises(FloatingPointError):filter_block(PolyphasePlan(1,1,(1e308,)),[10.])
        keys=plan.start().document()
        self.assertEqual(PolyphaseState.from_document(keys),plan.start())

    def test_cic_rejects_incompatible_baseline_and_admits_valid_restart(self):
        plan=CICPlan('decimate',4,2,word_bits=8)
        for check in (
            lambda:CICPlan('fractional',4,2),
            lambda:CICPlan('decimate',1,1),
            lambda:CICPlan('decimate',3,1,word_bits=1),
            lambda:plan.normalized_response([np.pi+1]),
            lambda:CICState.from_document({'schema':1}),
            lambda:cic_block(plan,[1],CICPlan('interpolate',4,2).start()),
            lambda:cic_block(plan,[1],replace(plan.start(),integrators=(300,1))),
            lambda:cic_block(plan,[1.5]),
            lambda:compensator(plan,16,.3*np.pi,.7*np.pi),
            lambda:compensator(plan,31,.7*np.pi,.3*np.pi),
            lambda:compensator(plan,31,.3*np.pi,.7*np.pi,rate_low=0),
            lambda:compensator(CICPlan('decimate',4,5,3),31,.63*np.pi,.8*np.pi),
        ):
            with self.assertRaises(ValueError):check()
        with self.assertRaises(ResourceLimitError):cic_block(plan,iter([1]))
        with self.assertRaises(ResourceLimitError):cic_block(CICPlan('interpolate',256,2),[1]*1025)
        self.assertEqual(cic_block(plan,[1,1,1,1]).codes,(1,))

    def test_converter_models_reject_temporal_and_calibration_inconsistencies(self):
        scale=ConverterScale(2,0.,4.)
        adc=ADCModel(scale)
        dac=DACModel(scale)
        discrete=Signal([0,1],metadata={'sample_rate_hz':2,'time_start_s':.25})
        analog=Signal([0.,2.,3.],0,1,'s','x','continuous')
        for check in (
            lambda:ConverterScale(17,0.,4.),
            lambda:ConverterScale(2,4.,0.),
            lambda:ConverterScale(2,0.,4.,offset=float('inf')),
            lambda:ADCModel(scale,(1.,)),
            lambda:ADCModel(scale,(1.,2.,float('nan'))),
            lambda:ADCModel(scale,noise_rms=-.1),
            lambda:ADCModel(scale,seed=-1),
            lambda:ADCRequest(adc,start_s=np.inf),
            lambda:ADCRequest(adc,count=0),
            lambda:ADCRequest(adc,times_s=(1.,.5)),
            lambda:ADCRequest(adc,rate_hz=2,times_s=(1.,)),
            lambda:DACRequest(dac,method='curve'),
            lambda:DACRequest(dac,start_s=np.inf),
            lambda:DACRequest(dac,factor=300),
            lambda:sample_adc(discrete,ADCRequest(adc,rate_hz=1)),
            lambda:sample_adc(discrete,ADCRequest(ADCModel(scale,jitter_rms_s=.1))),
            lambda:sample_adc(analog,ADCRequest(adc)),
            lambda:sample_adc(analog,ADCRequest(ADCModel(scale,(-2.,0.,0.)),rate_hz=1,count=1)),
            lambda:sample_adc(Signal([1j]),ADCRequest(adc)),
            lambda:sample_adc(Signal([1],units='Hz',domain='frequency'),ADCRequest(adc)),
            lambda:hold_dac(analog,DACRequest(dac)),
            lambda:hold_dac(discrete,DACRequest(dac,start_s=0)),
            lambda:hold_dac(Signal([1.5]),DACRequest(dac)),
            lambda:hold_dac(Signal([1]),DACRequest(dac)),
            lambda:hold_dac(Signal([1],metadata={'irregular_time_grid':True}),DACRequest(dac)),
        ):
            with self.assertRaises(ValueError):check()
        runtime=sample_adc(discrete,ADCRequest(ADCModel(scale,noise_rms=.02,seed=42)))
        self.assertNotEqual(runtime.observed.tolist(),discrete.values.real.tolist())
        backwards=Signal([3,2,0],2,-1,'s','x','continuous')
        self.assertEqual(sample_adc(backwards,ADCRequest(adc,times_s=(.5,))).observed[0],1)
        with self.assertRaises(ResourceLimitError):hold_dac(Signal(np.zeros(8192)),DACRequest(dac,1024,0,factor=64))

    def test_converter_fft_invalid_band_and_aliasing_do_not_invent_results(self):
        pure=Signal(np.tile([1,0,-1,0],32),metadata={'sample_rate_hz':128})
        rectangle=ConverterSpectrumRequest(32,window='boxcar',harmonic_order=4)
        for check in (
            lambda:ConverterSpectrumRequest(8,window='kaiser'),
            lambda:ConverterSpectrumRequest(8,harmonic_order=1),
            lambda:ConverterSpectrumRequest(8,tone_radius=0),
            lambda:ConverterSpectrumRequest(8,noise_low_hz=-1),
            lambda:analyze_converter(pure,replace(rectangle,sample_rate_hz=64)),
            lambda:analyze_converter(pure,replace(rectangle,noise_high_hz=32)),
            lambda:analyze_converter(Signal([1]*128),rectangle),
            lambda:analyze_converter(Signal([0]*7,metadata={'sample_rate_hz':128}),rectangle),
            lambda:analyze_converter(Signal([1,2],domain='continuous'),rectangle),
            lambda:analyze_converter(Signal([1]*128,metadata={'irregular_time_grid':True}),rectangle),
            lambda:analyze_converter(pure,replace(rectangle,noise_low_hz=31.5,noise_high_hz=32.5)),
        ):
            with self.assertRaises(ValueError):check()
        reported=analyze_converter(pure,rectangle).data
        self.assertEqual(reported['sinad']['status'],'plus_infinity')
        self.assertEqual(reported['harmonics'][-1]['status'],'folded_to_dc')
        zero=analyze_converter(Signal([0]*128),ConverterSpectrumRequest(12,sample_rate_hz=128,window='boxcar')).data
        self.assertEqual(zero['sfdr']['status'],'undefined')
        limited=analyze_converter(pure,ConverterSpectrumRequest(10,window='hann',noise_high_hz=20)).data
        self.assertEqual(limited['harmonics'][0]['status'],'straddles_measurement_band')
        self.assertEqual(limited['harmonics'][1]['status'],'outside_measurement_band')
        self.assertIsNone(limited['snr']['db'])

    def test_exchange_detects_contradictory_codes_and_failed_replace(self):
        q=Encoding('fixed',3,3)
        vector=CodeVector('x',q,(2,-1),'ascending n')
        bundle=EmbeddedBundle((vector,))
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder)
            path=directory/'vectors.csv'
            export_embedded(path,bundle)
            with path.open(encoding='utf-8',newline='') as stream:
                original=list(csv.reader(stream))
            for bad in (original[:2]+[original[2][:2]+['0']+original[2][3:],original[3]],
                        original[:3],original+[original[3]], [['bad']]):
                with path.open('w',encoding='utf-8',newline='') as stream:csv.writer(stream).writerows(bad)
                with self.assertRaises(ValueError):import_embedded(path)
            header=bundle.document()
            header['vectors'][0]['count']+=1
            with self.assertRaises(ValueError):bundle_from_document(header)
            broken=directory/'broken.bin'
            broken.write_bytes(b'no header')
            with self.assertRaises(ValueError):import_embedded(broken)
            export_embedded(broken,bundle)
            broken.write_bytes(broken.read_bytes()[:-1])
            with self.assertRaises(ValueError):import_embedded(broken)
            hexadecimal=directory/'words.hex'
            with self.assertRaises(ValueError):export_embedded(hexadecimal,EmbeddedBundle((vector,replace(vector,name='b'))))
            hexadecimal.write_text('deadbeef\n',encoding='ascii')
            with self.assertRaises(ValueError):import_embedded(hexadecimal)
            self.assertEqual(bundle.select('x').vectors,(vector,))
        for check in (
            lambda:CodeVector('1invalid',q,(2,),'ascending n'),
            lambda:CodeVector('x',Encoding('float32'),(2,),'n'),
            lambda:CodeVector('x',q,(100,),'n'),
            lambda:EmbeddedBundle((vector,vector)),
            lambda:EmbeddedBundle((vector,),byte_order='network'),
            lambda:bundle.select('absent'),
            lambda:bundle_from_calculation(Signal([1])),
            lambda:bundle_from_calculation({'kind':'undefined'}),
            lambda:bundle_from_transfer(Transfer([1],[1],'analog'),q),
            lambda:bundle_from_transfer(Transfer([1j],[1]),q),
            lambda:bundle_from_transfer(Transfer([1],[1]),q,overflow='unknown'),
        ):
            with self.assertRaises(ValueError):check()
        scalar=run_fixed(FixedRequest('convert',q,value=Fraction(1,4))).document()
        self.assertEqual(bundle_from_calculation(scalar).vectors[0].codes,(2,))
