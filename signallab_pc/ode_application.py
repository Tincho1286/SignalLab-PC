"""Reproducible expression-based ODE requests and project records."""

from dataclasses import dataclass
import math

import numpy as np

from .execution import ExecutionContext
from .model import Signal
from .numeric_formula import MAX_FORMULA_LENGTH, compile_numeric_formula
from .ode_numerical import ADAPTIVE_METHODS, FIXED_ORDERS, MAX_ODE_STATES, OdeEvent, OdeTrajectory, integrate_ode
from .operation_provenance import content_digest, encoded_digest, settings_digest
from .resources import ResourceLimitError
from .result_journal import snapshot
from .result_summary import number

_OPTIONS = ('steps','rtol','atol','max_step','max_steps','max_evaluations','complex_state','estimate_error')
_MAX_RECORD_VALUES = 1_000_000


@dataclass(frozen=True, slots=True)
class OdeRequest:
    expressions: tuple[str, ...]
    initial: tuple[complex, ...]
    t_span: tuple[float, float]
    method: str = 'rk45'
    settings: tuple[tuple, ...] = ()
    event_expression: str | None = None
    event_direction: int = 0

    def __post_init__(self):
        if (not isinstance(self.method,str) or self.method not in (*FIXED_ORDERS,*ADAPTIVE_METHODS)
                or not 1 <= len(self.expressions) == len(self.initial) <= MAX_ODE_STATES):
            raise ValueError('Elegí un método y cargá una ecuación y un valor inicial por estado.')
        expressions = tuple(self.expressions)
        if any(not isinstance(source,str) or not source.strip() or len(source) > MAX_FORMULA_LENGTH
               for source in expressions):
            raise ValueError('Las ecuaciones requieren fórmulas escalares de longitud válida.')
        initial = tuple(complex(value) for value in self.initial)
        if not np.isfinite(initial).all():
            raise ValueError('El estado inicial debe ser finito.')
        span = tuple(float(value) for value in self.t_span)
        if len(span) != 2 or not all(map(math.isfinite,span)):
            raise ValueError('El intervalo requiere t inicial y t final finitos.')
        settings = dict(self.settings)
        if len(settings) != len(self.settings) or settings.keys() - set(_OPTIONS):
            raise ValueError('La solicitud contiene opciones de integración desconocidas o duplicadas.')
        for key,value in settings.items():
            expected_type = bool if key in ('complex_state','estimate_error') else int if key in (
                'steps','max_steps','max_evaluations') else (int,float)
            allowed = expected_type if isinstance(expected_type,tuple) else (expected_type,)
            if type(value) not in allowed or (type(value) is float and not math.isfinite(value)):
                raise ValueError(f'La opción {key} tiene un tipo o valor incorrecto.')
        if (type(self.event_direction) is not int or self.event_direction not in (-1,0,1)
                or (self.event_expression is None and self.event_direction != 0)):
            raise ValueError('La dirección de evento requiere un cruce y vale −1, 0 o 1.')
        if self.event_expression is not None and (
            not isinstance(self.event_expression,str) or not self.event_expression.strip()
            or len(self.event_expression) > MAX_FORMULA_LENGTH
        ):
            raise ValueError('El evento requiere una fórmula escalar no vacía de longitud válida.')
        object.__setattr__(self,'expressions',expressions)
        object.__setattr__(self,'initial',initial)
        object.__setattr__(self,'t_span',span)
        object.__setattr__(self,'settings',tuple(sorted(settings.items())))

    def document(self):
        doc = {'schema':1,'expressions':list(self.expressions),'initial':[[v.real,v.imag] for v in self.initial],
               't_span':list(self.t_span),'method':self.method,'settings':dict(self.settings)}
        if self.event_expression is not None:
            doc['event'] = {'expression':self.event_expression,'direction':self.event_direction}
        return doc

    @classmethod
    def from_document(cls,doc):
        mandatory = {'schema','expressions','initial','t_span','method','settings'}
        if (not isinstance(doc,dict) or type(doc.get('schema')) is not int or doc['schema'] != 1
                or not mandatory <= doc.keys() or doc.keys() - mandatory - {'event'}
                or any(not isinstance(doc[key],list) for key in ('expressions','initial','t_span'))
                or len(doc['initial']) > MAX_ODE_STATES or not isinstance(doc['settings'],dict)):
            raise ValueError('La solicitud requiere el esquema 1, las ecuaciones, estado, intervalo y método.')
        pairs = doc['initial']
        if any(not isinstance(pair,list) or len(pair) != 2 or any(type(n) not in (float,int) for n in pair)
               for pair in pairs) or any(type(n) not in (float,int) for n in doc['t_span']):
            raise ValueError('Los estados iniciales requieren pares [real, imaginaria] y el intervalo valores reales.')
        event = doc.get('event',{})
        if not isinstance(event,dict) or ('event' in doc and (
            set(event) != {'expression','direction'} or not isinstance(event['expression'],str)
        )):
            raise ValueError('El evento requiere una expresión y su dirección.')
        return cls(tuple(doc['expressions']),tuple(complex(*v) for v in pairs),tuple(doc['t_span']),
                   doc['method'],tuple(doc['settings'].items()),event.get('expression'),event.get('direction',0))


