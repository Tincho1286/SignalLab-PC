"""Malicious/malformed IPC replies and safe shutdown across the SDR adapter boundary."""

from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc.assets.driver_host import NativeHost
from signallab_pc.assets.driver_wire import DriverError
from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_generation import GeneratorPlan,generate_signal
from signallab_pc.sdr_device import SdrConfiguration,SdrError
from signallab_pc.sdr_isolation import IsolatedSoapySdr,RemoteBinding,_Device,discover_isolated_soapy
from signallab_pc.sdr_soapy import discover_soapy, pluto_network_descriptor, remote_network_descriptor
from test_native_soapy import fake_api


class LocalClient:
    """Loopback transport exposing the real native dispatch, with injected response faults."""
    def __init__(self,python=None,*,execution=None):
        self.execution=execution or ExecutionContext()
        self.host=NativeHost(soapy_api=fake_api())
        self.runtime_version='3.14-test'
        self.closed=False
        self.faults={}
        self.calls=[]

    def call(self,operation,args=None,*,payload=b'',timeout_ms=3000,cleanup=False):
        if self.closed:raise DriverError('disconnected','closed')
        if not cleanup:self.execution.checkpoint()
        args=args or {}
        key=args.get('method',operation)
        self.calls.append((operation,key,timeout_ms,cleanup))
        if key in self.faults:
            fault=self.faults[key]
            if isinstance(fault,Exception):raise fault
            if callable(fault):return fault()
            return fault
        return self.host.dispatch(operation,args,payload)

    def close(self):
        self.closed=True
        self.host.close()

    def __enter__(self):return self
    def __exit__(self,*_):self.close()


