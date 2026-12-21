"""Bounded simulation of state-model cascades with explicit rational clock bridges."""

from dataclasses import dataclass
from fractions import Fraction
import math

import numpy as np

from .execution import ExecutionContext
from .jobs import checkpoint
from .interpolation_kernels import linear_grid
from .matrix_document import decode_pairs,encode_pairs
from .model import Signal
from .operation_provenance import content_digest,encoded_digest,settings_digest
from .resources import ResourceLimitError
from .sampled_state import propagate_samples,state_step
from .sampling import resample_rational
from .state_grid import prepare_inputs,validate_sources
from .state_space import StateModel
from .system_clock import CLOCK_MAPPING,validate_time_step

MAX_STAGES=8
MAX_CHANNELS=8
MAX_STATES=32
MAX_COUNT=65_536
MAX_CLOCK_RATIO=128
_MAX_CYCLE_TICKS=1_000_000
_MAX_RECORDED_VALUES=1_000_000


def _units(values):
    if isinstance(values,str):
        raise ValueError('Cargá una lista de unidades por puerto.')
    units=tuple(values)
    if not 1<=len(units)<=MAX_CHANNELS or any(not isinstance(unit,str) or not unit.strip() or len(unit)>40 for unit in units):
        raise ValueError('Indicá entre 1 y 8 unidades por puerto. Usá 1 para un canal adimensional.')
    return tuple(unit.strip() for unit in units)


@dataclass(frozen=True,slots=True)
class StageContract:
    input_units: tuple[str,...]
    output_units: tuple[str,...]
    initial: tuple[complex,...] = ()

    def __post_init__(self):
        initial=tuple(complex(value) for value in self.initial)
        if len(initial)>MAX_STATES or not np.isfinite(initial).all():
            raise ValueError('El estado inicial debe ser finito y tener hasta 32 elementos.')
        object.__setattr__(self,'initial',initial)
        object.__setattr__(self,'input_units',_units(self.input_units))
        object.__setattr__(self,'output_units',_units(self.output_units))

    def document(self):
        return {'input_units':list(self.input_units),'output_units':list(self.output_units),'initial':encode_pairs([self.initial])[0]}

    @classmethod
    def from_document(cls,document):
        if (not isinstance(document,dict) or set(document)!={'input_units','output_units','initial'}
                or any(not isinstance(document[name],list) for name in ('input_units','output_units','initial'))):
            raise ValueError('El contrato de etapa requiere unidades de entrada, de salida y un estado inicial.')
        return cls(document['input_units'],document['output_units'],decode_pairs([document['initial']],MAX_STATES)[0] if document['initial'] else ())


@dataclass(frozen=True,slots=True)
class ClockBridge:
    up: int
    down: int
    method: str = 'hold'

    def __post_init__(self):
        if any(type(value) is not int or value<1 for value in (self.up,self.down)) or self.method not in ('hold','linear','polyphase'):
            raise ValueError('El puente requiere una relación positiva L/M y un método de conversión.')
        ratio=Fraction(self.up,self.down)
        if max(ratio.numerator,ratio.denominator)>MAX_CLOCK_RATIO:
            raise ResourceLimitError(f'L y M reducidos deben ser menores o iguales a {MAX_CLOCK_RATIO}.')
        object.__setattr__(self,'up',ratio.numerator)
        object.__setattr__(self,'down',ratio.denominator)

    def document(self):return {'up':self.up,'down':self.down,'method':self.method}

    @classmethod
    def from_document(cls,document):
        if not isinstance(document,dict) or set(document)!={'up','down','method'}:
            raise ValueError('El puente requiere L, M y método.')
        return cls(**document)


