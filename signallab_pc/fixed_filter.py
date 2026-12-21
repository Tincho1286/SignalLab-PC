"""Configurable digital realizations with exact storage and internal casts."""

from dataclasses import dataclass, fields, replace
from fractions import Fraction
import json

import numpy as np
from .polynomial_roots import polynomial_roots
from scipy.optimize import linear_sum_assignment

from .execution import ExecutionContext
from .filters import Transfer
from .fixed_application import format_document, parse_rational, read_format
from .fixed_point import OVERFLOW_POLICIES, cast
from .input_files import decode_finite_json
from .model import Signal
from .operation_provenance import content_digest, encoded_digest, verify_inputs
from .precision import Encoding, ratio_text
from .resources import ResourceLimitError
from .signal_semantics import require_temporal
from .system_clock import input_metadata, reindex_clock
from .system_conditions import require_causal_roc
from .zero_state_cycle import ZeroInputCycle


STRUCTURE_LABELS = {'direct_i':'Forma directa I', 'direct_ii':'Forma directa II',
                    'transposed_ii':'Forma directa II transpuesta'}
STRUCTURES = tuple(STRUCTURE_LABELS)
MAX_SAMPLES = 65536
MAX_WORD_BITS = 256
MAX_SECTIONS = 32
MAX_DIRECT_ORDER = 64
MAX_TERM_UPDATES = 524288
MAX_TRACE_CODES = 262144


@dataclass(frozen=True, slots=True)
class FilterFormats:
    input: Encoding
    coefficient: Encoding
    state: Encoding
    output: Encoding
    product: Encoding | None = None
    accumulator: Encoding | None = None

    def __post_init__(self):
        for field in fields(self):
            encoding = getattr(self, field.name)
            if encoding is None and field.name in ('product', 'accumulator'):
                continue
            if not isinstance(encoding, Encoding) or encoding.kind != 'fixed' or encoding.width > MAX_WORD_BITS:
                raise ValueError(f'Cada formato de ejecución debe ser IQ o UIQ con hasta {MAX_WORD_BITS} bits.')

    def document(self):
        return {field.name: format_document(encoding) if (encoding := getattr(self, field.name)) is not None else None
                for field in fields(self)}

    @classmethod
    def from_document(cls, document):
        if not isinstance(document, dict) or set(document) != {f.name for f in fields(cls)}:
            raise ValueError('Indicá los formatos de entrada, coeficiente, estado, salida, producto y acumulador.')
        return cls(**{key: read_format(value) if value is not None else None for key, value in document.items()})


@dataclass(frozen=True, slots=True)
class FixedFilterRequest:
    formats: FilterFormats
    structure: str = 'transposed_ii'
    overflow: str = 'saturate'
    initial: tuple[Fraction, ...] = ()
    tail: int = 0
    keep_sections: bool = True
    trace_states: bool = False

    def __post_init__(self):
        if not isinstance(self.formats, FilterFormats) or self.structure not in STRUCTURES or self.overflow not in OVERFLOW_POLICIES:
            raise ValueError('Elegí la estructura, los formatos y la política de desborde.')
        if type(self.tail) is not int or not 0 <= self.tail <= MAX_SAMPLES:
            raise ValueError('Indicá una cantidad de ceros finales dentro del límite de muestras.')
        if type(self.keep_sections) is not bool or type(self.trace_states) is not bool:
            raise ValueError('La conservación de SOS y la traza de estados deben indicarse como opciones booleanas.')
        if (not isinstance(self.initial, tuple) or len(self.initial)>MAX_DIRECT_ORDER*2
                or any(type(value) is not Fraction or max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_WORD_BITS
                       for value in self.initial)):
            raise ValueError('Ingresá valores iniciales racionales de hasta 256 bits.')

    def document(self):
        return {'formats': self.formats.document(), 'structure': self.structure, 'overflow': self.overflow,
                'initial': [str(value) for value in self.initial], 'tail': self.tail,
                'keep_sections': self.keep_sections, 'trace_states': self.trace_states}

    @classmethod
    def from_document(cls, document):
        if (not isinstance(document, dict) or set(document) != {f.name for f in fields(cls)}
                or not isinstance(document['initial'], list) or len(document['initial']) > MAX_DIRECT_ORDER*2):
            raise ValueError('La solicitud de realización requiere formatos, estructura, desborde, estados y opciones.')
        arguments = {**document, 'formats': FilterFormats.from_document(document['formats']),
                     'initial': tuple(parse_rational(value) for value in document['initial'])}
        return cls(**arguments)


