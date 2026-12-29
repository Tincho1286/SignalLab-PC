"""External driver protocol, process isolation and read-only instrument capture."""

from functools import partial
from io import BytesIO
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from threading import Event, Timer, Thread
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc.assets.driver_wire import DriverError, read_frame, write_frame
from signallab_pc.driver_runtime import DriverClient
from signallab_pc.execution import ExecutionContext
from signallab_pc.instrument_application import ScopeRequest, read_scope
from signallab_pc.instrument_isolation import discover_isolated_visa, open_isolated_visa
from signallab_pc.instrument_scpi import InstrumentError
from signallab_pc.jobs import OperationCancelled
from test_instrument_visa import USB, TCP, SERIAL


ROOT=Path(__file__).resolve().parents[1]


class DriverRuntimeTests(TestCase):
    def test_transport_timeout_is_reported_immediately_and_retires_the_driver(self):
        with DriverClient(sys.executable) as client:
            with patch('signallab_pc.driver_runtime.read_frame',
                       side_effect=TimeoutError('Lectura de transporte vencida')):
                with self.assertRaisesRegex(DriverError, 'Lectura de transporte vencida') as failure:
                    client.call('hello')
            self.assertEqual(failure.exception.code, 'timeout')
            self.assertTrue(client.closed)
            self.assertFalse(client.thread.is_alive())
            with self.assertRaises(DriverError) as disconnected:
                client.call('hello')
            self.assertEqual(disconnected.exception.code, 'disconnected')

    def test_failed_shutdown_still_releases_the_transport_once(self):
        with DriverClient(sys.executable) as client:
            with patch.object(client, 'call', side_effect=OSError('Canal cerrado')):
                client.close()
            client._stop()
            self.assertTrue(client.closed)
            self.assertIsNotNone(client.process.poll())
            self.assertTrue(client.process.stdin.closed and client.process.stdout.closed)

    def test_frozen_sdr_runtime_is_discovered_next_to_the_application(self):
        from signallab_pc.driver_runtime import managed_sdr_root, sdr_runtime_environment, sdr_runtime_python

        for platform, executable in (('win32','python.exe'),('linux','bin/python3.13')):
            with self.subTest(platform=platform), TemporaryDirectory(prefix='SignalLab installed ') as directory:
                installed = Path(directory).resolve()
                root = installed/'sdr-runtime'
                app = installed/'SignalLab-PC'
                system = installed/'Windows'
                with (patch.object(sys,'platform',platform), patch.object(sys,'frozen',True,create=True),
                      patch.object(sys,'executable',str(app)), patch.object(os,'environ',{**os.environ,'SystemRoot':str(system)})):
                    interpreter = root/executable
                    self.assertEqual(sdr_runtime_python(root),interpreter)
                    self.assertIsNone(managed_sdr_root())
                    interpreter.parent.mkdir(parents=True)
                    interpreter.touch()
                    self.assertEqual(managed_sdr_root(),root)
                    env = sdr_runtime_environment(root)
                self.assertEqual(env['SIGNALLAB_MANAGED_SDR_RUNTIME'],str(root))
                if platform=='win32':
                    self.assertEqual(env['SOAPY_SDR_ROOT'],str(root/'Library'))
                    self.assertEqual(env['PATH'].split(os.pathsep),list(map(str,(root/'Library/bin',system/'System32',system))))
                else:
                    self.assertEqual(env['SOAPY_SDR_ROOT'],str(root))
                    self.assertEqual(env['CONDA_PREFIX'],str(root))

    def test_driver_process_inherits_only_the_selected_managed_runtime(self):
        with TemporaryDirectory(prefix='SignalLab installed ') as directory:
            root = Path(directory).resolve()
            script = self.script(root, '''
import os
from signallab_pc.assets.driver_wire import VERSION,read_frame,write_frame
while True:
    request,binary=read_frame(sys.stdin.buffer)
    operation=request['operation']
    if operation=='hello':
        result={'version':VERSION,'python':sys.version.split()[0]}
    elif operation=='inspect':
        result={'cwd':os.getcwd(),'managed_root':os.environ.get('SIGNALLAB_MANAGED_SDR_RUNTIME'),
                'plugin_path':os.environ.get('SOAPY_SDR_PLUGIN_PATH')}
    else:
        result=None
    write_frame(sys.stdout.buffer,dict(version=VERSION,sequence=request['sequence'],ok=True,result=result))
    if operation=='shutdown':break
''')
            executable = Path(sys.executable)
            from signallab_pc.driver_runtime import sdr_runtime_python
            for bundled, candidate in ((False,sdr_runtime_python(root)),(True,executable)):
                with self.subTest(bundled=bundled), patch.object(os,'environ',{**os.environ,
                    'SIGNALLAB_MANAGED_SDR_RUNTIME':'','SOAPY_SDR_PLUGIN_PATH':'external-plugins',
                }), patch('signallab_pc.driver_runtime.managed_sdr_root',return_value=root), patch(
                    'signallab_pc.driver_runtime.sdr_runtime_python',return_value=candidate,
                ), DriverClient(executable,script=script) as client:
                    info,binary = client.call('inspect')
                    self.assertFalse(binary)
                    self.assertEqual(Path(info['cwd']).resolve(),root if bundled else Path.cwd().resolve())
                    self.assertEqual(info['managed_root'],str(root) if bundled else '')
                    self.assertEqual(info['plugin_path'],'' if bundled else 'external-plugins')

    def test_relocated_linux_sdr_runtime_uses_its_own_module_and_library_root(self):
        from signallab_pc.driver_runtime import sdr_runtime_environment
        with TemporaryDirectory(prefix='SignalLab installed ') as directory:
            root=Path(directory).resolve()
            with patch('signallab_pc.driver_runtime.sys.platform','linux'):
                environment=sdr_runtime_environment(root)
        self.assertEqual(environment['CONDA_PREFIX'],str(root))
        self.assertEqual(environment['LD_LIBRARY_PATH'],str(root/'lib'))
        self.assertEqual(environment['SOAPY_SDR_PLUGIN_PATH'],'')

    def script(self,root,body):
        path=root/'standin.py'
        path.write_text(f'import sys\nsys.path[:0]=[{str(ROOT)!r},{str(ROOT/"tests")!r}]\n'+body,encoding='utf-8')
        return path

    def test_wire_preserves_binary_and_rejects_excess_sizes(self):
        stream=BytesIO()
        write_frame(stream,{'op':'read'},b'\x00\n\xff')
        stream.seek(0)
        self.assertEqual(read_frame(stream),({'op':'read'},b'\x00\n\xff'))
        with self.assertRaises(ValueError):
            read_frame(BytesIO(struct.pack('!II',1,9*1024**2)))
        with self.assertRaises(EOFError):
            read_frame(BytesIO(struct.pack('!II',3,0)+b'{'))

    def test_default_host_starts_without_any_optional_driver_import(self):
        with DriverClient(sys.executable) as client:
            self.assertTrue(client.runtime_version)
            with self.assertRaises(DriverError) as denied:
                client.call('unknown_operation')
            self.assertEqual(denied.exception.code,'protocol')
        self.assertEqual(client.process.poll(),0)

    def test_shutdown_allows_finalizers_but_does_not_trust_a_stalled_exit(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            for stalled in (False,True):
                marker=root/'released'
                script=self.script(root,f'''
from pathlib import Path
import time
from signallab_pc.assets.driver_wire import read_frame,write_frame,VERSION
for operation in ('hello','shutdown'):
    request,_=read_frame(sys.stdin.buffer)
    assert request['operation']==operation
    result={{'version':VERSION,'python':'fixture'}} if operation=='hello' else None
    write_frame(sys.stdout.buffer,dict(version=VERSION,sequence=request['sequence'],ok=True,result=result))
time.sleep({30 if stalled else .05})
Path({str(marker)!r}).write_text('released')
''')
                with self.subTest(stalled=stalled):
                    client=DriverClient(sys.executable,script=script)
                    start=monotonic()
                    client.close()
                    client.close()
                    self.assertLess(monotonic()-start,3)
                    self.assertFalse(client.thread.is_alive())
                    self.assertTrue(client.process.stdout.closed and client.process.stdin.closed)
                    if stalled:
                        self.assertNotEqual(client.process.returncode,0)
                        self.assertFalse(marker.exists())
                    else:
                        self.assertEqual(client.process.returncode,0)
                        self.assertEqual(marker.read_text(),'released')
                        marker.unlink()

    def test_driver_interpreter_resolution_and_local_admission(self):
        from signallab_pc.driver_runtime import driver_python
        # Windows can lose inherited empty environment values when patch.dict
        # clears and restores the native environment, even after the test ends.
        # This unit only reads the environment; replace its Python mapping.
        with patch.object(os,'environ',{}):
            self.assertEqual(driver_python(),str(Path(sys.executable)))
            with patch.object(sys,'frozen',True,create=True):
                with self.assertRaises(DriverError) as missing:driver_python()
                self.assertEqual(missing.exception.code,'missing_driver_runtime')
                with self.assertRaises(DriverError):driver_python(sys.executable)
            for name in ('python.exe','missing-relative.exe'):
                with self.assertRaises(DriverError):driver_python(name)
        with patch.object(os,'environ',{**os.environ,'SIGNALLAB_DRIVER_PYTHON':sys.executable}):
            self.assertEqual(driver_python(),str(Path(sys.executable)))
        with patch('signallab_pc.driver_runtime.launch_independent',side_effect=OSError('cannot launch')):
            with self.assertRaises(DriverError) as missing:DriverClient(sys.executable)
        self.assertEqual(missing.exception.code,'missing_driver_runtime')
        with DriverClient(sys.executable) as client:
            for args,kwargs in ((('hello',),{'timeout_ms':True}),(('hello',),{'timeout_ms':30001}),
                               (('',),{}),(('hello',[]),{}),(('hello',),{'payload':'not bytes'}),
                               (('hello',),{'payload':b'x'*(8*1024**2+1)})):
                with self.subTest(args=args,kwargs=list(kwargs)),self.assertRaises(ValueError):
                    client.call(*args,**kwargs)
            self.assertFalse(client.closed)
            with client.lock:
                with self.assertRaises(DriverError) as busy:client.call('hello')
            self.assertEqual(busy.exception.code,'busy')
            self.assertTrue(client.call('hello')[0]['python'])
        with self.assertRaises(DriverError) as disconnected:
            client.call('hello')
        self.assertEqual(disconnected.exception.code,'disconnected')

    def test_malformed_handshake_reply_sequence_and_eof_stop_process(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            for scenario in ('bad_handshake','wrong_sequence','error_payload','missing_result','eof'):
                with self.subTest(scenario=scenario):
                    script=self.script(root,f'''
from signallab_pc.assets.driver_wire import read_frame,write_frame,VERSION
first,_=read_frame(sys.stdin.buffer)
result={{'version':VERSION,'python':'3.14-fixture'}}
if {scenario!r}=='bad_handshake':result['python']=None
write_frame(sys.stdout.buffer,dict(version=VERSION,sequence=first['sequence'],ok=True,result=result))
if {scenario!r}!='bad_handshake':
    second,_=read_frame(sys.stdin.buffer)
    reply=dict(version=VERSION,sequence=second['sequence'],ok=True)
    if {scenario!r}=='wrong_sequence':reply.update(sequence=True,result=None)
    elif {scenario!r}=='error_payload':reply.update(ok=False,code='driver',message='failed')
    if {scenario!r}!='eof':
        write_frame(sys.stdout.buffer,reply,b'bad' if {scenario!r}=='error_payload' else b'')
''')
                    if scenario=='bad_handshake':
                        with self.assertRaises(DriverError) as bad:DriverClient(sys.executable,script=script)
                    else:
                        with DriverClient(sys.executable,script=script) as client:
                            with self.assertRaises(DriverError) as bad:client.call('request')
                            self.assertTrue(client.closed)
                            self.assertIsNotNone(client.process.poll())
                    expected='disconnected' if scenario=='eof' else 'protocol'
                    self.assertEqual(bad.exception.code,expected)

    def test_standalone_host_entrypoint_accepts_frames_and_rejects_bad_sequence(self):
        import subprocess
        from signallab_pc.assets.driver_wire import VERSION
        script=ROOT/'signallab_pc'/'assets'/'driver_host.py'
        def frames(sequence):
            stream=BytesIO()
            write_frame(stream,dict(version=VERSION,sequence=1,operation='hello',arguments={}))
            write_frame(stream,dict(version=VERSION,sequence=sequence,operation='shutdown',arguments={}))
            return stream.getvalue()
        with TemporaryDirectory() as folder:
            good=subprocess.run([sys.executable,'-B','-X','utf8',str(script)],cwd=folder,
                                input=frames(2),capture_output=True,timeout=10)
            self.assertEqual(good.returncode,0,good.stderr)
            stream=BytesIO(good.stdout)
            self.assertTrue(read_frame(stream)[0]['result']['python'])
            self.assertTrue(read_frame(stream)[0]['ok'])
            bad=subprocess.run([sys.executable,'-B','-X','utf8',str(script)],cwd=folder,
                               input=frames(1),capture_output=True,timeout=10)
            self.assertEqual(bad.returncode,1,bad.stderr)
            self.assertTrue(read_frame(BytesIO(bad.stdout))[0]['ok'])

    def test_scope_pipeline_through_external_process_with_fake_visa(self):
        with TemporaryDirectory() as folder:
            script=self.script(Path(folder),'''
from signallab_pc.assets.driver_host import NativeHost,serve
from test_instrument_visa import fake_api
api, _ = fake_api()
api.__version__ = 'fake-visa-1'
serve(sys.stdin.buffer,sys.stdout.buffer,NativeHost(visa_api=api))
''')
            factory=partial(DriverClient,sys.executable,script=script)
            with patch('signallab_pc.instrument_isolation.DriverClient',side_effect=lambda *_,**options:factory(**options)):
                self.assertEqual(discover_isolated_visa(),(USB,SERIAL,TCP))
                with open_isolated_visa(TCP) as transport:
                    with self.assertRaises(InstrumentError) as denied:
                        transport.send('OUTP ON',50)
                    self.assertEqual(denied.exception.code,'query_denied')
                capture=read_scope(ScopeRequest(visa_resource=TCP))
            np.testing.assert_allclose(capture.signal.values,[.125,.375,-.125,.15,.1575,.75])
            driver=capture.signal.metadata['experimental']['configuration']['driver']
            self.assertEqual(driver['pyvisa'],'fake-visa-1')
            self.assertTrue(driver['isolated'])
            self.assertEqual(capture.signal.metadata['time_start_s'],-.00125)

    def test_unresponsive_driver_is_terminated_on_timeout_and_cancel(self):
        with TemporaryDirectory() as folder:
            script=self.script(Path(folder),'''
from time import sleep
from signallab_pc.assets.driver_host import NativeHost,serve
class Host(NativeHost):
    def dispatch(self,op,args,data):
        if op=='slow':
            sleep(60)
        return super().dispatch(op,args,data)
serve(sys.stdin.buffer,sys.stdout.buffer,Host())
''')
            with DriverClient(sys.executable,script=script) as client:
                start=monotonic()
                with self.assertRaises(DriverError) as error:
                    client.call('slow',timeout_ms=100)
                self.assertEqual(error.exception.code,'timeout')
                self.assertLess(monotonic()-start,3.)
                self.assertIsNotNone(client.process.poll())
            event=Event()
            with DriverClient(sys.executable,script=script,execution=ExecutionContext(cancel=event)) as client:
                timer=Timer(.1,event.set)
                start=monotonic()
                timer.start()
                try:
                    with self.assertRaises(OperationCancelled):
                        client.call('slow',timeout_ms=10000)
                finally:
                    timer.cancel();timer.join()
                self.assertLess(monotonic()-start,3.)
                self.assertIsNotNone(client.process.poll())

    def test_soapy_rx_in_isolated_process_preserves_lost_segments_and_effective_clock(self):
        from signallab_pc.sdr_acquisition import AcquisitionOptions, acquire
        from signallab_pc.sdr_device import SdrConfiguration
        from signallab_pc.sdr_isolation import IsolatedSoapySdr, discover_isolated_soapy

        with TemporaryDirectory() as folder:
            script=self.script(Path(folder),'''
from types import SimpleNamespace
from signallab_pc.assets.driver_host import NativeHost,serve
from test_sdr_adapters import _FakeSoapyDevice
class Device(_FakeSoapyDevice):
    def __init__(self,address):
        super().__init__(address)
        self.readings.extend([(4,10**14),(-4,None),(4,10**14+4096)])
api=SimpleNamespace(Device=Device,SOAPY_SDR_RX=1,SOAPY_SDR_TX=0,SOAPY_SDR_TIMEOUT=-1,
                    SOAPY_SDR_OVERFLOW=-4,SOAPY_SDR_HAS_TIME=4,getLibVersion=lambda:'fake-0.8')
serve(sys.stdin.buffer,sys.stdout.buffer,NativeHost(soapy_api=api))
''')
            factory=partial(DriverClient,sys.executable,script=script)
            with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=lambda *_,**options:factory(**options)):
                descriptor,=discover_isolated_soapy('plutosdr')
                self.assertEqual(descriptor.driver_version,'fake-0.8')
                device=IsolatedSoapySdr(descriptor)
                device.open()
                with self.assertRaises(DriverError) as denied:
                    device.client.call('soapy_call',{'method':'setupStream','arguments':[0,'CF32',[0]]})
                self.assertEqual(denied.exception.code,'query_denied')
                device.close()
                result=acquire(device,SdrConfiguration(433e6,2e6,gain_db=6.,buffer_samples=4),
                               AcquisitionOptions(8,maximum_wall_s=6.))
            self.assertIsNone(device.client)
            self.assertEqual(result.configuration.effective.sample_rate_hz,1.92e6)
            self.assertEqual(result.configuration.effective.center_hz,433000025.)
            self.assertEqual(len(result.records),2)
            first,second=result.records
            np.testing.assert_array_equal(first.values,[1+.25j]*4)
            np.testing.assert_array_equal(second.values,first.values)
            self.assertEqual(second.metadata['discontinuity'],'restart')
            self.assertIsNone(second.metadata['lost_before'])
            self.assertEqual(first.metadata['experimental']['configuration']['driver_runtime']['soapy'],'fake-0.8')
            self.assertEqual(result.telemetry.overflows,1)

    def test_acquisition_cancel_terminates_a_stalled_native_soapy_read(self):
        from signallab_pc.sdr_acquisition import AcquisitionOptions, acquire
        from signallab_pc.sdr_device import DeviceDescriptor, SdrConfiguration
        from signallab_pc.sdr_isolation import IsolatedSoapySdr

        with TemporaryDirectory() as folder:
            root=Path(folder); marker=root/'reading'
            script=self.script(root,f'''
from pathlib import Path
from time import sleep
from types import SimpleNamespace
from signallab_pc.assets.driver_host import NativeHost,serve
from test_sdr_adapters import _FakeSoapyDevice
class Device(_FakeSoapyDevice):
    def readStream(self,*args,**kwargs):
        Path({str(marker)!r}).touch()
        sleep(60)
api=SimpleNamespace(Device=Device,SOAPY_SDR_RX=1,SOAPY_SDR_TX=0,SOAPY_SDR_TIMEOUT=-1,
                    SOAPY_SDR_OVERFLOW=-4,SOAPY_SDR_HAS_TIME=4,getLibVersion=lambda:'fake-0.8')
serve(sys.stdin.buffer,sys.stdout.buffer,NativeHost(soapy_api=api))
''')
            clients=[]
            def factory(*_,**options):
                client=DriverClient(sys.executable,script=script,**options);clients.append(client)
                return client
            event=Event(); timing=[]
            def cancel_when_reading():
                deadline=monotonic()+8.
                while not marker.exists() and monotonic()<deadline:sleep(.025)
                timing.append(monotonic());event.set()
            canceller=Thread(target=cancel_when_reading,daemon=True)
            canceller.start()
            descriptor=DeviceDescriptor('soapy','test-device','Stand-in','plutosdr',(('driver','plutosdr'),))
            with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=factory):
                with self.assertRaises(OperationCancelled):
                    acquire(IsolatedSoapySdr(descriptor),SdrConfiguration(433e6,2e6,buffer_samples=4),
                            AcquisitionOptions(32,maximum_wall_s=12.,timeout_ms=5000),
                            execution=ExecutionContext(cancel=event))
            canceller.join(9.)
            self.assertTrue(marker.exists())
            self.assertLess(monotonic()-timing[0],3.)
            self.assertEqual(len(clients),1)
            self.assertIsNotNone(clients[0].process.poll())

    def test_one_shot_tx_has_independent_authorization_and_closes_native_stream(self):
        import json
        from dataclasses import replace
        from signallab_pc.experimental_generation import GeneratorPlan,generate_signal
        from signallab_pc.sdr_device import DeviceDescriptor,SdrConfiguration,SdrError
        from signallab_pc.sdr_isolation import IsolatedSoapySdr
        from signallab_pc.sdr_transmission import transmit_record

        with TemporaryDirectory() as folder:
            root=Path(folder); log=root/'calls.jsonl'
            script=self.script(root,f'''
import json
from pathlib import Path
from types import SimpleNamespace
from signallab_pc.assets.driver_host import NativeHost,serve
from test_sdr_adapters import _FakeSoapyDevice
class Device(_FakeSoapyDevice):
    def record(self,data):
        with Path({str(log)!r}).open('a') as out:out.write(json.dumps(data)+'\\n')
    def getNumChannels(self,direction):return 1
    def setSampleRate(self,direction,channel,value):self.rate=value
    def setFrequency(self,direction,channel,value):self.center=value
    def setupStream(self,direction,fmt,channels):
        self.record(['setup',direction]);return super().setupStream(direction,fmt,channels)
    def activateStream(self,stream):
        self.record(['activate']);return super().activateStream(stream)
    def writeStream(self,stream,buffers,count,flags,timeoutUs):
        accepted=1 if count>1 else count
        self.record(['write',flags,[[float(x.real),float(x.imag)] for x in buffers[0][:accepted]]])
        return SimpleNamespace(ret=accepted)
    def deactivateStream(self,stream):
        self.record(['deactivate']);return super().deactivateStream(stream)
    def closeStream(self,stream):
        self.record(['close']);return super().closeStream(stream)
api=SimpleNamespace(Device=Device,SOAPY_SDR_RX=1,SOAPY_SDR_TX=0,SOAPY_SDR_TIMEOUT=-1,
                    SOAPY_SDR_OVERFLOW=-4,SOAPY_SDR_HAS_TIME=4,SOAPY_SDR_END_BURST=2,
                    getLibVersion=lambda:'fake-0.8')
serve(sys.stdin.buffer,sys.stdout.buffer,NativeHost(soapy_api=api))
''')
            factory=partial(DriverClient,sys.executable,script=script)
            descriptor=DeviceDescriptor('soapy','test-tx','Stand-in TX','plutosdr',(('driver','plutosdr'),))
            source=generate_signal(GeneratorPlan('tone',2e6,8,frequency_hz=2e5,center_hz=433e6,amplitude=.5))
            config=SdrConfiguration(433e6,2e6,gain_db=6.,buffer_samples=3)
            with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=lambda *_,**options:factory(**options)):
                device=IsolatedSoapySdr(descriptor)
                with self.assertRaises(SdrError):
                    transmit_record(device,source,config)
                self.assertIsNone(device.client)
                with self.assertRaises(ValueError):
                    transmit_record(device,source,replace(config,gain_db=None),confirmed=True)
                self.assertIsNone(device.client)
                stopped=Event();stopped.set()
                with self.assertRaises(OperationCancelled):
                    transmit_record(device,source,config,confirmed=True,stop=stopped)
                self.assertIsNone(device.client)
                device.open()
                with self.assertRaises(DriverError):
                    device.client.call('soapy_call',{'method':'setGain','arguments':[0,0,6.]})
                result=device.transmit_burst(config,source,confirmed=True,maximum_seconds=1.)
                self.assertEqual(result.accepted_samples,8)
                with self.assertRaises(DriverError):
                    device.client.call('soapy_call',{'method':'setupStream','arguments':[0,'CF32',[0]]})
                device.close()
            calls=[json.loads(line) for line in log.read_text().splitlines()]
            self.assertEqual(calls[:2],[['setup',0],['activate']])
            writes=calls[2:-2]
            self.assertEqual([item[1] for item in writes],[0]*7+[2])
            values=[complex(*item[2][0]) for item in writes]
            np.testing.assert_allclose(values,source.values,atol=1e-7)
            self.assertEqual(calls[-2:],[['deactivate'],['close']])