@dataclass(frozen=True,slots=True)
class CascadeRequest:
    stages: tuple[StageContract,...]
    bridges: tuple[ClockBridge,...]

    def __post_init__(self):
        stages,bridges=tuple(self.stages),tuple(self.bridges)
        if (not 2<=len(stages)<=MAX_STAGES or len(bridges)!=len(stages)-1
                or not all(isinstance(stage,StageContract) for stage in stages)
                or not all(isinstance(bridge,ClockBridge) for bridge in bridges)):
            raise ValueError('La cascada admite de 2 a 8 etapas y un puente explícito entre cada par.')
        for previous,current in zip(stages,stages[1:]):
            if previous.output_units!=current.input_units:
                raise ValueError('Los puertos conectados deben tener las mismas dimensiones y unidades. Agregá una etapa explícita para convertir amplitudes.')
        object.__setattr__(self,'stages',stages)
        object.__setattr__(self,'bridges',bridges)

    def document(self):
        return {'schema':1,'operation':'multirate','stages':[v.document() for v in self.stages],
                'bridges':[v.document() for v in self.bridges]}

    @classmethod
    def from_document(cls,document):
        if (not isinstance(document,dict) or set(document)!={'schema','operation','stages','bridges'} or type(document['schema']) is not int
                or document['schema']!=1 or document['operation']!='multirate'
                or not isinstance(document['stages'],list) or not 2<=len(document['stages'])<=MAX_STAGES
                or not isinstance(document['bridges'],list) or len(document['bridges'])!=len(document['stages'])-1):
            raise ValueError('Usá un documento de cascada multitasa de esquema 1.')
        return cls(tuple(map(StageContract.from_document,document['stages'])),tuple(map(ClockBridge.from_document,document['bridges'])))


@dataclass(frozen=True,slots=True)
class StageResult:
    period_s: float
    tick_stride: int
    inputs: tuple[Signal,...]
    states: tuple[Signal,...]
    outputs: tuple[Signal,...]


@dataclass(frozen=True,slots=True)
class CascadeExecution:
    request: CascadeRequest
    models: tuple[StateModel,...]
    sources: tuple[Signal,...]
    stages: tuple[StageResult,...]
    tick_s: str
    clock_cycle_ticks: int
    source_digests: tuple[str,...]
    stage_digests: tuple[tuple[tuple[str,...],...],...]

    def diagnostic(self):
        lines=[f'Tick común · {self.tick_s} s',f'Repetición del orden de eventos cada {self.clock_cycle_ticks} ticks',
               'Los relojes parten del primer instante del registro. Cuando coinciden dos actualizaciones, la etapa anterior proporciona su muestra actual.']
        for index,stage in enumerate(self.stages,1):
            lines.append(f'Etapa {index} · T = {stage.period_s:.12g} s · paso de {stage.tick_stride} ticks · {len(stage.inputs[0].values)} muestras')
        if any(bridge.method!='polyphase' and bridge.up<bridge.down for bridge in self.request.bridges):
            lines.append('Al menos un puente reduce la tasa sin un filtro antialias.')
        if any(bridge.method!='hold' for bridge in self.request.bridges):
            lines.append('Los puentes lineal y polifásico operan sobre el registro completo. Conservan el primer instante y pueden usar muestras posteriores.')
        return '\n\n'.join(lines)


