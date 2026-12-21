"""Headless MIMO simulation of recorded inputs and atomic trajectory publication."""

from copy import deepcopy
from dataclasses import dataclass

import numpy as np

from .execution import ExecutionContext
from .matrix_document import decode_pairs, encode_pairs
from .model import Signal
from .operation_provenance import content_digest, encoded_digest, settings_digest
from .state_grid import prepare_inputs,validate_sources
from .state_response_studies import simulate
from .state_space import StateModel


MAX_INITIAL_VALUES = 4096


@dataclass(frozen=True, slots=True)
class SimulationRequest:
    initial: tuple[complex, ...] = ()
    interpolation: str = 'hold'
    separate: bool = False

    def __post_init__(self):
        initial = tuple(complex(value) for value in self.initial)
        if not np.isfinite(initial).all() or self.interpolation not in ('hold','linear') or type(self.separate) is not bool:
            raise ValueError('La simulación requiere estado finito, retención admitida y modo de separación booleano.')
        object.__setattr__(self,'initial',initial)

    def document(self):
        return {'schema':1,'operation':'simulate','initial':encode_pairs([self.initial])[0],
                'interpolation':self.interpolation,'separate':self.separate}

    @classmethod
    def from_document(cls,document):
        fields = {'schema','operation','initial','interpolation','separate'}
        if (not isinstance(document,dict) or set(document) != fields or type(document['schema']) is not int
                or document['schema'] != 1 or document['operation'] != 'simulate'
                or not isinstance(document['initial'],list)):
            raise ValueError('La simulación requiere una solicitud de esquema 1.')
        values = (tuple(decode_pairs([document['initial']],MAX_INITIAL_VALUES)[0])
                  if document['initial'] else ())
        return cls(values,document['interpolation'],document['separate'])


@dataclass(frozen=True, slots=True)
class SimulationExecution:
    request: SimulationRequest
    run: dict
    source_digests: tuple[str, ...]
    transition_digest: str
    signals: dict[tuple, tuple[Signal, ...]]
    signal_digests: dict[tuple, tuple[str, ...]]


def _products(run):
    grid = run['grid']
    hold = run['input_hold']
    clock = {'sample_rate_hz':1/grid.step}
    if grid.time_start is not None:
        clock['time_start_s'] = grid.time_start
    for index,component in enumerate(run['components']):
        inputs = np.zeros_like(grid.values) if index==2 else grid.values
        for family,values,prefix in [('outputs',component['output'],'y'),('states',component['states'],'x'),('inputs',inputs,'u')]:
            signals = []
            for channel,column in enumerate(values.T,1):
                name = f'{prefix}{channel}'+(' · '+component['name'] if len(run['components']) > 1 else '')
                meta = dict(clock,operation='state_simulation_'+family,component=component['name'],input_hold=hold)
                if family=='inputs':
                    units=grid.sources[channel-1].metadata.get('amplitude_units')
                    if isinstance(units,str) and units:
                        meta['amplitude_units']=units
                if family=='inputs' and not grid.discrete:
                    meta.update(operation='response_input',input_interpolation='linear' if hold=='FOH' else 'hold')
                signals.append(Signal(column,grid.origin,1 if grid.discrete else grid.step,'n' if grid.discrete else 's',
                                      name,'discrete' if grid.discrete else 'continuous','',meta))
            yield (index,family),tuple(signals)


def run_state_simulation(model, sources, request: SimulationRequest, *, context=None):
    ctx = context if context is not None else ExecutionContext()
    ctx.checkpoint()
    if not isinstance(model,StateModel) or not isinstance(request,SimulationRequest):
        raise TypeError('La simulación requiere StateModel y SimulationRequest.')
    if len(sources) != model.inputs or any(not isinstance(source,Signal) for source in sources):
        raise ValueError('Se requiere una señal por entrada del modelo.')
    validate_sources(model,sources)
    steps = len(sources[0].values)
    channels = model.states+model.inputs+model.outputs
    multiple = 3 if request.separate else 1
    field_entries = sum(value.size for value in (model.A,model.B,model.C,model.D))
    propagation = (model.states+2*model.inputs)**2 if model.dt is None else 0
    work_bytes = 8192 + 128*(steps*channels*multiple+field_entries+propagation)

    def calculate():
        source_model = deepcopy(model)
        inputs = tuple(deepcopy(source) for source in sources)
        grid = prepare_inputs(source_model,inputs)
        initial = request.initial if request.initial else np.zeros(source_model.states)
        digests = tuple(content_digest(source,ctx.checkpoint) for source in (source_model,*inputs))
        run = simulate(source_model,grid,initial,request.separate,interpolation=request.interpolation)
        signals = dict(_products(run))
        proofs = {key:tuple(content_digest(signal,ctx.checkpoint) for signal in channels)
                  for key,channels in signals.items()}
        return SimulationExecution(request,run,digests,content_digest(run['transition'],ctx.checkpoint),signals,proofs)

    return ctx.run(calculate,work_bytes=work_bytes)


