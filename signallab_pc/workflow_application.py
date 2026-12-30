"""Versioned scientific workflows over existing Project and execution services."""

from contextlib import ExitStack
from dataclasses import asdict, dataclass, replace
import json
import math
import re
from sys import float_info
from types import MappingProxyType

from . import __version__, embedded_workflow, experimental_workflow, link_workflow, state_workflow, statistics_workflow
from . import sequence_workflow
from . import stream_workflow
from .comparison_application import ComparisonRequest, comparison_work_bytes, run_comparison, store_comparison
from .dft_application import DFTRequest, calculate_dft, store_dft
from .dsp_application import (FIRDesignRequest, FIRRequest, IDFTRequest, accepts_causal_fir, apply_fir, calculate_idft,
                              design_fir, stage_signal, store_fir_design)
from .execution import ExecutionContext
from .fourier_phase import DFT_REFERENCES
from .operation_provenance import encoded_digest, settings_digest
from .operations import finite_measures
from .project import Project
from .resources import ResourceLimitError
from .workflow_operation_catalog import CATALOG
from .workflow_capabilities import LIVE_MONITORS, WorkflowParameterError


MAX_STEPS = 24
MAX_DOCUMENT_BYTES = 128 * 1024
_WORKFLOW_BASE_BYTES = 4096
_LABEL = re.compile(r'[a-zA-Z][a-zA-Z0-9_]{0,47}')
_ADAPTER_MODULES = (link_workflow,embedded_workflow,state_workflow,statistics_workflow,experimental_workflow,
                    sequence_workflow,stream_workflow)
_ADAPTERS = {operation:adapter for adapter in _ADAPTER_MODULES for operation in adapter.ARITIES}
_ARITY = {'dft':(1,), 'idft':(1,), 'compare':(2,), 'design_fir':(0,), 'apply_fir':(2,), 'measure':(1,),
          **{operation:adapter.ARITIES[operation] for operation,adapter in _ADAPTERS.items()}}
if CATALOG.keys() != _ARITY.keys():
    raise RuntimeError('El catálogo visual y las operaciones de flujo difieren.')
_NAMES = {'dft':'DFT','idft':'DFT inversa','compare':'Comparar resultados',
          'design_fir':'Diseño FIR','apply_fir':'Filtrado FIR','measure':'Energía, potencia y RMS',
          **{operation:adapter.NAMES[operation] for operation,adapter in _ADAPTERS.items()}}


def _labels(values, *, minimum=1):
    return (isinstance(values,list) and minimum<=len(values)<=MAX_STEPS
            and all(isinstance(value,str) and _LABEL.fullmatch(value) for value in values)
            and len(set(values))==len(values))


def _parameters(operation, sources, options):
    if not isinstance(options,dict):
        raise ValueError('Los parámetros de la etapa deben ser un objeto JSON.')
    if operation in _ADAPTERS:
        return _ADAPTERS[operation].parameters(operation,options)
    if operation=='compare':
        if not options.keys()<={'alignment','start','stop','count','experiment'}:
            raise ValueError('La etapa de comparación contiene parámetros desconocidos.')
        return ComparisonRequest(*sources,**options).settings()
    if operation=='design_fir':
        return _design_parameters(options)
    if operation=='apply_fir':
        mode=options.get('mode','same')
        if options.keys()-{'mode'} or mode not in ('same','full','valid'):
            raise ValueError('El filtrado FIR admite same, full o valid.')
        return {'mode':mode}
    if operation=='measure':
        if options:
            raise ValueError('La medición evalúa el registro guardado y prescinde de parámetros adicionales.')
        return {}
    if operation=='idft':
        restore=options.get('restore_origin',True)
        if not options.keys()<={'restore_origin'} or type(restore) is not bool:
            raise ValueError('La DFT inversa sólo admite restore_origin como booleano.')
        return {'restore_origin':restore}
    length=options.get('length')
    centered=options.get('centered',True)
    phase=options.get('phase_reference','sample_indices')
    if length is not None and (type(length) is not int or length < 1):
        raise WorkflowParameterError('length', 'La DFT requiere una longitud positiva. Ingresá un entero o dejá '
                                     'desactivada la longitud para usar todas las muestras.')
    if (not options.keys()<={'length','centered','phase_reference'} or type(centered) is not bool
            or not isinstance(phase,str) or phase not in DFT_REFERENCES):
        raise ValueError('La DFT requiere una longitud positiva, un orden y una referencia de fase válidos.')
    return {'length':length,'centered':centered,'phase_reference':phase}