def _schedule(models,request,source_count):
    periods=[Fraction(1)]
    counts=[source_count]
    for bridge in request.bridges:
        periods.append(periods[-1]*Fraction(bridge.down,bridge.up))
        counts.append((counts[-1]-1)*bridge.up//bridge.down+1)
    divider=math.lcm(*(period.denominator for period in periods))
    strides=tuple(int(period*divider) for period in periods)
    cycle=math.lcm(*strides)
    if cycle>_MAX_CYCLE_TICKS or max(counts)>MAX_COUNT:
        raise ResourceLimitError(f'La cascada admite hasta {MAX_COUNT} muestras por etapa y un ciclo común de hasta {_MAX_CYCLE_TICKS} ticks.')
    tick=Fraction(str(models[0].dt))/divider
    try:
        actual=[float(tick*stride) for stride in strides]
    except OverflowError as exc:
        raise ValueError('El período de una etapa excede el rango numérico.') from exc
    if any(period<=0 or not math.isfinite(1/period) or not math.isclose(model.dt,period,rel_tol=1e-12)
           for model,period in zip(models,actual,strict=True)):
        raise ValueError('L/M no conecta los períodos físicos de los modelos seleccionados.')
    return tick,strides,cycle,actual,counts


def _convert(previous,bridge,count):
    if bridge.up==bridge.down:
        return np.column_stack([signal.values for signal in previous])
    if bridge.method=='polyphase':
        return np.column_stack([resample_rational(signal,bridge.up,bridge.down).values[:count] for signal in previous])
    if bridge.method=='hold':
        index=np.arange(count,dtype=np.int64)*bridge.down//bridge.up
        return np.column_stack([signal.values[index] for signal in previous])
    return np.column_stack([linear_grid(signal.values,bridge.up,stride=bridge.down) for signal in previous])


def _signal_columns(values,units,kind,index,origin,period,start):
    clock={'sample_rate_hz':1/period}
    if start is not None:clock.update(time_start_s=start,time_mapping=CLOCK_MAPPING)
    return tuple(Signal(column,origin,1,'n',f'{kind}{channel} · etapa {index+1}','discrete',metadata={
                     'operation':'multirate_cascade','stage':index+1,'family':kind,**clock,
                     **({'amplitude_units':units[channel-1]} if units is not None else {})})
                 for channel,column in enumerate(values.T,1))


def run_cascade(models,sources,request,*,context=None):
    models,sources=tuple(models),tuple(sources)
    ctx=context if context is not None else ExecutionContext()
    ctx.checkpoint()
    if not isinstance(request,CascadeRequest) or len(models)!=len(request.stages) or not all(isinstance(model,StateModel) for model in models):
        raise ValueError('Cargá un modelo de estados por etapa.')
    for model,contract in zip(models,request.stages,strict=True):
        if model.dt is None:
            raise ValueError('El perfil multitasa admite modelos discretos. Discretizá primero las etapas continuas.')
        if model.states>MAX_STATES or model.inputs!=len(contract.input_units) or model.outputs!=len(contract.output_units):
            raise ValueError('Los puertos declarados deben coincidir con las dimensiones del modelo, con hasta 32 estados.')
        if contract.initial and len(contract.initial)!=model.states:
            raise ValueError('Indicá un valor inicial por estado o dejá el vector vacío para reposo.')
    if len(sources)!=models[0].inputs or any(not isinstance(signal,Signal) for signal in sources):
        raise ValueError('Cargá una señal de entrada por canal de la primera etapa.')
    if tuple(signal.metadata.get('amplitude_units','1') for signal in sources)!=request.stages[0].input_units:
        raise ValueError('Las unidades registradas de las señales no coinciden con el puerto de entrada.')
    if len({signal.metadata.get('time_start_s') is None for signal in sources})!=1:
        raise ValueError('Los canales de entrada deben compartir la información del instante inicial de su reloj.')
    if any(signal.metadata.get('sample_rate_hz') is None for signal in sources):
        raise ValueError('Registrá la frecuencia de muestreo de cada señal de entrada.')
    validate_sources(models[0],sources)
    tick,strides,cycle,periods,counts=_schedule(models,request,len(sources[0].values))
    entries=sum(count*(model.inputs+model.states+model.outputs) for count,model in zip(counts,models,strict=True))
    if entries>_MAX_RECORDED_VALUES:
        raise ResourceLimitError(f'El registro conjunto admite hasta {_MAX_RECORDED_VALUES} valores de entradas, estados y salidas.')
    bridge_temporary=max((counts[i]+counts[i+1]+20*max(bridge.up,bridge.down)+8 for i,bridge in enumerate(request.bridges)
                          if bridge.method=='polyphase' and bridge.up!=bridge.down),default=0)

    def calculate():
        from copy import deepcopy

        plant=deepcopy(models);initial_sources=deepcopy(sources)
        digest=tuple(content_digest(value,ctx.checkpoint) for value in (*plant,*initial_sources))
        grid=prepare_inputs(plant[0],initial_sources)
        values,origin,start=grid.values,int(grid.origin),grid.time_start
        results=[]
        for index,(model,contract,period,count,stride) in enumerate(zip(plant,request.stages,periods,counts,strides,strict=True)):
            checkpoint(index/len(plant))
            if index:
                bridge=request.bridges[index-1]
                values=_convert(results[-1].outputs,bridge,count)
                if bridge.up!=bridge.down:origin=0
            validate_time_step(0. if start is None else start,period,count)
            initial=np.array(contract.initial,dtype=complex) if contract.initial else np.zeros(model.states,dtype=complex)
            transition=state_step(model,model.dt,'hold')
            output,states=propagate_samples(model,transition,values,initial,progress_base=index/len(plant),progress_span=1/len(plant))
            results.append(StageResult(period,stride,_signal_columns(values,contract.input_units,'u',index,origin,period,start),
                                       _signal_columns(states,None,'x',index,origin,period,start),
                                       _signal_columns(output,contract.output_units,'y',index,origin,period,start)))
        proofs=tuple(tuple(tuple(content_digest(signal,ctx.checkpoint) for signal in group)
                           for group in (stage.inputs,stage.states,stage.outputs)) for stage in results)
        return CascadeExecution(request,plant,initial_sources,tuple(results),str(tick),cycle,digest,proofs)

    return ctx.run(calculate,work_bytes=64_000+256*(entries+bridge_temporary))


def store_cascade(project,execution,*,model_ids=(),source_ids=(),context=None,tool=None):
    ctx=context if context is not None else ExecutionContext()
    request=execution.request.document()
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        def linked(values,keys,digests,title):
            if keys and len(keys)!=len(values):
                raise ValueError('La procedencia requiere una referencia por objeto.')
            result=[]
            for index,(value,digest) in enumerate(zip(values,digests,strict=True)):
                if keys and keys[index] is not None:
                    key=keys[index]
                    if content_digest(staged.get(key),ctx.checkpoint)!=digest:
                        raise ValueError('Una entrada referenciada cambió durante la simulación.')
                else:key=staged.add(value,operation=title,tool=tool,verification=(digest,(),ctx.checkpoint))
                result.append((key,digest))
            return result

        split=len(execution.models)
        models=linked(execution.models,model_ids,execution.source_digests[:split],'Etapa de la cascada')
        sources=linked(execution.sources,source_ids,execution.source_digests[split:],'Entrada de la cascada')
        previous=sources;groups=[];result_parents={}
        for model,stage,proofs in zip(models,execution.stages,execution.stage_digests,strict=True):
            products={}
            parents=dict((model,*previous))
            for family,signals,digests in zip(('inputs','states','outputs'),(stage.inputs,stage.states,stage.outputs),proofs,strict=True):
                rows=[]
                for signal,digest in zip(signals,digests,strict=True):
                    key=staged.add(signal,operation='Simulación multitasa',parents=tuple(parents),tool=tool,
                                   verification=(digest,tuple(parents.values()),ctx.checkpoint))
                    rows.append((key,digest));result_parents[key]=digest
                products[family]=[{'result_id':key} for key,_ in rows]
                if family=='inputs':
                    parents={model[0]:model[1],**dict(rows)}
                if family=='outputs':previous=rows
            groups.append(products)
        phases=[{'period_s':stage.period_s,'tick_stride':stage.tick_stride,'count':len(stage.inputs[0].values)} for stage in execution.stages]
        document={'schema':1,'kind':'multirate-cascade','request':request,'request_sha256':settings_digest(request),
                  'tick_s':execution.tick_s,'clock_cycle_ticks':execution.clock_cycle_ticks,'stages':phases,
                  'calculated_data':{'models':[{'result_id':key} for key,_ in models],
                                     'sources':[{'result_id':key} for key,_ in sources],'stages':groups},
                  'report':execution.diagnostic()}
        digest=encoded_digest('calculation',document,ctx.checkpoint)
        result_id=staged.add(document,title='Cascada multitasa',operation='Simulación multitasa',parents=tuple(result_parents),tool=tool,
                             verification=(digest,tuple(result_parents.values()),ctx.checkpoint))
    return {'result_id':result_id,'stages':groups}
