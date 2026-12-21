"""Cross-check the same physical interpolation at grids, ports and ADC inputs."""
from fractions import Fraction
import math
import unittest
from unittest.mock import patch

import numpy as np

from signallab_pc.continuous import interpolate_record
from signallab_pc.converters import ADCModel,ADCRequest,ConverterScale,sample_adc
from signallab_pc.interpolation_kernels import linear_grid,linear_record
from signallab_pc.model import Signal
from signallab_pc.multirate_simulation import CascadeRequest,ClockBridge,StageContract,run_cascade,store_cascade
from signallab_pc.project import Project
from signallab_pc.reconstruction_studies import analyze,inspect
from signallab_pc.resources import ResourceLimitError
from signallab_pc.rf_network import RFNetwork,interpolate
from signallab_pc.sampling import reconstruct,resample,resample_rational
from signallab_pc.state_grid import prepare_inputs
from signallab_pc.state_simulation import SimulationRequest,run_state_simulation
from signallab_pc.state_space import StateModel
from signallab_pc.state_workflow import plan_step


def identity(period,ports=1):
    return StateModel(np.empty((0,0)),np.empty((0,ports)),np.empty((ports,0)),np.eye(ports),period)


class LinearClockContracts(unittest.TestCase):
    def test_incompatible_channels_are_rejected_before_copying_or_propagation(self):
        stage=StageContract(('1','1'),('1','1'))
        plan=CascadeRequest((stage,stage),(ClockBridge(1,1),))
        model=identity(1,2)
        x=Signal([1,2],metadata={'sample_rate_hz':1,'time_start_s':0})
        y=Signal(np.zeros(50000),metadata=x.metadata)
        reversed_time=Signal([1,2],1.,-1.,'s','descending','continuous')
        with self.assertRaisesRegex(ValueError,'por cada canal'):prepare_inputs(model,[x])
        with self.assertRaisesRegex(ValueError,'dominio'):prepare_inputs(model,[x,reversed_time])
        with self.assertRaisesRegex(ValueError,'paso de entrada'):
            prepare_inputs(identity(None),[reversed_time])
        with patch.object(Signal,'__deepcopy__',create=True,side_effect=AssertionError('premature copy')):
            with self.assertRaisesRegex(ValueError,'cantidad de muestras'):
                run_state_simulation(model,(x,y),SimulationRequest())
            with self.assertRaisesRegex(ValueError,'cantidad de muestras'):
                run_cascade((model,model),(x,y),plan)
        with self.assertRaisesRegex(ValueError,'instante inicial'):
            run_cascade((model,model),(x,Signal([1,2],metadata={'sample_rate_hz':1})),plan)
        with self.assertRaisesRegex(ValueError,'por canal'):
            run_cascade((model,model),(x,),plan)
        with self.assertRaisesRegex(ValueError,'dimensiones'):
            run_cascade((model,identity(1)),(x,x),plan)
        with self.assertRaisesRegex(ValueError,'referencia por objeto'):
            result=run_cascade((model,model),(x,x),plan)
            project=Project()
            store_cascade(project,result,source_ids=('only-one',))
        self.assertFalse(project.headers())

    def test_invalid_session_contracts_and_resource_admission(self):
        port=StageContract(('1',),('1',))
        plan=CascadeRequest((port,port),(ClockBridge(1,2),))
        doc=plan.document()
        for bad in ({'schema':True},{'stages':[{},{}]},{'bridges':[{'up':1,'down':2}]},
                    {'stages':[{**port.document(),'output_units':[' ']},port.document()]}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                CascadeRequest.from_document({**doc,**bad})
        with self.assertRaisesRegex(ValueError,'rango numérico'):
            run_cascade((identity(1e308),identity(1e308)),(Signal([1],metadata={'sample_rate_hz':1e-308}),),plan)
        wide=identity(1,8)
        ports=StageContract(('1',)*8,('1',)*8)
        data=Signal(np.zeros(40000),metadata={'sample_rate_hz':1})
        with self.assertRaisesRegex(ResourceLimitError,'registro conjunto'):
            run_cascade((wide,wide),(data,)*8,CascadeRequest((ports,ports),(ClockBridge(1,1),)))

    def test_inspector_curve_and_discrete_subdivision_agree_at_crossing(self):
        for level in (1.,1.e300,1.e-280):
            source=Signal([complex(level,2),complex(-2*level,2)],origin=-4,
                          metadata={'sample_rate_hz':1,'time_start_s':.5})
            curve=analyze(source,1,.5,factor=3)
            plotted=curve['signals']['linear']
            readout=inspect(curve,plotted.axis[1],'linear')
            self.assertEqual(readout['value'],2j)
            self.assertEqual(plotted.values[1],readout['value'])
            self.assertEqual(resample(source,3,'linear').values[1],2j)
            self.assertEqual(reconstruct(source,1,.5,3,'linear').values[1],2j)
        # A neighbour of a true zero must retain the residual, not snap to zero.
        neighbour=math.nextafter(-2.,0.)
        residual=float((2+Fraction(neighbour))/3)
        self.assertNotEqual(residual,0)
        self.assertEqual(linear_grid(np.array([1.,neighbour]),3)[1],residual)

    def test_two_channel_rational_bridge_matches_direct_complex_lines_and_clock(self):
        stage=StageContract(('A','V'),('A','V'))
        data=[Signal(v,-7,metadata={'sample_rate_hz':'8','time_start_s':'-1.25','amplitude_units':unit})
              for unit,v in [('A',[2e299,-1e299,2e299,-1e299]),('V',[1+2j,4-1j,7-4j,10-7j])]]
        for up,down in ((3,2),(3,4),(1,2),(1,1)):
            bridge=ClockBridge(up,down,'linear')
            request=CascadeRequest((stage,stage),(bridge,))
            result=run_cascade((identity(.125,2),identity(.125*down/up,2)),data,request)
            a,v=result.stages[1].outputs
            steps=np.arange(0,3*up+1,down)
            self.assertEqual(a.origin,-7 if up==down else 0)
            self.assertEqual(a.metadata['time_start_s'],-1.25)
            self.assertEqual(v.metadata['sample_rate_hz'],8*up/down)
            np.testing.assert_allclose(v.values,1+2j+(3-3j)*steps/up,atol=1e-14)
            if up==3:self.assertEqual(a.values[1],0)
            self.assertEqual('sin un filtro antialias' in result.diagnostic(),down>up)

    def test_extreme_analog_ramp_and_cartesian_rf_preserve_the_midpoint(self):
        for step in (2.,-2.):
            start=0 if step>0 else 2
            signal=Signal([-1e308,1e308],start,step,'s','rampa','continuous')
            adc=ADCModel(ConverterScale(2,-1.,1.))
            sampled=sample_adc(signal,ADCRequest(adc,times_s=(1.,)))
            self.assertEqual(sampled.observed[0],0.)
            self.assertEqual(sampled.codes.values[0],2)
            expected=[0.,-1e308,0.,1e308,0.]
            np.testing.assert_array_equal(interpolate_record(signal,np.array([-1.,0.,1.,2.,3.])),
                                          expected if step>0 else expected[::-1])
        network=RFNetwork([0.,3.],[[[1+1e200j]], [[-2+1e200j]]],reference_ohm=[[50],[80]])
        probe=math.nextafter(1.,2.)
        response=interpolate(network,[1.,probe])
        self.assertEqual(response.values[0,0,0],1e200j)
        self.assertEqual(response.values[1,0,0].real,1-probe)
        self.assertEqual(response.reference_ohm[0,0],60.)

    def test_subnormal_and_zero_extension_are_distinct(self):
        tiny=math.ulp(0.)
        np.testing.assert_array_equal(linear_record(np.array([-.5]),np.array([2.]),np.array([-.5,0.])),[2.,0.])
        np.testing.assert_array_equal(linear_record(np.array([1.,2.]),np.ones(2),np.arange(-10.,0.)),0.)
        with self.assertRaises(FloatingPointError):
            linear_grid(np.array([tiny,0.]),2)
        np.testing.assert_array_equal(linear_grid(np.array([tiny,3*tiny]),2),[tiny,2*tiny,3*tiny])

    def test_adc_explicit_times_survive_requantizing_and_block_false_clocks(self):
        adc=ADCModel(ConverterScale(3,-1,1))
        x=Signal([0.,.2,.3],0,.25,'s','rampa','continuous')
        first=sample_adc(x,ADCRequest(adc,times_s=(0.,.1,.5)))
        second=sample_adc(first.signal,ADCRequest(adc))
        source=second.signal
        self.assertTrue(source.metadata['irregular_time_grid'])
        project=Project()
        model=identity(.25)
        keys=project.add(model),project.add(source)
        before=project.document()
        for action in (
            lambda:sample_adc(source,ADCRequest(adc,rate_hz=4)),
            lambda:resample(source,2,'linear'),
            lambda:resample_rational(source,2,1,rate=4),
            lambda:reconstruct(source,4,0,2,'zoh',override_clock=True),
            lambda:prepare_inputs(model,[source]),
            lambda:plan_step('state_simulate',SimulationRequest().document(),[project.describe(k) for k in keys]),
        ):
            with self.assertRaisesRegex(ValueError,'uniforme'):action()
        self.assertEqual(project.document(),before)

    def test_legacy_decimal_clock_strings_are_supported_but_booleans_are_not(self):
        model=identity(1.)
        for key in ('sample_rate_hz','time_start_s'):
            with self.assertRaises(ValueError):
                prepare_inputs(model,[Signal([1,2],metadata={key:True})])
        result=prepare_inputs(model,[Signal([1,2],metadata={'sample_rate_hz':'1e0','time_start_s':'-2.5'})])
        self.assertEqual(result.time_start,-2.5)
