"""The same finite, explicitly authorized burst boundary serves Qt and CLI."""

from dataclasses import replace
from threading import Event
from unittest import TestCase

import numpy as np

from signallab_pc.experimental_generation import GeneratorPlan,generate_signal
from signallab_pc.jobs import OperationCancelled
from signallab_pc.sdr_device import SdrConfiguration,SdrError
from signallab_pc.sdr_transmission import transmit_record
from signallab_pc.sdr_virtual import VirtualSdr


class BurstTests(TestCase):
    def test_loopback_detects_short_reads_wrong_acceptance_and_close_errors(self):
        from unittest.mock import patch
        from signallab_pc.sdr_transmission import validate_burst
        source=generate_signal(GeneratorPlan('tone',64.,8,frequency_hz=8.,amplitude=.5))
        config=SdrConfiguration(None,64.,gain_db=0.,buffer_samples=2)
        with self.assertRaises(ValueError):validate_burst([1,2],config,.25,physical=False)
        device=VirtualSdr()
        original=device.read
        calls=0
        def shortened(**kwargs):
            nonlocal calls
            calls+=1
            return original(**kwargs) if calls==1 else None
        with patch.object(device,'read',side_effect=shortened):
            with self.assertRaisesRegex(SdrError,'cantidad completa'):
                transmit_record(device,source,config,confirmed=True)
        self.assertEqual(device.telemetry.state,'closed')
        device=VirtualSdr()
        original=device.transmit_loopback
        with patch.object(device,'transmit_loopback',side_effect=lambda *a,**k:original(*a,**k)-1):
            with self.assertRaisesRegex(SdrError,'cantidad de muestras aceptadas'):
                transmit_record(device,source,config,confirmed=True)
        device=VirtualSdr()
        original=device.close
        def fail_close():
            original()
            raise OSError('fallo de cierre simulado')
        with patch.object(device,'close',side_effect=fail_close):
            with self.assertRaisesRegex(OSError,'cierre'):
                transmit_record(device,source,config,confirmed=True)
            with patch.object(device,'configure',side_effect=ValueError('configuración rechazada')):
                with self.assertRaisesRegex(ValueError,'configuración') as failed:
                    transmit_record(device,source,config,confirmed=True)
                self.assertIn('fallo de cierre',failed.exception.__notes__[0])

    def test_stop_before_first_block_and_at_end_never_commits_loopback(self):
        from unittest.mock import patch
        from signallab_pc.experimental_signal import concatenate_blocks
        source=generate_signal(GeneratorPlan('tone',64.,8,frequency_hz=8.,amplitude=.5))
        config=SdrConfiguration(None,64.,gain_db=0.,buffer_samples=2)
        event=Event();device=VirtualSdr()
        def stop_before_iter(*args,**kwargs):
            event.set()
            return concatenate_blocks(*args,**kwargs)
        with patch('signallab_pc.sdr_transmission.concatenate_blocks',side_effect=stop_before_iter):
            with self.assertRaises(OperationCancelled):
                transmit_record(device,source,config,confirmed=True,stop=event)
        self.assertEqual(device.telemetry.state,'closed')
        event.clear();original=device.read
        def stop_at_end(**kwargs):
            block=original(**kwargs)
            if block is None:event.set()
            return block
        with patch.object(device,'read',side_effect=stop_at_end):
            with self.assertRaises(OperationCancelled):
                transmit_record(device,source,config,confirmed=True,stop=event)
        self.assertEqual(device.telemetry.state,'closed')

    def test_virtual_stop_during_open_configuration_and_read_discards_every_partial_result(self):
        source=generate_signal(GeneratorPlan('tone',64.,8,frequency_hz=8.,amplitude=.5))
        config=SdrConfiguration(None,64.,gain_db=0.,buffer_samples=2)
        for moment in ('open','configure','start_rx','read'):
            with self.subTest(moment=moment):
                event=Event()
                device=VirtualSdr()
                original=getattr(device,moment)
                def stop(*args,**kwargs):
                    result=original(*args,**kwargs)
                    event.set()
                    return result
                from unittest.mock import patch
                with patch.object(device,moment,side_effect=stop):
                    with self.assertRaises(OperationCancelled):
                        transmit_record(device,source,config,confirmed=True,stop=event)
                self.assertEqual(device.telemetry.state,'closed')
        result=transmit_record(VirtualSdr(),source,config,confirmed=True)
        self.assertIsNone(result.receipt['configuration']['effective']['center_hz'])
        np.testing.assert_array_equal(result.loopback.values,source.values)

    def test_physical_boundary_validates_units_and_returns_only_a_controller_receipt(self):
        from unittest.mock import patch
        from signallab_pc.sdr_isolation import IsolatedSoapySdr,discover_isolated_soapy
        from test_sdr_isolation_contracts import LocalClient
        source=generate_signal(GeneratorPlan('tone',2e6,8,frequency_hz=250e3,amplitude=.5))
        config=SdrConfiguration(433e6,2e6,gain_db=6.)
        with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=LocalClient):
            descriptor,=discover_isolated_soapy()
            device=IsolatedSoapySdr(descriptor)
            with self.assertRaises(ValueError):
                transmit_record(device,source,replace(config,center_hz=None),confirmed=True)
            with self.assertRaises(ValueError):
                transmit_record(device,source,replace(config,gain_db=None),confirmed=True)
            units=generate_signal(GeneratorPlan('tone',2e6,8,frequency_hz=250e3,units='V'))
            with self.assertRaises(ValueError):transmit_record(device,units,config,confirmed=True)
            with self.assertRaises(ValueError):transmit_record(device,source.copy_with(values=3*source.values),config,confirmed=True)
            self.assertIsNone(device.client)
            result=transmit_record(device,source,config,confirmed=True)
            self.assertIsNone(result.loopback)
            self.assertEqual(result.receipt['mode'],'physical')
            self.assertEqual(result.receipt['accepted_samples'],8)
            self.assertIsNone(device.client)
    def test_cli_virtual_burst_preserves_project_and_requires_each_confirmation(self):
        from contextlib import redirect_stderr,redirect_stdout
        from io import StringIO
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from signallab_pc import session
        from signallab_pc.experimental_cli import main
        from signallab_pc.project import Project
        project=Project()
        source=generate_signal(GeneratorPlan('tone',64.,8,frequency_hz=8.,amplitude=.5,center_hz=100.))
        key=project.add(source)
        with TemporaryDirectory() as folder:
            original,target=(Path(folder)/name for name in ('input.slproj','output.slproj'))
            session.save(original,project,session.empty_workspace())
            arguments=['transmit-burst','--session',str(original),'--record',key,'--output',str(target)]
            with redirect_stderr(StringIO()):
                self.assertEqual(main(arguments),1)
            self.assertFalse(target.exists())
            stdout=StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main([*arguments,'--confirm-transmission']),0)
            result=json.loads(stdout.getvalue())
            loaded,_=session.load(target)
            np.testing.assert_array_equal(loaded.get(result['loopback_id']).values,source.values)
            self.assertEqual(loaded.get(result['result_id'])['mode'],'digital_loopback')
            self.assertEqual(loaded.headers()[-1]['parents'],[key,result['result_id']])
            earlier=target.read_bytes()
            with redirect_stderr(StringIO()):
                self.assertEqual(main(arguments),1)
            self.assertEqual(target.read_bytes(),earlier)

    def test_virtual_receipt_preserves_clock_and_exact_values(self):
        source=generate_signal(GeneratorPlan('tone',64.,8,first_index=-4,start_s=.5,center_hz=100.,
                                             frequency_hz=8.,amplitude=.5))
        config=SdrConfiguration(100.,64.,gain_db=0.,buffer_samples=3)
        device=VirtualSdr()
        with self.assertRaises(SdrError):
            transmit_record(device,source,config)
        self.assertEqual(device.telemetry.state,'closed')
        for settings,limit in [(replace(config,center_hz=99.),.25),(replace(config,sample_rate_hz=63.),.25),(config,.01)]:
            with self.assertRaises(ValueError):
                transmit_record(device,source,settings,confirmed=True,maximum_seconds=limit)
        event=Event();event.set()
        with self.assertRaises(OperationCancelled):
            transmit_record(device,source,config,confirmed=True,stop=event)
        result=transmit_record(device,source,config,confirmed=True)
        self.assertEqual(device.telemetry.state,'closed')
        np.testing.assert_array_equal(result.loopback.values,source.values)
        self.assertEqual(result.loopback.origin,-4)
        self.assertEqual(result.loopback.metadata['sample_rate_hz'],64.)
        self.assertEqual(result.receipt['mode'],'digital_loopback')
        self.assertEqual(result.receipt['accepted_samples'],8)
        self.assertEqual(result.receipt['finish'],'completed')
        self.assertEqual(len(result.receipt['source_sha256']),64)