def _design_parameters(options):
    if (not {'kind','taps','f1_rad'}<=options.keys()
            or options.keys()-{'kind','taps','f1_rad','f2_rad','window','beta','sample_period_s'}):
        raise ValueError('El diseño FIR requiere tipo, longitud y corte angular f1_rad.')
    kind,taps,f1=options['kind'],options['taps'],options['f1_rad']
    f2=options.get('f2_rad')
    window=options.get('window','hamming')
    beta=options.get('beta',8.6)
    period=options.get('sample_period_s')
    band=kind in ('bandpass','bandstop')
    if type(taps) is not int or taps < 1:
        raise WorkflowParameterError('taps', 'Longitud FIR. Ingresá al menos un coeficiente. Por ejemplo, 63.')
    if type(f1) not in (float, int) or not 0 < f1 < math.pi:
        raise WorkflowParameterError('f1_rad', 'Primer corte. Elegí una frecuencia mayor que 0 y menor que π '
                                     'rad/muestra. Por ejemplo, π/4.')
    if band and (type(f2) not in (float, int) or not f1 < f2 < math.pi):
        raise WorkflowParameterError('f2_rad', 'Segundo corte. Debe ser mayor que el primero y menor que π '
                                     'rad/muestra. Por ejemplo, π/2 si el primero es π/4.')
    if type(beta) not in (float, int) or not 0 <= beta <= float_info.max:
        raise WorkflowParameterError('beta', 'β de Kaiser. Ingresá un valor finito mayor o igual a cero.')
    if period is not None and (type(period) not in (float,int) or not 0<period<=float_info.max):
        raise WorkflowParameterError('sample_period_s', 'Período de muestreo. Ingresá un valor positivo en '
                                     'segundos. Para Fs = 1000 Hz, usá 0,001 s.')
    if (kind not in ('lowpass','highpass','bandpass','bandstop') or
            (not band and f2 is not None) or not isinstance(window,str)):
        raise ValueError('Revisá la longitud, los cortes en rad/muestra y el período de muestreo.')
    return dict(kind=kind,taps=taps,f1_rad=f1,f2_rad=f2,window=window,beta=beta,sample_period_s=period)


@dataclass(frozen=True, slots=True)
class _Step:
    label: str
    operation: str
    sources: tuple[str,...]
    _options: str

    @property
    def options(self):
        return json.loads(self._options)

    def document(self):
        return {'id':self.label,'operation':self.operation,'inputs':list(self.sources),
                'parameters':self.options}


