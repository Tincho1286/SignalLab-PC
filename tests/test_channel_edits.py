"""Synchronized edits are separate from raw observations, even after reopening."""
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc.channels import prepare_batch
from signallab_pc.experimental_signal import ExperimentalClock,ExperimentalContext,SampleBlock
from signallab_pc.model import Signal
from signallab_pc.project import Project
from test_desktop_session import DesktopSessionFixture


def pair(project):
    keys=[]
    for i in (1,2):
        context=ExperimentalContext(ExperimentalClock(8,-2,.5),representation='real',
                                    amplitude_units='V',full_scale=12,calibrated_watts_per_unit2=.02)
        keys.append(project.add(Signal(np.array([1.,2.,-1.,3.])*i,-2,name=f'x{i}',
                                       metadata=context.signal_metadata(-2))))
    return keys


class ChannelEdits(TestCase):
    def test_mirror_and_delay_are_about_zero_and_preserve_common_time(self):
        project=Project()
        keys=pair(project)
        for op,args,origin,values in [('shift',{'delay':-3},-5,[1,2,-1,3]),
                                     ('reverse',{},-1,[3,-1,2,1])]:
            outputs=prepare_batch(project,keys,op,**args).commit(project)
            restored=Project.from_document(project.document())
            for i,key in enumerate(outputs,1):
                result=restored.get(key)
                self.assertEqual(result.origin,origin)
                self.assertEqual(result.metadata['time_start_s'],.5+(origin+2)/8)
                np.testing.assert_array_equal(result.values,np.array(values)*i)
                self.assertEqual(SampleBlock.from_signal(result).context.clock.time_at(origin),
                                 result.metadata['time_start_s'])
                self.assertEqual(project.get(keys[i-1]).origin,-2)

    def test_complex_gain_does_not_label_output_as_raw_calibrated_real_data(self):
        project=Project()
        keys=pair(project)
        outputs=prepare_batch(project,keys,'scale',gain=2j,offset=-1).commit(project)
        for source,output in zip(keys,outputs):
            x=project.get(source)
            y=project.get(output)
            np.testing.assert_array_equal(y.values,2j*x.values-1)
            context=SampleBlock.from_signal(y).context
            self.assertEqual(context.representation,'iq')
            self.assertEqual(context.amplitude_units,'V')
            self.assertIsNone(context.full_scale)
            self.assertIsNone(context.calibrated_watts_per_unit2)
            self.assertEqual(SampleBlock.from_signal(x).context.full_scale,12)

    def test_failed_last_channel_never_publishes_first(self):
        project=Project()
        a,b=[project.add(Signal([1,2],metadata={'amplitude_units':unit})) for unit in ('A','V')]
        c=project.add(Signal([1,2],origin=1))
        for keys,op,args in [([a,b],'scale',dict(gain=1,offset=2)),
                             ([a,c],'reverse',{}),([a,b],'shift',dict(delay=.5))]:
            with self.assertRaises(ValueError):
                prepare_batch(project,keys,op,**args)
            self.assertEqual(project.active_count(),3)
        self.assertEqual(len(prepare_batch(project,[a,b],'scale',gain=2).commit(project)),2)


class ChannelEditControls(DesktopSessionFixture):
    def test_switching_operation_ignores_hidden_values(self):
        window=self.window()
        keys=pair(window.project)
        window.refresh_project()
        manager=window.open_channels()
        manager.select('all')
        manager.operation.setCurrentIndex(manager.operation.findData('shift'))
        self.assertFalse(manager.delay.isHidden())
        manager.delay.setText('1/2')
        with patch.object(manager,'warning') as warning:
            manager.run()
            warning.assert_called_once()
        self.assertEqual(window.project.active_count(),2)
        manager.operation.setCurrentIndex(manager.operation.findData('scale'))
        self.assertTrue(manager.delay.isHidden())
        manager.gain.setText('1/2')
        manager.offset.setText('-1')
        manager.run()
        self.assertEqual(window.project.active_count(),4)
        for source,row in zip(keys,list(window.project.headers())[-2:]):
            np.testing.assert_array_equal(window.project.get(row['id']).values,
                                          window.project.get(source).values/2-1)
