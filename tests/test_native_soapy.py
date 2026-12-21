"""Inspect the actual native-host contract with a deterministic device double."""

from dataclasses import asdict
import ctypes as ct
from io import BytesIO
import struct
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from signallab_pc.assets import native_soapy
from signallab_pc.assets.driver_host import NativeHost,serve
from signallab_pc.assets.driver_wire import DriverError,VERSION,read_frame,write_frame
from signallab_pc.sdr_device import SdrConfiguration
from test_sdr_adapters import _FakeSoapyDevice


class Device(_FakeSoapyDevice):
    def __init__(self,address):
        super().__init__(address)
        self.rate=2e6
        self.center=433e6
        self.gain=6.
        self.agc=False
        self.bandwidth=1e6
        self.antenna='A'
        self.writes=[]
        self.accepted=None
        self.readings=[(4,10**13),(2,10**13+2000),(-1,None)]

    def getNumChannels(self,direction):return 1
    def listSampleRates(self,direction,channel):return [1e6,2e6]
    def setSampleRate(self,direction,channel,value):self.rate=value
    def setFrequency(self,direction,channel,value):self.center=value
    def writeStream(self,stream,buffers,count,flags,timeoutUs):
        self.writes.append((count,flags,timeoutUs,buffers[0].copy()))
        return SimpleNamespace(ret=count if self.accepted is None else self.accepted)


def fake_api():
    return SimpleNamespace(Device=Device, SOAPY_SDR_RX=1,SOAPY_SDR_TX=0,SOAPY_SDR_TIMEOUT=-1,
                           SOAPY_SDR_OVERFLOW=-4,SOAPY_SDR_HAS_TIME=4,SOAPY_SDR_END_BURST=2,
                           getLibVersion=lambda:'test-only-0.8')