@dataclass(frozen=True, slots=True, init=False)
class WorkflowDefinition:
    title: str
    inputs: tuple[str,...]
    steps: tuple[_Step,...]
    outputs: tuple[str,...]

    def __init__(self, document):
        if (not isinstance(document,dict) or set(document)!={'schema','title','inputs','steps','outputs'}
                or type(document['schema']) is not int or document['schema']!=1
                or not isinstance(document['title'],str) or not 1<=len(document['title'].strip())<=100
                or not _labels(document['inputs'],minimum=0) or not _labels(document['outputs'])
                or not isinstance(document['steps'],list) or not 1<=len(document['steps'])<=MAX_STEPS):
            raise ValueError('El flujo requiere esquema 1, título, entradas, etapas y salidas nombradas.')
        available=set(document['inputs'])
        used=set()
        terminal=set()
        steps=[]
        for row in document['steps']:
            if (not isinstance(row,dict) or set(row)!={'id','operation','inputs','parameters'}
                    or not isinstance(row['operation'],str) or row['operation'] not in _ARITY
                    or not isinstance(row['id'],str) or not _LABEL.fullmatch(row['id']) or row['id'] in available
                    or not _labels(row['inputs'],minimum=0) or len(row['inputs']) not in _ARITY[row['operation']]):
                raise ValueError('La etapa requiere un nombre único, una operación admitida y sus entradas.')
            label,operation,sources=row['id'],row['operation'],tuple(row['inputs'])
            if not set(sources)<=available:
                raise ValueError(f'Etapa {label}. Referencia inexistente, adelantada o circular.')
            if terminal.intersection(sources):
                raise ValueError(f'Etapa {label}. Un visor es un destino final. Conectá la señal del bloque anterior.')
            try:
                options=_parameters(operation,sources,row['parameters'])
            except ValueError as exc:
                raise ValueError(f'Etapa {label}. {exc}') from exc
            steps.append(_Step(label,operation,sources,json.dumps(options,allow_nan=False)))
            available.add(label)
            used.update(sources)
            if operation in LIVE_MONITORS:
                terminal.add(label)
        if not set(document['outputs'])<={step.label for step in steps} or not set(document['inputs'])<=used:
            raise ValueError('Las salidas deben ser etapas existentes y cada entrada debe utilizarse.')
        object.__setattr__(self,'title',document['title'].strip())
        object.__setattr__(self,'inputs',tuple(document['inputs']))
        object.__setattr__(self,'steps',tuple(steps))
        object.__setattr__(self,'outputs',tuple(document['outputs']))

    def document(self):
        return {'schema':1,'title':self.title,'inputs':list(self.inputs),
                'steps':[step.document() for step in self.steps],'outputs':list(self.outputs)}

    def accepts_input(self, label, info):
        return label in self.inputs and all(
            _accepts_source(step.operation,info,step.sources.index(label),step.options)
            for step in self.steps if label in step.sources)


def _accepts_source(operation, info, position, options=None):
    if operation in _ADAPTERS:
        return _ADAPTERS[operation].accepts_source(operation,info,position,options)
    if operation=='apply_fir' and position==1:
        return accepts_causal_fir(info)
    if operation in ('dft','apply_fir','measure'):
        domains=('discrete','continuous') if operation=='measure' else ('discrete',)
        return info['kind']=='signal' and info.get('domain') in domains and info.get('data_kind')=='temporal'
    if operation=='idft':
        return bool(info.get('centered_dft')) or info.get('data_kind')=='dft_bins'
    return info['kind'] in ('signal','system')