@dataclass(frozen=True, slots=True)
class OdeExecution:
    request: OdeRequest
    trajectory: OdeTrajectory
    document: dict
    digest: str


def run_ode(request: OdeRequest, *, context=None):
    ctx = context if context is not None else ExecutionContext()
    ctx.checkpoint()
    count = len(request.initial)
    options = dict(request.settings)
    if request.method in FIXED_ORDERS:
        records = options.get('steps',0)
    else:
        records = options.get('max_steps',5000)
    if (records+1)*count > _MAX_RECORD_VALUES:
        raise ResourceLimitError(f'El resultado admite hasta {_MAX_RECORD_VALUES:,} valores de estado. Reducí el límite de pasos.')
    arguments = ('t',*(f'y{k+1}' for k in range(count)))
    evaluators = tuple(compile_numeric_formula(source,arguments) for source in request.expressions)
    if options.get('complex_state',False):
        initial = request.initial
    elif any(value.imag for value in request.initial):
        raise ValueError('El estado inicial es complejo. Activá estados complejos.')
    else:
        initial = tuple(value.real for value in request.initial)
    event = None
    if request.event_expression is not None:
        crossing = compile_numeric_formula(request.event_expression,arguments)
        event = OdeEvent(lambda t,y:crossing(t,*y),request.event_direction)
    trajectory = integrate_ode(lambda t,y:[function(t,*y) for function in evaluators],request.t_span,initial,
                               method=request.method,event=event,context=ctx,**options)
    desc = [f'Integración {request.method.upper()}',
            f'Pasos aceptados · {len(trajectory.time)-1}',
            f'Evaluaciones de la derivada · {trajectory.rhs_evaluations}',
            f'Último instante (s) · {number(trajectory.time[-1])}',
            'Motivo de terminación · '+('Evento' if trajectory.reason == 'event' else 'Extremo del intervalo'),
            'Los estados se aproximan en los instantes de integración. Para buscar una solución simbólica de una EDO, usá dsolve en el CAS.']
    if trajectory.estimated_final_error is not None:
        desc.append('Mayor error final estimado por refinamiento · '+number(np.max(trajectory.estimated_final_error)))
    if request.method in ADAPTIVE_METHODS:
        desc.append('El control adaptativo actúa sobre el error local estimado.')
    with ctx.reserve(4096+384*(trajectory.states.size+trajectory.time.size)):
        doc = request.document()
        result = {'schema':1,'kind':'numerical-ode','request':doc,'request_sha256':settings_digest(doc),
                  'time_unit':'s','trajectory':snapshot(trajectory,None),'report':'\n\n'.join(desc)}
        return OdeExecution(request,trajectory,result,encoded_digest('calculation',result,ctx.checkpoint))


def store_ode(project, execution: OdeExecution, *, context=None, tool=None):
    ctx = context if context is not None else ExecutionContext()
    ids = []
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        key = staged.add(execution.document,title='Integración numérica de EDO',operation='EDO '+execution.request.method,
                         tool=tool,verification=(execution.digest,(),ctx.checkpoint))
        if execution.request.method in FIXED_ORDERS:
            trajectory = staged.get(key)['trajectory']
            times = np.asarray(trajectory['time']['values'],dtype=float)
            states = trajectory['states']
            values = np.asarray(states['values'])
            if states['dtype'].startswith('complex'):
                values = values[:,0]+1j*values[:,1]
            data = values.reshape(states['shape'])
            if times[0] > times[-1]:
                times,data = times[::-1],data[::-1]
            step = (times[-1]-times[0])/(len(times)-1)
            for index,column in enumerate(data.T,1):
                ctx.checkpoint()
                signal = Signal(column,float(times[0]),float(step),'s',f'y{index}(t)','continuous','',
                                {'operation':'numerical_ode','method':execution.request.method,'sampled_trajectory':True})
                proof = content_digest(signal,ctx.checkpoint)
                ids.append(staged.add(signal,operation='Estado de la integración',parents=[key],tool=tool,
                                      verification=(proof,(execution.digest,),ctx.checkpoint)))
    return {'result_id':key,'signal_ids':ids,'request_sha256':execution.document['request_sha256']}
