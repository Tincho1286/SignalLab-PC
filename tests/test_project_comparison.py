import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import numpy as np

from signallab_pc import session
from signallab_pc.comparison_application import ComparisonRequest, comparison_request, run_comparison, store_comparison
from signallab_pc.comparison_core import compatible_descriptions
from signallab_pc.execution import ExecutionContext
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.operations import dft
from signallab_pc.project import Project


class ProjectComparisonTests(unittest.TestCase):
    def test_transfer_comparison_uses_the_same_frequencies_and_verified_order(self):
        project = Project()
        left = project.add(Transfer([1], [1, 1], 'analog'))
        right = project.add(Transfer([1], [1, 2], 'analog'))
        request = ComparisonRequest.from_document({'schema': 1, 'left': left, 'right': right, 'start': 0, 'stop': 2, 'count': 3})
        result = run_comparison(project, request)
        omega = np.array([0, 1, 2])
        delta = 1 / (2 + 1j * omega) - 1 / (1 + 1j * omega)
        np.testing.assert_allclose(result.data['trace']['error'], delta, rtol=0, atol=2e-16)
        self.assertAlmostEqual(result.document['metrics']['rms'], np.sqrt(np.mean(abs(delta) ** 2)))
        key = store_comparison(project, result)
        self.assertEqual(comparison_request(project, key), request)
        self.assertEqual(result.document['units'], 'rad/s')
        with self.assertRaisesRegex(ValueError, 'dos secuencias discretas'):
            run_comparison(project, ComparisonRequest(left, right, alignment='physical'))

        visible_report = project.get(key)
        copy = project.add(visible_report, title='Informe sin su comprobante', parents=(left, right))
        with self.assertRaisesRegex(ValueError, 'procedencia verificada'):
            comparison_request(project, copy)
        swapped = project.add(visible_report, title='Informe con asociaciones distintas', parents=(right, left),
                              verification=(result.digest, result.input_digests[::-1], lambda: None))
        with self.assertRaisesRegex(ValueError, 'referencias de la comparación'):
            comparison_request(project, swapped)

    def test_dirac_overlap_is_scientific_evidence_even_without_common_regular_samples(self):
        project = Project()
        left = project.add(Signal([0,0],0,.5,'s',domain='continuous', metadata={'dirac_at_zero':[1,0]}))
        right = project.add(Signal([0,0],1,.5,'s',domain='continuous', metadata={'dirac_at_zero':[4,0]}))
        result = run_comparison(project, ComparisonRequest(left,right))
        self.assertEqual(result.document['metrics']['count'],0)
        self.assertEqual(result.document['impulses']['metrics']['absolute_max'],3)
        key = store_comparison(project,result)
        self.assertEqual(project.describe(key)['status'],'approximate')

    def test_invalid_comparison_parameters_are_reported_before_execution(self):
        request = {'schema': 1, 'left': 'a', 'right': 'b'}
        for change, error in (({'schema': True}, 'esquema'), ({'right': 'a'}, 'distintos'),
                              ({'alignment': 'nearest'}, 'alineación'), ({'count': True}, 'intervalo'),
                              ({'count': 1}, 'intervalo'), ({'stop': float('inf')}, 'intervalo'),
                              ({'start': 2, 'stop': 1}, 'intervalo')):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, error):
                ComparisonRequest.from_document(request | change)

    def test_physical_comparison_keeps_common_decimal_times_at_different_sample_rates(self):
        project = Project()
        metadata = {'amplitude_units': 'V', 'sample_rate_hz': 10, 'time_start_s': 0.0}
        first = project.add(Signal(np.arange(14), -6, metadata=metadata))
        slower_clock = dict(metadata, sample_rate_hz=5, time_start_s=.1)
        samples = [1, 6, 5, 7, 9, 11, 13]
        second = project.add(Signal(samples, 50, metadata=slower_clock))
        different = project.add(Signal(samples, 50, metadata=dict(slower_clock, time_start_s=.1001)))

        for left, right, error in ((first, second, 3), (second, first, -3)):
            result = run_comparison(project, ComparisonRequest(left, right, alignment='physical'))
            np.testing.assert_allclose(result.data['trace']['coordinates'], [.1, .3, .5, .7, .9, 1.1, 1.3],
                                       rtol=0, atol=3e-16)
            np.testing.assert_array_equal(result.data['trace']['error'], [0, error, 0, 0, 0, 0, 0])
            self.assertAlmostEqual(result.document['metrics']['rms'], 3 / np.sqrt(7))

        shifted = run_comparison(project, ComparisonRequest(first, different, alignment='physical'))
        self.assertEqual(shifted.document['metrics']['count'], 0)
        self.assertIsNone(shifted.document['metrics']['rms'])

    def test_saved_comparison_replays_after_binary_roundtrip_and_import(self):
        project=Project()
        left=project.add(Signal([0,1+2j,3],-2,metadata={'amplitude_units':'V'}))
        right=project.add(Signal([4+6j,3,6],-1,metadata={'amplitude_units':'V'}))
        result=run_comparison(project,ComparisonRequest(left,right))
        np.testing.assert_array_equal(result.data['trace']['coordinates'],[-1,0])
        np.testing.assert_array_equal(result.data['trace']['error'],[3+4j,0])
        self.assertAlmostEqual(result.document['metrics']['rms'],5/2**.5)
        key=store_comparison(project,result)
        from signallab_pc.cas_transfer import payload
        self.assertEqual(set(payload(project.get(key))['items']),{'metrics'})
        with TemporaryDirectory() as folder:
            path=Path(folder)/'comparison.slproj'
            session.save(path,project,session.empty_workspace())
            reopened,_=session.load(path)
            imported=Project()
            mapping=imported.incorporate(reopened,root=key)
            verified=Project.from_document(imported.document())
        restored=comparison_request(verified,mapping[key])
        self.assertEqual(restored.sources,(mapping[left],mapping[right]))
        replay=run_comparison(verified,restored)
        self.assertEqual(replay.document['metrics'],result.document['metrics'])
        self.assertEqual(replay.input_digests,result.input_digests)

    def test_catalog_and_execution_reject_incompatible_ordinate_meaning(self):
        sample=Signal([1,2,3,4],-2)
        density=Signal([1,2],0,1,'Hz',domain='frequency',metadata={
            'operation':'spectral_density','density_units':'V²/Hz','sidedness':'two-sided, FFT-shifted'})
        pairs=(
            (Signal([1],metadata={'amplitude_units':'V'}),Signal([1],metadata={'amplitude_units':'A'})),
            (dft(sample,phase_reference='sample_indices'),dft(sample,phase_reference='record_offset')),
            (density,density.copy_with(metadata={**density.metadata,'sidedness':'one-sided'})),
            (Transfer([1],[1],sample_period_s=.01),Transfer([1],[1],sample_period_s=.02)),
        )
        for a,b in pairs:
            with self.subTest(a=a.name,b=b.name):
                project=Project()
                left,right=project.add(a),project.add(b)
                self.assertFalse(compatible_descriptions(project.describe(left),project.describe(right)))
                with self.assertRaisesRegex(ValueError,'incompatibles'):
                    run_comparison(project,ComparisonRequest(left,right))
                self.assertEqual(len(project.headers()),2)

    def test_cancelled_or_tampered_result_has_no_partial_publication(self):
        project=Project()
        request=ComparisonRequest(project.add(Signal([1,2])),project.add(Signal([1,5])))
        result=run_comparison(project,request)
        event=Event()
        event.set()
        with self.assertRaises(OperationCancelled):
            store_comparison(project,result,context=ExecutionContext(cancel=event))
        result.document['metrics']['rms']=0
        with self.assertRaisesRegex(ValueError,'cambió'):
            store_comparison(project,result)
        self.assertEqual(len(project.headers()),2)

    def test_project_cli_replays_the_python_calculation_without_qt(self):
        prefix="""import importlib.abc, sys
class RejectQt(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(('PySide6','PyQt','matplotlib.backends.backend_qt')):
            raise AssertionError(fullname)
sys.meta_path.insert(0, RejectQt())
from signallab_pc.__main__ import main
raise SystemExit(main(sys.argv[1:]))
"""
        with TemporaryDirectory() as folder:
            path=Path(folder)/'project.slproj'
            request_path=Path(folder)/'request.json'
            project=Project()
            left=project.add(Signal([1,2,3],-2))
            right=project.add(Signal([2,3,4],-2))
            session.save(path,project,session.empty_workspace())
            request_path.write_text(json.dumps({'schema':1,'left':left,'right':right}),encoding='utf-8')
            def cli(*arguments):
                completed=subprocess.run([sys.executable,'-B','-X','utf8','-c',prefix,'project',*map(str,arguments)],
                                         capture_output=True,text=True,encoding='utf-8',timeout=30)
                self.assertEqual(completed.returncode,0,completed.stderr)
                return json.loads(completed.stdout)
            inspection=cli('inspect','--session',path)
            self.assertEqual([row['id'] for row in inspection['records']],[left,right])
            first=cli('compare','--session',path,'--request',request_path,'--output',path)
            replay=cli('compare','--session',path,'--record',first['result_id'],'--output',path)
            self.assertEqual(replay['metrics'],run_comparison(project,ComparisonRequest(left,right)).document['metrics'])
            self.assertEqual(replay['request_sha256'],first['request_sha256'])
            reopened,_=session.load(path)
            self.assertEqual(len(reopened.headers('calculation')),2)