def _check_step(step, descriptions):
    from .comparison_core import compatible_descriptions, physical_clock
    from .system_clock import input_period_clock, reindex_clock
    sources=[descriptions[name] for name in step.sources]
    if step.operation=='design_fir':
        taps=step.options['taps']
        return dict(kind='system',domain='digital',sample_period_s=step.options['sample_period_s'],
                    numerator_count=taps,denominator_count=1,complex_coefficients=False),4096+256*taps
    first=sources[0]
    if step.operation=='compare':
        if step.options['alignment']=='experimental':
            from .experimental_comparison import ExperimentAlignment, comparison_coordinates
            adjustment = ExperimentAlignment.from_document(step.options['experiment'])
            comparison_coordinates(*sources, adjustment)
            return {'kind':'calculation'}, 16384
        physical = step.options['alignment'] == 'physical'
        if not compatible_descriptions(*sources) or (physical and first['domain'] != 'discrete'):
            raise ValueError('La comparación requiere registros y ejes compatibles con el modo elegido.')
        if physical:
            for name, source in zip(step.sources,sources,strict=True):
                if (clock := source.get('physical_clock')) is not None:
                    try:
                        physical_clock(clock,source['count'])
                    except ValueError as exc:
                        raise ValueError(f'Entrada {name}. {exc}') from exc
        return {'kind':'calculation'},4096
    if step.operation in ('apply_fir','measure'):
        for index, info in enumerate(sources):
            if not _accepts_source(step.operation, info, index):
                detail = ('Conectá una señal temporal al primer puerto.' if index == 0 else
                          'Conectá un filtro FIR causal al segundo puerto. Podés usar la salida de Diseño FIR.')
                raise WorkflowParameterError(f'inlet:{index}', detail)
        if step.operation=='measure':
            return {'kind':'calculation'},4096
        taps=sources[1]['numerator_count']
        mode=step.options['mode']
        if mode=='valid' and first['count']<taps:
            raise WorkflowParameterError('mode', 'Solo solapamiento completo requiere al menos tantas muestras '
                                         f'como coeficientes FIR. Hay {first["count"]} muestras y {taps} coeficientes. '
                                         'Elegí «Longitud de entrada» o usá una señal más larga.')
        count=first['count']+({'same':0,'full':taps-1,'valid':1-taps}[mode])
        output={field:first[field] for field in ('kind','domain','data_kind','units','comparison_traits')}
        if (clock := first.get('physical_clock')) is not None:
            clock=input_period_clock(sources[1].get('sample_period_s'),clock,max(count,first['count']))
            output['physical_clock']=reindex_clock(clock,taps-1 if mode=='valid' else 0,count)
        if 'origin' in first:
            output.update(origin=first['origin']+(taps-1 if mode=='valid' else 0),step=1)
        return {**output,'count':count},4096+64*count+160*taps
    if step.operation=='idft':
        if not _accepts_source(step.operation,first,0):
            raise WorkflowParameterError('inlet:0', 'La DFT inversa requiere un registro de bins DFT. '
                                         'Conectá la salida de una DFT sin centrar.')
        traits=(first['comparison_traits'][0],None,None,None,None)
        origin = first.get('inverse_origin', 0) if step.options['restore_origin'] else 0
        output = dict(kind='signal',domain='discrete',data_kind='temporal',count=first['count'],
                      units=first.get('dft_input_units','n'),physical_clock=first.get('inverse_clock'),
                      experimental_reference=first.get('inverse_experimental_reference', {}),
                      comparison_traits=traits,step=1)
        if origin is not None:
            output['origin'] = origin
        return output,4096+64*first['count']
    if not _accepts_source(step.operation,first,0):
        raise WorkflowParameterError('inlet:0', 'La DFT requiere una secuencia temporal de índices enteros. '
                                     'Conectá una señal discreta, por ejemplo, x[n].')
    count=step.options['length'] or first['count']
    centered=step.options['centered']
    traits=(first['comparison_traits'][0],None,step.options['phase_reference'],None,None)
    reference = first.get('experimental_reference', {'amplitude_units':traits[0]})
    if count > first['count']:
        # The padded samples were not observed. Only carry the ordinary
        # I/Q frequency reference and units that the inverse can inherit.
        reference = {'amplitude_units':traits[0],
                     'representation':'iq' if reference.get('representation') == 'iq' else None,
                     'center_hz':reference.get('center_hz')}
    return dict(kind='signal',domain='frequency' if centered else 'discrete',count=count,
                data_kind='spectrum' if centered else 'dft_bins',units='rad/muestra' if centered else 'bin k',
                dft_input_units=first['units'],centered_dft=centered,comparison_traits=traits,
                inverse_clock=first.get('physical_clock'),inverse_origin=first.get('origin'),
                inverse_experimental_reference=reference),4096+64*count


def _describe_step(step, descriptions):
    """Describe an output and its allocations without evaluating the operation."""
    adapter = _ADAPTERS.get(step.operation)
    if adapter is not None:
        return adapter.plan_step(step.operation, step.options, [descriptions[name] for name in step.sources])
    info, storage = _check_step(step, descriptions)
    decoded = 0
    if step.operation != 'compare':
        for source in step.sources:
            entry = descriptions[source]
            decoded += (4096+16*entry['count'] if entry['kind']=='signal' else
                        4096+160*(entry['numerator_count']+entry['denominator_count']))
    return info, storage, decoded


