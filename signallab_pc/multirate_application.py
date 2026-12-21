"""Shared Signal, clock and Project boundary for block rate conversion."""

from dataclasses import dataclass
from fractions import Fraction
import math
from sys import float_info

import numpy as np

from .cic import CICPlan, cic_block
from .execution import ExecutionContext
from .filters import Transfer
from .fixed_application import format_document, read_format
from .fixed_point import cast
from .model import Signal
from .multirate_stream import MAX_OUTPUT, MAX_PRODUCTS, MAX_TAPS, PolyphasePlan, filter_block
from .operation_provenance import content_digest, encoded_digest, verify_inputs
from .precision import Encoding
from .resources import ResourceLimitError
from .sampling import positive_finite
from .signal_semantics import require_temporal
from .system_clock import CLOCK_MAPPING, reindex_clock, validate_clock_resolution


MAX_STAGES = 8
MAX_STREAM_INPUT = 262144
MAX_PIPELINE_SAMPLES = 262144
MAX_PIPELINE_PRODUCTS = 33_554_432
RESPONSE_GRID_POINTS = 16384


@dataclass(frozen=True, slots=True)
class CICStage:
    plan: CICPlan
    encoding: Encoding = Encoding('fixed',16,0,'nearest_even')
    normalize: bool = True

    def __post_init__(self):
        if (not isinstance(self.plan,CICPlan) or not isinstance(self.encoding,Encoding)
                or self.encoding.kind!='fixed' or self.encoding.width>128 or type(self.normalize) is not bool):
            raise ValueError('El CIC necesita un formato IQ o UIQ de entrada de hasta 128 bits.')

    def document(self):
        return {'kind':'cic','plan':self.plan.document(),'encoding':format_document(self.encoding),
                'normalize':self.normalize}


def _stage_document(stage):
    if isinstance(stage,CICStage):
        return stage.document()
    return {'kind':'polyphase','up':stage.up,'down':stage.down,'phase':stage.phase,
            'taps':[[value.real,value.imag] for value in stage.taps]}


def _read_stage(document):
    if isinstance(document,dict) and document.get('kind')=='polyphase':
        if set(document)=={'kind','up','down','phase','taps'} and isinstance(document['taps'],list):
            if 1<=len(document['taps'])<=MAX_TAPS and all(
                    isinstance(value,list) and len(value)==2 and all(
                        type(x) in (float,int) and abs(x)<=float_info.max for x in value)
                    for value in document['taps']):
                return PolyphasePlan(document['up'],document['down'],
                                     tuple(complex(*value) for value in document['taps']),document['phase'])
        if set(document)=={'kind','up','down','phase','half_width','beta'}:
            return PolyphasePlan.antialias(document['up'],document['down'],phase=document['phase'],
                                          half_width=document['half_width'],beta=document['beta'])
    if (isinstance(document,dict) and document.get('kind')=='cic'
            and set(document)=={'kind','plan','encoding','normalize'} and isinstance(document['plan'],dict)):
        try:
            plan=CICPlan(**document['plan'])
        except TypeError as exc:
            raise ValueError('Revisá los parámetros del plan CIC.') from exc
        return CICStage(plan,read_format(document['encoding']),document['normalize'])
    raise ValueError('Cada etapa debe especificar un plan polifásico o CIC válido.')


@dataclass(frozen=True, slots=True)
class RatePipelineRequest:
    stages: tuple[PolyphasePlan | CICStage,...]
    block_size: int = 1024
    flush_fir: bool = True

    def __post_init__(self):
        if (not isinstance(self.stages,tuple) or not 1<=len(self.stages)<=MAX_STAGES
                or any(not isinstance(stage,(PolyphasePlan,CICStage)) for stage in self.stages)):
            raise ValueError(f'La cadena necesita de una a {MAX_STAGES} etapas de tasa válidas.')
        if type(self.block_size) is not int or not 1<=self.block_size<=32768 or type(self.flush_fir) is not bool:
            raise ValueError('Usá hasta 32768 muestras por bloque y elegí si se conserva la cola de los FIR.')

    def document(self):
        return {'schema':1,'stages':[_stage_document(stage) for stage in self.stages],
                'block_size':self.block_size,'flush_fir':self.flush_fir}

    @classmethod
    def from_document(cls, document):
        if (not isinstance(document,dict) or set(document)!={'schema','stages','block_size','flush_fir'}
                or type(document['schema']) is not int or document['schema']!=1
                or not isinstance(document['stages'],list) or not 1<=len(document['stages'])<=MAX_STAGES):
            raise ValueError('La solicitud requiere schema 1, etapas, tamaño de bloque y política de cola.')
        return cls(tuple(_read_stage(stage) for stage in document['stages']),document['block_size'],document['flush_fir'])


