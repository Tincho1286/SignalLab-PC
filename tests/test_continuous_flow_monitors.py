"""Continuous sources and multiple terminal visualizers share one sampled clock."""

from itertools import islice
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc.live_workflow import compile_live_workflow
from signallab_pc.project import Project
from signallab_pc.sdr_acquisition import AcquisitionOptions, DisplayMailbox, DisplayOptions, acquire, virtual_noise_source
from signallab_pc.sdr_device import SdrConfiguration
from signallab_pc.sdr_virtual import VirtualSdr
from signallab_pc.stream_generation import ContinuousGenerator
from signallab_pc.experimental_stream_analysis import StreamingSpectrumPlan
from signallab_pc.workflow_application import WorkflowDefinition


def step(label, operation, *sources, **parameters):
    return dict(id=label, operation=operation, inputs=list(sources), parameters=parameters)


def flow(*steps, outputs):
    return WorkflowDefinition(dict(schema=1,title='Visores sincronizados',inputs=[],steps=list(steps),outputs=list(outputs)))


class ContinuousMonitorTests(TestCase):
    def test_periodic_and_formula_sources_are_continuous_between_reads(self):
        rate = 48_000.
        t = np.arange(336)/rate
        cases = [
            (ContinuousGenerator('tone', rate, representation='iq', frequency_hz=3000), np.exp(2j*np.pi*3000*t)),
            (ContinuousGenerator('square', rate, frequency_hz=1000, duty=.25), np.where(np.arange(336)%48 < 12,1,-1)),
            (ContinuousGenerator('expression', rate, expression='sin(2*pi*123*t)+0.25'), np.sin(2*np.pi*123*t)+.25),
        ]
        for source, reference in cases:
            with self.subTest(kind=source.kind):
                blocks = list(islice(source.blocks(21), 16))
                self.assertEqual([block.first_index for block in blocks], list(range(0,336,21)))
                self.assertEqual(blocks[-1].context.clock.time_at(315), t[315])
                np.testing.assert_allclose(np.concatenate([block.values for block in blocks]), reference, atol=1e-12)

    def test_virtual_sdr_noise_has_no_discrete_tone_and_carries_selected_center(self):
        frames = []
        for center in (100e6,102e6):
            request = SdrConfiguration(center,48_000.,buffer_samples=4096)
            device = virtual_noise_source(request,playback='accelerated')
            result = acquire(device,request,AcquisitionOptions(samples=8192))
            signal, = result.records
            self.assertEqual(signal.metadata['center_frequency_hz'], center)
            values = signal.values
            self.assertLess(abs(np.mean(values)), .02)
            self.assertAlmostEqual(np.mean(abs(values)**2), .25**2, delta=.005)
            power = abs(np.fft.fft(values))**2
            self.assertLess(max(power)/sum(power), .01)
            frames.append(values)
        self.assertFalse(np.array_equal(*frames))

    def test_parallel_monitors_share_source_and_see_filtered_and_unfiltered_samples(self):
        project = Project()
        definition = flow(step('tone','stream_generate',frequency_hz=3000.,representation='iq'),
                          step('gain','signal_gain','tone',factor=[.25,0.]),
                          step('clock','scope_time','tone'), step('spectrum','scope_frequency','gain',length=256),
                          step('constellation','scope_iq','gain'), outputs=('clock','spectrum','constellation'))
        plan = compile_live_workflow(project,definition,{},'tone','clock',monitors=definition.outputs)
        self.assertEqual([name for name,_,_ in plan.stages], ['gain'])
        mailboxes = {name:DisplayMailbox() for name in definition.outputs}
        request = SdrConfiguration(None,48_000.,buffer_samples=256)
        display = DisplayOptions(StreamingSpectrumPlan(256,0,256),processor=plan)
        options = AcquisitionOptions(samples=1024, maximum_wall_s=None)
        device = VirtualSdr(plan.generator)
        with patch('signallab_pc.sdr_acquisition.monotonic', return_value=0.):
            result = acquire(device,request,options,monitor=True,
                             display=display,monitor_mailboxes=mailboxes)
        self.assertFalse(result.records)
        self.assertEqual(result.telemetry.known_lost_samples, 0)
        self.assertEqual(result.queue.rejected_samples, 0)
        self.assertEqual(result.continuity.received_samples, 1024)
        self.assertEqual(result.display_replacements, 3)
        self.assertEqual(dict(result.monitor_replacements), dict.fromkeys(definition.outputs,1))
        raw, spectrum, iq = (mailboxes[name].take() for name in definition.outputs)
        self.assertEqual(raw.block_index, iq.block_index)
        np.testing.assert_allclose(iq.values, .25*raw.values)
        self.assertEqual(spectrum.frequencies_hz[np.argmax(abs(spectrum.fft))], 3000.)
        self.assertTrue(all(frame.context.clock.sample_rate_hz == 48_000. for frame in (raw,spectrum,iq)))
        self.assertFalse(project.headers())
        duplicate = dict.fromkeys(definition.outputs, mailboxes['clock'])
        with self.assertRaisesRegex(ValueError,'buzones de cuadros independientes'):
            acquire(VirtualSdr(plan.generator),request,options,monitor=True,
                    display=display,monitor_mailboxes=duplicate)
        for name, box in mailboxes.items():
            box.publish(raw)
            box.publish(raw)
        with patch('signallab_pc.sdr_acquisition.monotonic', return_value=0.):
            repeated = acquire(device,request,options,monitor=True,
                               display=display,monitor_mailboxes=mailboxes)
        self.assertEqual(repeated.monitor_replacements, result.monitor_replacements)
        self.assertEqual(repeated.telemetry.samples, 1024)
        self.assertEqual(device.telemetry.samples, 2048)

    def test_fft_can_feed_frequency_monitor_but_not_a_temporal_monitor(self):
        project = Project()
        generator = step('tone','stream_generate')
        dft = step('dft','dft','tone',length=64,centered=False)
        valid = flow(generator,dft,step('spectrum','scope_frequency','dft'),outputs=('spectrum',))
        plan = compile_live_workflow(project,valid,{},'tone','spectrum')
        monitor, = plan.monitors
        self.assertEqual((monitor.view,monitor.spectrum.length,monitor.source), ('dft',64,'tone'))
        invalid = flow(generator,dft,step('time','scope_time','dft'),outputs=('time',))
        with self.assertRaisesRegex(ValueError,'requiere muestras temporales'):
            compile_live_workflow(project,invalid,{},'tone','time')
        with self.assertRaisesRegex(ValueError,'destino final'):
            flow(generator,step('time','scope_time','tone'),step('dft','dft','time'),outputs=('dft',))