class NativeSoapyTests(TestCase):
    def setUp(self):
        self.api=fake_api()
        self.host=native_soapy.NativeSoapy(self.api)
        self.host.dispatch('soapy_open',{'address':{'driver':'test-only','serial':'fixture'}},b'')
        self.device=self.host.device
        self.config=asdict(SdrConfiguration(433e6,2e6,bandwidth_hz=1e6,gain_db=6.,antenna='A',buffer_samples=3))

    def test_detected_and_network_addresses_use_the_native_kwargs_overload(self):
        self.host.close()
        class Kwargs(dict):
            pass
        opened=[]
        discovered=[]
        class TypedDevice(Device):
            def __init__(self,address):
                if not isinstance(address,Kwargs):
                    raise RuntimeError('SoapySDR::Device::make() no match')
                opened.append(dict(address))
                super().__init__(address)
            @staticmethod
            def enumerate(address):
                discovered.append(dict(address))
                return []
        self.api.KwargsFromString=lambda _:Kwargs()
        self.api.Device=TypedDevice
        self.host.dispatch('soapy_discover',{'driver':'rtlsdr'},b'')
        self.assertEqual(discovered,[{'driver':'rtlsdr'}])
        for address in ({'driver':'rtlsdr','serial':'00000001'},
                        {'driver':'plutosdr','uri':'usb:1.16.5'},
                        {'driver':'plutosdr','uri':'ip:192.168.2.1'}):
            self.host.dispatch('soapy_open',{'address':address},b'')
            self.assertEqual(opened[-1],address)
            self.host.close()

    def test_signed_iq_selection_converts_to_complex_and_rejects_unsupported_format(self):
        self.host.close()
        class IntegerDevice(Device):
            def getStreamFormats(self,*_):return ['CF32','CS16','CS32']
            def getNativeStreamFormat(self,*_):return 'CS16',2048.
            def setupStream(self,direction,fmt,channels):
                self.format=fmt
                return super().setupStream(direction,fmt,channels)
            def readStream(self,stream,buffers,count,timeoutUs):
                codes = [-2048,1024] if self.format=='CS16' else [-2**31,2**30]
                buffers[0][:2] = codes
                return SimpleNamespace(ret=1,flags=0,timeNs=None)
        self.api.Device=IntegerDevice
        for encoding in ('CS16','CS32','CS8'):
            with self.subTest(format=encoding):
                self.host.dispatch('soapy_open',{'address':{'driver':'fixture','signallab_rx_format':encoding}},b'')
                if encoding=='CS8':
                    with self.assertRaisesRegex(DriverError,'no admite CS8'):
                        self.host.method('setupStream',[1,'CF32',[0]])
                else:
                    self.host.method('setupStream',[1,'CF32',[0]])
                    self.host.method('activateStream',['rx'])
                    self.assertEqual(self.host.dispatch('soapy_rx_encoding',{},b''),(encoding,b''))
                    result,payload=self.host.read(2,100_000)
                    self.assertEqual(result['ret'],1)
                    np.testing.assert_array_equal(np.frombuffer(payload,dtype='<c8'),[-1+.5j])
                self.host.close()

    def test_cs12_sign_extension_and_explicit_cf32_use_the_declared_layout(self):
        self.host.close()
        class DeviceWithPackedIQ(Device):
            def getStreamFormats(self,*_):return ['CS12','CF32']
            def getNativeStreamFormat(self,*_):return 'CS12',2048.
            def setupStream(self,direction,fmt,channels):
                self.format=fmt
                return super().setupStream(direction,fmt,channels)
            def readStream(self,stream,buffers,count,timeoutUs):
                if self.format == 'CS12':
                    # (-2048, 2047), (0x5a3, -0x16c), (0, -1)
                    buffers[0][:9] = [0x00,0xf8,0x7f, 0xa3,0x45,0xe9, 0x00,0xf0,0xff]
                else:
                    buffers[0][:3] = [-1+.5j,.25-.75j,0]
                return SimpleNamespace(ret=3,flags=0,timeNs=None)
        self.api.Device=DeviceWithPackedIQ
        for fmt, expected in (('CS12',np.array([-2048+2047j,0x5a3-0x16c*1j,-1j])/2048),
                              ('CF32',[-1+.5j,.25-.75j,0])):
            with self.subTest(fmt=fmt):
                self.host.dispatch('soapy_open',{'address':{'driver':'fixture','signallab_rx_format':fmt}},b'')
                self.host.method('setupStream',[1,'CF32',[0]])
                self.host.method('activateStream',['rx'])
                self.assertEqual(self.host.dispatch('soapy_rx_encoding',{},b'')[0],fmt)
                result,payload=self.host.read(4,100_000)
                self.assertEqual(result['ret'],3)
                np.testing.assert_array_equal(np.frombuffer(payload,dtype='<c8'),expected)
                self.host.close()

    def test_open_reports_module_and_address_failures_separately(self):
        self.host.close()
        for driver,message,expected in (
            ('rtlsdr','SoapySDR::Device::make() no match','módulo «rtlsdr»'),
            ('plutosdr','no device context found','ip:192.168.2.1'),
        ):
            with (self.subTest(driver=driver),
                  patch.object(self.api,'Device',side_effect=RuntimeError(message)),
                  self.assertRaisesRegex(DriverError,expected)):
                self.host.dispatch('soapy_open',{'address':{'driver':driver,'uri':'ip:192.168.2.1'}},b'')
        with self.assertRaisesRegex(ValueError,'Formato I/Q'):
            self.host.dispatch('soapy_open',{'address':{'driver':'fixture','signallab_rx_format':'other'}},b'')

    def test_native_scale_query_supports_the_packaged_output_parameter(self):
        from unittest.mock import Mock

        class SwigDevice:
            this = 1234

            def getNativeStreamFormat(self,direction,channel,fullScale):
                raise AssertionError('The SWIG method must not be called with a Python scalar.')

        pcm=ct.create_string_buffer(b'CS16')

        def query(handle,direction,channel,scale):
            self.assertEqual((handle,direction,channel),(1234,1,2))
            ct.cast(scale,ct.POINTER(ct.c_double))[0]=2048.
            return ct.addressof(pcm)

        library=SimpleNamespace(SoapySDRDevice_getNativeStreamFormat=Mock(side_effect=query),
                                SoapySDR_free=Mock())
        for platform in ('win32','linux'):
            with (self.subTest(platform=platform),
                  patch.object(native_soapy.sys,'platform',platform),
                  patch.object(native_soapy.os,'RTLD_NOLOAD',4,create=True),
                  patch.object(ct,'WinDLL',return_value=SimpleNamespace(GetModuleHandleW=Mock(return_value=456)),create=True),
                  patch.object(ct,'CDLL',return_value=library)):
                self.assertEqual(native_soapy.native_stream_format(SwigDevice(),1,2),('CS16',2048.))
                library.SoapySDR_free.assert_called_with(ct.addressof(pcm))

    def test_native_query_rejects_ambiguous_or_unavailable_full_scale(self):
        read=Mock()
        device=SimpleNamespace(getNativeStreamFormat=read)
        for invalid in (None,('CS16',),('',12),('CS16',True),('CS16','bad')):
            read.return_value=invalid
            with self.subTest(response=invalid), self.assertRaises(DriverError):
                native_soapy.native_stream_format(device,1,0)
        read.side_effect=TypeError('other binding error')
        with self.assertRaisesRegex(TypeError,'other binding'):
            native_soapy.native_stream_format(device,1,0)
        device.this=123
        read.side_effect=TypeError('fullScale')
        kernel=SimpleNamespace(GetModuleHandleW=Mock(return_value=0))
        with (patch.object(native_soapy.sys,'platform','win32'),
              patch.object(ct,'WinDLL',return_value=kernel,create=True),
              self.assertRaisesRegex(DriverError,'escala')):
            native_soapy.native_stream_format(device,1,0)
        library=SimpleNamespace(SoapySDRDevice_getNativeStreamFormat=Mock(return_value=0),SoapySDR_free=Mock())
        with (patch.object(native_soapy.sys,'platform','linux'),
              patch.object(native_soapy.os,'RTLD_NOLOAD',4,create=True),
              patch.object(ct,'CDLL',return_value=library), self.assertRaisesRegex(DriverError,'formato')):
            native_soapy.native_stream_format(device,1,0)
        library.SoapySDR_free.assert_not_called()

    def test_managed_runtime_search_is_local_and_released_on_load_error(self):
        from pathlib import Path
        root=Path(native_soapy.sys.executable).resolve().parent
        key='SIGNALLAB_MANAGED_SDR_RUNTIME'
        with (patch.object(native_soapy,'_managed_windows_dlls',None),
              patch.object(native_soapy.sys,'platform','win32'),
              patch.object(native_soapy.os,'environ',{**native_soapy.os.environ,key:str(root/'another')}),
              patch.object(native_soapy,'import_module',return_value=self.api),
              patch.object(native_soapy.os,'add_dll_directory',create=True) as search,
              patch.object(ct,'WinDLL',create=True) as dll):
            self.assertIs(native_soapy.load_api(),self.api)
            search.assert_not_called()
            native_soapy.os.environ[key]=str(root)
            dll.side_effect=OSError('missing libiio')
            with self.assertRaisesRegex(DriverError,'missing libiio'):
                native_soapy.load_api()
            search.return_value.close.assert_called_once()
            dll.side_effect=None
            self.assertIs(native_soapy.load_api(),self.api)
            dll.assert_called_with(str(root/'Library/bin/libiio.dll'),winmode=0x1100)
            self.assertIs(native_soapy.load_api(),self.api)
            self.assertEqual(search.call_count,2)

    def test_runtime_probe_checks_null_device_without_hardware(self):
        api=self.api
        api.listModules=lambda:['bundle']
        api.loadModule=lambda path:'bad module'
        with self.assertRaisesRegex(DriverError,'bad module'):
            native_soapy.runtime_probe(api)
        api.loadModule=lambda path:''
        api.getLoaderResult=lambda path:dict.fromkeys(('rtlsdr','plutosdr','remote','hackrf'),'')
        api.KwargsFromString=lambda raw:{}
        api.Device=Mock()
        null=api.Device.return_value
        null.getDriverKey.return_value='wrong'
        with self.assertRaisesRegex(DriverError,'clave'):
            native_soapy.runtime_probe(api)
        api.Device.assert_called_once_with({'driver':'null'})
        null.getDriverKey.return_value='null'
        null.getNativeStreamFormat.return_value=('CS16',0.)
        with self.assertRaisesRegex(DriverError,'escala'):
            native_soapy.runtime_probe(api)
        null.getNativeStreamFormat.return_value=('CS16',2048.)
        with patch('signallab_pc.assets.native_pluto._libraries'):
            self.assertEqual(native_soapy.runtime_probe(api)['soapy'],api.getLibVersion())

    def test_invalid_routes_and_receive_controls_are_not_applied(self):
        for channel in (0,1):
            with self.assertRaises(DriverError):
                self.call('setRxGainControlMode',1,channel,'fast_attack')
        self.host.close()
        for address in ({'driver':'rtlsdr','signallab_second_rx':'1'},
                        {'driver':'rtlsdr','signallab_pluto_tx':'1'},
                        {'driver':'plutosdr','uri':'ip:fixture','signallab_second_rx':'1','signallab_rx_format':'CS12'}):
            with self.subTest(address=address),self.assertRaises((DriverError,ValueError)):
                self.host.dispatch('soapy_open',{'address':address},b'')
            self.assertIsNone(self.host.device)
        with patch.object(self.api,'Device',side_effect=RuntimeError('device busy')), self.assertRaisesRegex(RuntimeError,'device busy'):
            self.host.dispatch('soapy_open',{'address':{'driver':'fixture'}},b'')

    def test_partial_rx_checks_timestamp_flags_and_count_before_returning_data(self):
        self.call('setupStream',1,'CF32',[0])
        self.call('activateStream','rx')
        read={'samples':4,'timeout_us':1000}
        self.host.dispatch('soapy_read',read,b'')
        for count,flags,ns in ((1.2,0,None),(np.bool_(True),0,None),(1,False,None),
                               (1,4,None),(1,4,True),(1,4,2**63),(1,4,-2**63-1)):
            with (self.subTest(fields=(count,flags,ns)),
                  patch.object(self.device,'readStream',return_value=SimpleNamespace(ret=count,flags=flags,timeNs=ns)),
                  self.assertRaises(DriverError) as error):
                self.host.dispatch('soapy_read',read,b'')
            self.assertEqual(error.exception.code,'response')
        header,payload=self.host.dispatch('soapy_read',read,b'')
        self.assertEqual(header['ret'],2)
        self.assertEqual(len(payload),16)

    def test_detected_rtl_reports_usb_claim_and_serial_problems_at_open(self):
        self.host.close()
        for detail,code in (('Unable to open RTL-SDR device','usb_access'),
                            ('rtlsdr_get_index_by_serial(00000001) - -3','connection')):
            with self.subTest(detail=detail), patch.object(self.api,'Device',side_effect=RuntimeError(detail)) as opener:
                address={'driver':'RTLSDR','serial':'00000001','tuner':'unavailable','label':'Generic RTL2832U'}
                with self.assertRaises(DriverError) as caught:
                    self.host.dispatch('soapy_open',{'address':address},b'')
                self.assertEqual(caught.exception.code,code)
                self.assertIn('00000001',str(caught.exception))
                opener.assert_called_once_with({'driver':'rtlsdr','serial':'00000001'})

    def test_rtl_loads_numerical_dependencies_in_setup_before_activating_usb(self):
        self.host.close()
        self.host.dispatch('soapy_open',{'address':{'driver':'rtlsdr','serial':'00000001'}},b'')
        with patch('signallab_pc.assets.native_soapy.import_module',return_value=np) as imported:
            self.call('setupStream',1,'CF32',[0])
            imported.assert_called_once_with('numpy')
            self.assertFalse(self.host.active)
            self.call('activateStream','rx')
            self.host.read(4,100_000)
            imported.assert_called_once_with('numpy')

    def tearDown(self):
        self.host.close()

    def test_installer_probe_verifies_loaded_modules_and_tezuka_bindings(self):
        api=self.api
        modules={'rtl.dll':{'rtlsdr':''},'hackrf.dll':{'hackrf':''},'pluto.dll':{'plutosdr':''},'remote.dll':{'remote':''}}
        api.listModules=lambda: list(modules)
        api.loadModule=lambda path:''
        api.getLoaderResult=modules.__getitem__
        with patch('signallab_pc.assets.native_pluto._libraries') as iio:
            probe,binary=self.host.dispatch('soapy_runtime_probe',{},b'')
            self.assertEqual(probe['drivers'],['hackrf','plutosdr','remote','rtlsdr'])
            self.assertTrue(probe['pluto_iio_rx'])
            self.assertEqual((probe['buffer_bytes'],binary),(32768,b''))
            iio.assert_called_once()
        modules['pluto.dll']['plutosdr']='missing dependency'
        with self.assertRaisesRegex(DriverError,'plutosdr'):
            self.host.dispatch('soapy_runtime_probe',{},b'')

    def call(self,name,*args):
        return self.host.dispatch('soapy_call',{'method':name,'arguments':list(args)},b'')[0]

    def arm(self,**kwargs):
        settings=dict(configuration=self.config,samples=4,maximum_seconds=.5,confirmed=True)
        settings.update(kwargs)
        return self.host.dispatch('soapy_tx_arm',settings,b'')

    def native_write(self,values,flags=0,timeout=1000,count=None):
        data=np.asarray(values,dtype='<c8').tobytes()
        return self.host.dispatch('soapy_tx_write',{'samples':len(values) if count is None else count,
              'flags':flags,'timeout_us':timeout},data)[0]['ret']

    def prepare_tx(self):
        self.arm()
        for method,value in native_soapy._TX_SETTINGS.items():
            self.call(method,0,0,self.config[value])
        self.assertEqual(self.call('setupStream',0,'CF32',[0]),'tx')

    def test_inventory_errors_and_lazy_driver_loading(self):
        native=native_soapy.NativeSoapy()
        with patch.object(native_soapy,'import_module',return_value=self.api) as load:
            self.assertIs(native.api,self.api)
            self.assertIs(native.api,self.api)
            load.assert_called_once_with('SoapySDR')
        for exception,code in ((ModuleNotFoundError(name='SoapySDR'),'missing_driver'),
             (ModuleNotFoundError(name='driver_dependency'),'incompatible_driver'),
             (ImportError('bad binding'),'incompatible_driver'),(OSError('missing DLL'),'incompatible_driver')):
            with self.subTest(exception=exception),patch.object(native_soapy,'import_module',side_effect=exception):
                with self.assertRaises(DriverError) as result:native_soapy.load_api()
                self.assertEqual(result.exception.code,code)
        with patch.object(native_soapy,'import_module',return_value=SimpleNamespace(Device=Device)):
            with self.assertRaisesRegex(DriverError,'interfaz'):native_soapy.load_api()
        info,binary=self.host.dispatch('soapy_info',{},b'')
        self.assertEqual(info['version'],'test-only-0.8');self.assertEqual(info['end_burst'],2)
        self.assertEqual(info['constants']['SOAPY_SDR_RX'],1);self.assertEqual(binary,b'')
        found,_=self.host.dispatch('soapy_discover',{'driver':'fixture_driver'},b'')
        self.assertEqual(found[0]['driver'],'fixture_driver')
        implicit,_=self.host.dispatch('soapy_discover',{'driver':None},b'')
        self.assertTrue(implicit)
        for driver in (3,'bad-driver','é','', 'x'*33):
            with self.subTest(driver=driver),self.assertRaises(ValueError):
                self.host.dispatch('soapy_discover',{'driver':driver},b'')
        with patch.object(Device,'enumerate',return_value=({'driver':'test'} for _ in range(4097))):
            with self.assertRaisesRegex(DriverError,'4096'):
                self.host.dispatch('soapy_discover',{'driver':None},b'')
        with self.assertRaisesRegex(DriverError,'abierto'):
            self.host.dispatch('soapy_open',{'address':{'driver':'test'}},b'')
        self.host.dispatch('soapy_close',{},b'')
        for address in ({},[],{'': 'x'},{'driver':'bad\x00name'},{'a\x00b':'x'},
                        {'a':3},{'a':'x'*2049},{str(i):'x' for i in range(65)}):
            with self.subTest(address=address),self.assertRaises(ValueError):
                self.host.dispatch('soapy_open',{'address':address},b'')
        with self.assertRaisesRegex(DriverError,'cerrado'):
            self.call('getNumChannels',1)
        self.host.dispatch('soapy_close',{},b'')

    def test_rx_settings_queries_and_stream_readback(self):
        self.assertTrue(self.call('hasHardwareTime'))
        self.assertEqual(self.call('getNumChannels',1),1)
        self.assertEqual(self.call('getSampleRateRange',1,0),[[1e6,4e6,0.]])
        self.assertEqual(self.call('getGainRange',1,0),[-30.,80.,0.])
        self.assertEqual(self.call('listSampleRates',1,0),[1e6,2e6])
        self.assertEqual(self.call('listBandwidths',1,0),[0.,1e6])
        self.assertEqual(self.call('listAntennas',1,0),['A','B'])
        self.assertEqual(self.call('getStreamFormats',1,0),['CF32'])
        self.assertTrue(self.call('hasGainMode',1,0))
        for method,value in (('setSampleRate',2e6),('setFrequency',433e6),
                             ('setBandwidth',1e6),('setGainMode',False),('setGain',3.),('setAntenna','B')):
            self.assertIsNone(self.call(method,1,0,value))
            self.assertEqual(self.call('get'+method[3:],1,0),value)
        for method,args in (('setGainMode',(1,0,0)),('setAntenna',(1,0,'')),
                ('setGain',(1,0,float('inf'))),('setGain',(1,0,10**1000)),
                ('setGain',(True,0,3)),('getGain',(1,True)),('getGain',(1,1))):
            with self.subTest(method=method,args=args),self.assertRaises(ValueError):
                self.call(method,*args)
        for args in ((0,'CF32',[0]),(2,'CF32',[0]),(1,'CS16',[0]),(1,'CF32',[1]),(1,'CF32',[])):
            with self.subTest(args=args),self.assertRaises(DriverError):
                self.call('setupStream',*args)
        with self.assertRaises(DriverError):self.call('setGain',0,0,6.)
        self.assertEqual(self.call('setupStream',1,'CF32',[0]),'rx')
        self.assertEqual(self.call('getStreamMTU','rx'),1024)
        with self.assertRaises(DriverError):self.call('setGain',1,0,4.)
        with self.assertRaises(DriverError):self.call('setupStream',1,'CF32',[0])
        with self.assertRaises(ValueError):
            self.host.dispatch('soapy_read',{'samples':4,'timeout_us':1000},b'')
        self.assertEqual(self.call('activateStream','rx'),0)
        with self.assertRaises(DriverError):self.call('activateStream','rx')
        header,payload=self.host.dispatch('soapy_read',{'samples':4,'timeout_us':1000},b'')
        self.assertEqual(header,{'ret':4,'flags':4,'timeNs':10**13})
        np.testing.assert_array_equal(np.frombuffer(payload,dtype='<c8'),[1+.25j]*4)
        previous=self.host.buffer
        header,payload=self.host.dispatch('soapy_read',{'samples':4,'timeout_us':1000},b'')
        self.assertIs(self.host.buffer,previous)
        self.assertEqual(header['ret'],2)
        self.assertEqual(len(payload),16)
        header,payload=self.host.dispatch('soapy_read',{'samples':2,'timeout_us':1000},b'')
        self.assertEqual(header['ret'],-1);self.assertEqual(payload,b'')
        self.assertIsNot(self.host.buffer,previous)
        with self.assertRaisesRegex(DriverError,'Método'):
            self.call('writeRegister',1,2)
        with self.assertRaisesRegex(DriverError,'Método'):
            self.call('deactivateStream','tx')
        with self.assertRaisesRegex(DriverError,'RX no admite'):
            self.host.dispatch('soapy_read',{'samples':2,'timeout_us':1000},b'x')
        with self.assertRaisesRegex(DriverError,'perfil RX'):
            self.host.dispatch('soapy_unknown',{},b'')
        self.call('deactivateStream','rx')
        self.call('closeStream','rx')
        self.assertEqual(self.device.actions[-2:],['deactivate','close'])

    def test_rx_malformed_samples_activation_failure_and_poisoned_close(self):
        self.call('setupStream',1,'CF32',[0])
        with patch.object(self.device,'activateStream',return_value=-3):
            self.assertEqual(self.call('activateStream','rx'),-3)
        self.assertFalse(self.host.active)
        with self.assertRaises(ValueError):
            self.host.dispatch('soapy_read',{'samples':2,'timeout_us':1000},b'')
        self.call('closeStream','rx')
        self.assertEqual(self.device.actions[-2:],['deactivate','close'])
        self.call('setupStream',1,'CF32',[0]);self.call('activateStream','rx')
        for samples,timeout in ((0,1000),(native_soapy.MAX_SAMPLES+1,1000),(True,1000),(2,0),(2,5000001)):
            with self.subTest(samples=samples,timeout=timeout),self.assertRaises(ValueError):
                self.host.dispatch('soapy_read',{'samples':samples,'timeout_us':timeout},b'')
        result=SimpleNamespace(ret=3,flags=0,timeNs=None)
        with patch.object(self.device,'readStream',return_value=result):
            with self.assertRaisesRegex(DriverError,'más muestras'):
                self.host.dispatch('soapy_read',{'samples':2,'timeout_us':1000},b'')
        result.ret=2
        with patch.object(self.device,'readStream',return_value=result):
            with self.assertRaisesRegex(DriverError,'finitas'):
                self.host.dispatch('soapy_read',{'samples':2,'timeout_us':1000},b'')
        result.ret=True
        with patch.object(self.device,'readStream',return_value=result):
            with self.assertRaisesRegex(DriverError,'entero'):
                self.host.dispatch('soapy_read',{'samples':2,'timeout_us':1000},b'')
        with patch.object(self.device,'deactivateStream',return_value=-6):
            with self.assertRaisesRegex(DriverError,'detener'):
                self.call('closeStream','rx')
        self.assertEqual(self.device.actions[-1],'close')
        self.assertIsNone(self.host.device)
        self.assertTrue(self.host.poisoned)
        with self.assertRaisesRegex(DriverError,'reiniciá'):
            self.host.dispatch('soapy_open',{'address':{'driver':'test'}},b'')

    def test_tx_denies_unconfirmed_and_malformed_authorizations(self):
        with self.assertRaisesRegex(DriverError,'autorización'):
            self.arm(confirmed=False)
        with self.assertRaises(ValueError):self.arm(configuration={})
        for field,value in (('channel',True),('channel',1),('format','CS16'),
            ('buffer_samples',0),('agc',True),('gain_db',None),('sample_rate_hz',0.),
            ('sample_rate_hz',10**1000),('center_hz',None),('bandwidth_hz',-2.),('antenna','')):
            with self.subTest(field=field,value=value),self.assertRaises(DriverError):
                self.arm(configuration=dict(self.config,**{field:value}))
        for kwargs in ({'samples':0},{'samples':1000001},{'maximum_seconds':2.},{'maximum_seconds':1e-10}):
            with self.subTest(kwargs=kwargs),self.assertRaises(DriverError):self.arm(**kwargs)
        delattr(self.api,'SOAPY_SDR_END_BURST')
        info,_=self.host.dispatch('soapy_info',{},b'')
        self.assertIsNone(info['end_burst'])
        with self.assertRaisesRegex(DriverError,'canal TX'):self.arm()
        self.api.SOAPY_SDR_END_BURST=2
        self.arm()
        with self.assertRaises(DriverError):self.arm()
        with self.assertRaises(DriverError):self.call('setGain',0,0,7.)
        with self.assertRaises(DriverError):self.call('setGain',1,0,6.)
        with self.assertRaises(DriverError):self.call('setupStream',1,'CF32',[0])
        self.host.dispatch('soapy_tx_disarm',{},b'')
        self.assertIsNone(self.host.tx)
        self.assertEqual(self.device.actions,[])

    def test_tx_readbacks_all_enforced_before_activation(self):
        cases=(('getSampleRate',1e6),('getFrequency',455e6),('getGainMode',True),
               ('getGain',6.1),('getGain',float('nan')),('getBandwidth',2e6),
               ('getBandwidth',0.),('getAntenna','B'))
        for method,value in cases:
            with self.subTest(method=method,value=value):
                self.prepare_tx()
                with patch.object(self.device,method,return_value=value):
                    with self.assertRaises(DriverError) as rejected:self.call('activateStream','tx')
                    self.assertEqual(rejected.exception.code,'configuration')
                self.assertNotIn('activate',self.device.actions)
                self.host.dispatch('soapy_tx_disarm',{},b'')
                self.assertIsNone(self.host.stream)
        self.assertFalse(self.device.writes)

    def test_failed_stop_blocks_further_io_even_if_the_driver_requires_a_retry(self):
        for direction,token in ((0,'tx'),(1,'rx')):
            if token=='tx':
                self.prepare_tx()
            else:
                self.call('setupStream',direction,'CF32',[0])
            self.call('activateStream',token)
            with patch.object(self.device,'deactivateStream',side_effect=[-1,RuntimeError('lost'),0]) as stop:
                self.assertEqual(self.call('deactivateStream',token),-1)
                self.assertFalse(self.host.active)
                with self.assertRaises(RuntimeError):
                    self.call('deactivateStream',token)
                with self.assertRaises(DriverError):
                    self.call('activateStream',token)
                if token=='tx':
                    with self.assertRaises(DriverError):
                        self.native_write([.1])
                    self.assertFalse(self.device.writes)
                else:
                    with self.assertRaises(ValueError):
                        self.host.read(2,1000)
                self.call('closeStream',token)
                self.assertEqual(stop.call_count,3)
            if token=='tx':
                self.host.dispatch('soapy_tx_disarm',{},b'')

    def test_tx_rejects_receive_only_agc_and_does_not_require_optional_bandwidth(self):
        with self.assertRaisesRegex(ValueError,'explícita'):
            self.arm(configuration=dict(self.config,agc_mode='fast_attack'))
        self.arm(configuration=dict(self.config,bandwidth_hz=None,antenna=None))
        self.call('setupStream',0,'CF32',[0])
        with patch.object(self.device,'getBandwidth',side_effect=AssertionError('unexpected query')):
            self.call('activateStream','tx')
        with patch.object(self.device,'writeStream',return_value=SimpleNamespace(ret=np.bool_(True))), \
             self.assertRaisesRegex(DriverError,'no entero'):
            self.native_write([.25])
        self.assertEqual(self.host.tx['sent'],0)
        self.host.close()

    def test_optional_direct_pluto_falls_back_and_checks_the_native_full_scale(self):
        self.host.close()
        address={'driver':'plutosdr','uri':'ip:radio.invalid','signallab_rx_format':'CS16',
                 'signallab_pluto_iio':'1'}
        with patch('signallab_pc.assets.native_pluto._libraries',side_effect=DriverError('missing_driver','IIO')):
            self.host.dispatch('soapy_open',{'address':address},b'')
        self.assertIsInstance(self.host.device,Device)
        with patch.object(self.host.device,'getStreamFormats',return_value=['CS16']), \
             patch.object(self.host.device,'getNativeStreamFormat',return_value=('CS16',0.),create=True), \
             self.assertRaisesRegex(DriverError,'escala'):
            self.call('setupStream',1,'CF32',[0])
        self.assertIsNone(self.host.stream)
        self.host.close()

    def test_tx_scoped_write_flags_limits_deadline_and_replay_denied(self):
        self.prepare_tx()
        with self.assertRaises(DriverError):self.native_write([.5])
        self.assertEqual(self.call('activateStream','tx'),0)
        with self.assertRaises(DriverError):self.call('activateStream','tx')
        for values,flags,timeout,count in (([.2],2,1000,None),([.2,.3],0,1000,3),
                ([.2]*4,0,1000,None),([.2],0,100001,None),([.2],0,0,None),
                ([2.],0,1000,None),([complex(float('nan'),0)],0,1000,None)):
            with self.subTest(values=values,flags=flags,timeout=timeout,count=count),self.assertRaises(DriverError):
                self.native_write(values,flags,timeout,count)
        self.assertFalse(self.device.writes)
        with patch.object(native_soapy,'monotonic',return_value=self.host.tx['started']+1):
            with self.assertRaisesRegex(DriverError,'plazo'):
                self.native_write([.2])
        self.device.accepted=4
        with self.assertRaisesRegex(DriverError,'más muestras'):
            self.native_write([.2])
        self.device.accepted=-1
        self.assertEqual(self.native_write([.2]),-1)
        self.assertEqual(self.host.tx['sent'],0)
        self.device.accepted=1
        self.assertEqual(self.native_write([.2,.3,.4]),1)
        self.device.accepted=None
        self.assertEqual(self.native_write([.3,.4]),2)
        with self.assertRaises(DriverError):self.native_write([.5])
        self.assertEqual(self.native_write([.5],flags=2),1)
        self.assertTrue(self.host.tx['ended'])
        with self.assertRaises(DriverError):self.native_write([.5],flags=2)
        self.call('deactivateStream','tx')
        with self.assertRaisesRegex(DriverError,'usada'):self.call('activateStream','tx')
        self.call('closeStream','tx')
        with self.assertRaises(DriverError):self.call('setupStream',0,'CF32',[0])
        self.host.dispatch('soapy_tx_disarm',{},b'')
        self.assertIsNone(self.host.tx)
        self.assertEqual(self.device.actions[-2:],['deactivate','close'])


