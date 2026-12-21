"""CIC integrators and combs with block state, exact or modular arithmetic."""

from dataclasses import dataclass
import math

import numpy as np
from scipy.signal import firwin2

from .execution import ExecutionContext
from .filters import Transfer
from .multirate_stream import MAX_BLOCK, MAX_OUTPUT
from .operation_provenance import settings_digest
from .resources import ResourceLimitError
from .sampling import converter_quantity

MAX_CIC_RATE = 256


@dataclass(frozen=True, slots=True)
class CICPlan:
    direction: str
    rate: int
    stages: int
    differential_delay: int = 1
    phase: int = 0
    word_bits: int | None = None

    def __post_init__(self):
        if self.direction not in ('decimate','interpolate'):
            raise ValueError('Elegí un CIC interpolador o decimador.')
        for value,name,low,high in ((self.rate,'factor de tasa',2,MAX_CIC_RATE),(self.stages,'etapas',1,8),
                                    (self.differential_delay,'retardo diferencial',1,16),
                                    (self.phase,'fase',0,self.rate-1 if type(self.rate) is int else -1)):
            if type(value) is not int or not low<=value<=high:
                raise ValueError(f'El campo {name} requiere un entero entre {low} y {high}.')
        if self.word_bits is not None and (type(self.word_bits) is not int or not 2<=self.word_bits<=256):
            raise ValueError('La aritmética modular utiliza palabras con signo de 2 a 256 bits.')

    def document(self):
        return {'direction':self.direction,'rate':self.rate,'stages':self.stages,
                'differential_delay':self.differential_delay,'phase':self.phase,'word_bits':self.word_bits}

    @property
    def gain(self):
        raw=(self.rate*self.differential_delay)**self.stages
        return raw if self.direction=='decimate' else raw//self.rate

    @property
    def guard_bits(self):
        return (self.gain-1).bit_length()

    @property
    def delay_high_rate(self):
        return self.stages*(self.rate*self.differential_delay-1)/2

    def start(self, *, integrators=(), combs=()):
        stages=self.stages
        zeros=(0,)*self.differential_delay
        state=CICState(settings_digest(self.document()),0,0,tuple(integrators) if integrators else (0,)*stages,
                       tuple(tuple(row) for row in combs) if combs else (zeros,)*stages)
        _check_state(self,state)
        return state

    def normalized_response(self, omega_low):
        """Magnitude on the common baseband expressed in low-rate rad/sample."""
        omega=np.asarray(omega_low,dtype=float)
        if not np.isfinite(omega).all() or np.any(abs(omega)>np.pi):
            raise ValueError('La frecuencia de banda base debe quedar entre −π y π a la tasa baja.')
        turns=self.differential_delay*omega/math.tau
        nearest=np.rint(turns)
        # A zero of the rectangular sections is exact. Avoid sin(k*pi)
        # roundoff and distinguish the adjacent representable frequencies.
        zero=nearest*math.tau/self.differential_delay
        near_null=nearest!=0
        distance=(omega-zero)*self.differential_delay/2
        numerator=np.divide(np.sin(distance),turns*np.pi,out=np.ones_like(omega),where=near_null)
        numerator=np.where(near_null,numerator,np.sinc(turns))
        denominator=np.sinc(omega/(2*np.pi*self.rate))
        return abs(numerator/denominator)**self.stages


@dataclass(frozen=True, slots=True)
class CICState:
    plan_hash: str
    consumed: int
    produced: int
    integrators: tuple[int,...]
    combs: tuple[tuple[int,...],...]

    def document(self):
        return {'schema':1,'plan_sha256':self.plan_hash,'consumed':self.consumed,'produced':self.produced,
                'integrators':list(self.integrators),'combs':[list(row) for row in self.combs]}

    @classmethod
    def from_document(cls,document):
        keys={'schema','plan_sha256','consumed','produced','integrators','combs'}
        if (not isinstance(document,dict) or set(document)!=keys or type(document['schema']) is not int
                or document['schema']!=1 or not isinstance(document['plan_sha256'],str)
                or type(document['consumed']) is not int or not 0<=document['consumed']<2**63
                or type(document['produced']) is not int or not 0<=document['produced']<=document['consumed']*MAX_CIC_RATE
                or not isinstance(document['integrators'],list) or not 1<=len(document['integrators'])<=8
                or not isinstance(document['combs'],list) or len(document['combs'])!=len(document['integrators'])
                or any(not isinstance(row,list) or not 1<=len(row)<=16
                       or len(row)!=len(document['combs'][0]) for row in document['combs'])
                or any(type(x) is not int or not -(1<<1024)<=x<1<<1024
                       for row in (document['integrators'],*document['combs']) for x in row)):
            raise ValueError('El estado CIC tiene un formato inválido.')
        return cls(document['plan_sha256'],document['consumed'],document['produced'],
                   tuple(document['integrators']),tuple(tuple(row) for row in document['combs']))