def _plan(project, definition, bindings, context):
    if (not isinstance(bindings,dict) or bindings.keys()!=set(definition.inputs)
            or any(not isinstance(key,str) or not key for key in bindings.values())):
        raise ValueError('Asigná un identificador del proyecto a cada entrada del flujo.')
    descriptions={}
    cascade_sources={label for step in definition.steps if step.operation=='rf_cascade' for label in step.sources}
    for label,key in bindings.items():
        context.checkpoint()
        try:
            descriptions[label]=(link_workflow.cascade_source_description(project,key,context)
                                 if label in cascade_sources else project.describe(key))
        except KeyError as exc:
            raise ValueError(f'La entrada {label} no está en el proyecto.') from exc
    plan=[]
    planned={}
    retained=_WORKFLOW_BASE_BYTES
    for step in definition.steps:
        context.checkpoint()
        try:
            info, storage, decoded = _describe_step(step, descriptions)
            workspace=0
            if (work_bytes := getattr(_ADAPTERS.get(step.operation), 'work_bytes', None)) is not None:
                inputs=[descriptions[name] for name in step.sources]
                workspace=work_bytes(step.operation,step.options,inputs,info)
            if step.operation=='monte_carlo_fir':
                statistics_workflow.validate_marginal_workflow(project,step.sources,bindings,planned)
            retained+=storage
            estimate=retained+decoded+workspace
            if step.operation=='compare' and step.options['alignment']=='experimental':
                estimate+=comparison_work_bytes([descriptions[name] for name in step.sources],
                                                  step.options['count'], experimental=True)
            context.require(estimate)
        except ValueError as exc:
            raise ValueError(f'Etapa {step.label}. {exc}') from exc
        except ResourceLimitError as exc:
            raise ResourceLimitError(f'Etapa {step.label}. {exc}') from exc
        plan.append((step,storage,decoded,estimate))
        planned[step.label]=step
        descriptions[step.label]=info
    return plan


def validate_workflow(project: Project, definition: WorkflowDefinition, bindings, *, context=None):
    """Return a JSON-ready preflight receipt without running engines or storing results."""
    ctx=context if context is not None else ExecutionContext()
    ctx.checkpoint()
    plan=_plan(project.snapshot(),definition,bindings,ctx)
    return {
        'schema':1,
        'status':'preflight_validated',
        'request_sha256':settings_digest(definition.document()),
        'outputs':list(definition.outputs),
        'steps':[{'id':step.label,'operation':step.operation,'inputs':list(step.sources),
                  'estimated_retained_and_decoded_bytes':estimate}
                 for step,_,_,estimate in plan],
    }


def _run_step(project, step, keys, context):
    if step.operation in _ADAPTERS:
        return _ADAPTERS[step.operation].run_step(project,step.operation,step.options,keys,context)
    if step.operation=='compare':
        request=ComparisonRequest(*keys,**step.options)
        return (store_comparison(project,run_comparison(project,request,context=context),context=context),)
    if step.operation=='design_fir':
        options=dict(step.options)
        f1,f2=options.pop('f1_rad'),options.pop('f2_rad')
        request=FIRDesignRequest(**options,f1=f1/math.tau,f2=f2/math.tau if f2 is not None else None)
        return store_fir_design(project,design_fir(request,context),execution=context)
    source_id=keys[0]
    source=project.get(source_id)
    if step.operation=='dft':
        result=calculate_dft(DFTRequest(source,**step.options),context)
        return (store_dft(project,result,source_id=source_id,execution=context)[1],)
    if step.operation=='measure':
        checkpoint=context.checkpoint
        data=asdict(context.run(lambda:finite_measures(source),work_bytes=128*len(source.values)))
        if isinstance(units:=source.metadata.get('amplitude_units'),str) and units:
            data['amplitude_units']=units
        data['axis_units']=source.units
        proof=encoded_digest('calculation',data,checkpoint),(project.record_digest(source_id,checkpoint),),checkpoint
        return (project.add(data,title='Energía, potencia y RMS',operation='measures',parents=keys,verification=proof),)
    if step.operation=='apply_fir':
        result=apply_fir(FIRRequest(source,project.get(keys[1]),**step.options),context)
    else:
        result=calculate_idft(IDFTRequest(source,**step.options),context)
    return (stage_signal(project,result,parents=keys,execution=context),)


@dataclass(frozen=True, slots=True)
class WorkflowRun:
    result_id: str
    outputs: MappingProxyType


@dataclass(frozen=True, slots=True)
class _PreparedWorkflow:
    _baseline: Project
    _staged: Project
    _context: ExecutionContext
    _receipt: WorkflowRun

    def publish(self, project):
        self._context.checkpoint(100)
        project.publish_prepared(self._staged,based_on=self._baseline,before_commit=self._context.checkpoint)
        return self._receipt