@dataclass(frozen=True, slots=True)
class _Section:
    b: tuple
    a: tuple
    states: tuple[str, ...]


def _make_section(b, a, structure):
    order = max(len(b),len(a))-1
    if structure == 'direct_i':
        names = tuple(f'x[n−{k}]' for k in range(1,len(b))) + tuple(f'y[n−{k}]' for k in range(1,len(a)))
    elif structure == 'direct_ii':
        names = tuple(f'w[n−{k}]' for k in range(1,order+1))
    else:
        names = tuple(f'd[{k}]' for k in range(order))
    return _Section(tuple(b),tuple(a),names)


class _Cuts:
    def __init__(self, request):
        self.formats = request.formats
        self.overflow = request.overflow
        self.counts = {}
        self.section = 0
        self.index = None

    def convert(self, value, boundary, label=''):
        encoding = getattr(self.formats, boundary)
        if encoding is None:
            return value
        try:
            result = cast(value, encoding, self.overflow)
        except OverflowError as exc:
            position = f', n={self.index}' if self.index is not None else ''
            raise OverflowError(f'Sección {self.section+1}, {boundary} {label}{position}: {exc}') from exc
        row = self.counts.setdefault((self.section, boundary, label), {
            'section': self.section+1, 'boundary': boundary, 'label': label, 'casts': 0,
            'changed': 0, 'overflows': 0, 'first_overflow': None, 'peak_abs_code': 0,
        })
        row['casts'] += 1
        represented = result.word.value
        row['changed'] += represented != value
        if result.overflow:
            if not row['overflows']:
                row['first_overflow'] = self.index
            row['overflows'] += 1
        row['peak_abs_code'] = max(row['peak_abs_code'],abs(result.word.code))
        return represented


def _identity(value, boundary, label=''):
    return value


def _sum_products(coefficients, values, convert, total, *, subtract=False):
    for coefficient,value in zip(coefficients,values,strict=True):
        product = convert(coefficient*value,'product')
        total = convert((total-product) if subtract else (total+product),'accumulator')
    return total


def _section_step(section, state, x, structure, convert, zero):
    b,a = section.b,section.a
    if structure == 'direct_i':
        input_delay = len(b)-1
        previous_input, previous_output = state[:input_delay],state[input_delay:]
        total = _sum_products(b,[x,*previous_input],convert,zero)
        total = _sum_products(a[1:],previous_output,convert,total,subtract=True)
        y = convert(total,'output')
        updated = ([x,*previous_input[:-1]] if previous_input else []) + ([y,*previous_output[:-1]] if previous_output else [])
    elif structure == 'direct_ii':
        internal = _sum_products(a[1:],state[:len(a)-1],convert,x,subtract=True)
        stored = convert(internal,'state',section.states[0]) if state else internal
        total = _sum_products(b,[stored,*state[:len(b)-1]],convert,zero)
        y = convert(total,'output')
        # The newest state already crossed its storage boundary before evaluating y.
        return y, ([stored]+[convert(value,'state',label) for value,label in zip(state[:-1],section.states[1:],strict=True)]
                  if state else [])
    else:
        product = convert(b[0]*x,'product')
        total = convert(product+state[0],'accumulator') if state else product
        y = convert(total,'output')
        updated = []
        for k in range(len(state)):
            feedforward = convert(b[k+1]*x,'product') if k+1<len(b) else zero
            feedback = convert(a[k+1]*y,'product') if k+1<len(a) else zero
            next_state = convert(feedforward-feedback,'accumulator')
            if k+1 < len(state):
                next_state = convert(next_state+state[k+1],'accumulator')
            updated.append(next_state)
    return y,[convert(value,'state',label) for value,label in zip(updated,section.states,strict=True)]


