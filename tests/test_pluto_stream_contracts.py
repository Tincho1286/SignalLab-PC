"""Pluto adapter invariants with in-memory IIO calls only."""
import ctypes as ct
import errno
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from signallab_pc.assets import native_pluto as p
from signallab_pc.assets.driver_wire import DriverError
from test_native_pluto import IioFixture
from test_native_soapy import fake_api


class PlutoReceiveContracts(TestCase):
    def setUp(self):
        self.iio = IioFixture()
        self.api = fake_api()
        self.rx = self.api.SOAPY_SDR_RX

    def open(self, **kwargs):
        device = p.PackedPlutoRx('ip:radio.invalid',self.api,libraries=(self.iio,self.iio),**kwargs)
        self.addCleanup(device.close)
        return device

    def test_runtime_library_resolution_and_missing_abi(self):
        for platform, folder, suffix in [('win32','Library/bin','.dll'), ('linux','lib','.so.0')]:
            with self.subTest(platform=platform), patch.object(p.sys,'platform',platform), \
                 patch.object(p, 'os', SimpleNamespace(environ={'SIGNALLAB_MANAGED_SDR_RUNTIME': 'local'})), \
                 patch.object(p.ct,'CDLL',side_effect=[Mock(),Mock()]) as load:
                iio,ad=p._libraries()
                paths=[call.args[0].replace(chr(92),'/') for call in load.call_args_list]
                self.assertEqual(paths,[f'local/{folder}/{name}{suffix}' for name in ('libiio','libad9361')])
                self.assertEqual(iio.iio_buffer_refill.restype,ct.c_ssize_t)
                self.assertEqual(len(ad.ad9361_set_bb_rate.argtypes),2)
        for failure in (OSError('missing'),AttributeError('incompatible')):
            with patch.object(p.ct,'CDLL',side_effect=failure),self.assertRaises(DriverError) as exc:
                p._libraries()
            self.assertEqual(exc.exception.code,'missing_driver')

    def test_unbundled_driver_host_uses_its_own_wire_errors_and_releases_contexts(self):
        import sys
        from importlib import import_module
        from pathlib import Path
        names=('driver_host','native_visa','native_soapy','driver_wire','native_pluto')
        previous={key:sys.modules.pop(key) for key in names if key in sys.modules}
        try:
            with patch.object(sys,'path',[str(Path(p.__file__).parent),*sys.path]):
                host=import_module('driver_host').NativeHost(soapy_api=self.api)
                native=import_module('native_pluto')
                wire=import_module('driver_wire')
                with patch.object(native,'_libraries',return_value=(self.iio,self.iio)):
                    modules={name+'.dll':{name:''} for name in ('plutosdr','hackrf','remote','rtlsdr')}
                    self.api.listModules=lambda:list(modules)
                    self.api.loadModule=lambda path:''
                    self.api.getLoaderResult=modules.__getitem__
                    probe,_=host.dispatch('soapy_runtime_probe',{},b'')
                    self.assertTrue(probe['pluto_iio_rx'])
                    for setting in ('signallab_second_rx','signallab_pluto_tx'):
                        address={'driver':'plutosdr','uri':'ip:radio.invalid',setting:'1'}
                        self.iio.model=b'ADALM'
                        if setting=='signallab_pluto_tx':
                            self.iio.model=b'PlutoSky'
                            self.iio.iio_context_find_device=lambda *_:None
                        with self.assertRaises(wire.DriverError) as failure:
                            host.dispatch('soapy_open',{'address':address},b'')
                        self.assertEqual(failure.exception.code,'configuration')
                    host.close()
                    self.assertEqual(self.iio.destroyed,[1,1])
        finally:
            for key in names:
                sys.modules.pop(key,None)
            sys.modules.update(previous)

    def test_host_rejects_misaligned_cross_slot_and_spurious_timeout_offsets(self):
        from signallab_pc.assets.native_soapy import NativeSoapy
        host=NativeSoapy(self.api)
        host.active=True
        host.rx_shared_limit=16*p.RX_RING_SLOTS
        host._pluto_iio=Mock(stride=2,buffer_samples=8)
        for count,offset in [(1,False),(1,1),(2,14),(1,host.rx_shared_limit),
                             (self.api.SOAPY_SDR_TIMEOUT,0)]:
            host._pluto_iio.read_ring.return_value=(SimpleNamespace(ret=count,flags=0,timeNs=None),offset)
            with self.assertRaises(DriverError) as error:
                host.read_rx_ring(dict(samples=2,timeout_us=1000))
            self.assertEqual(error.exception.code,'response')
        host._pluto_iio.refill_statistics.assert_not_called()

    def test_invalid_address_missing_devices_and_missing_lanes(self):
        with self.assertRaises(ValueError):
            p.PackedPlutoRx('unrecognized',self.api,libraries=(self.iio,self.iio))
        with patch.object(self.iio,'iio_context_find_device',return_value=None), \
             self.assertRaisesRegex(DriverError,'AD9361'):
            self.open()
        with patch.object(self.iio,'iio_device_find_channel',return_value=None), \
             self.assertRaisesRegex(DriverError,'voltage0'):
            self.open()
        self.iio.model=b'ADALM-PLUTO'
        with self.assertRaisesRegex(DriverError,'RX2'):
            self.open(second_input=True)
        self.assertEqual(self.iio.destroyed,[1,1,1])
        self.assertEqual(self.open().getNumChannels(self.rx),1)

    def test_unreadable_switch_is_not_assumed_to_have_a_second_input(self):
        with patch.object(self.iio,'iio_device_debug_attr_read_longlong',return_value=-errno.EIO):
            self.assertEqual(self.open().getNumChannels(self.rx),1)
            with self.assertRaises(DriverError):
                self.open(second_input=True)
            self.iio.channels.update({(2,b'voltage1'):10,(3,b'voltage2'):8,(3,b'voltage3'):9})
            self.assertEqual(self.open(second_input=True).lanes,((6,),(8,)))
        self.assertFalse(self.iio.reg_writes)

    def test_mode_change_before_activation_and_before_close_never_rewrites_the_new_mode(self):
        dev=self.open()
        dev.setSampleRate(self.rx,1,2.5e6)
        stream=dev.setupStream(self.rx,'CF32',[1])
        self.iio.debug[p.RX_MODE]=1
        before=list(self.iio.reg_writes)
        with self.assertRaisesRegex(DriverError,'modo RX'):
            dev.activateStream(stream)
        dev.close()
        self.assertEqual(self.iio.reg_writes,before)
        self.assertEqual(self.iio.destroyed,[1])
        self.assertEqual(self.iio.dma_samples,0)

    def test_external_port_change_is_not_overwritten_on_retry_or_close(self):
        dev=self.open()
        dev.setSampleRate(self.rx,1,2.5e6)
        self.iio.reg=0xC5
        before=list(self.iio.reg_writes)
        with self.assertRaisesRegex(DriverError,'fuera'):
            dev.setSampleRate(self.rx,0,2.5e6)
        dev.close()
        self.assertEqual(self.iio.reg,0xC5)
        self.assertEqual(self.iio.reg_writes,before)

    def test_unconfirmed_switch_rolls_back_and_agc_readback_is_mandatory(self):
        dev=self.open()
        with patch.object(self.iio,'iio_device_reg_write',return_value=0), \
             self.assertRaisesRegex(DriverError,'conmutación'):
            dev.setSampleRate(self.rx,1,2.5e6)
        with self.assertRaisesRegex(DriverError,'disponibles'):
            dev.setRxGainControlMode(self.rx,0,'unknown')
        with patch.object(self.iio,'iio_channel_attr_write',return_value=1), \
             self.assertRaisesRegex(DriverError,'confirmó'):
            dev.setRxGainControlMode(self.rx,0,'fast_attack')
        dev.close()
        self.assertEqual((self.iio.debug[p.RX_INPUT],self.iio.reg),(1,0x45))

    def test_channel_clock_readback_updates_dma_only_for_a_changed_request(self):
        dev=self.open()
        read=dev._read
        with patch.object(dev,'_read',side_effect=lambda channel,key:
                          '2400000' if channel==4 and key==b'sampling_frequency' else read(channel,key)), \
             patch.object(self.iio,'ad9361_set_bb_rate',return_value=0):
            dev.setSampleRate(self.rx,0,2.4e6)
        self.assertEqual(dev.getSampleRate(),2.4e6)
        self.assertEqual(dev.getStreamMTU(None),61440)
        for rate in ('0','-1','nan','inf','61440001'):
            self.iio.attributes[b'sampling_frequency']=rate
            with self.assertRaisesRegex(DriverError,'tasa RX'):
                dev.setupStream(self.rx,'CF32',[0])
        self.iio.attributes[b'sampling_frequency']='61440000'
        dev.setupStream(self.rx,'CF32',[0])
        self.assertEqual(dev.buffer_samples,p.MAX_RX_DMA_SAMPLES)

    def test_protocol_order_and_reactivation_cannot_leak_a_second_buffer(self):
        dev=self.open()
        for options in [(0,'CF32',[0]),(self.rx,'CS8',[0]),(self.rx,'CF32',[0,1]),(self.rx,'CF32',[2])]:
            with self.assertRaises(DriverError):
                dev.setupStream(*options)
        stream=dev.setupStream(self.rx,'CF32',[0])
        with self.assertRaises(DriverError):
            dev.read_packed(1,1000)
        with self.assertRaises(DriverError):
            dev.attach_refill_ring(None)
        with patch.object(self.iio,'iio_device_set_kernel_buffers_count',return_value=-errno.ENOSYS):
            dev.activateStream(stream)
        with self.assertRaises(DriverError):
            dev.setupStream(self.rx,'CF32',[1])
        with self.assertRaises(DriverError):
            dev.activateStream(stream)
        with self.assertRaises(DriverError):
            dev.read_ring(2,1000)
        for count,timeout in [(0,100),(-1,100),(1,-1),(True,10)]:
            with self.assertRaises(DriverError):
                dev.read_packed(count,timeout)
        self.assertIsNone(dev.reader)
        dev.closeStream(stream)
        self.assertEqual(self.iio.streams_closed,1)
        self.assertFalse(self.iio.enabled)

    def test_slow_consumer_never_overwrites_slots_or_blocks_shutdown(self):
        from queue import Empty, Full, Queue
        for ring in (False,True):
            saturated=Event()
            class ObservedQueue(Queue):
                def put(self,*args,**kwargs):
                    try:
                        return super().put(*args,**kwargs)
                    except Full:
                        saturated.set()
                        raise

                def get(self,*args,**kwargs):
                    try:
                        return super().get(*args,**kwargs)
                    except Empty:
                        if ring and kwargs.get('timeout') is not None:
                            saturated.set()
                        raise
            dev=self.open()
            dev.activateStream(None)
            with patch.object(p,'Queue',ObservedQueue), \
                 patch.object(self.iio,'iio_buffer_refill',return_value=6):
                if ring:
                    data=bytearray(dev.buffer_samples*dev.stride*p.RX_RING_SLOTS)
                    dev.attach_refill_ring(SimpleNamespace(buf=memoryview(data)))
                    result,offset=dev.read_ring(1,500000)
                    self.assertEqual(offset,0)
                else:
                    result,_=dev.read_packed(1,500000)
                self.assertEqual(result.ret,1)
                self.assertTrue(saturated.wait(2.))
                if ring:
                    self.assertEqual(dev.refill_statistics()['bytes'],p.RX_RING_SLOTS*6)
                    self.assertEqual(data[:6],self.iio.payload.raw)
                dev.deactivateStream(None)
                self.assertIsNone(dev.reader)
                self.assertIsNone(dev.shared_refills)

    def test_invalid_shared_regions_are_rejected_before_the_reader_starts(self):
        dev=self.open()
        dev.activateStream(None)
        size=dev.buffer_samples*dev.stride*p.RX_RING_SLOTS
        for view in (memoryview(bytearray(size-1)),memoryview(bytes(size)),
                     memoryview(bytearray(2*size))[::2]):
            with self.assertRaises(DriverError):
                dev.attach_refill_ring(SimpleNamespace(buf=view))
            self.assertIsNone(dev.shared_refills)
        mapping=SimpleNamespace(buf=memoryview(bytearray(size)))
        dev.attach_refill_ring(mapping)
        with self.assertRaises(DriverError):
            dev.attach_refill_ring(mapping)
        with self.assertRaises(DriverError):
            dev.read_packed(2,1000)
        self.assertIsNone(dev.reader)
        self.iio.refills=[-errno.EOVERFLOW,6]
        result,offset=dev.read_ring(3,500000)
        self.assertEqual((result.ret,offset),(self.api.SOAPY_SDR_OVERFLOW,None))
        result,offset=dev.read_ring(3,500000)
        self.assertEqual(result.ret,3)
        self.assertEqual(bytes(mapping.buf[offset:offset+6]),self.iio.payload.raw)
        self.assertEqual(dev.refill_statistics()['bytes'],6)

    def test_direct_cf32_scaling_timeouts_and_overrun_leave_the_destination_tail_intact(self):
        for packed,values,dtype,scale in [(True,[-128,127,-1,1],'i1',128),
                                         (False,[-2048,2047,-1,1],'<i2',2048)]:
            with self.subTest(packed=packed):
                raw=np.asarray(values,dtype=dtype).tobytes()
                self.iio.payload=ct.create_string_buffer(raw,len(raw))
                self.iio.stride=len(raw)//2
                self.iio.refills=[-errno.EINTR,-errno.EOVERFLOW,len(raw)]
                dev=self.open(packed=packed)
                dev.activateStream(None)
                dst=np.full(5,7+9j,dtype=np.complex64)
                for code in (self.api.SOAPY_SDR_TIMEOUT,self.api.SOAPY_SDR_OVERFLOW):
                    self.assertEqual(dev.readStream(None,[dst],2,timeoutUs=500000).ret,code)
                    np.testing.assert_array_equal(dst,7+9j)
                self.assertEqual(dev.readStream(None,[dst],4,timeoutUs=500000).ret,2)
                np.testing.assert_array_equal(dst[:2],[complex(*values[:2])/scale,complex(*values[2:])/scale])
                np.testing.assert_array_equal(dst[2:],7+9j)
                dev.closeStream(None)

    def test_clock_change_ends_segment_and_restart_drops_the_unread_tail(self):
        dev=self.open()
        dev.activateStream(None)
        with patch.object(p,'monotonic',side_effect=[0.,.6,.6,1.2,1.2]), \
             patch.object(dev,'getSampleRate',side_effect=[2.5e6,1.25e6]):
            self.assertEqual(dev.read_packed(1,500000)[0].ret,1)
            self.assertEqual(dev.read_packed(2,500000)[0].ret,2)
            with self.assertRaises(DriverError) as error:
                dev.read_packed(1,500000)
            self.assertEqual(error.exception.code,'clock_changed')
        dev.deactivateStream(None)
        self.iio.refills=[6]
        dev.activateStream(None)
        self.assertEqual(bytes(dev.read_packed(1,500000)[1]),self.iio.payload.raw[:2])
        dev.deactivateStream(None)
        self.assertFalse(dev.pending)
        self.assertIsNone(dev.reader)

    def test_cancel_unblocks_slow_refill_then_destroys_the_buffer_once(self):
        dev=self.open()
        entered,release=Event(),Event()
        def refill(_):
            entered.set()
            release.wait(2.)
            return -errno.EINTR
        dev.activateStream(None)
        with patch.object(self.iio,'iio_buffer_refill',side_effect=refill), \
             patch.object(self.iio,'iio_buffer_cancel',side_effect=lambda _:release.set()):
            self.assertEqual(dev.read_packed(1,1000)[0].ret,self.api.SOAPY_SDR_TIMEOUT)
            self.assertTrue(entered.wait(1.))
            dev.deactivateStream(None)
            self.assertTrue(release.is_set())
            self.assertIsNone(dev.reader)
        dev.close()
        self.assertEqual(self.iio.streams_closed,1)
