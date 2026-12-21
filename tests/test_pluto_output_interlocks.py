"""Control-plane and buffer checks against a memory-only DAC, never a physical device."""
import ctypes as ct
import errno
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from signallab_pc.assets import native_pluto as p
from signallab_pc.assets.driver_wire import DriverError
from test_native_pluto import IioFixture
from test_native_soapy import fake_api


class OutputInterlocks(TestCase):
    def setUp(self):
        self.api=fake_api()
        self.tx=self.api.SOAPY_SDR_TX
        fake=self.io=IioFixture()
        self.loader=self.enterContext(patch.object(p,'_libraries',return_value=(fake,fake)))
        fake.debug[p.PlutoTxSwitch.INPUT]=1
        fake.iio_context_find_device=lambda ctx,name:{b'ad9361-phy':2,b'cf-ad9361-dds-core-lpc':11}.get(name)
        fake.channels.update({(2,b'altvoltage1'):12,(2,b'voltage1'):13,
                              **{(11,f'voltage{i}'.encode()):14+i for i in range(4)}})
        fake.iio_device_get_channel=lambda device,index:14+index
        fake.attributes.update({b'powerdown':'1',b'frequency':'433000000',b'hardwaregain':'-83 dB',
                                b'rf_port_select':'A',b'rf_port_select_available':'A B',
                                b'rf_bandwidth':'1000000',b'sampling_frequency':'2000000'})
        fake.stride=4
        fake.payload=ct.create_string_buffer(512)
        def read_reg(dev,register,out):
            self.assertEqual(register,p.PlutoTxSwitch.REGISTER)
            ct.cast(out,ct.POINTER(ct.c_uint32))[0]=fake.reg
            return 0
        def write_reg(dev,register,value):
            self.assertEqual(register,p.PlutoTxSwitch.REGISTER)
            fake.reg=value
            return 0
        fake.iio_device_reg_read=read_reg
        fake.iio_device_reg_write=write_reg
        fake.iio_buffer_first=lambda buffer,lane:ct.addressof(fake.payload)+(lane%2)*2
        fake.iio_buffer_push_partial=Mock(return_value=4)

    def probe(self):
        dev=p.PlutoIioTx.probe('usb:1.2.3',self.api)
        if dev is not None:
            self.addCleanup(dev.close)
        return dev

    def test_non_pluto_or_unavailable_driver_never_claims_a_device(self):
        self.assertIsNone(p.PlutoIioTx.probe('local:',self.api))
        self.loader.assert_not_called()
        with patch.object(p,'_libraries',side_effect=DriverError('missing_driver','missing')):
            self.assertIsNone(self.probe())
        with patch.object(self.io,'iio_create_context_from_uri',return_value=0):
            self.assertIsNone(self.probe())
        for version,model in [(b'unrecognized',b'PlutoSky'),(b'tezuka',b'generic')]:
            self.io.firmware,self.io.model=version,model
            self.assertIsNone(self.probe())
        self.io.model=b'Fishball'
        with patch.object(self.io,'iio_context_find_device',return_value=None),self.assertRaisesRegex(DriverError,'DAC'):
            self.probe()
        self.assertEqual(self.io.destroyed,[1,1,1])
        self.io.iio_buffer_push_partial.assert_not_called()

    def test_dual_mode_needs_both_lanes_and_uses_channel_specific_controls(self):
        self.io.debug[p.RX_MODE]=1
        del self.io.channels[11,b'voltage3']
        dev=self.probe()
        self.assertEqual(dev.getNumChannels(self.tx),1)
        self.assertFalse(dev.getNumChannels(self.api.SOAPY_SDR_RX))
        self.assertFalse(dev.hasHardwareTime())
        self.assertFalse(dev.hasGainMode())
        self.assertEqual(dev.getStreamFormats(),['CF32'])
        self.assertEqual(dev.listAntennas(self.tx,0),['A','B'])
        for r,expected in [(dev.getSampleRateRange()[0],(520834,61440000)),
                           (dev.getFrequencyRange()[0],(47500000,6e9)),
                           (dev.getBandwidthRange()[0],(200000,56e6)),(dev.getGainRange(),(0.,89.))]:
            self.assertEqual((r.minimum(),r.maximum()),expected)
        dev.setAntenna(self.tx,0,'B')
        dev.setGain(self.tx,0,9.)
        dev.setFrequency(self.tx,0,100e6)
        dev.setBandwidth(self.tx,0,2e6)
        self.assertEqual(dev.getAntenna(self.tx,0),'B')
        self.assertEqual(dev.getGain(self.tx,0),9.)
        self.assertEqual(dev.getFrequency(),100e6)
        self.assertEqual(dev.getBandwidth(self.tx,0),2e6)
        with patch.object(self.io,'ad9361_set_bb_rate',return_value=0) as rate:
            dev.setSampleRate(self.tx,0,2e6)
            rate.assert_not_called()
            dev.setSampleRate(self.tx,0,3e6)
            self.assertEqual(dev.getSampleRate(),3e6)
        with self.assertRaises(DriverError):
            dev.prepare_burst(1,4)
        self.io.iio_buffer_push_partial.assert_not_called()

    def test_changed_mode_or_port_invalidates_authorization(self):
        dev=self.probe()
        with self.assertRaises(DriverError):
            dev.activateStream(None)
        dev.prepare_burst(1,8)
        self.assertEqual(dev.getStreamMTU(None),8)
        with self.assertRaises(DriverError):
            dev.prepare_burst(1,8)
        with self.assertRaises(DriverError):
            dev.setupStream(self.tx,'CF32',[0])
        with self.assertRaises(DriverError):
            dev.switch.select(0)
        self.io.debug[p.RX_MODE]=1
        with self.assertRaisesRegex(DriverError,'modo'):
            dev.setupStream(self.tx,'CF32',[1])
        with self.assertRaisesRegex(DriverError,'modo'):
            dev.activateStream(None)
        with self.assertRaisesRegex(DriverError,'1R1T'):
            dev.switch.verify(1)
        self.io.debug[p.RX_MODE]=0
        self.io.reg=0x45
        with self.assertRaisesRegex(DriverError,'autorización'):
            dev.activateStream(None)
        self.assertFalse(self.io.enabled)
        self.io.iio_buffer_push_partial.assert_not_called()

    def test_failed_switch_and_unconfirmed_oscillator_do_not_leave_an_armed_stream(self):
        dev=self.probe()
        self.io.attributes[b'powerdown']='0'
        with patch.object(self.io,'iio_channel_attr_write',return_value=1), \
             self.assertRaisesRegex(DriverError,'oscilador'):
            dev.prepare_burst(1,16)
        self.assertFalse(dev.armed)
        with patch.object(self.io,'iio_device_reg_write',return_value=0), \
             self.assertRaisesRegex(DriverError,'salida física'):
            dev.prepare_burst(1,16)
        self.assertFalse(dev.armed)
        self.assertIsNone(dev.selected)
        self.assertEqual(self.io.debug[p.PlutoTxSwitch.INPUT],1)
        self.assertEqual(self.io.attributes[b'powerdown'],'1')
        self.io.iio_buffer_push_partial.assert_not_called()

    def test_failed_dma_activation_always_releases_lanes_on_close(self):
        for attr,value,reason in [('stride',2,'intercalado'),('dma_buffer',0,'no cíclico'),
                                  ('iio_buffer_first',lambda *_:0,'orden')]:
            with self.subTest(attr=attr),patch.object(self.io,attr,value):
                dev=self.probe()
                dev.prepare_burst(0,16)
                stream=dev.setupStream(self.tx,'CF32',[0])
                with self.assertRaisesRegex(DriverError,reason):
                    dev.activateStream(stream)
                dev.closeStream(stream)
                self.assertFalse(self.io.enabled)
                self.assertIsNone(dev.buffer)
                self.assertEqual(self.io.attributes[b'powerdown'],'1')
                dev.close()
        self.io.iio_buffer_push_partial.assert_not_called()

    def test_missing_buffer_partial_and_disconnected_writes_are_not_acknowledged(self):
        self.io.debug[p.RX_MODE]=1
        dev=self.probe()
        def submit():
            return dev.writeStream(None,[np.zeros(2,dtype='complex64')],2,flags=0,timeoutUs=4000)
        with self.assertRaises(DriverError):
            submit()
        dev.prepare_burst(1,16)
        stream=dev.setupStream(self.tx,'CF32',[1])
        dev.activateStream(stream)
        with self.assertRaises(DriverError):
            dev.activateStream(stream)
        with patch.object(self.io,'iio_buffer_start',return_value=0),self.assertRaisesRegex(DriverError,'disponible'):
            submit()
        self.io.iio_buffer_push_partial.assert_not_called()
        with self.assertRaisesRegex(DriverError,'completo'):
            submit()
        self.io.iio_buffer_push_partial.return_value=-errno.ENODEV
        with self.assertRaises(DriverError) as failure:
            submit()
        self.assertEqual(failure.exception.code,'disconnected')
        dev.close()
        self.assertFalse(dev.armed)
        self.assertFalse(self.io.enabled)
        self.assertEqual(self.io.streams_closed,1)

    def test_shutdown_failure_revokes_authorization_and_retries_only_cleanup(self):
        dev=self.probe()
        dev.prepare_burst(1,16)
        stream=dev.setupStream(self.tx,'CF32',[1])
        dev.activateStream(stream)
        with patch.object(self.io,'iio_channel_attr_write',return_value=-errno.EIO), \
             self.assertRaises(DriverError):
            dev.deactivateStream(stream)
        self.assertFalse(dev.armed)
        self.assertFalse(self.io.enabled)
        self.assertIsNone(dev.buffer)
        with self.assertRaises(DriverError):
            dev.prepare_burst(0,8)
        with self.assertRaises(DriverError):
            dev.activateStream(stream)
        dev.close()
        self.assertEqual(self.io.streams_closed,1)
        self.assertEqual(self.io.attributes[b'powerdown'],'1')
        self.assertEqual(self.io.reg,0x45)
        self.assertEqual(self.io.destroyed,[1])

    def test_restore_failure_preserves_the_original_route_for_a_retry(self):
        dev=self.probe()
        with patch.object(self.io,'iio_device_reg_write',return_value=-errno.EIO), \
             self.assertRaises(DriverError) as failure:
            dev.prepare_burst(1,8)
        self.assertIn('Aplicar salida TX',str(failure.exception))
        self.assertTrue(failure.exception.__notes__)
        self.assertFalse(dev.armed)
        self.assertIsNotNone(dev.switch.original)
        dev.close()
        self.assertIsNone(dev.switch.original)
        self.assertEqual(self.io.reg,0x45)
        self.io.iio_buffer_push_partial.assert_not_called()

    def test_library_binding_requires_partial_write_and_readback_before_use(self):
        lib=Mock(spec=ct.CDLL)
        lib.iio_buffer_first=Mock()
        lib.iio_buffer_push_partial=Mock()
        lib.iio_create_context_from_uri=Mock(return_value=None)
        with patch.object(p,'_libraries',return_value=(lib,self.io)):
            self.assertIsNone(self.probe())
        self.assertEqual(lib.iio_buffer_first.restype,ct.c_void_p)
        self.assertEqual(lib.iio_buffer_push_partial.restype,ct.c_ssize_t)
        self.assertEqual(len(lib.iio_buffer_push_partial.argtypes),2)
        dev=self.probe()
        with patch.object(dev,'_write',wraps=dev._write) as write:
            dev.setSampleRate(self.tx,0,3e6)
            write.assert_not_called()
        self.assertEqual(dev.getSampleRate(),3e6)