def _initial(groups, request):
    count = sum(len(group.states) for group in groups)
    if len(request.initial) == 1:
        return request.initial*count
    if not request.initial:
        return (Fraction(0),)*count
    if len(request.initial) != count:
        raise ValueError(f'La realización requiere {count} estados iniciales en el orden declarado.')
    return request.initial


def _split_state(groups, values, convert):
    start=0
    result=[]
    for section,group in enumerate(groups):
        if isinstance(convert,_Cuts):
            convert.section=section
        length=len(group.states)
        store=convert.convert if isinstance(convert,_Cuts) else convert
        result.append([store(values[start+i],'state',label) for i,label in enumerate(group.states)])
        start+=length
    return result


def _reference(groups, initial, source, request, context):
    states=_split_state(groups,[float(value) for value in initial],_identity)
    result=np.empty(len(source))
    for index,x in enumerate(source):
        if index%128==0:context.checkpoint()
        for section,group in enumerate(groups):
            x,states[section]=_section_step(group,states[section],float(x),request.structure,_identity,0.)
        result[index]=x
    return result


def _error(output, reference):
    keep=np.isfinite(reference)
    if not keep.any():
        return {'compared':0, 'scale':None, 'max_error_over_scale':None, 'rms_error_over_scale':None}
    selected=reference[keep]
    scale=float(max(1.,np.max(abs(selected)),np.max(abs(output[keep]))))
    difference=output[keep]/scale-selected/scale
    maximum=float(np.max(abs(difference)))
    rms=maximum*float(np.sqrt(np.mean((difference/maximum)**2))) if maximum else 0.
    return {'compared':int(keep.sum()), 'scale':scale, 'max_error_over_scale':maximum, 'rms_error_over_scale':rms}


def _shift_measure(original, quantized):
    distance=abs(original[:,None]-quantized[None,:])
    row,col=linear_sum_assignment(distance)
    return {'original_count':len(original),'quantized_count':len(quantized),
            'max_shift':float(np.max(distance[row,col],initial=0)) if len(row) else None}


def _linear_report(original, quantized, original_groups, quantized_groups):
    comparisons=[]
    for index,(before,after) in enumerate(zip(original_groups,quantized_groups,strict=True),1):
        roots=lambda coefficients: polynomial_roots([float(value) for value in coefficients])
        poles=roots(before.a);cast_poles=roots(after.a)
        comparisons.append({'section':index,'poles':_shift_measure(poles,cast_poles),
            'zeros':_shift_measure(roots(before.b),roots(after.b)),
            'original_stability':original.causal_pole_stability(poles),
            'quantized_stability':quantized.causal_pole_stability(cast_poles)})
    omega=np.linspace(0,np.pi,2049)
    ideal,stored=original.response(omega),quantized.response(omega)
    valid=np.isfinite(ideal)&np.isfinite(stored)
    scale=max(1.,float(np.max(abs(ideal[valid]),initial=0)),float(np.max(abs(stored[valid]),initial=0)))
    deviation=float(np.max(abs(stored[valid]/scale-ideal[valid]/scale))) if valid.any() else None
    return {'sections':comparisons,'sampled_response_points':int(valid.sum()),'response_scale':scale,
            'peak_complex_deviation_over_scale':deviation}


@dataclass(frozen=True, slots=True)
class FixedFilterResult:
    request: FixedFilterRequest
    output: Signal
    quantized_system: Transfer
    reference: np.ndarray
    storage_reference: np.ndarray
    source_hashes: tuple[str,str]
    output_hashes: tuple[str,str]
    reference_hashes: tuple[str | None, str | None]
    _document_json: str

    def document(self):
        return decode_finite_json(self._document_json)


_REFERENCE_TITLES = ('Referencia en coma flotante', 'Referencia con entradas y coeficientes cuantizados')