class DriverWireHostTests(TestCase):
    def test_wire_rejects_duplicates_nonfinite_and_malformed_documents(self):
        for payload in (b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":1e999}',b'[]',
                        b'['*2000+b'0'+b']'*2000):
            with self.subTest(payload=payload[:50]),self.assertRaises(ValueError):
                read_frame(BytesIO(struct.pack('!II',len(payload),0)+payload))
        with self.assertRaises(ValueError):
            write_frame(BytesIO(),{'x':float('nan')})
        with self.assertRaises(ValueError):
            write_frame(BytesIO(),{'x':'a'*300000})

    def test_host_serves_valid_sequences_closes_on_replayed_sequence(self):
        source=BytesIO()
        operations=(('hello',{}),('soapy_open',{'address':{'driver':'fixture'}}),
                    ('soapy_call',{'method':'setupStream','arguments':[1,'CF32',[0]]}),
                    ('soapy_call',{'method':'activateStream','arguments':['rx']}),
                    ('soapy_read',{'samples':4,'timeout_us':1000}),
                    ('soapy_read',{'samples':0,'timeout_us':1000}))
        for sequence,(operation,args) in enumerate(operations,1):
            write_frame(source,dict(version=VERSION,sequence=sequence,operation=operation,arguments=args))
        # The repeated sequence must not reach the native device.
        write_frame(source,dict(version=VERSION,sequence=6,operation='soapy_close',arguments={}))
        source.seek(0);output=BytesIO();host=NativeHost(soapy_api=fake_api())
        with self.assertRaisesRegex(ValueError,'Mensaje'):
            serve(source,output,host)
        self.assertIsNone(host.soapy.device)
        output.seek(0)
        receipts=[read_frame(output) for _ in operations]
        self.assertTrue(all(frame['ok'] for frame,_ in receipts[:-1]))
        self.assertEqual(receipts[-1][0]['code'],'configuration')
        self.assertEqual(len(receipts[-2][1]),32)
