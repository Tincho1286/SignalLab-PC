"""Causal block processing with explicit rate phase and immutable state."""

from dataclasses import dataclass, field
import math

import numpy as np
from scipy.signal import firwin

from .execution import ExecutionContext
from .operation_provenance import settings_digest
from .resources import ResourceLimitError


MAX_FACTOR = 1024
MAX_TAPS = 8193
MAX_BLOCK = 131072
MAX_OUTPUT = 262144
MAX_PRODUCTS = 8_388_608


def _factor(value):
    if type(value) is not int or not 1<=value<=MAX_FACTOR:
        raise ValueError(f'Los factores de tasa deben ser enteros entre 1 y {MAX_FACTOR}.')
    return value


def _samples(values, limit, description):
    # Require a sized record so memory admission can precede the array conversion.
    if not isinstance(values,(tuple,list,np.ndarray)) or len(values)>limit:
        raise ResourceLimitError(f'{description} admite hasta {limit} muestras.')
    result=np.asarray(values,dtype=np.complex128)
    if result.ndim!=1 or not np.isfinite(result).all():
        raise ValueError(f'{description} requiere un vector unidimensional finito.')
    return result


@dataclass(frozen=True, slots=True)
class PolyphasePlan:
    up: int
    down: int
    taps: tuple
    phase: int = 0
    _digest: str = field(init=False,repr=False,compare=False)

    def __post_init__(self):
        _factor(self.up)
        _factor(self.down)
        if type(self.phase) is not int or not 0<=self.phase<self.down:
            raise ValueError('La fase debe ser un índice en la rejilla intermedia, entre 0 y M−1.')
        values=_samples(self.taps,MAX_TAPS,'El FIR polifásico')
        if not len(values):
            raise ValueError('El FIR polifásico debe contener coeficientes.')
        object.__setattr__(self,'taps',tuple(map(complex,values)))
        object.__setattr__(self,'_digest',settings_digest({'up':self.up,'down':self.down,'phase':self.phase,
                               'taps':[(value.real,value.imag) for value in self.taps]}))

    @classmethod
    def antialias(cls,up,down,*,half_width=10,beta=5.,phase=0):
        _factor(up)
        _factor(down)
        if type(half_width) is not int or half_width<1 or not math.isfinite(beta) or beta<0:
            raise ValueError('Ingresá una semilongitud entera y un β de Kaiser finito y no negativo.')
        maximum=max(up,down)
        length=2*half_width*maximum+1
        if length>MAX_TAPS:
            raise ResourceLimitError(f'El FIR antialias admite hasta {MAX_TAPS} coeficientes.')
        taps=(1.,) if maximum==1 else tuple(up*firwin(length,1/maximum,window=('kaiser',beta)))
        return cls(up,down,taps,phase)

    @property
    def history_limit(self):
        return (len(self.taps)+self.up-2)//self.up

    @property
    def digest(self):
        return self._digest

    def start(self,history=()):
        values=_samples(history,self.history_limit,'El historial inicial')
        return PolyphaseState(self.digest,0,self.phase,tuple(map(complex,values)),False)


@dataclass(frozen=True, slots=True)
class PolyphaseState:
    plan_hash: str
    consumed: int
    next_tick: int
    history: tuple[complex,...]
    finalized: bool

    def document(self):
        return {'schema':1,'plan_sha256':self.plan_hash,'consumed':self.consumed,'next_tick':self.next_tick,
                'history':[[value.real,value.imag] for value in self.history],'finalized':self.finalized}

    @classmethod
    def from_document(cls,document):
        keys={'schema','plan_sha256','consumed','next_tick','history','finalized'}
        if (not isinstance(document,dict) or set(document)!=keys or type(document['schema']) is not int
                or document['schema']!=1 or not isinstance(document['history'],list) or len(document['history'])>MAX_TAPS
                or not all(isinstance(row,list) and len(row)==2 for row in document['history'])):
            raise ValueError('El estado polifásico tiene un formato inválido.')
        values=tuple(complex(*row) for row in document['history'])
        return cls(document['plan_sha256'],document['consumed'],document['next_tick'],values,document['finalized'])


@dataclass(frozen=True, slots=True)
class RateBlock:
    values: np.ndarray
    first_output: int
    products: int
    state: PolyphaseState


def filter_block(plan: PolyphasePlan, block, state=None, *, final=False, context=None):
    """Return outputs and a new state once the whole block succeeds."""
    ctx=context if context is not None else ExecutionContext()
    if state is None:
        state=plan.start()
    if (not isinstance(state,PolyphaseState) or state.plan_hash!=plan.digest or state.finalized
            or type(state.consumed) is not int or not 0<=state.consumed<2**63
            or type(state.next_tick) is not int or state.next_tick<plan.phase
            or (state.next_tick-plan.phase)%plan.down
            or not min(state.consumed,plan.history_limit)<=len(state.history)<=plan.history_limit
            or type(final) is not bool):
        raise ValueError('El estado no corresponde al plan, tiene una fase inválida o ya fue finalizado.')
    before=(state.consumed-1)*plan.up+min(plan.up-1,len(plan.taps)-1)
    if state.next_tick!=plan.phase+plan.down*max(0,(before-plan.phase)//plan.down+1):
        raise ValueError('La fase guardada no coincide con las muestras consumidas.')
    if not isinstance(block,(tuple,list,np.ndarray)) or len(block)>MAX_BLOCK:
        raise ResourceLimitError(f'El bloque admite hasta {MAX_BLOCK} muestras.')
    consumed=state.consumed+len(block)
    if consumed>=2**63:
        raise ResourceLimitError('El estado supera la cantidad de índices admitida.')
    upper= (consumed-1)*plan.up + min(plan.up-1,len(plan.taps)-1)
    if final:
        upper=(consumed-1)*plan.up+len(plan.taps)-1 if consumed else -1
    count=max(0,(upper-state.next_tick)//plan.down+1)
    if count>MAX_OUTPUT or count*((len(plan.taps)+plan.up-1)//plan.up)>MAX_PRODUCTS:
        raise ResourceLimitError('Separá el bloque. La salida o el trabajo polifásico estimado excede el presupuesto por bloque.')
    estimate=96*(len(block)+len(plan.taps)+len(state.history)+count)
    with ctx.reserve(estimate):
        history=_samples(state.history,plan.history_limit,'El historial polifásico')
        data=np.concatenate((history,_samples(block,MAX_BLOCK,'El bloque')))
        data_start=state.consumed-len(history)
        taps=np.asarray(plan.taps)
        values=np.zeros(count,dtype=np.complex128)
        products=0
        with np.errstate(over='ignore',invalid='ignore'):
            for index in range(count):
                if index%128==0:
                    ctx.checkpoint()
                tick=state.next_tick+index*plan.down
                latest=min(tick//plan.up,consumed-1)
                earliest=max(data_start,(tick-len(taps)+plan.up)//plan.up)
                if latest>=earliest:
                    offset=tick-latest*plan.up
                    active=taps[offset:offset+(latest-earliest+1)*plan.up:plan.up]
                    values[index]=np.dot(active,data[earliest-data_start:latest-data_start+1][::-1])
                    products+=len(active)
        if not np.isfinite(values).all():
            raise FloatingPointError('La convolución polifásica excede el rango numérico.')
        keep=min(len(data),plan.history_limit)
        next_state=PolyphaseState(state.plan_hash,consumed,state.next_tick+count*plan.down,
                                  tuple(map(complex,data[len(data)-keep:])),final)
        ctx.checkpoint()
    values.setflags(write=False)
    return RateBlock(values,(state.next_tick-plan.phase)//plan.down,products,next_state)