def _output_count(plan, consumed):
    return ((consumed+plan.rate-1-plan.phase)//plan.rate if plan.direction=='decimate' else consumed*plan.rate)


def _check_state(plan,state):
    if (not isinstance(state,CICState) or state.plan_hash!=settings_digest(plan.document())
            or type(state.consumed) is not int or not 0<=state.consumed<2**63
            or type(state.produced) is not int or state.produced!=_output_count(plan,state.consumed)
            or not isinstance(state.integrators,tuple) or not isinstance(state.combs,tuple)
            or len(state.integrators)!=plan.stages or len(state.combs)!=plan.stages
            or any(not isinstance(row,tuple) or len(row)!=plan.differential_delay for row in state.combs)):
        raise ValueError('El estado CIC no corresponde a las etapas, fases o relojes del plan.')
    width=plan.word_bits
    low,high=(-(1<<(width-1)),1<<(width-1)) if width is not None else (-(1<<1024),1<<1024)
    if any(type(code) is not int or not low<=code<high for code in (*state.integrators,*(v for row in state.combs for v in row))):
        raise ValueError('Un estado CIC está fuera del formato de acumulación.')


@dataclass(frozen=True, slots=True)
class CICBlock:
    codes: tuple[int,...]
    first_output: int
    integrator_additions: int
    comb_subtractions: int
    wraps: dict[str,int]
    state: CICState


def cic_block(plan: CICPlan, samples, state=None, *, context=None):
    ctx=context if context is not None else ExecutionContext()
    state=plan.start() if state is None else state
    _check_state(plan,state)
    if isinstance(samples,np.ndarray) and samples.ndim!=1:
        raise ValueError('El CIC necesita un vector unidimensional de códigos enteros.')
    if not isinstance(samples,(tuple,list,np.ndarray)) or len(samples)>MAX_BLOCK:
        raise ResourceLimitError(f'El bloque de entrada admite hasta {MAX_BLOCK} códigos enteros.')
    count=state.consumed+len(samples)
    output_count=_output_count(plan,count)
    if count>=2**63 or output_count-state.produced>MAX_OUTPUT:
        raise ResourceLimitError('La longitud de salida CIC por bloque supera el presupuesto.')
    estimate=224*(len(samples)+output_count-state.produced+plan.stages*(1+plan.differential_delay))
    with ctx.reserve(estimate):
        for index,value in enumerate(samples):
            if index%512==0:ctx.checkpoint()
            if isinstance(value,(bool,np.bool_)) or not isinstance(value,(int,np.integer)) or int(value).bit_length()>256:
                raise ValueError('El CIC exacto recibe códigos enteros de hasta 256 bits.')
        integrators=list(state.integrators)
        comb_memory=[list(row) for row in state.combs]
        result=[]
        wraps=dict(input=0,integrators=0,combs=0)
        pivot=1<<(plan.word_bits-1) if plan.word_bits is not None else None

        def reduce(value,kind):
            if pivot is not None and not -pivot<=value<pivot:
                wraps[kind]+=1
                return (value+pivot)%(2*pivot)-pivot
            return value

        def integrate(value):
            for stage in range(plan.stages):
                value=reduce(value+integrators[stage],'integrators')
                integrators[stage]=value
            return value

        def comb(value,position):
            slot=position%plan.differential_delay
            for stage in range(plan.stages):
                delayed=comb_memory[stage][slot]
                comb_memory[stage][slot]=value
                value=reduce(value-delayed,'combs')
            return value

        for index,value in enumerate(samples):
            if index%64==0:ctx.checkpoint()
            position=state.consumed+index
            code=reduce(int(value),'input')
            if plan.direction=='decimate':
                integrated=integrate(code)
                if position%plan.rate==plan.phase:
                    result.append(comb(integrated,state.produced+len(result)))
            else:
                difference=comb(code,position)
                for phase in range(plan.rate):
                    result.append(integrate(difference if phase==plan.phase else 0))
        next_state=CICState(state.plan_hash,count,output_count,tuple(integrators),tuple(tuple(row) for row in comb_memory))
        _check_state(plan,next_state)
        ctx.checkpoint()
    high_count=len(samples) if plan.direction=='decimate' else len(result)
    low_count=len(result) if plan.direction=='decimate' else len(samples)
    return CICBlock(tuple(result),state.produced,high_count*plan.stages,low_count*plan.stages,wraps,next_state)


def compensator(plan: CICPlan, taps, pass_edge, stop_edge, *, rate_low=None, context=None):
    ctx=context if context is not None else ExecutionContext()
    if type(taps) is not int or not 5<=taps<=513 or taps%2==0:
        raise ValueError('El compensador requiere una longitud impar entre 5 y 513.')
    pass_edge=converter_quantity(pass_edge,'Borde de paso')
    stop_edge=converter_quantity(stop_edge,'Borde de rechazo')
    if not 0<pass_edge<stop_edge<math.pi or pass_edge>=2*math.pi/plan.differential_delay:
        raise ValueError('Los bordes deben cumplir 0 < paso < rechazo < π y el paso debe quedar antes del primer nulo.')
    if rate_low is not None:rate_low=converter_quantity(rate_low,'Tasa baja de la compensación')
    edges=np.linspace(0,pass_edge,65)
    if np.any(np.diff(edges)<=0):
        raise ValueError('El borde de paso es demasiado pequeño para resolver la banda de compensación.')
    response=plan.normalized_response(edges)
    if response[-1]<1/16:
        raise ValueError('La caída exige una ganancia de compensación mayor a 16. Reducí la banda útil.')
    gains=1/response
    with ctx.reserve(1024*taps):
        coefficients=firwin2(taps,np.r_[edges,stop_edge,np.pi],np.r_[gains,0.,0.],fs=2*np.pi)
        result=Transfer(coefficients,[1.],name='Compensador FIR de CIC',
                        sample_period_s=None if rate_low is None else 1/rate_low,roc={'mode':'right'})
        ctx.checkpoint()
    return result
