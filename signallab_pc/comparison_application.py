"""Compare and replay two project records through the shared scientific engine."""

from dataclasses import dataclass
import math
from sys import float_info

from . import __version__
from .comparison_core import compare, compatible_descriptions, summary
from .execution import ExecutionContext
from .operation_provenance import content_digest, encoded_digest, settings_digest


_SETTINGS = {'alignment', 'start', 'stop', 'count'}


@dataclass(frozen=True, slots=True)
class ComparisonRequest:
    left: str
    right: str
    alignment: str = 'index'
    start: float = 0.
    stop: float = math.pi
    count: int = 2001

    def __post_init__(self):
        if not all(isinstance(key, str) and key for key in self.sources) or self.left==self.right:
            raise ValueError('Elegí dos registros distintos del proyecto.')
        if self.alignment not in ('index','physical'):
            raise ValueError('La alineación puede ser por índices o por reloj físico.')
        if (type(self.count) is not int or self.count<2
                or not all(type(bound) in (int,float) and -float_info.max<=bound<=float_info.max
                           for bound in (self.start,self.stop))
                or self.start>=self.stop):
            raise ValueError('El intervalo de frecuencia debe ser finito, creciente y contener al menos dos puntos.')

    @property
    def sources(self):
        return self.left,self.right

    def settings(self):
        return {'alignment':self.alignment,'start':self.start,'stop':self.stop,'count':self.count}

    @classmethod
    def from_document(cls, document):
        if (not isinstance(document,dict) or type(document.get('schema')) is not int or document['schema']!=1
                or not {'left','right'}<=document.keys()
                or not document.keys()<=_SETTINGS | {'schema','left','right'}):
            raise ValueError('La solicitud de comparación requiere el esquema 1 y dos identificadores, left y right.')
        return cls(**{key:value for key,value in document.items() if key!='schema'})


@dataclass(frozen=True, slots=True)
class ComparisonExecution:
    request: ComparisonRequest
    data: dict
    document: dict
    digest: str
    input_digests: tuple[str,str]


def run_comparison(project, request, *, context=None):
    ctx=context if context is not None else ExecutionContext()
    ctx.checkpoint(0)
    snapshot=project.snapshot()
    descriptions=tuple(snapshot.describe(key) for key in request.sources)
    if not compatible_descriptions(*descriptions):
        raise ValueError('Los registros tienen tipos, dominios, unidades, convenciones o relojes incompatibles.')
    if descriptions[0]['domain']!='discrete' and request.alignment!='index':
        raise ValueError('La alineación por reloj físico requiere dos secuencias discretas.')
    count=sum(info['count'] for info in descriptions if info['kind']=='signal') or request.count
    with ctx.reserve(4096+192*int(count)):
        inputs=tuple(snapshot.get(key) for key in request.sources)
        digests=tuple(content_digest(value,ctx.checkpoint) for value in inputs)
        data=compare(*inputs,**request.settings())
        ctx.checkpoint()
        fields=('metrics','alignment','clock_note','impulses','scope','units','domain','frequency_interval',
                'frequency_count','conditions')
        settings=request.settings()
        document={name:data[name] for name in fields if name in data}
        document.update(operation='result_comparison',schema=1,settings=settings,application_version=__version__,
                        request_sha256=settings_digest(settings),report=summary(data).plain_text(),
                        calculated_data={'source_ids':[{'result_id':key} for key in request.sources]})
        digest=encoded_digest('calculation',document,ctx.checkpoint)
    ctx.checkpoint(100)
    return ComparisonExecution(request,data,document,digest,digests)


def store_comparison(project, execution, *, context=None, tool=None):
    ctx=context if context is not None else ExecutionContext()
    with project.stage_records(before_commit=ctx.checkpoint) as staging:
        return staging.add(execution.document,title='Comparación A / B',operation='Comparación de resultados',
                           parents=execution.request.sources,tool=tool,
                           verification=(execution.digest,execution.input_digests,ctx.checkpoint))


def comparison_request(project, key):
    """Restore a request with project-local references, including after import."""
    stored, parents = project.calculation_for_replay(key, 'result_comparison')
    settings = stored.get('settings')
    if not isinstance(settings, dict) or settings.keys() != _SETTINGS or settings_digest(settings) != stored.get('request_sha256'):
        raise ValueError('La configuración de la comparación no coincide con su huella.')
    outputs = stored.get('calculated_data')
    sources = outputs.get('source_ids') if isinstance(outputs, dict) else None
    expected = [{'result_id': parent} for parent in parents]
    if len(parents) != 2 or sources != expected:
        raise ValueError('Las referencias de la comparación no coinciden con sus entradas registradas.')
    return ComparisonRequest(*parents, **settings)