def validate_realization_size(numerator_count, denominator_count, section_count, count, request):
    """Apply the same shape and work limits before planning and running a fixed filter."""
    sections = section_count if request.keep_sections else 0
    if sections > MAX_SECTIONS or not sections and max(numerator_count, denominator_count)-1 > MAX_DIRECT_ORDER:
        raise ResourceLimitError(f'La ejecución admite {MAX_SECTIONS} secciones o un orden directo de hasta {MAX_DIRECT_ORDER}.')
    n_b, n_a = (3, 3) if sections else (numerator_count, denominator_count)
    states_per_section = n_b+n_a-2 if request.structure == 'direct_i' else max(n_b, n_a)-1
    term_count = (sections or 1)*(n_b+n_a)
    state_count = (sections or 1)*states_per_section
    if (count > MAX_SAMPLES or count*term_count > MAX_TERM_UPDATES
            or request.trace_states and count*state_count > MAX_TRACE_CODES):
        raise ResourceLimitError('La cantidad de muestras, operaciones o estados almacenados supera el presupuesto de la realización.')
    return state_count


def _reference_signals(output, reference, storage_reference):
    for title, operation, values in zip(_REFERENCE_TITLES, ('fixed_float_reference', 'fixed_storage_reference'),
                                         (reference, storage_reference), strict=True):
        if np.isfinite(values).all():
            yield output.copy_with(values=values, name=title, metadata={**output.metadata,'operation':operation})
        else:
            yield None


def execute_filter(system: Transfer, source: Signal, request: FixedFilterRequest, *, context=None):
    ctx = context if context is not None else ExecutionContext()
    if not isinstance(system,Transfer) or system.domain!='digital' or system.advance:
        raise ValueError('La realización necesita un H(z) causal, sin avances.')
    if not isinstance(source,Signal) or source.domain!='discrete':
        raise ValueError('La entrada debe ser una señal discreta real.')
    require_temporal(source)
    require_causal_roc(system)
    count=len(source.values)+request.tail
    section_count=0 if system.sos is None else len(system.sos)
    state_count=validate_realization_size(len(system.b),len(system.a),section_count,count,request)
    groups=([(row[:3],row[3:]) for row in system.sos] if request.keep_sections and system.sos is not None
            else [(system.b,system.a)])
    sections=[_make_section(b,a,request.structure) for b,a in groups]
    estimate=192*count+4096*state_count+128*count*state_count*int(request.trace_states)+4096**2
    with ctx.reserve(estimate):
        if np.any(source.values.imag) or any(np.any(np.asarray(b).imag) or np.any(np.asarray(a).imag) for b,a in groups):
            raise ValueError('Esta realización exacta utiliza muestras y coeficientes reales.')
        hashes=(content_digest(system,ctx.checkpoint),content_digest(source,ctx.checkpoint))
        metadata=input_metadata(system,source)
        clock=reindex_clock(metadata,0,count)
        if count > len(source.values):
            metadata.pop('observation_times_s',None)
        if source.origin+count-1>np.iinfo(np.int64).max:
            raise ValueError('Los ceros finales exceden el rango de índices de la señal.')
        result=_execute(groups,system,source,sections,request,{**metadata,**clock},clock,ctx,hashes)
        verify_inputs((system,source),hashes,ctx.checkpoint)
    return result


