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
