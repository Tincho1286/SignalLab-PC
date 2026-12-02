"""Execute and store nominal loop studies independently of Qt."""

from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from .execution import ExecutionContext
from .filters import Transfer
from .loop_parameter_study import study_parameter
from .loop_sensitivity import analyze_loop
from .operation_provenance import content_digest,encoded_digest,settings_digest
from .result_journal import snapshot
from .result_summary import number
from .root_locus import study

def locus_report(result):
    values=[f'Realimentación negativa · D + K·N = 0 · {len(result.gains)} valores de K',
            f'Intervalos con enlace indeterminado · {np.count_nonzero(result.uncertain_links)}',
            'El trazado usa la derivada de cada polo respecto de K. Cuando no se acredita un enlace entre dos ganancias, la figura conserva ambos conjuntos de polos y corta las líneas.']
    values.extend(f'Posible raíz múltiple · K = {number(gain)} · polo {number(pole)}' for gain,pole in result.multiple_roots)
    values.extend(f'Pérdida de grado · K = {number(gain)} · al menos una rama pasa por infinito' for gain in result.singular_gains)
    if result.asymptote_center is not None:
        values.append('Centro de asíntotas · '+number(result.asymptote_center)+'\nÁngulos (rad) · '+', '.join(map(number,result.asymptote_angles)))
    return '\n\n'.join(values)


def sensitivity_report(result,*,title='Sensibilidad del lazo nominal con realimentación negativa',interpretation=None):
    if interpretation is None:
        interpretation=('S mide la transmisión de perturbaciones sumadas a la salida. T mide el seguimiento de la '
                        'referencia e indica el módulo de la transmisión del ruido de medición. P·S corresponde '
                        'a perturbaciones a la entrada de la planta.')
    lines=[title,result.stability,interpretation,
           'Las curvas evalúan las expresiones racionales sobre la frontera de Fourier. En un canal causal inestable son valores algebraicos. Los máximos corresponden a la malla evaluada.']
    for key,(frequency,peak) in result.peaks.items():
        lines.append(f'Máximo observado de |{key}| · {number(peak)} en {number(frequency)} {result.units}')
    if result.separation is not None:
        lines.append('Menor distancia observada de K·P al punto −1 · '+number(result.separation))
    if result.margin is not None:
        lines.append('Distancia firmada de los polos de los canales hasta la frontera · '+number(result.margin))
    return '\n\n'.join(lines)


def parameter_report(result):
    from collections import Counter

    counts=Counter(result.classifications)
    design='Barrido regular' if result.diagnostic['generation']['method']=='sweep' else 'Muestreo uniforme'
    rows=[f'{design} de {result.parameter} · {len(result.values)} escenarios',result.diagnostic['scope']]
    rows.extend(f'{state} · {count}' for state,count in counts.items())
    for key,peaks in (('S',result.peak_s),('T',result.peak_t)):
        if np.isfinite(peaks).any():
            index=int(np.nanargmax(peaks))
            rows.append(f'Mayor |{key}| observado · {number(peaks[index])} con {result.parameter} = {number(result.values[index])}')
    return '\n\n'.join(rows)


_REQUIRED={'locus':{'start','stop','count'},'sensitivity':{'gain'},
           'parameter':{'gain','lower','upper','count'}}
_TITLES={'locus':'Lugar de raíces','sensitivity':'Sensibilidad del lazo','parameter':'Variación de un parámetro'}


