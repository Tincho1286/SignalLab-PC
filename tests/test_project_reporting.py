from base64 import b64decode
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np

from signallab_pc import session
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.project_reporting import build_report, export_report
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow


EXAMPLES=Path(__file__).resolve().parents[1]/'docs/engineering/phase_09/examples'


class ReportMarkup(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.tags=[]
        self.images=[]
        self.links=[]
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attrs=dict(attrs)
        if tag=='img':
            self.images.append(attrs['src'])
        if tag=='a':
            self.links.append(attrs['href'])


class ProjectReportingTests(unittest.TestCase):
    def test_fir_report_is_regenerable_and_preserves_measurements_and_equations(self):
        project=Project()
        source=project.add(Signal([1,0,0,0],-2,metadata={'sample_rate_hz':32.,'time_start_s':.125,
                                                       'amplitude_units':'V'}))
        definition=WorkflowDefinition(json.loads((EXAMPLES/'filter-analysis.json').read_text(encoding='utf-8')))
        receipt=run_workflow(project,definition,{'original':source})
        with TemporaryDirectory() as folder:
            base=Path(folder)
            session.save(base/'session.slproj',project,session.empty_workspace())
            reopened,_=session.load(base/'session.slproj')
            original=build_report(project,receipt.result_id)
            document=export_report(reopened,receipt.result_id,base/'report.json')
            self.assertEqual(document,original)
            self.assertEqual(json.loads((base/'report.json').read_text(encoding='utf-8'))['root'],receipt.result_id)
            export_report(reopened,receipt.result_id,base/'report.html')
            markup=(base/'report.html').read_text(encoding='utf-8')
        data={record['header']['id']:record for record in document['records']}
        measured=data[receipt.outputs['measures']]
        self.assertIn('V',measured['fields'].values())
        self.assertEqual(measured['description']['status'],'measured')
        self.assertIn(receipt.outputs['filter'],data[receipt.outputs['filtered']]['inputs'])
        self.assertAlmostEqual(project.get(receipt.outputs['measures'])['energy'],1/9+3/(2*math.pi**2),delta=1e-14)
        self.assertIn('rad/muestra',markup)
        self.assertIn('Σ',markup)
        self.assertIn('Huella científica registrada',markup)
        chart=ReportMarkup(markup)
        self.assertTrue(chart.images)
        self.assertTrue(all(b64decode(uri.split(',',1)[1]).startswith(b'\x89PNG\r\n\x1a\n') for uri in chart.images))
        self.assertTrue(all(link.startswith('#record-') for link in chart.links))

    def test_report_escapes_text_and_limits_previews_without_changing_record(self):
        project=Project()
        samples=np.zeros(1000)
        samples[699]=10
        source=project.add(Signal(samples,-10),title='<script>title</script>')
        project.organize(source,description='<img src="file:///sensible">')
        with TemporaryDirectory() as folder:
            path=Path(folder)/'report.html'
            document=export_report(project,source,path)
            markup=path.read_text(encoding='utf-8')
        record=document['records'][0]
        self.assertEqual(len(record['table']['values']),16)
        self.assertEqual(record['table']['count'],1000)
        self.assertIn([689,10,0],record['figure']['values'])
        self.assertLessEqual(len(record['figure']['values']),360)
        self.assertEqual(project.get(source).values.size,1000)
        decoded=ReportMarkup(markup)
        self.assertNotIn('script',decoded.tags)
        self.assertEqual(len(decoded.images),1)
        self.assertIn('&lt;script&gt;title&lt;/script&gt;',markup)

    def test_cancelled_report_keeps_previous_export(self):
        from signallab_pc.project_reporting import _html_article

        project=Project()
        source=project.add(Signal([1,2]))
        cancelled=Event()
        context=ExecutionContext(cancel=cancelled)
        def cancel_after_render(*args):
            output=_html_article(*args)
            cancelled.set()
            return output
        with TemporaryDirectory() as folder:
            path=Path(folder)/'report.html'
            path.write_bytes(b'Previous report')
            with patch('signallab_pc.project_reporting._html_article',side_effect=cancel_after_render):
                with self.assertRaises(OperationCancelled):
                    export_report(project,source,path,context=context,figures=False)
            self.assertEqual(path.read_bytes(),b'Previous report')

    def test_cli_exports_without_qt_and_protects_source_session(self):
        bootstrap="""import importlib.abc, sys
class RejectQt(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(('PySide6', 'PyQt', 'matplotlib.backends.backend_qt')):
            raise AssertionError(fullname)
        if '--no-figures' in sys.argv and fullname.startswith('matplotlib'):
            raise AssertionError(fullname)
sys.meta_path.insert(0, RejectQt())
from signallab_pc.__main__ import main
raise SystemExit(main(sys.argv[1:]))
"""
        project=Project()
        key=project.add(Signal([1,2j]))
        with TemporaryDirectory() as folder:
            source=Path(folder)/'project.slproj'
            target=Path(folder)/'report.html'
            session.save(source,project,session.empty_workspace())
            content=source.read_bytes()
            command=[sys.executable,'-B','-X','utf8','-c',bootstrap,'project','report','--session',str(source),
                     '--record',key,'--output']
            result=subprocess.run([*command,str(target)],capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['result_id'],key)
            self.assertTrue(ReportMarkup(target.read_text(encoding='utf-8')).images)
            data_path=Path(folder)/'report.json'
            plain=subprocess.run([*command,str(data_path),'--no-figures'],capture_output=True,text=True,
                                 encoding='utf-8',timeout=30)
            self.assertEqual(plain.returncode,0,plain.stderr)
            entry,=json.loads(data_path.read_bytes())['records']
            self.assertIsNone(entry['figure'])
            self.assertEqual(entry['table']['values'],[[0,1.,0.],[1,0.,2.]])
            result=subprocess.run([*command,str(source)],capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(result.returncode,1,result.stderr)
            self.assertEqual(source.read_bytes(),content)

    def test_notebook_runs_as_plain_python_and_preserves_both_disciplines(self):
        notebook=EXAMPLES/'proyecto-fir.ipynb'
        bootstrap="""import json, sys
from pathlib import Path
data=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
scope={'__name__':'__main__'}
for cell in data['cells']:
    if cell['cell_type']=='code':
        exec(compile(''.join(cell['source']),cell['id'],'exec'),scope)
assert not any(name.startswith(('PySide6','PyQt')) for name in sys.modules)
"""
        with TemporaryDirectory() as folder:
            env={**os.environ,'SIGNALLAB_NOTEBOOK_OUTPUT':folder,'MPLBACKEND':'Agg'}
            completed=subprocess.run([sys.executable,'-B','-X','utf8','-c',bootstrap,str(notebook)],
                                     cwd=EXAMPLES.parents[3],env=env,capture_output=True,
                                     text=True,encoding='utf-8',timeout=45)
            self.assertEqual(completed.returncode,0,completed.stderr)
            folder=Path(folder)
            required={'filtro.html','campaña.html','proyecto.slproj','monte-carlo'}
            self.assertTrue(required<={path.name for path in folder.iterdir()})
            project,_=session.load(folder/'proyecto.slproj')
            reports=[project.get(row['id']).get('operation') for row in project.headers('calculation')]
            self.assertIn('monte_carlo',reports)
            self.assertIn('project_workflow',reports)
            html=(folder/'campaña.html').read_text(encoding='utf-8')
            self.assertIn('Estimaciones por escenario',html)
            self.assertIn('Intervalo',html)
