"""Exercise end-to-end experimental CLI records, safe discovery and rejected outputs."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc import session
from signallab_pc.experimental_cli import main
from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.sigmf_storage import open_sigmf
from signallab_pc.storage import save_json


class ExperimentalCommandTests(TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name)
        self.original=self.folder/'input.slproj'
        self.target=self.folder/'output.slproj'
        self.source_file=self.folder/'signal.json'
        self.other_file=self.folder/'second.json'
        self.archive=self.folder/'record.sigmf'
        context=ExperimentalContext(ExperimentalClock(64.,0,.125),center_hz=100.)
        self.values=.5*np.exp(2j*np.pi*np.arange(32)/8)
        source=SampleBlock(self.values,0,context).to_signal()
        second=SampleBlock(self.values,32,context).to_signal()
        save_json(source,self.source_file)
        save_json(second,self.other_file)
        project=Project()
        self.key=project.add(source)
        self.second=project.add(second)
        self.system=project.add(Transfer([.5,.5],[1],sample_period_s=1/64))
        session.save(self.original,project,session.empty_workspace())
        self.input=['--session',str(self.original),'--record',self.key]
        self.output=['--output',str(self.target)]

    def command(self,*arguments,code=0):
        stdout,stderr=StringIO(),StringIO()
        with redirect_stdout(stdout),redirect_stderr(stderr):
            result=main(list(arguments))
        self.assertEqual(result,code,stderr.getvalue())
        return json.loads(stdout.getvalue()) if code==0 else stderr.getvalue()

    def record(self,receipt):
        stored,_=session.load(self.target)
        return stored.get(receipt['result_id'])

    def test_sigmf_storage_cli_export_copy_interval_and_replay(self):
        receipt=self.command('sigmf-export',*self.input,'--output',str(self.archive))
        self.assertEqual(open_sigmf(self.archive).reference(),receipt)
        self.command('sigmf-export',*self.input,'--output',str(self.original),code=1)
        imported=self.command('sigmf-import','--input',str(self.archive),'--start','7','--stop','18',*self.output)
        np.testing.assert_array_equal(self.record(imported).values,self.values[7:18])
        self.assertEqual(self.record(imported).origin,7)
        copied=self.folder/'copied.sigmf'
        self.command('sigmf-copy','--input',str(self.archive),'--output',str(copied))
        np.testing.assert_array_equal(open_sigmf(copied).read_signal().values,self.values)
        self.command('sigmf-import','--input',str(self.archive),'--output',str(self.archive),code=1)
        replay=self.command('capture','--replay',str(copied),'--samples','14',*self.output)
        project,_=session.load(self.target)
        np.testing.assert_array_equal(project.get(replay['result_ids'][0]).values,self.values[:14])
        self.assertEqual(project.get(replay['source_reference_id']),open_sigmf(copied).reference())
        self.command('capture','--replay',str(copied),'--output',str(copied),code=1)
        self.command('capture','--replay',str(copied),'--rate','128','--samples','8',*self.output,code=1)

    def test_virtual_capture_and_configuration_receipts(self):
        options=['--rate','64','--center-hz','100','--samples','16','--buffer-samples','3']
        receipt=self.command('capture',*options,*self.output)
        project,_=session.load(self.target)
        np.testing.assert_allclose(project.get(receipt['result_ids'][0]).values,self.values[:16],atol=1e-14)
        self.assertEqual(receipt['configuration']['effective']['sample_rate_hz'],64.)
        self.assertEqual(receipt['capture']['received_samples'],16)
        self.assertEqual(receipt['queue']['delivered_samples'],16)
        self.assertEqual(receipt['queue']['rejected_samples'],0)
        self.assertIsNone(receipt['rx_refill'])
        self.assertIsNone(receipt['source_reference_id'])
        receipt=self.command('capture',*options,'--output',str(self.archive))
        self.assertEqual(receipt['result_ids'],[])
        np.testing.assert_allclose(open_sigmf(self.archive).read_signal().values,self.values[:16],atol=3e-8)
        self.command('capture','--device','missing','--samples','2',*self.output,code=1)
        old=self.target.read_bytes()
        with patch('signallab_pc.sdr_isolation.discover_isolated_soapy',return_value=()):
            self.command('capture','--device','missing',*options,*self.output,code=1)
        self.assertEqual(self.target.read_bytes(),old)

    def test_cli_edits_reuse_parent_identity_and_file_inputs(self):
        receipt=self.command('concatenate',*self.input,'--second-record',self.second,*self.output)
        np.testing.assert_array_equal(self.record(receipt).values,np.tile(self.values,2))
        receipt=self.command('concatenate','--signal',str(self.source_file),
                             '--secondary-signal',str(self.other_file),*self.output)
        np.testing.assert_array_equal(self.record(receipt).values,np.tile(self.values,2))
        self.command('concatenate','--signal',str(self.source_file),'--second-record',self.second,*self.output,code=1)
        self.command('concatenate','--signal',str(self.source_file),'--secondary-signal',str(self.other_file),
                     '--output',str(self.other_file),code=1)
        self.command('concatenate',*self.input,'--second-record',self.system,*self.output,code=1)
        receipt=self.command('repeat',*self.input,'--repetitions','3',*self.output)
        np.testing.assert_array_equal(self.record(receipt).values,np.tile(self.values,3))
        receipt=self.command('gain',*self.input,'--amplitude','2','--phase-rad','0.5',*self.output)
        np.testing.assert_allclose(self.record(receipt).values,2*np.exp(.5j)*self.values,atol=1e-15)

    def test_cli_profile_honors_explicit_transform_size(self):
        args=('stft-frame',*self.input,'--profile','dtmf','--frame','2','--phase','local',*self.output)
        spectrum=self.record(self.command(*args,'--nfft','64'))
        self.assertEqual(len(spectrum.values),64)
        window=.5-.5*np.cos(2*np.pi*np.arange(8)/8)
        expected=np.fft.fftshift(np.fft.fft(self.values[:8]*window,64))/window.sum()
        np.testing.assert_allclose(spectrum.values,expected,atol=2e-15)

    def test_cli_spectrum_wavelet_and_multirate_errors_keep_existing_outputs(self):
        result=self.command('stft-reconstruct',*self.input,'--length','8','--overlap','4',*self.output)
        np.testing.assert_allclose(self.record(result).values,self.values,atol=2e-15)
        old=self.target.read_bytes()
        self.command('stft-frame',*self.input,'--frame','1000',*self.output,code=1)
        unknown_clock=self.folder/'no-clock.json'
        save_json(Signal([1,0,0,0]),unknown_clock)
        self.command('stft-frame','--signal',str(unknown_clock),'--frequency-unit','hz',*self.output,code=1)
        self.command('filter-record','--signal',str(self.source_file),'--system-record',self.system,*self.output,code=1)
        self.command('wavelet-denoise','--signal',str(self.source_file),'--reference-record',self.second,*self.output,code=1)
        self.command('wavelet-cwt',*self.input,*self.output,code=1)
        self.assertEqual(self.target.read_bytes(),old)
        receipt=self.command('convert',*self.input,'--mode','ddc','--offset-hz','8','--down','2','--taps','0.5','0.5',*self.output)
        expected=np.full(16,.5+0j);expected[0]=.25
        np.testing.assert_allclose(self.record(receipt).values,expected,atol=1e-14)
        receipt=self.command('wavelet-reconstruct',*self.input,'--wavelet','haar',*self.output)
        np.testing.assert_allclose(self.record(receipt).values,self.values,atol=2e-15)

    def test_generation_rejects_malformed_or_overwritten_request(self):
        request=self.folder/'request.json'
        request.write_text('[]',encoding='utf-8')
        self.assertIn('objeto JSON',self.command('generate','--request',str(request),*self.output,code=1))
        self.assertFalse(self.target.exists())
        plan={'kind':'tone','sample_rate_hz':64.,'samples':32,'frequency_hz':8.,'amplitude':.5}
        request.write_text(json.dumps(plan),encoding='utf-8')
        before=request.read_bytes()
        self.command('generate','--request',str(request),'--output',str(request),code=1)
        self.assertEqual(request.read_bytes(),before)
        receipt=self.command('generate','--request',str(request),*self.output)
        np.testing.assert_allclose(self.record(receipt).values,self.values,atol=1e-14)

    def test_packaged_experimental_contract_runs_without_native_drivers(self):
        from signallab_pc.self_check import _check_experimental_support
        _check_experimental_support(self.folder)

    def test_native_command_boundaries_use_only_virtual_or_supplied_test_transport(self):
        from signallab_pc.sdr_device import SdrError
        from signallab_pc.instrument_scpi import InstrumentError
        from signallab_pc.sdr_isolation import discover_isolated_soapy
        from test_sdr_isolation_contracts import LocalClient
        with patch('signallab_pc.sdr_isolation.discover_isolated_soapy',side_effect=SdrError('driver','unavailable')):
            result=self.command('sdr-devices')
            self.assertTrue(result['devices'][0]['virtual'])
            self.assertEqual(result['driver_status']['code'],'driver')
        with patch('signallab_pc.sdr_isolation.DriverClient',side_effect=LocalClient):
            device,=discover_isolated_soapy()
            inventory=self.command('sdr-devices')
            self.assertEqual(inventory['devices'][1]['identity'],device.identity)
            rx=self.command('capture','--device',device.identity,'--rate','2000000',
                            '--center-hz','433000000','--samples','4',*self.output)
            stored,_=session.load(self.target)
            np.testing.assert_array_equal(stored.get(rx['result_ids'][0]).values,[1+.25j]*4)
            # The fixture handles every native command locally; no radio is opened.
            source=SampleBlock(self.values,0,ExperimentalContext(ExperimentalClock(2e6),center_hz=433e6)).to_signal()
            save_json(source,self.source_file)
            args=['transmit-burst','--signal',str(self.source_file),'--device',device.identity,'--center-hz','433000000',
                  '--gain','3','--confirm-transmission',*self.output]
            tx=self.command(*args)
            self.assertIsNone(tx['loopback_id'])
            self.assertEqual(tx['accepted_samples'],32)
        self.command('transmit-burst',*self.input,'--device','missing','--confirm-transmission',*self.output,code=1)
        with patch('signallab_pc.sdr_isolation.discover_isolated_soapy',return_value=()):
            self.command('transmit-burst','--signal',str(self.source_file),'--device','missing',
                         '--center-hz','433000000','--gain','3','--confirm-transmission',*self.output,code=1)
        self.assertTrue(self.command('instrument-devices')['devices'][0]['simulated'])
        with patch('signallab_pc.instrument_isolation.discover_isolated_visa',return_value=('USB::TEST::INSTR',)):
            self.assertEqual(self.command('instrument-devices','--visa')['devices'][1]['address'],'USB::TEST::INSTR')
        with patch('signallab_pc.instrument_isolation.discover_isolated_visa',side_effect=InstrumentError('driver','unavailable')):
            self.command('instrument-devices','--visa',code=1)
        result=self.command('instrument-capture',*self.output)
        self.assertTrue(result['simulated'])
        self.assertEqual(result['sample_count'],6)
        self.command('instrument-capture','--max-points','2',*self.output,code=1)