@dataclass(frozen=True,slots=True)
class LoopRequest:
    operation: str
    options: dict
    frequencies: tuple[float,...] | None = None

    def __post_init__(self):
        if not isinstance(self.operation,str) or self.operation not in _REQUIRED or not isinstance(self.options,dict):
            raise ValueError('Elegí un lugar de raíces, sensibilidad o estudio de un parámetro.')
        required=_REQUIRED[self.operation]
        optional={'coefficient','seed'} if self.operation=='parameter' else set()
        if not required<=self.options.keys()<=required|optional:
            raise ValueError('Los parámetros no corresponden al estudio de lazo solicitado.')
        options={}
        for key,value in self.options.items():
            if key in ('count','coefficient','seed'):
                if key in optional and value is None:
                    options[key]=None
                    continue
                if not isinstance(value,(int,np.integer)) or isinstance(value,bool):
                    raise ValueError(f'{key} debe ser entero.')
                options[key]=int(value)
            else:
                if not isinstance(value,(float,int,np.floating,np.integer)) or isinstance(value,bool) or not np.isfinite(float(value)):
                    raise ValueError(f'{key} debe ser real y finito.')
                options[key]=float(value)
        object.__setattr__(self,'options',MappingProxyType(options))
        if self.operation=='locus':
            if self.frequencies is not None:
                raise ValueError('El lugar de raíces usa un intervalo de ganancias.')
            return
        minimum,maximum=(2,2048) if self.operation=='parameter' else (1,16384)
        if not isinstance(self.frequencies,(tuple,list,np.ndarray)) or not minimum<=len(self.frequencies)<=maximum:
            raise ValueError(f'El estudio requiere entre {minimum} y {maximum} frecuencias.')
        grid=np.asarray(self.frequencies)
        if grid.dtype.kind not in 'fiu' or grid.ndim!=1 or not np.isfinite(grid).all():
            raise ValueError('Ingresá una lista de frecuencias reales y finitas.')
        object.__setattr__(self,'frequencies',tuple(map(float,grid)))

    @classmethod
    def from_document(cls,document):
        if (not isinstance(document,dict) or type(document.get('schema')) is not int or document['schema']!=1
                or not document.keys()<={'schema','operation','options','frequencies'}):
            raise ValueError('La solicitud de estudio de lazo requiere el esquema 1.')
        return cls(document.get('operation'),document.get('options'),document.get('frequencies'))


@dataclass(frozen=True,slots=True)
class LoopRun:
    result: object
    report: str
    document: dict
    transfers: dict
    source_sha256: str


def run_loop(system,request,*,context=None):
    if not isinstance(system,Transfer) or not isinstance(request,LoopRequest):
        raise TypeError('El estudio requiere una transferencia y una solicitud de lazo.')
    ctx=context if context is not None else ExecutionContext()
    operation=request.operation
    settings={'schema':1,'operation':operation,'options':dict(request.options),'frequencies':request.frequencies}
    request_digest=settings_digest(settings)
    source_digest=content_digest(system,ctx.checkpoint)
    transfers={}
    if operation=='locus':
        count=request.options['count']
        order=min(65,max(len(system.b),len(system.a)+system.advance))
        estimated=8192+320*order*(min(count,16384)+order) if type(count) is int and count>=2 else 8192
        result=ctx.run(lambda:study(system,**request.options),work_bytes=estimated)
        report,payload=locus_report(result),result
    elif operation=='parameter':
        result=study_parameter(system,frequencies=request.frequencies,context=ctx,**request.options)
        report,payload=parameter_report(result),result
        estimated=8192+512*len(request.frequencies)+512*len(result.values)
    else:
        estimated=8192+1024*len(request.frequencies)+384*min(65,max(len(system.a),len(system.b)))**2
        result=ctx.run(lambda:analyze_loop(system,request.options['gain'],request.frequencies),work_bytes=estimated)
        report,transfers=sensitivity_report(result),result.transfers
        payload={name:getattr(result,name) for name in ('omega','tracks','peaks','stability','margin','separation','units')}
    data=ctx.run(lambda:snapshot(payload,None),work_bytes=estimated)
    if content_digest(system,ctx.checkpoint)!=source_digest:
        raise ValueError('La transferencia cambió durante el estudio.')
    return LoopRun(result,report,{'schema':1,'request':settings,'request_sha256':request_digest,
                                 'source_sha256':source_digest,'report':report,'result':data},transfers,source_digest)


def store_loop(project,run,*,source_id=None,tool=None,context=None):
    ctx=context if context is not None else ExecutionContext()
    if settings_digest(run.document['request'])!=run.document['request_sha256']:
        raise ValueError('La solicitud cambió después del cálculo.')
    title=_TITLES[run.document['request']['operation']]
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        parents=(source_id,) if source_id else ()
        digests=(run.source_sha256,) if source_id else ()
        systems={}
        for name,transfer in run.transfers.items():
            digest=content_digest(transfer,ctx.checkpoint)
            key=staged.add(transfer,operation=title,parents=parents,tool=tool,
                           verification=(digest,digests,ctx.checkpoint))
            systems[name]=(key,digest)
        identifiers={name:key for name,(key,_) in systems.items()}
        document=dict(run.document)
        if identifiers:
            document['calculated_data']={name:{'result_id':key} for name,key in identifiers.items()}
        digest=encoded_digest('calculation',document,ctx.checkpoint)
        key=staged.add(document,title=title,operation=title,parents=(*parents,*identifiers.values()),tool=tool,
                       verification=(digest,(*digests,*(value[1] for value in systems.values())),ctx.checkpoint))
    return {'result_id':key,'systems':identifiers,'request_sha256':document['request_sha256']}
