"""Exercise the real VISA host and isolate malformed response/cancellation paths."""

from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc.assets.driver_host import NativeHost,serve
from signallab_pc.assets.driver_wire import DriverError,VERSION,read_frame,write_frame
from signallab_pc.instrument_application import ScopeRequest,read_scope
from signallab_pc.instrument_isolation import discover_isolated_visa,open_isolated_visa
from signallab_pc.instrument_scpi import InstrumentError
from signallab_pc.resources import ResourceLimitError
from test_instrument_visa import fake_api,TCP,USB,SERIAL
from test_sdr_isolation_contracts import LocalClient


def instrument_client():
    client=LocalClient()
    api,manager=fake_api()
    api.__version__='test-visa'
    client.host=NativeHost(visa_api=api)
    return client,manager


class IsolatedVisaContracts(TestCase):
    def test_scope_application_and_read_only_native_host(self):
        for settings in ({'channel':'CH5'},{'max_points':0},{'timeout_ms':30001},
                         {'backend':'arbitrary'},{'visa_resource':'bad resource'}):
            with self.subTest(settings=settings),self.assertRaises(ValueError):
                ScopeRequest(**settings)
        with self.assertRaises(TypeError):read_scope({})
        client,manager=instrument_client()
        with patch('signallab_pc.instrument_isolation.DriverClient',return_value=client):
            result=read_scope(ScopeRequest(visa_resource=TCP,channel='CH1'))
        np.testing.assert_allclose(result.signal.values,[.125,.375,-.125,.15,.1575,.75])
        self.assertTrue(manager.device.wire.closed)
        self.assertTrue(manager.closed)
        self.assertTrue(client.closed)
        self.assertEqual(result.signal.metadata['experimental']['configuration']['driver']['pyvisa'],'test-visa')
        self.assertTrue(all(query.endswith('?') for query in manager.device.wire.sent))

    def test_discovery_invalid_inventory_and_driver_error_categories(self):
        for backend in ('bad','/tmp/driver'):
            with self.assertRaises(ValueError):discover_isolated_visa(backend=backend)
        with patch('signallab_pc.instrument_isolation.DriverClient',side_effect=DriverError('missing_driver_runtime','no interpreter')):
            with self.assertRaises(InstrumentError) as missing:discover_isolated_visa()
            self.assertEqual(missing.exception.code,'missing_driver_runtime')
        client,_=instrument_client()
        with patch('signallab_pc.instrument_isolation.DriverClient',return_value=client):
            self.assertEqual(discover_isolated_visa(),(USB,SERIAL,TCP))
        self.assertTrue(client.closed)
        for result,payload in ((None,b''),([TCP],b'x'),(['not a VISA address'],b''),([TCP]*4097,b'')):
            client,_=instrument_client()
            client.faults['visa_discover']=(result,payload)
            with patch('signallab_pc.instrument_isolation.DriverClient',return_value=client):
                with self.assertRaises(InstrumentError) as invalid:discover_isolated_visa()
                self.assertEqual(invalid.exception.code,'response')
            self.assertTrue(client.closed)
        client,_=instrument_client()
        client.faults['visa_discover']=DriverError('resources','inventory bound')
        with patch('signallab_pc.instrument_isolation.DriverClient',return_value=client):
            with self.assertRaises(ResourceLimitError):discover_isolated_visa()

    def test_open_validation_and_query_boundary_never_enables_output(self):
        with self.assertRaises(ValueError):
            with open_isolated_visa(TCP,backend='other'):pass
        for info,payload in (({},b''),({'backend':'other','python':'3.14','pyvisa':'test'},b''),
                             ({'backend':'ivi','python':'','pyvisa':'test'},b''),
                             ({'backend':'ivi','python':'3.14','pyvisa':'test'},b'x')):
            client,_=instrument_client()
            client.faults['visa_open']=(info,payload)
            with patch('signallab_pc.instrument_isolation.DriverClient',return_value=client):
                with self.assertRaises(InstrumentError):
                    with open_isolated_visa(TCP):pass
            self.assertTrue(client.closed)
        client,manager=instrument_client()
        with patch('signallab_pc.instrument_isolation.DriverClient',return_value=client):
            with open_isolated_visa(TCP) as transport:
                for query in ('OUTP ON','*IDN?;OUTP ON','CURVE?\nOUTP ON'):
                    with self.assertRaises(InstrumentError) as denied:transport.send(query,50)
                    self.assertEqual(denied.exception.code,'query_denied')
                with self.assertRaises(DriverError):
                    client.call('visa_open',{'resource':TCP,'backend':'ivi','timeout_ms':50})
                self.assertEqual(manager.device.wire.sent,[])
                client.faults['visa_send']=('unexpected',b'')
                with self.assertRaises(InstrumentError):transport.send('*IDN?',50)
                client.faults.clear()
                for args in ((0,50,False),(1,50,'text'),(1,0,False)):
                    with self.assertRaises(ValueError):transport.read(args[0],args[1],text=args[2])
                client.faults['visa_read']=(None,b'oversize')
                with self.assertRaises(InstrumentError):transport.read(1,50)
                client.faults['visa_read']=(1,b'x')
                with self.assertRaises(InstrumentError):transport.read(1,50)
                client.faults.clear()
                transport.send('*IDN?',50)
                self.assertTrue(transport.read(7,50,text=True))
                transport.close()
                with self.assertRaises(InstrumentError):transport.read(1,50)
                transport.close()
        self.assertTrue(manager.closed)

    def test_close_failure_preserves_original_failure_and_releases_worker(self):
        client,manager=instrument_client()
        with patch('signallab_pc.instrument_isolation.DriverClient',return_value=client):
            with self.assertRaisesRegex(ValueError,'original') as failure:
                with open_isolated_visa(TCP):
                    client.faults['visa_close']=DriverError('driver','close failed')
                    raise ValueError('original acquisition error')
            self.assertIn('close failed',failure.exception.__notes__[0])
        self.assertTrue(client.closed)
        self.assertTrue(manager.closed)
        client,_=instrument_client()
        with patch('signallab_pc.instrument_isolation.DriverClient',return_value=client):
            with self.assertRaises(InstrumentError):
                with open_isolated_visa(TCP):
                    client.faults['visa_close']=DriverError('driver','close failed')
        self.assertTrue(client.closed)
        client,_=instrument_client()
        with patch('signallab_pc.instrument_isolation.DriverClient',return_value=client):
            with open_isolated_visa(TCP) as transport:
                client.close()
                with self.assertRaises(InstrumentError):transport.send('*IDN?',100)

    def test_actual_host_returns_distinct_wire_errors_and_shuts_down(self):
        api,manager=fake_api()
        host=NativeHost(visa_api=api)
        operations=(('hello',{},b''),('visa_read',{'size':1,'timeout_ms':1,'text':False},b''),
                    ('hello',{},b'x'),('visa_discover',{'backend':'invalid'},b''),
                    ('unknown',{},b''),('shutdown',{},b''))
        source=BytesIO()
        for sequence,(operation,args,payload) in enumerate(operations,1):
            write_frame(source,dict(version=VERSION,sequence=sequence,operation=operation,arguments=args),payload)
        source.seek(0);destination=BytesIO()
        serve(source,destination,host)
        destination.seek(0)
        frames=[read_frame(destination)[0] for _ in operations]
        self.assertTrue(frames[0]['ok'])
        self.assertEqual([frame.get('code') for frame in frames[1:-1]],['disconnected','protocol','configuration','protocol'])
        self.assertTrue(frames[-1]['ok'])
        self.assertIsNone(host.visa)
