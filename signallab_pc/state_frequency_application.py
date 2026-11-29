"""Shared MIMO response, singular gains, and transactional channel publication."""

from copy import deepcopy
from dataclasses import dataclass
import math

import numpy as np

from .execution import ExecutionContext
from .frequency_analysis import frequency_grid
from .model import Signal
from .operation_provenance import content_digest,encoded_digest,settings_digest
from .resources import ResourceLimitError
from .result_journal import snapshot
from .state_space import StateModel

_MAX_FREQUENCIES=32_768
_MAX_POINTS=524_288


@dataclass(frozen=True,slots=True)
class StateFrequencyRequest:
    start: float
    stop: float
    count: int
    normalized: bool=False

    def __post_init__(self):
        if (type(self.start) not in (int,float) or type(self.stop) not in (int,float)
                or not all(map(math.isfinite,(self.start,self.stop))) or self.start>=self.stop
                or type(self.count) is not int or not 2<=self.count<=_MAX_FREQUENCIES or type(self.normalized) is not bool):
            raise ValueError('La frecuencia requiere un intervalo creciente y de 2 a 32.768 puntos.')
        object.__setattr__(self,'start',float(self.start))
        object.__setattr__(self,'stop',float(self.stop))

    def document(self):
        return {'schema':1,'operation':'frequency','start':self.start,'stop':self.stop,'count':self.count,'normalized':self.normalized}

    @classmethod
    def from_document(cls,document):
        if (not isinstance(document,dict) or set(document)!={'schema','operation','start','stop','count','normalized'}
                or type(document['schema']) is not int or document['schema']!=1 or document['operation']!='frequency'):
            raise ValueError('La respuesta MIMO requiere una solicitud de esquema 1.')
        return cls(document['start'],document['stop'],document['count'],document['normalized'])


@dataclass(frozen=True,slots=True)
class StateFrequencyExecution:
    model: StateModel
    model_digest: str
    request: StateFrequencyRequest
    omega: np.ndarray
    response: np.ndarray
    singular_values: np.ndarray
    units: str
    document: dict
    channel_data: tuple


def run_state_frequency(model,request,*,context=None):
    if not isinstance(model,StateModel) or not isinstance(request,StateFrequencyRequest):
        raise TypeError('Se requiere un modelo de estados y una solicitud de frecuencia.')
    if request.normalized and model.dt is None:
        raise ValueError('El modelo continuo usa rad/s.')
    entries=request.count*model.outputs*model.inputs
    if entries>_MAX_POINTS:raise ResourceLimitError(f'El perfil MIMO admite hasta {_MAX_POINTS} valores de canal en conjunto.')
    ctx=context if context is not None else ExecutionContext()

    def calculate():
        source=deepcopy(model)
        model_digest=content_digest(source,ctx.checkpoint)
        omega=frequency_grid(request.start,request.stop,request.count)
        response,singular=source.frequency_study(omega,normalized=request.normalized)
        unit='rad/muestra' if request.normalized else 'rad/s'
        channels=[]
        missing=0
        for i in range(source.outputs):
            for j in range(source.inputs):
                ctx.checkpoint()
                values=response[:,i,j]
                finite=np.isfinite(values)
                missing+=int(np.count_nonzero(~finite))
                if finite.all():
                    meta={'operation':'state_space_frequency','system_domain':source.domain,'dt':source.dt,
                          'convention':'C*(zI-A)^-1*B+D' if source.dt is not None else 'C*(sI-A)^-1*B+D'}
                    product=Signal(values,request.start,(request.stop-request.start)/(request.count-1),unit,
                                   f'H{i+1},{j+1}','frequency',metadata=meta)
                    digest=content_digest(product,ctx.checkpoint)
                else:
                    product={'omega':omega.tolist(),'units':unit,'response':[[float(v.real),float(v.imag)] if good else None for v,good in zip(values,finite)],
                             'output':i+1,'input':j+1,'scope':'null = singular o no representable'}
                    digest=encoded_digest('calculation',product,ctx.checkpoint)
                channels.append((i,j,product,digest))
        report=(f'{source.outputs} × {source.inputs} canales · {request.count} frecuencias\nPuntos de canal no finitos: {missing}\n\n'
                'La vista conjunta muestra hasta 16 canales. El selector permite ver cualquiera de ellos. '
                'Los puntos singulares se conservan como no disponibles. σ₁ es la máxima ganancia de la matriz para entradas de norma unitaria.')
        document={'schema':1,'kind':'mimo-frequency','request':request.document(),'request_sha256':settings_digest(request.document()),
                  'model_sha256':model_digest,'report':report,
                  'omega':snapshot(omega,None),'singular_values':snapshot(singular,None),'units':unit}
        return StateFrequencyExecution(source,model_digest,request,omega,response,singular,unit,document,tuple(channels))

    return ctx.run(calculate,work_bytes=32_000+320*(entries+request.count*(1+min(model.inputs,model.outputs)))+256*model.states**2)


def store_state_frequency(project,execution,*,model_id=None,source_parent=None,context=None,tool=None):
    ctx=context if context is not None else ExecutionContext()
    document=dict(execution.document)
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        if model_id is None:
            parents=(source_parent,) if source_parent is not None else ()
            parent_proofs=tuple(content_digest(staged.get(key),ctx.checkpoint) for key in parents)
            model_id=staged.add(execution.model,operation='Modelo para respuesta MIMO',parents=parents,tool=tool,
                                verification=(execution.model_digest,parent_proofs,ctx.checkpoint))
        ids={};proofs={model_id:execution.model_digest}
        for i,j,product,digest in execution.channel_data:
            key=staged.add(product,title=f'H{i+1},{j+1}',operation='Respuesta de canal MIMO',parents=[model_id],tool=tool,
                           verification=(digest,(execution.model_digest,),ctx.checkpoint))
            ids[f'y{i+1}/u{j+1}']={'result_id':key}
            proofs[key]=digest
        document['calculated_data']={**ids,'omega':document['omega'],'singular_values':document['singular_values'],'units':execution.units}
        digest=encoded_digest('calculation',document,ctx.checkpoint)
        report=staged.add(document,title='Ganancias por valores singulares',operation='Respuesta MIMO',parents=tuple(proofs),tool=tool,
                          verification=(digest,tuple(proofs.values()),ctx.checkpoint))
    return {'model_id':model_id,'result_id':report,'channels':ids}