def store_state_simulation(project, execution: SimulationExecution, *, model_id=None, model_parent=None,
                           source_ids=(), source_parents=(), context=None, tool=None):
    ctx = context if context is not None else ExecutionContext()
    run = execution.run
    grid, model = run['grid'],run['model']
    request = execution.request.document()
    request_sha = settings_digest(request)
    input_ids, output_ids = [],{}
    model_sha,*input_shas = execution.source_digests
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        def add_input(source, digest, parent_ids, label):
            parents = [staged.get(key) for key in parent_ids]
            proofs = tuple(encoded_digest('calculation',parent,ctx.checkpoint) if isinstance(parent,dict)
                           else content_digest(parent,ctx.checkpoint) for parent in parents)
            return staged.add(source,operation=label,parents=parent_ids,tool=tool,
                              verification=(digest,proofs,ctx.checkpoint))

        if not model_id:
            model_id = add_input(model,model_sha,[model_parent] if model_parent else [],'Modelo para simulación')
        for index,(signal,proof) in enumerate(zip(grid.sources,input_shas,strict=True)):
            reference = source_ids[index] if index < len(source_ids) else None
            parent_ids = source_parents[index] if index < len(source_parents) else ()
            input_ids.append(reference or add_input(signal,proof,parent_ids,'Entrada de la simulación'))
        hold = run['input_hold']
        transition_id = model_id
        if not grid.discrete:
            transition_id = staged.add(run['transition'],operation=f'Realización {hold} de estados',parents=[model_id],
                                       tool=tool,verification=(execution.transition_digest,(model_sha,),ctx.checkpoint))
        input_proofs = {}
        for key,digest in zip((model_id,*input_ids,transition_id),
                              (model_sha,*input_shas,execution.transition_digest),strict=True):
            if input_proofs.setdefault(key,digest) != digest:
                raise ValueError('Una referencia indica dos entradas con contenido diferente.')
        document = {
            'schema':1,'kind':'state-simulation','request':request,'request_sha256':request_sha,
            'step_s':grid.step,'first_coordinate':grid.origin,'time_start_s':grid.time_start,
            'count':len(grid.axis),'input_hold':hold,'domain':model.domain,
            'components':[c['name'] for c in run['components']],
            'report':f'Simulación en espacio de estados\n\n{len(grid.axis)} puntos · {hold}\n'
                     f'Primera coordenada · {grid.origin}\nPeríodo o paso · {grid.step} s',
            'calculated_data':{'model':{'result_id':model_id},'transition':{'result_id':transition_id},
                               'inputs':[{'result_id':key} for key in input_ids]},
        }
        if hold=='FOH':
            document['physical_propagation'] = {'left':encode_pairs(run['propagation'].left),
                                                'right':encode_pairs(run['propagation'].right),
                                                'coordinates':'x[k]=q[k]+Γ₁·u[k]'}
        proof = encoded_digest('calculation',document,ctx.checkpoint)
        record = staged.add(document,title='Simulación de estados',operation='Simulación MIMO',parents=input_proofs,
                            tool=tool,verification=(proof,tuple(input_proofs.values()),ctx.checkpoint))
        for group, signals in execution.signals.items():
            output_ids[group] = tuple(staged.add(signal,operation='Trayectoria de simulación',parents=[record],
                                                 tool=tool,verification=(digest,(proof,),ctx.checkpoint))
                                      for signal,digest in zip(signals,execution.signal_digests[group],strict=True))
        references = {f'{index}:{family}':[{'result_id':value} for value in ids]
                      for (index,family),ids in output_ids.items()}
        report = {'schema':1,'kind':'state-trajectories',
                  'report':document['report'],'calculated_data':{'simulation':{'result_id':record},
                                                                'trajectories':references}}
        parents = [record,*[key for ids in output_ids.values() for key in ids]]
        digests = (proof,*[digest for group in output_ids for digest in execution.signal_digests[group]])
        report_id = staged.add(report,title='Informe de simulación de estados',operation='Simulación MIMO',
                               parents=parents,tool=tool,
                               verification=(encoded_digest('calculation',report,ctx.checkpoint),digests,ctx.checkpoint))
    return {'model_id':model_id,'transition_id':transition_id,'result_id':record,'report_id':report_id,'outputs':output_ids,
            'input_ids':tuple(input_ids),'request_sha256':request_sha}