def sweep_accumulator(system,source,request,widths,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    if (not isinstance(widths,(tuple,list)) or not 1<=len(widths)<=8
            or any(type(width) is not int or not 1<=width<=MAX_WORD_BITS for width in widths)):
        raise ValueError('El barrido admite hasta ocho longitudes enteras de acumulador.')
    encoding=request.formats.accumulator
    if encoding is None:
        raise ValueError('Activá la conversión de sumas para comparar acumuladores.')
    if any(width-encoding.fractional_bits<int(encoding.signed) for width in widths):
        raise ValueError('Cada palabra debe contener la parte fraccionaria y, cuando corresponda, el signo.')
    if len(widths)*(len(source.values)+request.tail)>MAX_SAMPLES:
        raise ResourceLimitError('El barrido supera el presupuesto acumulado de muestras.')
    results=[]
    for width in dict.fromkeys(widths):
        configured=replace(encoding,integer_bits=width-encoding.fractional_bits)
        spec=replace(request,formats=replace(request.formats,accumulator=configured))
        results.append(execute_filter(system,source,spec,context=ctx))
    ctx.checkpoint()
    return tuple(results)


def _quantize_sections(groups, request, machine, context):
    original=[]
    fixed=[]
    fixed_coefficients=[]
    for index,(b,a) in enumerate(groups):
        context.checkpoint()
        machine.section=index
        original.append(_make_section([float(v.real) for v in b],[float(v.real) for v in a],request.structure))
        bq=[machine.convert(Fraction.from_float(float(v.real)),'coefficient',f'b[{k}]') for k,v in enumerate(b)]
        aq=[Fraction(1)]+[machine.convert(Fraction.from_float(float(v.real)),'coefficient',f'a[{k}]')
                           for k,v in enumerate(a[1:],1)]
        fixed.append(_make_section(bq,aq,request.structure))
        scale=2**request.formats.coefficient.fractional_bits
        fixed_coefficients.append({'b_codes':[int(value*scale) for value in bq],
                                   'a_codes':[int(value*scale) for value in aq[1:]],'a0_implicit':1})
    return original, fixed, fixed_coefficients


def _execute(groups,system,source,sections,request,metadata,clock,context,hashes):
    machine=_Cuts(request)
    original, fixed, fixed_coefficients = _quantize_sections(groups, request, machine, context)
    numeric_sections=[_make_section(tuple(map(float,group.b)),tuple(map(float,group.a)),request.structure) for group in fixed]
    quantized_system=(Transfer.from_sos([list(group.b+group.a) for group in numeric_sections],
                        'Filtro con coeficientes de punto fijo',sample_period_s=system.sample_period_s)
                      if request.keep_sections and system.sos is not None else
                      Transfer(numeric_sections[0].b,numeric_sections[0].a,name='Filtro con coeficientes de punto fijo',
                               sample_period_s=system.sample_period_s,roc={'mode':'right'}))
    initial=_initial(sections,request)
    states=_split_state(fixed,initial,machine)
    stored_initial=tuple(value for group in states for value in group)
    signal=np.pad(source.values.real,(0,request.tail))
    input_values=np.empty(len(signal))
    output_values=np.empty(len(signal))
    input_codes,output_codes,state_trace=[],[],[]
    input_scale=2**request.formats.input.fractional_bits
    output_scale=2**request.formats.output.fractional_bits
    state_scale=2**request.formats.state.fractional_bits
    detector=ZeroInputCycle()
    zero=Fraction(0)
    for offset,value in enumerate(signal):
        if offset%64==0:context.checkpoint()
        machine.index=source.origin+offset
        machine.section=0
        x=machine.convert(Fraction.from_float(float(value)),'input')
        input_codes.append(int(x*input_scale))
        input_values[offset]=float(x)
        detector.before(x==0,[state for row in states for state in row],machine.index)
        for index,group in enumerate(fixed):
            machine.section=index
            x,states[index]=_section_step(group,states[index],x,request.structure,machine.convert,zero)
        flattened=[state for row in states for state in row]
        detector.after(flattened,machine.index,zero)
        if request.trace_states:state_trace.append([int(state*state_scale) for state in flattened])
        output_codes.append(int(x*output_scale))
        output_values[offset]=float(x)
    context.checkpoint()
    reference=_reference(original,initial,signal,request,context)
    storage_reference=_reference(numeric_sections,stored_initial,input_values,request,context)
    metadata.pop('core_provenance',None)
    metadata.pop('calculated_formula',None)
    output=source.copy_with(values=output_values,expression='',name='Salida de punto fijo',metadata={
        **metadata,'operation':'fixed_filter','structure':request.structure,
        'amplitude_units':source.metadata.get('amplitude_units',''),
    })
    output_hashes=(content_digest(quantized_system,context.checkpoint),content_digest(output,context.checkpoint))
    reference_hashes=tuple(content_digest(item,context.checkpoint) if item is not None else None
                           for item in _reference_signals(output,reference,storage_reference))
    document={
        'schema':1,'kind':'fixed-filter','request':request.document(),'origin':source.origin,'clock':clock,
        'amplitude_units':output.metadata['amplitude_units'],
        'input_codes':input_codes,'output_codes':output_codes,'coefficients':fixed_coefficients,
        'state_names':[f'S{i+1} · {name}' for i,group in enumerate(fixed) for name in group.states],
        'initial_state_codes':[int(value*state_scale) for value in stored_initial],
        'final_state_codes':[int(value*state_scale) for row in states for value in row],
        'state_trace':state_trace if request.trace_states else None,'cycle':detector.cycle,
        'conversions':list(machine.counts.values()),'total_error':_error(output_values,reference),
        'arithmetic_error':_error(output_values,storage_reference),
        'linearized':_linear_report(system,quantized_system,original,fixed),
        'system_sha256':hashes[0],'source_sha256':hashes[1],
        'quantized_system_sha256':output_hashes[0],'output_sha256':output_hashes[1],
    }
    return FixedFilterResult(request,output,quantized_system,reference,storage_reference,hashes,output_hashes,reference_hashes,
                             json.dumps(document,allow_nan=False))


def store_fixed_filter(project, system, source, result, *, system_id=None, source_id=None,
                       system_parents=(), source_parents=(), context=None, tool=None):
    ctx=context if context is not None else ExecutionContext()
    verify_inputs((system,source),result.source_hashes,ctx.checkpoint)
    verify_inputs((result.quantized_system,result.output),result.output_hashes,ctx.checkpoint)
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        identifiers=[]
        for value,key,expected,parents in zip((system,source),(system_id,source_id),result.source_hashes,
                                             (system_parents,source_parents),strict=True):
            if key is None:
                parents=tuple(dict.fromkeys(parents))
                if any(parent not in staged._records for parent in parents):
                    raise ValueError('El origen de la entrada ya no está en el proyecto.')
                hashes=tuple(staged._record_digest(staged._records[parent],ctx.checkpoint) for parent in parents)
                key=staged.add(value,operation='Entrada para realizar en punto fijo',tool=tool,parents=parents,
                               verification=(expected,hashes,ctx.checkpoint))
            identifiers.append(key)
        system_key=staged.add(result.quantized_system,operation='Cuantización de coeficientes para realizar',
                              parents=identifiers[:1],tool=tool,
                              verification=(result.output_hashes[0],result.source_hashes[:1],ctx.checkpoint))
        output_key=staged.add(result.output,operation='Realización en punto fijo',parents=[*identifiers,system_key],tool=tool,
                              verification=(result.output_hashes[1],(*result.source_hashes,result.output_hashes[0]),ctx.checkpoint))
        references={}
        reference_parents=[]
        reference_hashes=[]
        signals=_reference_signals(result.output,result.reference,result.storage_reference)
        for role,signal,digest in zip(('reference','storage_reference'),signals,result.reference_hashes,strict=True):
            if (signal is None)!=(digest is None):
                raise ValueError('La referencia temporal cambió después del cálculo.')
            if signal is None:
                continue
            parents=identifiers if role=='reference' else [*identifiers,system_key]
            hashes=result.source_hashes if role=='reference' else (*result.source_hashes,result.output_hashes[0])
            reference_key=staged.add(signal,operation=signal.name,parents=parents,tool=tool,
                                     verification=(digest,hashes,ctx.checkpoint))
            references[role]=reference_key
            reference_parents.append(reference_key)
            reference_hashes.append(digest)
        document=result.document()
        records={'system':system_key,'output':output_key,**references}
        document['calculated_data']={role:{'result_id':key} for role,key in records.items()}
        report_key=staged.add(document,title='Códigos y estados de la realización',operation='Realización en punto fijo',
                              parents=[system_key,output_key,*reference_parents],tool=tool,
                              verification=(encoded_digest('calculation',document,ctx.checkpoint),
                                            (*result.output_hashes,*reference_hashes),ctx.checkpoint))
    return {'system_id':system_key,'signal_id':output_key,'result_id':report_key,'source_ids':identifiers,
            'references':references}


def store_fixed_filter_sweep(project,system,source,results,*,system_id=None,source_id=None,context=None,tool=None,
                             system_parents=(),source_parents=()):
    ctx=context if context is not None else ExecutionContext()
    identifiers=[]
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        for result in results:
            ids=store_fixed_filter(staged,system,source,result,system_id=system_id,source_id=source_id,context=ctx,
                                   tool=tool,system_parents=system_parents,source_parents=source_parents)
            system_id,source_id=ids['source_ids']
            identifiers.append(ids)
    return tuple(identifiers)
