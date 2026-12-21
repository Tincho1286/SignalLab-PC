"""Observe the Tezuka receive contract through the isolated-driver dispatch."""
import ctypes as ct
import errno
from threading import Event
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc.assets.driver_wire import DriverError
from signallab_pc.assets.native_pluto import DMA_BUFFERS, HOST_BUFFERS, RX_RING_SLOTS, PackedPlutoRx, RX_ENABLE_REGISTER, RX_INPUT, RX_MODE
from signallab_pc.sdr_device import SdrConfiguration, SdrError
from signallab_pc.sdr_isolation import IsolatedSoapySdr
from signallab_pc.sdr_soapy import pluto_network_descriptor, pluto_packed_rx
from test_native_soapy import fake_api
from test_sdr_isolation_contracts import LocalClient


class IioFixture:
    def __init__(self):
        self.firmware=b'tezuka-v0.3.17'
        self.model=b'PlutoSky Rev.2 (Z7020/AD9361)'
        self.debug={RX_MODE:0,RX_INPUT:1}
        self.reg=0x45
        self.reg_writes=[]
        self.channels={(2,b'voltage0'):4,(2,b'altvoltage0'):5,(3,b'voltage0'):6,(3,b'voltage1'):7}
        self.attributes={b'rf_port_select_available':'A_BALANCED B_BALANCED',b'rf_port_select':'A_BALANCED',
                         b'sampling_frequency':'2500000',b'frequency':'100000000',b'hardwaregain':'20.0 dB',
                         b'rf_bandwidth':'1500000',b'gain_control_mode':'manual',
                         b'gain_control_mode_available':'manual slow_attack fast_attack hybrid'}
        self.payload=ct.create_string_buffer(bytes.fromhex('80 7f 40 c0 ff 01'),6)
        self.refills=[6,-errno.ETIMEDOUT]
        self.enabled=set()
        self.timeouts=[]
        self.destroyed=[]
        self.streams_closed=0
        self.stride=2
        self.dma_buffer=7
        self.dma_samples=0
        self.dma_buffers=0

    def iio_create_context_from_uri(self,uri):self.uri=uri;return 1
    def iio_context_get_attr_value(self,context,attr):return {b'fw_version':self.firmware,b'hw_model':self.model}.get(attr)
    def iio_context_set_timeout(self,context,timeout):self.timeouts.append(timeout);return 0
    def iio_context_find_device(self,context,name):return {b'ad9361-phy':2,b'cf-ad9361-lpc':3}[name]
    def iio_device_find_channel(self,device,name,output):return self.channels.get((device,name))
    def iio_device_get_channels_count(self,device):return sum(key[0]==device for key in self.channels)
    def iio_device_get_channel(self,device,index):return 6+index
    def iio_channel_enable(self,channel):self.enabled.add(channel)
    def iio_channel_disable(self,channel):self.enabled.discard(channel)
    def iio_device_get_sample_size(self,device):return self.stride
    def iio_device_create_buffer(self,device,count,cyclic):self.dma_samples=count;return self.dma_buffer
    def iio_device_set_kernel_buffers_count(self,device,count):self.dma_buffers=count;return 0
    def iio_buffer_refill(self,buffer):return self.refills.pop(0)
    def iio_buffer_start(self,buffer):return ct.addressof(self.payload)
    def iio_buffer_step(self,buffer):return self.stride
    def iio_buffer_cancel(self,buffer):pass
    def iio_buffer_destroy(self,buffer):self.streams_closed+=1
    def iio_context_destroy(self,context):self.destroyed.append(context)
    def ad9361_set_bb_rate(self,device,rate):self.attributes[b'sampling_frequency']=str(rate);return 0

    def iio_device_debug_attr_read_longlong(self,device,name,output):
        ct.cast(output,ct.POINTER(ct.c_longlong))[0]=self.debug[name]
        return 0

    def iio_device_debug_attr_write_longlong(self,device,name,value):
        self.debug[name]=value
        return 0

    def iio_device_reg_read(self,device,register,output):
        assert register==RX_ENABLE_REGISTER
        ct.cast(output,ct.POINTER(ct.c_uint32))[0]=self.reg
        return 0

    def iio_device_reg_write(self,device,register,value):
        assert register==RX_ENABLE_REGISTER
        self.reg=value
        self.reg_writes.append(value)
        return 0

    def iio_channel_attr_read(self,channel,attr,buffer,length):
        result=self.attributes[attr].encode('ascii')
        ct.memmove(buffer,result,len(result))
        return len(result)

    def iio_channel_attr_write(self,channel,attr,value):
        self.attributes[attr]=value.decode('ascii')
        return len(value)