@dataclass(frozen=True, slots=True)
class RatePipelineResult:
    output: Signal
    filters: tuple[Transfer,...]
    source_hash: str
    product_hashes: tuple[str,...]
    report: dict


def _bound_output(stage,count,flush):
    if not count:
        return 0
    if isinstance(stage,PolyphasePlan):
        tail=len(stage.taps)-1 if flush else min(stage.up-1,len(stage.taps)-1)
        return max(0,((count-1)*stage.up+tail-stage.phase)//stage.down+1)
    plan=stage.plan
    return ((count+plan.rate-1-plan.phase)//plan.rate if plan.direction=='decimate' else count*plan.rate)


def _block_size(stage,requested):
    if isinstance(stage,PolyphasePlan):
        per_output=(len(stage.taps)+stage.up-1)//stage.up
        max_output=min(MAX_OUTPUT,MAX_PRODUCTS//per_output)
        max_for_stage=max(1,max_output*stage.down//stage.up//2)
    else:
        max_for_stage=MAX_OUTPUT//stage.plan.rate if stage.plan.direction=='interpolate' else requested
    return max(1,min(requested,max_for_stage))


def _spectral_profile(up, down, high_rate, *, taps=None, cic=None):
    """Grid estimates for translated copies of a common passband."""
    count = RESPONSE_GRID_POINTS
    omega = np.fft.fftfreq(count, d=1/math.tau)
    peak_tap = 1.
    if cic is None:
        coeffs = np.asarray(taps)
        peak_tap = max(float(np.max(abs(coeffs.real))),float(np.max(abs(coeffs.imag))))
        if peak_tap:
            coeffs = coeffs.real/peak_tap+1j*(coeffs.imag/peak_tap)
        response = abs(np.fft.fft(coeffs, count))
    else:
        length = cic.rate * cic.differential_delay
        response = abs(np.sinc(length*omega/math.tau)/np.sinc(omega/math.tau))**cic.stages
    edge = .8*math.pi/max(up,down)
    distance = abs(omega)
    passing = response[distance<=edge]
    dc = float(response[0])
    gain = dc*peak_tap
    useful_dc = dc>8*np.finfo(float).eps*float(np.max(response))

    def measure(factor):
        if factor==1 or not useful_dc:
            return None
        spacing = math.tau/factor
        folded = abs((omega+spacing/2) % spacing-spacing/2)
        image = (folded<=edge)&(distance>edge)
        peak = float(np.max(response[image],initial=0))/dc
        return 20*math.log10(max(peak, np.finfo(float).tiny))

    return {'grid_points':count,'reference_band_hz':(edge/math.tau)*high_rate,
            'gain_at_dc':gain if math.isfinite(gain) else None,
            'passband_minimum_relative_to_dc':float(np.min(passing)/dc) if useful_dc else None,
            'passband_maximum_relative_to_dc':float(np.max(passing)/dc) if useful_dc else None,
            'image_peak_db_relative_to_dc':measure(up),'alias_peak_db_relative_to_dc':measure(down)}


def _polyphase(stage, values, request, clock, ctx):
    input_rate, first_s=clock
    high_rate=positive_finite(input_rate*stage.up,'Fs intermedia')
    output_rate=positive_finite(high_rate/stage.down,'Fs de salida')
    output_first=None if first_s is None else first_s+stage.phase/high_rate
    size=_block_size(stage,request.block_size)
    state=None
    chunks=[]
    products=0
    for start in range(0,len(values),size):
        block=filter_block(stage,values[start:start+size],state,
                           final=request.flush_fir and start+size>=len(values),context=ctx)
        state=block.state
        products+=block.products
        chunks.append(block.values)
    peak=max(map(abs,stage.taps))
    symmetric=bool(np.allclose(stage.taps,stage.taps[::-1],rtol=1e-13,atol=peak*8*np.finfo(float).eps))
    fir=Transfer(stage.taps,[1],name='FIR causal de cambio de tasa',sample_period_s=1/high_rate,roc={'mode':'right'})
    report={'kind':'polyphase','ratio':[stage.up,stage.down],'phase':stage.phase,'products':products,
            'state_samples':stage.history_limit,'group_delay_seconds':((len(stage.taps)-1)/2)/high_rate if symmetric else None,
            'input_rate_hz':input_rate,'output_rate_hz':output_rate,'output_start_s':output_first,
            'final_state':state.document(),'input_samples':len(values),
            'spectral_profile':_spectral_profile(stage.up,stage.down,high_rate,taps=stage.taps)}
    return np.concatenate(chunks),(output_rate,output_first),fir,report


def _cic_input(samples,encoding,ctx):
    """Saturate binary64 samples after rounding, exactly as fixed_point.cast."""
    if encoding.width>53:
        codes=[]
        clipped=0
        for index,value in enumerate(samples):
            if index%128==0:ctx.checkpoint()
            result=cast(Fraction.from_float(float(value)),encoding)
            codes.append(result.word.code)
            clipped+=int(result.overflow)
        return codes,clipped
    # Multiplication by a nonnegative power of two is exact, except for
    # overflow, which necessarily saturates. Both code limits fit in binary64.
    ctx.checkpoint()
    with np.errstate(over='ignore'):
        scaled=np.ldexp(samples,encoding.fractional_bits)
    mode=encoding.rounding
    if mode in ('round','nearest_up'):
        # Do not add 0.5 before rounding: that moves neighbours of a tie.
        fraction,whole=np.modf(scaled)
        threshold=fraction<=-.5 if mode=='round' else fraction<-.5
        raw=whole+(fraction>=.5)-threshold
    else:
        raw={'nearest_even':np.rint,'floor':np.floor,'ceil':np.ceil,'truncate':np.trunc}[mode](scaled)
    low,high=encoding.code_range
    clipped=int(np.count_nonzero((raw<low)|(raw>high)))
    return np.clip(raw,low,high).astype(np.int64).tolist(),clipped


def _cic(stage, values, request, clock, ctx):
    if np.any(values.imag):
        raise ValueError('La etapa CIC necesita una señal real. Separá las componentes antes de agregar el CIC.')
    input_rate,first_s=clock
    plan=stage.plan
    decimate=plan.direction=='decimate'
    high_rate=input_rate if decimate else positive_finite(input_rate*plan.rate,'Fs alta')
    output_rate=positive_finite((input_rate/plan.rate) if decimate else high_rate,'Fs de salida')
    output_first=None if first_s is None else first_s+(plan.phase/high_rate if decimate else 0)
    size=_block_size(stage,request.block_size)
    state=None
    codes=[]
    adds=subtracts=clipped=0
    wraps=dict(input=0,integrators=0,combs=0)
    for start in range(0,len(values),size):
        batch,saturated=_cic_input(values.real[start:start+size],stage.encoding,ctx)
        clipped+=saturated
        result=cic_block(plan,batch,state,context=ctx)
        state=result.state
        for kind,total in result.wraps.items():wraps[kind]+=total
        adds+=result.integrator_additions
        subtracts+=result.comb_subtractions
        codes.extend(result.codes)
    divisor=2**stage.encoding.fractional_bits*(plan.gain if stage.normalize else 1)
    array=np.empty(len(codes),dtype=complex)
    for start in range(0,len(codes),4096):
        ctx.checkpoint()
        array[start:start+4096]=[code/divisor for code in codes[start:start+4096]]
    profile=_spectral_profile(1 if decimate else plan.rate,plan.rate if decimate else 1,high_rate,cic=plan)
    profile['gain_at_dc']=1 if stage.normalize else plan.gain
    injection=0 if decimate else plan.phase
    report={'kind':'cic','direction':plan.direction,'gain':plan.gain,'growth_bits':plan.guard_bits,
            'input_format':format_document(stage.encoding),'input_saturations':clipped,'wraps':wraps,
            'integrator_additions':adds,'comb_subtractions':subtracts,'state_words':plan.stages*(1+plan.differential_delay),
            'dc_normalized':stage.normalize,'group_delay_seconds':plan.delay_high_rate/high_rate,
            'signal_delay_seconds':(plan.delay_high_rate+injection)/high_rate,
            'phase_offset_seconds':plan.phase/high_rate,
            'selection_phase':plan.phase if decimate else None,
            'input_rate_hz':input_rate,'output_rate_hz':output_rate,'output_start_s':output_first,
            'injection_phase':plan.phase if not decimate else None,'final_state':state.document(),
            'input_samples':len(values),'codes':codes,
            'spectral_profile':profile}
    return array,(output_rate,output_first),None,report


def process_rates(source: Signal,request: RatePipelineRequest,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    if not isinstance(source,Signal) or source.domain!='discrete':
        raise ValueError('La conversión por bloques necesita una señal discreta.')
    require_temporal(source)
    if source.metadata.get('irregular_time_grid'):
        raise ValueError('La cadena de cambio de tasa requiere muestras con reloj uniforme.')
    input_count=len(source.values)
    if input_count>MAX_STREAM_INPUT:
        raise ResourceLimitError(f'El registro de entrada admite hasta {MAX_STREAM_INPUT} muestras.')
    counts=[input_count]
    work=0
    for stage in request.stages:
        count=_bound_output(stage,counts[-1],request.flush_fir)
        if not count:
            raise ValueError('La fase y longitud seleccionadas no producen muestras en una etapa.')
        work+=count*((len(stage.taps)+stage.up-1)//stage.up) if isinstance(stage,PolyphasePlan) else (counts[-1]+count)*stage.plan.stages
        counts.append(count)
    if sum(counts)>MAX_PIPELINE_SAMPLES or work>MAX_PIPELINE_PRODUCTS:
        raise ResourceLimitError('La suma de muestras o el trabajo de todas las etapas supera el presupuesto por cadena.')
    initial=reindex_clock(source.metadata,0,input_count)
    if 'sample_rate_hz' not in initial:
        raise ValueError('Indicá la frecuencia de muestreo de entrada para cambiar la tasa.')
    clock=(initial['sample_rate_hz'],initial.get('time_start_s'))
    checksum=content_digest(source,ctx.checkpoint)
    report=[]
    filters=[]
    values=source.values
    with ctx.reserve(224*sum(counts)+32768*len(counts)+64*RESPONSE_GRID_POINTS):
        for index,stage in enumerate(request.stages):
            processor=_polyphase if isinstance(stage,PolyphasePlan) else _cic
            values,clock,system,row=processor(stage,values,request,clock,ctx)
            validate_clock_resolution(clock[1] if clock[1] is not None else 0.,clock[0],len(values))
            if system is not None:filters.append(system)
            row['output_samples']=len(values)
            row['operations_per_output']=(row['products'] if 'products' in row else
                                           row['integrator_additions']+row['comb_subtractions'])/len(values)
            report.append(row)
            ctx.checkpoint(min(99,(index+1)*100//len(request.stages)))
        rate,first_s=clock
        metadata={'operation':'resample_stream','input_origin':source.origin,'sample_rate_hz':rate}
        if first_s is not None:
            metadata.update(time_start_s=first_s,time_mapping=CLOCK_MAPPING)
        if 'amplitude_units' in source.metadata:
            metadata['amplitude_units']=source.metadata['amplitude_units']
        output=source.copy_with(values=values,origin=0,name='Salida de cambio de tasa',metadata=metadata,expression='')
        products=tuple(content_digest(value,ctx.checkpoint) for value in (*filters,output))
        verify_inputs((source,),(checksum,),ctx.checkpoint)
    return RatePipelineResult(output,tuple(filters),checksum,products,{'schema':1,'kind':'rate-pipeline',
                              'source_sha256':checksum,'request':request.document(),'stages':report})


def store_rates(project,source,result,*,source_id=None,source_parents=(),filter_source_id=None,tool=None,context=None):
    ctx=context if context is not None else ExecutionContext()
    verify_inputs((source,),(result.source_hash,),ctx.checkpoint)
    verify_inputs((*result.filters,result.output),result.product_hashes,ctx.checkpoint)
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        source_key=source_id
        if source_key is None:
            parents=tuple(dict.fromkeys(source_parents))
            if any(parent not in staged._records for parent in parents):
                raise ValueError('El origen de la entrada ya no está en el proyecto.')
            hashes=tuple(staged._record_digest(staged._records[parent],ctx.checkpoint) for parent in parents)
            source_key=staged.add(source,operation='Entrada de cambio de tasa',parents=parents,tool=tool,
                                  verification=(result.source_hash,hashes,ctx.checkpoint))
        filter_parents=()
        filter_hashes=()
        if filter_source_id is not None:
            original=staged.get(filter_source_id)
            if (not isinstance(original,Transfer) or len(result.filters)!=1
                    or original.domain!='digital' or original.advance or len(original.a)!=1
                    or (original.sample_period_s is not None and not math.isclose(
                        original.sample_period_s,result.filters[0].sample_period_s,rel_tol=1e-12))
                    or not np.array_equal(result.filters[0].b,original.b)):
                raise ValueError('El FIR registrado ya no coincide con el filtro de la etapa.')
            filter_parents=(filter_source_id,)
            filter_hashes=(content_digest(original,ctx.checkpoint),)
        filter_keys=[staged.add(value,operation='FIR polifásico',tool=tool,parents=filter_parents,
                                verification=(digest,filter_hashes,ctx.checkpoint))
                     for value,digest in zip(result.filters,result.product_hashes[:-1],strict=True)]
        output=staged.add(result.output,operation='Cambio de tasa por bloques',parents=[source_key,*filter_keys],tool=tool,
                          verification=(result.product_hashes[-1],(result.source_hash,*result.product_hashes[:-1]),ctx.checkpoint))
        document=result.report
        key=staged.add(document,title='Cadena de cambio de tasa',operation='Cambio de tasa por bloques',
                       parents=[output],tool=tool,
                       verification=(encoded_digest('calculation',document,ctx.checkpoint),(result.product_hashes[-1],),ctx.checkpoint))
    return {'source_id':source_key,'result_id':output,'filter_ids':filter_keys,'report_id':key}
