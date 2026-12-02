import cmath
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from signallab_pc import session
from signallab_pc.communications_storage import load_experiment
from signallab_pc.model import Signal
from signallab_pc.operations import dft, idft
from signallab_pc.project import Project
from signallab_pc.project_reporting import build_report
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, workflow_definition
from test_project_link_workflow import example, rf_input


class MultidisciplinaryProjectTests(unittest.TestCase):
    def test_link_spectrum_roundtrip_preserves_clock_and_projects_keep_the_workflow(self):
        project=Project()
        network=rf_input(project)
        rx=run_workflow(project,WorkflowDefinition(example('rf-digital-link.json')),{'network':network})
        source=rx.outputs['digital']
        project.organize(network,group='RF',tags=['entrada','atenuador'],description='Red de referencia')
        project.organize(source,group='Comunicaciones',tags=['BPSK'])
        definition=WorkflowDefinition(example('link-fourier.json'))
        binding={'experiment':source}
        catalog=project.describe(source)
        self.assertTrue(definition.accepts_input('experiment',catalog))
        self.assertFalse(definition.accepts_input('experiment',project.describe(network)))
        flow=run_workflow(project,definition,binding)
        self.assertEqual(load_experiment(project,source).records['awgn'],flow.outputs['iq'])
        project.organize(flow.result_id,group='Fourier',tags=['repetible'])
        original=project.get(flow.outputs['iq'])
        reconstruction=project.get(flow.outputs['restored'])
        count=128*8+73
        self.assertEqual(original.values.size,count)
        spectrum=project.get(flow.outputs['spectrum'])
        self.assertEqual(spectrum.units,'rad/muestra')
        for k in (-4,0,5,12):
            i=k+count//2
            expected=sum(value*cmath.exp(-2j*np.pi*k*n/count) for n,value in enumerate(original.values,original.origin))
            self.assertAlmostEqual(abs(spectrum.values[i]-expected),0.,delta=4e-12)
        self.assertEqual(spectrum.metadata['dft_phase_reference'],'sample_indices')
        np.testing.assert_allclose(reconstruction.values,original.values,rtol=0,atol=2e-14)
        timing={'symbol_rate_hz':2000.,'samples_per_symbol':8,'sample_rate_hz':16000.,'time_start_s':0.,
                'communications_representation':'complex_baseband','amplitude_units':'1'}
        self.assertEqual({key:reconstruction.metadata[key] for key in timing},timing)
        self.assertEqual(reconstruction.origin,original.origin)
        self.assertLess(project.get(flow.outputs['check'])['metrics']['absolute_max'],2e-14)
        report=build_report(project,flow.result_id,figures=True)
        records={row['header']['id']:row for row in report['records']}
        self.assertEqual(report['omitted_records'],0)
        self.assertIn(network,records)
        self.assertIn(rx.outputs['budget'],records)
        self.assertIsNotNone(records[flow.outputs['spectrum']]['figure'])
        self.assertEqual(records[flow.outputs['restored']]['fields']['Tasa de símbolos (símbolos/s)'],2000.)
        with TemporaryDirectory() as folder:
            file=Path(folder)/'study.slproj'
            session.save(file,project,session.empty_workspace())
            reopened,_=session.load(file)
        self.assertEqual(project.dependencies(),reopened.dependencies())
        for key,group in ((network,'RF'),(source,'Comunicaciones'),(flow.result_id,'Fourier')):
            header=next(item for item in reopened.headers() if item['id']==key)
            self.assertEqual(header['organization']['group'],group)
        restored_definition,restored_binding=workflow_definition(reopened,flow.result_id)
        self.assertEqual(restored_definition.document(),definition.document())
        self.assertEqual(restored_binding,binding)
        retry=run_workflow(reopened,restored_definition,restored_binding)
        self.assertEqual(retry.outputs['iq'],flow.outputs['iq'])
        self.assertEqual(reopened.record_digest(retry.outputs['spectrum'],lambda:None),
                         project.record_digest(flow.outputs['spectrum'],lambda:None))
        np.testing.assert_array_equal(reopened.get(retry.outputs['restored']).values,reconstruction.values)

    def test_clock_roundtrip_retains_center_and_checks_explicit_symbol_rate(self):
        metadata={'communications_representation':'complex_baseband','center_frequency_hz':-15e3,
                  'sample_rate_hz':8,'symbol_rate_hz':2,'samples_per_symbol':4,'time_start_s':.25}
        source=Signal([1+2j,-3,2+1j,0],-3,metadata=metadata)
        for centered in (False,True):
            result=idft(dft(source,centered=centered,phase_reference='sample_indices'),restore_origin=True)
            self.assertEqual(result.origin,-3)
            self.assertEqual({key:result.metadata[key] for key in metadata},metadata)
        with self.assertRaisesRegex(ValueError,'reloj I/Q'):
            dft(source.copy_with(metadata={**metadata,'sample_rate_hz':10}))

    def test_link_signal_can_feed_fourier_inside_the_same_transaction(self):
        project=Project()
        network=rf_input(project)
        full=example('rf-digital-link.json')
        extra=example('link-fourier.json')
        extra['steps'][0]['inputs']=['digital']
        full['steps'].extend(extra['steps'])
        full['outputs'].extend(extra['outputs'])
        result=run_workflow(project,WorkflowDefinition(full),{'network':network})
        self.assertEqual(project.get(result.outputs['check'])['metrics']['count'],1097)
        self.assertEqual(project.dependencies()[result.outputs['spectrum']],(result.outputs['iq'],))
        self.assertEqual(load_experiment(project,result.outputs['digital']).records['awgn'],result.outputs['iq'])