def prepare_workflow(project: Project, definition: WorkflowDefinition, bindings, *, context=None):
    """Compute privately so a desktop worker can defer the commit until accepted."""
    ctx=context if context is not None else ExecutionContext()
    ctx.checkpoint()
    baseline=project.snapshot()
    if not isinstance(bindings,dict):
        raise ValueError('Asigná un identificador del proyecto a cada entrada del flujo.')
    records=dict(bindings)
    plan=_plan(baseline,definition,records,ctx)
    staged=baseline.snapshot()
    details={}
    with ctx.aggregate_progress() as progress, ExitStack() as memory:
        progress.checkpoint(0)
        last_reported=0
        memory.enter_context(ctx.reserve(_WORKFLOW_BASE_BYTES))
        retained=_WORKFLOW_BASE_BYTES
        for index,(step,output_bytes,input_bytes,estimate) in enumerate(plan):
            memory.enter_context(ctx.reserve(output_bytes))
            retained+=output_bytes
            # The estimate includes engine workspace for experimental
            # operations. Subtract only actual outer reservations here.
            limit=None if ctx.max_work_bytes is None else max(1,ctx.max_work_bytes-retained-input_bytes)
            def emit(value, position=index):
                nonlocal last_reported
                translated=min(99,(position*100+value)//len(plan))
                if translated>last_reported:
                    last_reported=translated
                    progress.checkpoint(translated)
            emit(0)
            child=replace(ctx,max_work_bytes=limit,progress=emit)
            with ctx.reserve(input_bytes):
                try:
                    primary,*auxiliary=_run_step(staged,step,[records[name] for name in step.sources],child)
                    records[step.label]=primary
                    if auxiliary:
                        details[step.label]=[{'result_id':key} for key in auxiliary]
                except ValueError as exc:
                    raise ValueError(f'Etapa {step.label}. {exc}') from exc
                except ResourceLimitError as exc:
                    raise ResourceLimitError(f'Etapa {step.label}. {exc}') from exc
            emit(100)
        payload=definition.document()
        data={'schema':1,'operation':'project_workflow','definition':payload,'application_version':__version__,
              'request_sha256':settings_digest(payload),'calculated_data':{'records':{
                  label:{'result_id':key} for label,key in records.items()},'details':details},
              'report':'\n\n'.join([definition.title,'Etapas ejecutadas',*[
                  f'{step.label} · {_NAMES[step.operation]} ({", ".join(step.sources)})' for step in definition.steps
              ],'Salidas · '+', '.join(definition.outputs)])}
        checkpoint=ctx.checkpoint
        parents=list(dict.fromkeys([*records.values(),*(ref['result_id'] for row in details.values() for ref in row)]))
        parent_digests=tuple(staged.record_digest(key,checkpoint) for key in parents)
        proof=encoded_digest('calculation',data,checkpoint),parent_digests,checkpoint
        key=staged.add(data,title=definition.title,operation='Flujo de proyecto',parents=parents,verification=proof)
        progress.checkpoint(99 if last_reported<99 else None)
    receipt=WorkflowRun(key,MappingProxyType({label:records[label] for label in definition.outputs}))
    return _PreparedWorkflow(baseline,staged,ctx,receipt)


def run_workflow(project: Project, definition: WorkflowDefinition, bindings, *, context=None):
    """Compute against a snapshot and publish the entire run together."""
    return prepare_workflow(project,definition,bindings,context=context).publish(project)


def workflow_definition(project, key):
    data, parents = project.calculation_for_replay(key, 'project_workflow')
    definition=WorkflowDefinition(data.get('definition'))
    if settings_digest(definition.document())!=data.get('request_sha256'):
        raise ValueError('La definición del flujo no coincide con su huella.')
    outputs = data.get('calculated_data')
    records = outputs.get('records') if isinstance(outputs, dict) else None
    bindings = {}
    for label in definition.inputs:
        entry = records.get(label) if isinstance(records, dict) else None
        key = entry.get('result_id') if isinstance(entry, dict) else None
        if not isinstance(key, str) or key not in parents:
            raise ValueError(f'La entrada {label} no coincide con las referencias guardadas del flujo.')
        bindings[label] = key
    return definition, bindings