class TezukaReceiveTests(TestCase):
    def setUp(self):
        self.iio=IioFixture()
        self.enterContext(patch('signallab_pc.assets.native_pluto._libraries',return_value=(self.iio,self.iio)))
        self.enterContext(patch('signallab_pc.sdr_isolation.DriverClient',side_effect=LocalClient))
        self.device=IsolatedSoapySdr(pluto_packed_rx(pluto_network_descriptor('192.168.2.1')))
        self.addCleanup(self.device.close)

    def open_rx2(self, fmt):
        from dataclasses import replace
        descriptor=pluto_network_descriptor('192.168.2.1')
        address=dict(descriptor.address,signallab_second_rx='1',signallab_rx_format=fmt)
        device=IsolatedSoapySdr(replace(descriptor,address=tuple(sorted(address.items()))))
        self.addCleanup(device.close)
        device.open()
        return device

    def test_rx2_on_one_lane_uses_tezuka_switch_and_restores_the_original_port(self):
        device=self.open_rx2('CS8')
        self.assertEqual(tuple(cap.index for cap in device.capabilities.rx),(0,1))
        device.configure(SdrConfiguration(101e6,2.4e6,channel=1,agc=True,agc_mode='fast_attack'))
        self.assertEqual((self.iio.debug[RX_INPUT],self.iio.reg),(2,0x85))
        self.assertEqual(self.iio.attributes[b'gain_control_mode'],'fast_attack')
        device.start_rx()
        self.assertEqual(self.iio.enabled,{6})
        block=device.read()
        np.testing.assert_array_equal(block.values,[-1+127j/128,.5-.5j,(-1+1j)/128])
        self.assertEqual(block.context.configuration['rx_route'],{'channel':1,'mode':'1R1T'})
        self.assertEqual(device.configuration.effective.channel,1)
        self.assertEqual(device.configuration.effective.agc_mode,'fast_attack')
        device.close()
        self.assertEqual((self.iio.debug[RX_INPUT],self.iio.reg),(1,0x45))

    def test_rx2_on_two_lanes_reads_its_iq_pair_as_lsb_aligned_cs16(self):
        self.iio.debug[RX_MODE]=1
        self.iio.channels.update({(2,b'voltage1'):10,(3,b'voltage2'):8,(3,b'voltage3'):9})
        self.iio.stride=4
        codes=np.array([-2048,2047,64,-1024],dtype='<i2').tobytes()
        self.iio.payload=ct.create_string_buffer(codes,len(codes))
        self.iio.refills=[len(codes)]
        device=self.open_rx2('CS16')
        device.configure(SdrConfiguration(101e6,2.4e6,channel=1))
        device.start_rx()
        self.assertEqual(self.iio.enabled,{8,9})
        self.assertEqual(device.input_encoding,'CS16 por libiio')
        block=device.read()
        np.testing.assert_array_equal(block.values,np.array([-2048+2047j,64-1024j])/2048)
        self.assertEqual(block.context.configuration['rx_route'],{'channel':1,'mode':'2R2T'})
        self.assertEqual(self.iio.reg_writes,[])

    def test_rx2_can_enable_only_its_packed_lane_in_2r2t(self):
        self.iio.debug[RX_MODE]=1
        self.iio.channels.update({(2,b'voltage1'):10,(3,b'voltage2'):8,(3,b'voltage3'):9})
        device=self.open_rx2('CS8')
        device.configure(SdrConfiguration(101e6,2.5e6,channel=1))
        device.start_rx()
        self.assertEqual(self.iio.enabled,{8})
        np.testing.assert_array_equal(device.read().values,[-1+127j/128,.5-.5j,(-1+1j)/128])
        self.assertEqual(self.iio.reg_writes,[])

    def test_automatic_pluto_reception_uses_raw_cs16_on_the_isolated_channel(self):
        from dataclasses import replace
        descriptor=pluto_network_descriptor('192.168.2.1')
        address=dict(descriptor.address,signallab_pluto_iio='1')
        device=IsolatedSoapySdr(replace(descriptor,address=tuple(sorted(address.items()))))
        self.addCleanup(device.close)
        self.iio.stride=4
        codes=np.array([2047,-2048],dtype='<i2').tobytes()
        self.iio.payload=ct.create_string_buffer(codes,len(codes))
        self.iio.refills=[len(codes)]
        device.open();device.configure(SdrConfiguration(101e6,2.5e6));device.start_rx()
        block=device.read()
        self.assertEqual(block.context.configuration['transport_iq_format'],'CS16')
        self.assertTrue(any(row[0]=='soapy_read_ring' for row in device.client.calls))
        np.testing.assert_array_equal(block.values,[2047/2048-1j])

    def test_pluto_verifies_selected_modes_and_pumps_usb_without_an_ipc_request_per_read(self):
        api=fake_api()
        device=PackedPlutoRx('usb:1.16.5',api,libraries=(self.iio,self.iio))
        self.addCleanup(device.close)
        device.setSampleRate(api.SOAPY_SDR_RX,0,2.5e6)
        for mode in ('slow_attack','fast_attack','hybrid'):
            device.setRxGainControlMode(api.SOAPY_SDR_RX,0,mode)
            self.assertEqual(self.iio.attributes[b'gain_control_mode'],mode)
        stream=device.setupStream(api.SOAPY_SDR_RX,'CF32',[0])
        device.activateStream(stream)
        self.assertEqual((self.iio.dma_samples,self.iio.dma_buffers),(65_536,DMA_BUFFERS))
        filled=Event()
        calls=[]
        def refill(_):
            calls.append(1)
            if len(calls)==HOST_BUFFERS+1:
                filled.set()
            return 6
        with patch.object(self.iio,'iio_buffer_refill',side_effect=refill):
            result,_=device.read_packed(3,100_000)
            self.assertEqual(result.ret,3)
            self.assertTrue(filled.wait(1.))
            self.assertLessEqual(device.refill_queue.qsize(),HOST_BUFFERS)
            device.closeStream(stream)
        self.assertIsNone(device.reader)

    def test_network_descriptor_is_explicit_and_validates_the_destination(self):
        self.assertEqual(dict(pluto_network_descriptor('ip:192.168.2.1').address),
                         {'driver':'plutosdr','uri':'ip:192.168.2.1'})
        self.assertEqual(dict(pluto_network_descriptor('pluto.local').address)['uri'],'ip:pluto.local')
        for invalid in ('','999.168.2.1','http://192.168.2.1','name;extra'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):pluto_network_descriptor(invalid)

    def test_cs8_consumes_signed_pairs_in_order_over_partial_reads(self):
        self.device.open()
        self.assertEqual(self.iio.uri,b'ip:192.168.2.1')
        self.assertFalse(self.device.capabilities.tx)
        request=SdrConfiguration(101e6,2.4e6,bandwidth_hz=2e6,gain_db=15.,antenna='B_BALANCED',buffer_samples=2)
        configuration=self.device.configure(request)
        self.assertEqual(configuration.effective,request)
        self.iio.enabled.add(7)
        self.device.start_rx()
        self.assertEqual(self.iio.enabled,{6})
        a,b=self.device.read(),self.device.read()
        np.testing.assert_array_equal(a.values,[-1+127j/128,.5-.5j])
        np.testing.assert_array_equal(b.values,[(-1+1j)/128])
        self.assertEqual(b.first_index,2)
        self.assertEqual(b.context.configuration['transport_iq_format'],'CS8')
        self.assertEqual(b.context.clock.sample_rate_hz,2.4e6)
        with self.assertRaises(TimeoutError):self.device.read()
        self.assertEqual(self.iio.timeouts,[2000,100])
        self.device.close()
        self.assertEqual(self.iio.enabled,set())
        self.assertEqual(self.iio.destroyed,[1])
        self.assertEqual(self.iio.streams_closed,1)

    def test_45_msps_network_uses_a_bounded_dma_ring_and_packed_ipc(self):
        self.device.open()
        configuration = self.device.configure(SdrConfiguration(101e6,45e6,buffer_samples=262_144))
        self.assertEqual(configuration.effective.sample_rate_hz,45e6)
        self.device.start_rx()
        self.assertEqual(self.iio.dma_buffers,8)
        self.assertEqual(self.iio.dma_samples,1_126_400)
        client=self.device.client
        native_read=client.host.dispatch
        with patch.object(client.host,'dispatch',wraps=native_read) as dispatch:
            block=self.device.read()
        self.assertEqual(dispatch.call_args.args[0],'soapy_read_ring')
        np.testing.assert_array_equal(block.values,[-1+127j/128,.5-.5j,(-1+1j)/128])
        self.assertEqual(block.context.clock.sample_rate_hz,45e6)
        stats = self.device.rx_refill_statistics()
        self.assertEqual(stats['bytes'], 6)
        self.assertGreater(stats['reading_ns'], 0)

    def test_shared_transfer_is_bounded_and_releases_mapping_when_rx_stops(self):
        from multiprocessing.shared_memory import SharedMemory
        self.device.open()
        self.device.configure(SdrConfiguration(101e6,2.5e6,buffer_samples=2))
        self.device.start_rx()
        remote = self.device.client.host.soapy
        name = self.device._device.rx_shared.name
        self.assertEqual(remote.rx_shared_limit, self.iio.dma_samples*2*RX_RING_SLOTS)
        self.assertTrue(remote.rx_ring)
        with self.assertRaises(ValueError):
            remote.read_rx_ring({'samples':262145,'timeout_us':100000})
        with self.assertRaises(DriverError):
            remote.open_rx_shared({'name':name,'size':4})
        first,second = self.device.read(),self.device.read()
        np.testing.assert_array_equal(first.values,[-1+127j/128,.5-.5j])
        np.testing.assert_array_equal(second.values,[(-1+1j)/128])
        self.assertEqual(first.context.configuration['driver_runtime']['rx_ipc'],'shared-ring')
        self.device.stop_rx()
        self.assertIsNone(remote.rx_shared)
        self.assertIsNone(self.device._device.rx_shared)
        with self.assertRaises(FileNotFoundError):
            SharedMemory(name=name, create=False, track=False)

    def test_shared_rx_passes_actual_subprocess_boundary(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from signallab_pc.driver_runtime import DriverClient

        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as tmp:
            script = Path(tmp)/'rx-host.py'
            script.write_text(
                "import sys\n"
                f"sys.path[:0]=[{str(root)!r},{str(root/'tests')!r}]\n"
                "from signallab_pc.assets.driver_host import NativeHost,serve\n"
                "from signallab_pc.assets import native_pluto\n"
                "from test_native_pluto import IioFixture\n"
                "from test_native_soapy import fake_api\n"
                "iio=IioFixture()\n"
                "native_pluto._libraries=lambda:(iio,iio)\n"
                "serve(sys.stdin.buffer,sys.stdout.buffer,NativeHost(soapy_api=fake_api()))\n",
                encoding='utf-8')
            with patch('signallab_pc.sdr_isolation.DriverClient',
                       side_effect=lambda *a,**k:DriverClient(*a,script=script,**k)):
                try:
                    self.device.open()
                    self.device.configure(SdrConfiguration(101e6,2.5e6,buffer_samples=2))
                    self.device.start_rx()
                    first, second = self.device.read(), self.device.read()
                    self.assertEqual(first.context.configuration['driver_runtime']['rx_ipc'],'shared-ring')
                    np.testing.assert_array_equal(first.values,[-1+127j/128,.5-.5j])
                    np.testing.assert_array_equal(second.values,[(-1+1j)/128])
                    self.assertEqual(second.first_index,2)
                finally:
                    self.device.close()

    def test_older_host_falls_back_to_packed_pipe_without_changing_samples(self):
        self.device.open()
        self.device.configure(SdrConfiguration(101e6,2.5e6,buffer_samples=2))
        self.device.client.faults['soapy_rx_ring_open'] = DriverError('protocol','fixture')
        self.device.client.faults['soapy_rx_shared_open'] = DriverError('shared_unavailable','fixture')
        self.device.start_rx()
        self.assertIsNone(self.device._device.rx_shared)
        first = self.device.read()
        np.testing.assert_array_equal(first.values,[-1+127j/128,.5-.5j])
        self.assertEqual(first.context.configuration['driver_runtime']['rx_ipc'],'pipe')
        self.assertTrue(any(row[0]=='soapy_read_packed' for row in self.device.client.calls))

    def test_shared_receive_rejects_invalid_mappings_and_payload_sizes(self):
        from multiprocessing.shared_memory import SharedMemory
        from uuid import uuid4
        from signallab_pc.sdr_isolation import _Device

        self.device.open()
        remote = self.device.client.host.soapy
        valid_name = 'slrx_'+uuid4().hex[:24]
        with self.assertRaises(DriverError):
            remote.open_rx_shared({'name':valid_name,'size':4})
        self.device.configure(SdrConfiguration(101e6,2.5e6,buffer_samples=2))
        with patch.object(_Device,'enable_shared_rx',return_value=False):
            self.device.start_rx()
        for name,size in (('../foreign',4),(valid_name,0),(valid_name,3),(valid_name,2**30)):
            with self.subTest(name=name,size=size),self.assertRaises(ValueError):
                remote.open_rx_shared({'name':name,'size':size})
        with self.assertRaisesRegex(DriverError,'memoria RX'):
            remote.open_rx_shared({'name':valid_name,'size':4})
        owner=SharedMemory(name=valid_name,create=True,size=4)
        try:
            with self.assertRaisesRegex(ValueError,'tamaño real'):
                remote.open_rx_shared({'name':valid_name,'size':8192})
            remote.open_rx_shared({'name':valid_name,'size':4})
            with patch.object(remote,'read',return_value=({'ret':2,'flags':0,'timeNs':None},b'x')):
                with self.assertRaisesRegex(DriverError,'no coincide'):
                    remote.read_rx_shared({'samples':2,'timeout_us':100000})
            self.device.stop_rx()
            self.assertIsNone(remote.rx_shared)
        finally:
            owner.close()
            owner.unlink()

    def test_failed_ring_attachment_releases_mapping_and_allows_fallback(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from signallab_pc.sdr_isolation import _Device
        self.device.open()
        self.device.configure(SdrConfiguration(101e6,2.5e6,buffer_samples=2))
        with patch.object(_Device,'enable_shared_rx',return_value=False):
            self.device.start_rx()
        remote=self.device.client.host.soapy
        adapter=remote._pluto_iio
        size=RX_RING_SLOTS*adapter.buffer_samples*adapter.stride
        mapping=SimpleNamespace(size=size,close=Mock())
        name='slrx_'+'a'*24
        with (patch('multiprocessing.shared_memory.SharedMemory',return_value=mapping),
              patch.object(adapter,'attach_refill_ring',side_effect=DriverError('stream','ring unavailable')),
              self.assertRaisesRegex(DriverError,'ring unavailable')):
            remote.open_rx_shared({'name':name,'size':size},ring=True)
        mapping.close.assert_called_once()
        self.assertIsNone(remote.rx_shared)
        fallback=SimpleNamespace(size=4,close=Mock(),buf=bytearray(b'ABCD'))
        with patch('multiprocessing.shared_memory.SharedMemory',return_value=fallback):
            remote.open_rx_shared({'name':name,'size':4})
        with self.assertRaises(ValueError):
            remote.read_rx_shared({'samples':3,'timeout_us':1000})
        read={'samples':1,'timeout_us':1000}
        for count,content in ((2,b'1234'),(1,b'1'),(-1,b'12')):
            reply=SimpleNamespace(ret=count,flags=0,timeNs=None)
            with patch.object(adapter,'read_packed',return_value=(reply,content)),self.assertRaises(DriverError):
                remote.read_rx_shared(read)
            self.assertEqual(fallback.buf,b'ABCD')
        timeout=SimpleNamespace(ret=-1,flags=0,timeNs=None)
        with patch.object(adapter,'read_packed',return_value=(timeout,b'')):
            self.assertEqual(remote.read_rx_shared(read)['ret'],-1)
        self.assertEqual(fallback.buf,b'ABCD')
        self.device.stop_rx()
        fallback.close.assert_called_once()

    def test_shared_allocation_failure_falls_back_and_invalid_acknowledgement_stops_rx(self):
        self.device.open()
        request = SdrConfiguration(101e6,2.5e6,buffer_samples=2)
        self.device.configure(request)
        with patch('multiprocessing.shared_memory.SharedMemory',side_effect=OSError('fixture')):
            self.device.start_rx()
        self.assertIsNone(self.device._device.rx_shared)
        np.testing.assert_array_equal(self.device.read().values,[-1+127j/128,.5-.5j])
        self.device.stop_rx()
        self.device.client.faults['soapy_rx_ring_open']=(None,b'unexpected')
        with self.assertRaisesRegex(SdrError,'no confirmó'):
            self.device.start_rx()
        self.assertIsNone(self.device._shared_owner)
        self.assertIsNone(self.device.client.host.soapy.stream)

    def test_legacy_mapping_remains_available_when_host_does_not_offer_the_ring(self):
        self.device.open()
        self.device.configure(SdrConfiguration(101e6,2.5e6,buffer_samples=2))
        self.device.client.faults['soapy_rx_ring_open'] = DriverError('protocol','fixture')
        self.device.start_rx()
        first = self.device.read()
        np.testing.assert_array_equal(first.values, [-1+127j/128,.5-.5j])
        self.assertEqual(first.context.configuration['driver_runtime']['rx_ipc'], 'shared-memory')

    def test_ring_reuses_slots_without_overwriting_partly_consumed_refills(self):
        self.device.open()
        self.device.configure(SdrConfiguration(101e6,2.5e6,buffer_samples=2))
        next_code = iter(range(1, 2*RX_RING_SLOTS+1))

        def refill(_buffer):
            if (code := next(next_code, None)) is None:
                return -errno.ETIMEDOUT
            ct.memmove(self.iio.payload, bytes((code,1,code,2,code,3)), 6)
            return 6

        with patch.object(self.iio, 'iio_buffer_refill', side_effect=refill):
            self.device.start_rx()
            for code in range(1, 2*RX_RING_SLOTS+1):
                first, last = self.device.read(), self.device.read()
                np.testing.assert_array_equal(first.values, [(code+1j)/128,(code+2j)/128])
                np.testing.assert_array_equal(last.values, [(code+3j)/128])
            self.device.stop_rx()

    def test_ring_rejects_a_reply_that_crosses_a_slot_boundary(self):
        self.device.open()
        self.device.configure(SdrConfiguration(101e6,2.5e6,buffer_samples=2))
        self.device.start_rx()
        self.device.client.faults['soapy_read_ring'] = ({'ret':2,'flags':0,'timeNs':None,
                                                         'offset':self.iio.dma_samples*2-2,
                                                         'refill':{'bytes':0,'reading_ns':0,'waiting_ns':0}}, b'')
        with self.assertRaisesRegex(SdrError,'posición inválida'):
            self.device.read()
        self.assertIsNone(self.device.client.host.soapy.rx_shared)

    def test_ring_validates_timeout_replies_and_transport_counters(self):
        self.device.open()
        self.device.configure(SdrConfiguration(101e6,2.5e6,buffer_samples=2))
        self.device.start_rx()
        wire = self.device._device
        reply = {'ret':self.device._api.SOAPY_SDR_TIMEOUT, 'flags':0, 'timeNs':None,
                 'offset':None, 'refill':{'bytes':6,'reading_ns':2000,'waiting_ns':1000}}
        buffer = np.zeros(2, dtype=np.complex128)
        self.device.client.faults['soapy_read_ring'] = (reply,b'')
        result = wire.readStream(self.device._stream,[buffer],2,100000)
        self.assertEqual(result.ret,reply['ret'])
        self.assertEqual(wire.rx_refill,reply['refill'])
        np.testing.assert_array_equal(buffer,[0,0])
        for invalid, message in (({'offset':0}, 'sin muestras'),
                                 ({'refill':{**reply['refill'],'bytes':-1}},'medición de transporte')):
            with self.subTest(invalid=invalid):
                self.device.client.faults['soapy_read_ring'] = ({**reply,**invalid},b'')
                with self.assertRaisesRegex(SdrError,message):
                    wire.readStream(self.device._stream,[buffer],2,100000)

    def test_existing_dashboard_rate_sizes_dma_without_resetting_decimation(self):
        self.iio.attributes[b'sampling_frequency']='45000000'
        self.device.open()
        with patch.object(self.iio,'ad9361_set_bb_rate',wraps=self.iio.ad9361_set_bb_rate) as setter:
            self.device.configure(SdrConfiguration(101e6,45e6,buffer_samples=262144))
            self.device.start_rx()
            setter.assert_not_called()
        self.assertEqual(self.iio.dma_samples,1126400)
        self.assertEqual(len(self.device._buffer),262144)
        self.assertEqual(self.device.configuration.effective.sample_rate_hz,45e6)

    def test_usb_rejects_45_msps_before_writing_the_device_clock(self):
        api=fake_api()
        packed=PackedPlutoRx('usb:1.16.5',api,libraries=(self.iio,self.iio))
        self.addCleanup(packed.close)
        with self.assertRaisesRegex(DriverError,'Ethernet gigabit'):
            packed.setSampleRate(api.SOAPY_SDR_RX,0,45e6)
        self.assertEqual(self.iio.attributes[b'sampling_frequency'],'2500000')

    def test_requires_matching_firmware_and_packing(self):
        self.iio.firmware=b'v0.39'
        with self.assertRaisesRegex(SdrError,'firmware Tezuka'):self.device.open()
        self.assertEqual(self.iio.destroyed,[1])
        self.iio.firmware=b'tezuka-v0.3.17'
        self.device.open()
        self.device.configure(SdrConfiguration(100e6,2.5e6))
        self.iio.stride=4
        with self.assertRaisesRegex(SdrError,'tamaño de muestra'):self.device.start_rx()
        self.assertFalse(self.iio.enabled)

    def test_malformed_iq_and_disconnect_discard_the_native_stream(self):
        for data, message in ((3,'empaquetado inválido'),(-errno.ENODEV,'Leer el búfer')):
            with self.subTest(refill=data):
                self.device.open()
                self.device.configure(SdrConfiguration(100e6,2.5e6))
                self.device.start_rx()
                self.iio.refills=[data]
                with self.assertRaisesRegex(SdrError,message):
                    self.device.read()
                self.device.close()
                self.assertFalse(self.iio.enabled)
        self.assertEqual(self.iio.streams_closed,2)

    def test_network_connection_failure_and_usb_buffer_failure_release_resources(self):
        with patch.object(self.iio,'iio_create_context_from_uri',return_value=None):
            with self.assertRaisesRegex(SdrError,'ip:192.168.2.1'):
                self.device.open()
        self.assertFalse(self.iio.destroyed)
        api = fake_api()
        device = PackedPlutoRx('usb:1.16.5',api,libraries=(self.iio,self.iio))
        self.assertEqual(self.iio.uri,b'usb:1.16.5')
        self.iio.dma_buffer=None
        try:
            stream=device.setupStream(api.SOAPY_SDR_RX,'CF32',[0])
            with self.assertRaisesRegex(DriverError,'activar el búfer'):
                device.activateStream(stream)
            device.closeStream(stream)
        finally:
            device.close()
        self.assertFalse(self.iio.enabled)
        self.assertEqual(self.iio.destroyed,[1])


    def test_equal_requested_rate_does_not_reprogram_the_dashboard_decimator(self):
        self.iio.attributes[b'sampling_frequency']='1250000'
        device=PackedPlutoRx('ip:192.168.2.1',fake_api(),libraries=(self.iio,self.iio))
        self.addCleanup(device.close)
        with patch.object(self.iio,'ad9361_set_bb_rate',wraps=self.iio.ad9361_set_bb_rate) as setter:
            device.setSampleRate(device.soapy.SOAPY_SDR_RX,0,1.25e6)
            setter.assert_not_called()
            device.setSampleRate(device.soapy.SOAPY_SDR_RX,0,2.5e6)
            setter.assert_called_once_with(device.phy,2500000)

    def test_pluto_tx2_is_verified_in_single_and_dual_lane_modes(self):
        from dataclasses import asdict
        from signallab_pc.assets.native_soapy import NativeSoapy
        from signallab_pc.assets.native_pluto import PlutoTxSwitch
        self.iio.debug[PlutoTxSwitch.INPUT]=1
        initial_get=self.iio.iio_context_find_device
        self.iio.iio_context_find_device=lambda context,name: 11 if name==b'cf-ad9361-dds-core-lpc' else initial_get(context,name)
        self.iio.channels.update({(2,b'altvoltage1'):12,(2,b'voltage1'):13,
                                 **{(11,f'voltage{i}'.encode()):14+i for i in range(4)}})
        self.iio.iio_device_get_channel=lambda device,index:14+index
        self.iio.attributes.update({b'powerdown':'0',b'frequency':'433000000',b'hardwaregain':'-83 dB',
                                    b'rf_port_select':'A',b'rf_bandwidth':'1000000',b'sampling_frequency':'2000000'})
        self.iio.stride=4
        self.iio.payload=ct.create_string_buffer(512)
        def read_reg(dev,reg,out):
            self.assertEqual(reg,PlutoTxSwitch.REGISTER);ct.cast(out,ct.POINTER(ct.c_uint32))[0]=self.iio.reg;return 0
        def write_reg(dev,reg,value):
            self.assertEqual(reg,PlutoTxSwitch.REGISTER);self.iio.reg=value;return 0
        self.iio.iio_device_reg_read=read_reg;self.iio.iio_device_reg_write=write_reg
        self.iio.iio_buffer_first=lambda buffer,lane:ct.addressof(self.iio.payload)+(lane%2)*2
        writes=[]
        def push(buffer,count):
            writes.append(ct.string_at(ct.addressof(self.iio.payload),count*4));return count*4
        self.iio.iio_buffer_push_partial=push
        for mode,uri in ((0,'usb:1.16.5'),(1,'ip:192.168.2.1')):
            with self.subTest(mode=mode):
                self.iio.debug[RX_MODE]=mode;self.iio.reg=0x45
                host=NativeSoapy(fake_api())
                try:
                    host.dispatch('soapy_open',{'address':{'driver':'plutosdr','uri':uri,'signallab_pluto_tx':'1'}},b'')
                    self.assertEqual(host.method('getNumChannels',[0]),2)
                    self.assertEqual(self.iio.reg,0x45)
                    setup=[0,'CF32',[1]]
                    with self.assertRaises(DriverError):host.method('setupStream',setup)
                    config=asdict(SdrConfiguration(433e6,2e6,bandwidth_hz=1e6,gain_db=6.,antenna='A',channel=1,buffer_samples=3))
                    host.arm_tx(dict(configuration=config,samples=3,maximum_seconds=.25,confirmed=True))
                    self.assertEqual(self.iio.attributes[b'powerdown'],'1')
                    host.method('setupStream',setup)
                    self.assertEqual(self.iio.reg,0x85 if mode==0 else 0x45)
                    host.method('activateStream',['tx'])
                    self.assertEqual(self.iio.enabled,{14,15} if mode==0 else {16,17})
                    self.assertEqual(self.iio.attributes[b'powerdown'],'0')
                    host.write_tx({'samples':2,'flags':0,'timeout_us':10000},np.array([.5-.5j,.25+0j],dtype='<c8').tobytes())
                    host.write_tx({'samples':1,'flags':2,'timeout_us':10000},np.array([.5j],dtype='<c8').tobytes())
                    np.testing.assert_array_equal(np.frombuffer(writes[-2],dtype='<i2'),[16383,-16383,8191,0])
                    self.assertEqual(len(writes[-1]),4)
                    host.method('closeStream',['tx'])
                    self.assertEqual(self.iio.reg,0x45)
                    self.assertEqual(self.iio.debug[PlutoTxSwitch.INPUT],1)
                    self.assertEqual(self.iio.attributes[b'powerdown'],'1')
                    self.assertFalse(self.iio.enabled)
                finally:
                    host.close()
