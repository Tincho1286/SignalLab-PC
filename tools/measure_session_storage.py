"""Profile the production session formats in isolated Python processes."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from check_resource_limits import peak_rss


ROOT = Path(__file__).resolve().parents[1]
RECORDS = 2


def samples(count, index):
    import numpy as np

    rng = np.random.default_rng(20261212+index)
    return rng.normal(size=count)+1j*rng.normal(size=count)


def probe(action, path, count, source):
    sys.path.insert(0,str(source))
    import numpy as np
    from signallab_pc import __version__, session
    from signallab_pc.model import Signal
    from signallab_pc.project import Project

    if action == 'write':
        project = Project()
        for index in range(RECORDS):
            project.add(Signal(samples(count,index),-index,metadata={'sample_rate_hz':8000.,'time_start_s':.25}))
    started = perf_counter()
    if action == 'write':
        session.save(path,project,session.empty_workspace())
    else:
        project, workspace = session.load(path)
    seconds = perf_counter()-started
    peak = peak_rss()
    if action == 'read':
        if workspace != session.empty_workspace() or len(project.headers()) != RECORDS:
            raise ValueError('La sesión reabierta no coincide con el perfil.')
        for index,row in enumerate(project.headers()):
            signal = project.get(row['id'])
            np.testing.assert_array_equal(signal.values,samples(count,index))
            if (signal.origin,signal.metadata['sample_rate_hz'],signal.metadata['time_start_s']) != (-index,8000.,.25):
                raise ValueError('La sesión reabierta perdió su reloj.')
    return {'seconds':seconds,'peak_rss_bytes':peak,'size_bytes':path.stat().st_size,'version':__version__}


def measure(source, count, repeats):
    env = os.environ | {'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    command = [sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),'--source',str(source),'--samples',str(count)]
    cases = {}
    with TemporaryDirectory(prefix='signallab-session-profile-') as directory:
        for extension in ('json','slproj'):
            path = Path(directory)/('study.'+extension)
            rows = {'write':[],'read':[]}
            for _ in range(repeats):
                for action,trials in rows.items():
                    output = subprocess.check_output([*command,'--probe',action,str(path)],cwd=source,env=env,timeout=120)
                    trials.append(json.loads(output))
            cases[extension] = {action:{'median_seconds':median(row['seconds'] for row in trials),
                                        'median_peak_rss_bytes':median(row['peak_rss_bytes'] for row in trials),
                                        'trials':trials} for action,trials in rows.items()}
    modules = source/'signallab_pc'
    filenames = ('project.py','session.py','atomic_file.py','project_archive.py','project_json.py','input_files.py')
    hashes = {name:sha256((modules/name).read_bytes()).hexdigest() for name in filenames if (modules/name).is_file()}
    return {'os':platform.platform(),'python':platform.python_version(),'samples_per_record':count,
            'records':RECORDS,'repeats':repeats,'source_sha256':hashes,'cases':cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--source',type=Path,default=ROOT)
    parser.add_argument('--samples',type=int,default=262144)
    parser.add_argument('--repeats',type=int,default=3)
    parser.add_argument('--probe',nargs=2,help=argparse.SUPPRESS)
    args = parser.parse_args()
    source = args.source.resolve()
    if args.samples<1 or args.repeats<1:
        parser.error('Las muestras y las repeticiones deben ser positivas.')
    if args.probe:
        action,path = args.probe
        print(json.dumps(probe(action,Path(path),args.samples,source)))
    elif args.output is not None:
        report = measure(source,args.samples,args.repeats)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    else:
        parser.error('Indicá --output.')


if __name__ == '__main__':
    main()
