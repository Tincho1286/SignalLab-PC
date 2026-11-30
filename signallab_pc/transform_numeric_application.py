"""Shared requests and verified results for rational numerical transforms."""

from dataclasses import dataclass
import math

import numpy as np

from .execution import ExecutionContext
from .filters import Transfer
from .model import Signal
from .operation_provenance import content_digest,encoded_digest,settings_digest
from .result_journal import snapshot
from .result_summary import number
from .transform_numeric import MAX_LAPLACE_TIMES,MAX_Z_INDICES,evaluate_rational,inverse_laplace_numeric,inverse_z_numeric

_MAX_PLANE_COORDINATES=4096


@dataclass(frozen=True,slots=True)
class TransformNumericRequest:
    operation: str
    coordinates: tuple
    formal: bool = False
    radius: float | None = None
    atol: float = 1e-10
    rtol: float = 1e-7

    def __post_init__(self):
        if self.operation not in ('evaluate','inverse') or type(self.formal) is not bool:
            raise ValueError('Elegí evaluación compleja o inversión.')
        values=tuple(self.coordinates)
        if not 1<=len(values)<=_MAX_PLANE_COORDINATES:
            raise ValueError('Ingresá entre 1 y 4.096 puntos de cálculo.')
        if self.operation=='evaluate':
            if self.radius is not None:
                raise ValueError('El radio de integración pertenece a la inversa Z.')
            values=tuple(complex(value) for value in values)
        elif self.formal or any(type(value) not in (float,int) for value in values):
            raise ValueError('La inversión requiere coordenadas reales y una interpretación de convergencia.')
        if not np.isfinite(values).all():
            raise ValueError('Las coordenadas tienen que ser finitas.')
        if self.radius is not None:
            radius=float(self.radius)
            if not math.isfinite(radius) or radius<=0:raise ValueError('El radio debe ser positivo y finito.')
            object.__setattr__(self,'radius',radius)
        atol,rtol=float(self.atol),float(self.rtol)
        if not all(map(math.isfinite,(atol,rtol))) or atol<=0 or not 0<rtol<1:
            raise ValueError('Las tolerancias deben ser positivas y finitas.')
        object.__setattr__(self,'coordinates',values)
        object.__setattr__(self,'atol',atol)
        object.__setattr__(self,'rtol',rtol)

    def document(self):
        coordinate=[[value.real,value.imag] for value in self.coordinates] if self.operation=='evaluate' else list(self.coordinates)
        return {'schema':1,'operation':self.operation,'coordinates':coordinate,'formal':self.formal,
                'radius':self.radius,'atol':self.atol,'rtol':self.rtol}

    @classmethod
    def from_document(cls,doc):
        if (not isinstance(doc,dict) or set(doc)!={'schema','operation','coordinates','formal','radius','atol','rtol'}
                or type(doc['schema']) is not int or doc['schema']!=1 or not isinstance(doc['coordinates'],list)
                or len(doc['coordinates'])>_MAX_PLANE_COORDINATES):
            raise ValueError('La solicitud requiere el esquema 1 de transformadas numéricas.')
        values=doc['coordinates']
        if doc['operation']=='evaluate':
            if any(not isinstance(pair,list) or len(pair)!=2 or any(type(part) not in (int,float) for part in pair)
                   for pair in values):
                raise ValueError('Cada punto del plano se carga como par [real, imaginaria].')
            values=[complex(*pair) for pair in values]
        return cls(doc['operation'],tuple(values),doc['formal'],doc['radius'],doc['atol'],doc['rtol'])


@dataclass(frozen=True,slots=True)
class TransformNumericExecution:
    system: Transfer
    system_digest: str
    request: TransformNumericRequest
    result: object
    document: dict
    digest: str
    signal: Signal | None
    signal_digest: str | None