class IsolatedContractTests(TestCase):
    def test_rx_route_mismatch_and_disconnect_release_the_stream(self):
        with patch('signallab_pc.sdr_isolation.DriverClient', side_effect=LocalClient):
            descriptor, = discover_isolated_soapy()
            device = IsolatedSoapySdr(descriptor)
            self.addCleanup(device.close)
            device.open()
            client = device.client
            with self.assertRaisesRegex(SdrError, 'Detené'):
                device.prepare_transmission()
            device.configure(SdrConfiguration(433e6, 2e6, buffer_samples=4))
            client.faults['soapy_rx_encoding'] = ('CS16 por libiio', b'')
            client.faults['soapy_rx_route'] = ({'channel': 1, 'mode': '2R2T'}, b'')
            with self.assertRaisesRegex(SdrError, 'canal de recepción'):
                device.start_rx()
            self.assertIsNone(client.host.soapy.stream)
            self.assertEqual(device.telemetry.state, 'idle')

            def disconnect():
                client.close()
                raise DriverError('driver', 'Controlador caído')

            client.faults['soapy_rx_encoding'] = disconnect
            with self.assertRaises(SdrError) as failure:
                device.start_rx()
            self.assertEqual(failure.exception.code, 'disconnected')
            self.assertIsNone(client.host.soapy.stream)

    def test_tx_preflight_refuses_missing_gain_burst_capability_and_disconnected_client(self):
        device = IsolatedSoapySdr(pluto_network_descriptor('192.168.2.1'))
        context = ExecutionContext()
        request = SdrConfiguration(433e6, 2e6, gain_db=6)
        for options in (dict(agc=True, gain_db=None), dict(gain_db=None)):
            with self.assertRaisesRegex(SdrError, 'ganancia manual'):
                with device._tx_session(replace(request, **options), 2, .5, context):
                    self.fail('Se inició TX sin ganancia manual')
        device._api = SimpleNamespace(SOAPY_SDR_END_BURST=None)
        with self.assertRaisesRegex(SdrError, 'ráfagas'):
            with device._tx_session(request, 2, .5, context):
                self.fail('Se inició TX sin final de ráfaga')
        device._api.SOAPY_SDR_END_BURST = 1
        with self.assertRaisesRegex(SdrError, 'detectar'):
            with device._tx_session(request, 2, .5, context):
                self.fail('Se inició TX sin conexión')

    def test_pluto_tx_preparation_keeps_identity_but_removes_rx_route_settings(self):
        pluto = pluto_network_descriptor('192.168.2.1')
        receive_settings = {'signallab_rx_format':'CS8', 'signallab_pluto_iio':'1',
                            'signallab_second_rx':'1', 'tezuka_format':'CS8'}
        rx_address = dict(pluto.address) | receive_settings
        rx = replace(pluto, address=tuple(sorted(rx_address.items())))
        transmitter = IsolatedSoapySdr(rx)
        transmitter.prepare_transmission()
        self.assertEqual(dict(transmitter.descriptor.address), dict(pluto.address) | {'signallab_pluto_tx':'1'})
        self.assertEqual(dict(rx.address), rx_address)
        self.assertEqual(transmitter.descriptor.identity, rx.identity)
        remote = remote_network_descriptor('192.168.2.2', 55132, 'plutosdr')
        generic = IsolatedSoapySdr(remote)
        generic.prepare_transmission()
        self.assertEqual(generic.descriptor, remote)
        self.assertIsNone(transmitter.client)

    def test_rtl_transport_budget_does_not_change_native_no_sample_timeout(self):
        client=LocalClient()
        self.addCleanup(client.close)
        device=RemoteBinding(client).Device({'driver':'rtlsdr','serial':'00000001'})
        buffers=[np.empty(2,dtype=np.complex64)]
        client.faults['soapy_read']=({'ret':-1,'flags':0,'timeNs':None},b'')
        self.assertEqual(device.readStream('rx',buffers,2,100_000).ret,-1)
        self.assertEqual(client.calls[-1][2],1500)
        client.faults['soapy_read']=DriverError('timeout','process stopped')
        with self.assertRaisesRegex(SdrError,'controlador dejó de responder al leer'):
            device.readStream('rx',buffers,2,100_000)

    def test_invalid_format_receipt_releases_the_activated_stream(self):
        client = LocalClient()
        with patch('signallab_pc.sdr_isolation.DriverClient',return_value=client):
            (descriptor,) = discover_soapy(binding=RemoteBinding(client))
            device = IsolatedSoapySdr(descriptor)
            self.addCleanup(device.close)
            device.open()
            device.configure(SdrConfiguration(433e6,2e6,buffer_samples=4))
            client.faults['soapy_rx_encoding'] = (None,b'')
            with self.assertRaisesRegex(SdrError,'codificación I/Q inválida'):
                device.start_rx()
            self.assertEqual(device.telemetry.state,'idle')
            self.assertIsNone(client.host.soapy.stream)

    def test_remote_profiles_keep_host_port_and_optional_server_driver(self):
        endpoint = remote_network_descriptor('lab-sdr.local',55132,'hackrf')
        address = dict(endpoint.address)
        self.assertEqual((address['driver'],address['remote'],address['remote:driver']),
                         ('remote','lab-sdr.local:55132','hackrf'))
        self.assertNotIn('remote:driver',dict(remote_network_descriptor('192.168.1.12',55132).address))
        for host,port,driver in (('http://lab',55132,None),('lab',0,None),
                                 ('lab',65536,None),('lab',55132,'bad,driver')):
            with self.subTest(host=host,port=port,driver=driver),self.assertRaises(ValueError):
                remote_network_descriptor(host,port,driver)

    def test_filtered_discovery_retains_the_driver_when_a_module_omits_it(self):
        device = SimpleNamespace(enumerate=lambda settings:[{'serial':'00000001'}])
        binding = SimpleNamespace(Device=device,getLibVersion=lambda:'fixture')
        (explicit,) = discover_soapy('rtlsdr',binding=binding)
        (unknown,) = discover_soapy(binding=binding)
        self.assertEqual(dict(explicit.address),{'driver':'rtlsdr','serial':'00000001'})
        self.assertEqual(unknown.driver,'unknown')
        self.assertNotIn('driver',dict(unknown.address))

    def test_binding_rejects_corrupt_identity_and_inventory(self):
        client=LocalClient()
        info,_=client.host.dispatch('soapy_info',{},b'')
        malformed=({},dict(info,version=''),dict(info,constants={}),dict(info,end_burst='2'),
                   dict(info,constants=dict(info['constants'],SOAPY_SDR_RX=0)),
                   dict(info,constants=dict(info['constants'],SOAPY_SDR_TIMEOUT=1)),
                   dict(info,constants=dict(info['constants'],SOAPY_SDR_HAS_TIME=0)))
        for data in malformed:
            client.faults['soapy_info']=(data,b'')
            with self.subTest(data=data),self.assertRaises(SdrError):
                RemoteBinding(client)
        client.faults['soapy_info']=(info,b'x')
        with self.assertRaises(SdrError):RemoteBinding(client)
        client.faults.clear()
        binding=RemoteBinding(client)
        self.assertEqual(binding.getLibVersion(),'test-only-0.8')
        for data in (None,{},[1],[{}],[{'driver':3}],[{'driver':'bad\x00value'}]):
            client.faults['soapy_discover']=(data,b'')
            with self.subTest(data=data),self.assertRaises(SdrError):
                binding.Device.enumerate({'driver':None})
        client.faults['soapy_discover']=([{'driver':'test'}],b'x')
        with self.assertRaises(SdrError):binding.Device.enumerate({})
        client.faults.clear()
        self.assertTrue(binding.Device.enumerate({}))
        client.faults['soapy_open']=('unexpected',b'')
        with self.assertRaises(SdrError):binding.Device({'driver':'test'})
        client.close()

    def test_remote_methods_check_response_types_and_ranges(self):
        client=LocalClient()
        device=RemoteBinding(client).Device({'driver':'fixture'})
        self.assertEqual(device.getNumChannels(1),1)
        self.assertEqual(device.getGainRange(1,0).minimum(),-30.)
        self.assertEqual(device.getSampleRateRange(1,0)[0].maximum(),4e6)
        self.assertEqual(device.getSampleRateRange(1,0)[0].step(),0.)
        self.assertEqual(device.listSampleRates(1,0),[1e6,2e6])
        with self.assertRaises(AttributeError):device.writeRegister
        cases=(('getSampleRateRange',(1,0),None),('getSampleRateRange',(1,0),[[1,2]]),
               ('getGainRange',(1,0),[5,1,0]),('getGainRange',(1,0),[True,1,0]),
               ('getNumChannels',(1,),True),('getNumChannels',(1,),257),
               ('listSampleRates',(1,0),[float('inf')]),('listSampleRates',(1,0),[10**1000]),
               ('listAntennas',(1,0),['bad\x00state']),('listStreamFormats',(1,0),[]),
               ('getGain',(1,0),float('nan')),('hasHardwareTime',(),1),
               ('getAntenna',(1,0),3),('setGain',(1,0,3.),'accepted'),
               ('setupStream',(1,'CF32',[0]),'tx'),('closeStream',('rx',),0))
        for method,args,value in cases:
            with self.subTest(method=method):
                client.faults[method]=(value,b'')
                expected=AttributeError if method=='listStreamFormats' else SdrError
                with self.assertRaises(expected):
                    getattr(device,method)(*args)
                client.faults.clear()
        client.faults['getGain']=(6.,b'extra')
        with self.assertRaisesRegex(SdrError,'binarios'):device.getGain(1,0)
        client.faults['getGain']=DriverError('driver','permission denied')
        with self.assertRaises(SdrError) as denied:device.getGain(1,0)
        self.assertEqual(denied.exception.code,'permission')
        client.close()
        with self.assertRaisesRegex(SdrError,'confirmar'):device.closeStream('rx')

    def test_binary_payload_and_sample_counters_are_checked_before_assignment(self):
        client=LocalClient()
        device=RemoteBinding(client).Device({'driver':'fixture'})
        device.setupStream(1,'CF32',[0]);device.activateStream('rx')
        values=np.zeros(4,dtype=np.complex64)
        receipt=device.readStream('rx',[values],4,1000)
        self.assertEqual(receipt.ret,4)
        np.testing.assert_array_equal(values,[1+.25j]*4)
        good={'ret':2,'flags':4,'timeNs':100}
        bad=(None,{'ret':2},dict(good,ret=True),dict(good,ret=5),dict(good,flags='4'),
             dict(good,timeNs=2**63),dict(good,timeNs='100'))
        for result in (*bad,good):
            client.faults['soapy_read']=(result,b'x')
            with self.subTest(result=result),self.assertRaisesRegex(SdrError,'bloque RX'):
                device.readStream('rx',[values],4,1000)
        for stream,count,timeout,bufs in (('tx',4,1000,[values]),('rx',0,1000,[values]),
                                           ('rx',4,0,[values]),('rx',4,1000,[])):
            with self.assertRaises(ValueError):device.readStream(stream,bufs,count,timeout)
        client.faults.clear()
        device.deactivateStream('rx');device.closeStream('rx')
        config=SdrConfiguration(433e6,2e6,bandwidth_hz=1e6,gain_db=6.,antenna='A',buffer_samples=4)
        from dataclasses import asdict
        client.call('soapy_tx_arm',dict(configuration=asdict(config),samples=4,maximum_seconds=.5,confirmed=True))
        device.tx_maximum=.5
        device.setupStream(0,'CF32',[0]);device.activateStream('tx')
        samples=np.array([.25+.5j,.125-.25j],dtype=np.complex64)
        self.assertEqual(device.writeStream('tx',[samples],2,0,1000).ret,2)
        for invalid in ((None,b''),({'ret':True},b''),({'ret':3},b''),({'ret':1},b'blob')):
            client.faults['soapy_tx_write']=invalid
            with self.assertRaisesRegex(SdrError,'escritura TX'):
                device.writeStream('tx',[samples],2,0,1000)
        with self.assertRaises(SdrError):device.writeStream('rx',[samples],2,0,1000)
        with self.assertRaises(SdrError):device.writeStream('tx',[samples],2,True,1000)
        with self.assertRaises(SdrError):device.writeStream('tx',[samples],2,0,0)
        client.faults.clear()
        self.assertTrue(any(row[1]=='activateStream' and row[2]==500 for row in client.calls))
        device.deactivateStream('tx');device.closeStream('tx')
        client.call('soapy_tx_disarm')
        client.close()

    def test_standard_pluto_may_wait_for_libiio_while_other_drivers_keep_the_short_deadline(self):
        samples = np.zeros(4, dtype=np.complex64)
        for address, expected_deadline in (({'driver':'plutosdr','uri':'ip:192.168.2.1'},5500),
                                           ({'driver':'fixture'},350)):
            with self.subTest(address=address), LocalClient() as client:
                device = RemoteBinding(client).Device(address)
                device.setupStream(1,'CF32',[0])
                device.activateStream('rx')
                self.assertEqual(device.readStream('rx',[samples],4,100_000).ret,4)
                self.assertIn(('soapy_read','soapy_read',expected_deadline,False),client.calls)

    def test_failed_discovery_and_open_release_the_client(self):
        with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=DriverError('missing_driver_runtime','no interpreter')):
            with self.assertRaises(SdrError) as failure:discover_isolated_soapy()
            self.assertEqual(failure.exception.code,'missing_driver_runtime')
        with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=LocalClient):
            descriptor,=discover_isolated_soapy()
        device=IsolatedSoapySdr(descriptor)
        with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=DriverError('missing_driver_runtime','no interpreter')):
            with self.assertRaises(SdrError):device.open()
        self.assertIsNone(device.client)
        broken=LocalClient()
        broken.faults['soapy_info']=({},b'')
        with patch('signallab_pc.sdr_isolation.DriverClient',return_value=broken):
            with self.assertRaises(SdrError):device.open()
        self.assertTrue(broken.closed);self.assertIsNone(device.client)
        with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=LocalClient):
            device.open()
            with self.assertRaises(SdrError):device.open()
            device.close()

    def test_disarm_failure_and_driver_termination_invalidate_the_device(self):
        source=generate_signal(GeneratorPlan('tone',2e6,4,center_hz=433e6,frequency_hz=250e3,amplitude=.5))
        config=SdrConfiguration(433e6,2e6,gain_db=6.,buffer_samples=2)
        with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=LocalClient):
            descriptor,=discover_isolated_soapy()
            device=IsolatedSoapySdr(descriptor)
            device.open()
            client=device.client
            client.faults['soapy_tx_arm']=DriverError('confirmation','refused')
            with self.assertRaises(SdrError):
                device.transmit_burst(config,source,confirmed=True,maximum_seconds=.5)
            self.assertEqual(device.telemetry.state,'idle')
            self.assertFalse(client.closed)
            client.faults.clear()
            client.faults['soapy_tx_disarm']=DriverError('stream','no confirmación de cierre')
            with self.assertRaises(SdrError):
                device.transmit_burst(config,source,confirmed=True,maximum_seconds=.5)
            self.assertTrue(client.closed)
            self.assertIsNone(device.client)
            self.assertEqual(device.telemetry.state,'disconnected')
            device.open()
            client=device.client
            def timeout():
                client.close()
                raise DriverError('timeout','controlador detenido')
            client.faults['soapy_tx_write']=timeout
            with self.assertRaises(SdrError) as failure:
                device.transmit_burst(config,source,confirmed=True,maximum_seconds=.5)
            self.assertIn('detenido',str(failure.exception))
            self.assertEqual(device.telemetry.state,'disconnected')
            device.close()

    def test_close_during_active_tx_requests_stop_without_reusing_grant(self):
        source=generate_signal(GeneratorPlan('tone',2e6,4,center_hz=433e6,frequency_hz=250e3,amplitude=.5))
        config=SdrConfiguration(433e6,2e6,gain_db=6.,buffer_samples=2)
        with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=LocalClient):
            descriptor,=discover_isolated_soapy()
            device=IsolatedSoapySdr(descriptor)
            device.open()
            client=device.client
            driver=client.host.soapy.device
            original=driver.writeStream
            def stop(*args,**kwargs):
                with self.assertRaisesRegex(SdrError,'detener TX'):
                    device.close()
                self.assertFalse(client.closed)
                return original(*args,**kwargs)
            with patch.object(driver,'writeStream',side_effect=stop):
                receipt=device.transmit_burst(config,source,confirmed=True,maximum_seconds=.5)
            self.assertEqual(receipt.accepted_samples,2)
            self.assertIsNone(client.host.soapy.tx)
            self.assertEqual(driver.actions[-2:],['deactivate','close'])
            device.close()
