"""Create small compatibility fixtures with the writers of published releases."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
PRODUCERS = {
    '2.0.0': ('adfad5c093a236b0565f00f5e97845acf040ec96', '2.0.0-dft.json'),
    '2.4.1': ('05ae5e238908b9bfba948a27f8123835b4d01104', '2.4.1-rf.slproj'),
    '2.5.1': ('1a8d8bebf62bd6a7f43edc416053dd44c492d751', '2.5.1-iq.slproj'),
    '2.9.10': ('fc82e6404cb778bd4eaca04dea4cb3571b52d995', '2.9.10-flow-cas.slproj'),
}


def write_fixture(source, version, target):
    sys.path.insert(0,str(source))
    from signallab_pc import __version__, session
    from signallab_pc.model import Signal
    from signallab_pc.project import Project

    if __version__ != version or not Path(session.__file__).is_relative_to(source):
        raise ValueError(f'El productor debe ejecutar las fuentes de {version}.')
    project = Project()
    workspace = session.empty_workspace()
    clock = {'sample_rate_hz':8., 'time_start_s':.25}
    signal = Signal([1,2j,3,-1],-2,name='Entrada',metadata=clock)
    if version == '2.0.0':
        from signallab_pc.filters import Transfer
        from signallab_pc.operations import dft

        parent = project.add(signal)
        project.add(dft(signal,centered=True),title='Espectro',parents=[parent],operation='DFT')
        system = Transfer([1],[1,-.5],sample_period_s=.125,roc={'mode':'left'})
        project.add(system,title='Sistema izquierdo',operation='Análisis LTI')
    elif version == '2.4.1':
        from signallab_pc.rf_network import RFNetwork
        from signallab_pc.rf_storage import store_network

        network = RFNetwork([1e6,2e6],[[[0,.5],[.5,0]],[[0,.25j],[.25j,0]]],
                            reference_ohm=[50,75],port_names=['Entrada','Salida'],name='Red de referencia')
        store_network(project,network)
    elif version == '2.5.1':
        from signallab_pc.fixed_quantization import QuantizationSpec, quantify, store_quantization
        from signallab_pc.precision import Encoding

        signal = Signal([.1,1.25,-.25,-3],-2,name='Entrada IQ',metadata=clock)
        results = quantify(signal,[QuantizationSpec(Encoding('fixed',2,6))],distributions=False)
        store_quantization(project,signal,results)
    elif version == '2.9.10':
        from signallab_pc.cas_engine import calculate
        from signallab_pc.cas_transfer import saved_answer
        from signallab_pc.workflow_application import WorkflowDefinition, run_workflow

        parent = project.add(signal)
        definition = WorkflowDefinition({'schema':1,'title':'Ida y vuelta DFT','inputs':['entrada'],
            'steps':[{'id':'espectro','operation':'dft','inputs':['entrada'],'parameters':{}},
                     {'id':'restaurada','operation':'idft','inputs':['espectro'],'parameters':{}}],
            'outputs':['restaurada']})
        run_workflow(project,definition,{'entrada':parent})
        command = 'a := 5/8 + i/4'
        answer = calculate({'cell':1,'source':command})
        state = answer.pop('state')
        key = project.add({'source':command,'cas_answer':saved_answer(answer,state,1)},operation='Resultado CAS')
        workspace.update(tabs=[['cas','worksheet']],active=0,cas={
            'version':1,'state':state,'entries':[{'cell':1,'source':command,'imported':False,
                                               'status':'done','result_id':key}],
            'input':'abs(a)','commands':[command],'draft':'','command_position':1,
            'selected':1,'math_size':17,'digits':'24','bindings':answer['variables'],
        })
    session.save(target,project,workspace)


def generate(output):
    fixtures = {}
    files = []
    with TemporaryDirectory(prefix='signallab-producers-') as scratch:
        folder = Path(scratch)
        for version,(revision,name) in PRODUCERS.items():
            source = folder/version
            source.mkdir()
            archive = folder/'source.tar'
            subprocess.run(['git','archive','--format=tar',f'--output={archive}',revision,'signallab_pc'],
                           cwd=ROOT,check=True,timeout=60)
            with tarfile.open(archive) as tar:
                tar.extractall(source,filter='data')
            target = source/name
            subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),str(target),
                            '--historical-source',str(source),'--version',version],
                           cwd=source,check=True,timeout=60)
            fixtures[name] = target.read_bytes()
            files.append({'file':name,'version':version,'commit':revision,
                          'sha256':sha256(fixtures[name]).hexdigest()})
    output.mkdir(parents=True,exist_ok=True)
    for name,data in fixtures.items():
        (output/name).write_bytes(data)
    (output/'producer-manifest.json').write_text(json.dumps({'schema':1,'files':files},indent=2)+'\n',encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--historical-source',type=Path,help=argparse.SUPPRESS)
    parser.add_argument('--version',choices=PRODUCERS,help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.historical_source is None:
        generate(args.output.resolve())
    else:
        write_fixture(args.historical_source.resolve(),args.version,args.output.resolve())


if __name__ == '__main__':
    main()