def _signal(system,result):
    coordinates=result.coordinates
    if not result.converged.all():
        return None
    if system.domain=='digital':
        if not np.all(np.diff(coordinates)==1):return None
        meta={'operation':'numerical_z_inverse','roc':system.roc}
        if system.sample_period_s is not None:meta['sample_rate_hz']=1/system.sample_period_s
        return Signal(result.values,int(coordinates[0]),1,'n','Inversa Z numérica','discrete',metadata=meta)
    if len(coordinates)<2 or np.any(np.diff(coordinates)<=0):return None
    step=(coordinates[-1]-coordinates[0])/(len(coordinates)-1)
    if not np.isclose(np.diff(coordinates),step,rtol=1e-12,atol=0).all():return None
    return Signal(result.values,float(coordinates[0]),float(step),'s','Laplace inversa numérica','continuous',
                  metadata={'operation':'numerical_laplace_inverse','roc':system.roc})


def run_transform_numeric(system,request,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    ctx.checkpoint()
    if not isinstance(system,Transfer) or not isinstance(request,TransformNumericRequest):
        raise TypeError('Se requiere Transfer y TransformNumericRequest.')
    source=Transfer.from_document(system.to_document())
    system_digest=content_digest(source,ctx.checkpoint)
    produced=None
    if request.operation=='evaluate':
        result=evaluate_rational(source,request.coordinates,formal=request.formal,context=ctx)
        text=[result.scope,f'Puntos dentro de la ROC · {np.count_nonzero(result.inside_roc)} / {len(result.inside_roc)}',
              f'Valores finitos · {np.count_nonzero(np.isfinite(result.values))}']
    else:
        options={'atol':request.atol,'rtol':request.rtol,'context':ctx}
        if source.domain=='analog':
            if request.radius is not None:raise ValueError('El radio sólo corresponde a la inversa Z.')
            if len(request.coordinates)>MAX_LAPLACE_TIMES:raise ValueError('La inversa de Laplace admite hasta 64 tiempos.')
            result=inverse_laplace_numeric(source,request.coordinates,**options)
        else:
            if request.radius is None:raise ValueError('Indicá el radio del contorno de integración.')
            if len(request.coordinates)>MAX_Z_INDICES or any(type(value) is not int for value in request.coordinates):
                raise ValueError('La inversa Z requiere índices enteros.')
            result=inverse_z_numeric(source,request.coordinates,request.radius,**options)
        text=[result.scope,f'Puntos dentro de tolerancia · {np.count_nonzero(result.converged)} / {len(result.converged)}',
              'Para obtener una expresión temporal cuando el motor simbólico pueda resolverla, elegí el método Algebraico en la operación Inversa.']
        finite=result.indicator[np.isfinite(result.indicator)]
        if finite.size:text.append('Mayor indicador finito · '+number(np.max(finite)))
        produced=_signal(source,result)
    payload=request.document()
    document={'schema':1,'kind':'numerical-transform','request':payload,'system_sha256':system_digest,
              'request_sha256':settings_digest(payload),'result':snapshot(result,None),'report':'\n\n'.join(text)}
    return TransformNumericExecution(source,system_digest,request,result,document,
                                     encoded_digest('calculation',document,ctx.checkpoint),produced,
                                     content_digest(produced,ctx.checkpoint) if produced is not None else None)


def store_transform_numeric(project,execution,*,system_id=None,source_id=None,context=None,tool=None):
    ctx=context if context is not None else ExecutionContext()
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        parents,proof=(),()
        if source_id is not None:
            source_digest=content_digest(staged.get(source_id),ctx.checkpoint)
            if source_digest==execution.system_digest:
                system_id=source_id
            else:
                parents,proof=(source_id,),(source_digest,)
        if system_id is None:
            system_id=staged.add(execution.system,operation='Transformada racional',parents=parents,tool=tool,
                                 verification=(execution.system_digest,proof,ctx.checkpoint))
        key=staged.add(execution.document,title='Transformada numérica',operation=execution.request.operation,
                        parents=[system_id],tool=tool,verification=(execution.digest,(execution.system_digest,),ctx.checkpoint))
        signal_id=None
        if execution.signal is not None:
            signal_id=staged.add(execution.signal,operation='Muestras verificadas de transformada inversa',
                                 parents=[key],tool=tool,verification=(execution.signal_digest,(execution.digest,),ctx.checkpoint))
    return {'system_id':system_id,'result_id':key,'signal_id':signal_id}
