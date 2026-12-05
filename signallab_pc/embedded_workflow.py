"""Adapt the existing discrete realizations and analog prototype to project workflows."""

import numpy as np

from . import __version__
from .communications_data import integer, real
from .filters import rc
from .fixed_filter import (MAX_DIRECT_ORDER, MAX_SAMPLES, MAX_TRACE_CODES, FixedFilterRequest,
                           execute_filter, store_fixed_filter, validate_realization_size)
from .operation_provenance import content_digest, encoded_digest, settings_digest
from .resources import ResourceLimitError
from .system_conditions import require_causal_roc


NAMES = {'design_rc': 'Filtro RC', 'discretize_bilinear': 'Discretización bilineal',
         'fixed_realize': 'Realizar filtro en punto fijo', 'fixed_signal': 'Recuperar señal de la realización'}
ARITIES = {'design_rc': (0,), 'discretize_bilinear': (1,), 'fixed_realize': (2,), 'fixed_signal': (1,)}
_SIGNAL_ROLES = ('output', 'reference', 'storage_reference')


def parameters(operation, options):
    if operation == 'design_rc':
        required = {'kind', 'resistance_ohm', 'capacitance_f'}
        if not required <= options.keys() or options.keys()-required-{'stages'}:
            raise ValueError('El filtro RC requiere tipo, resistencia en Ω y capacidad en F.')
        if options['kind'] not in ('lowpass', 'highpass'):
            raise ValueError('El filtro RC admite lowpass o highpass.')
        return {'kind': options['kind'], 'resistance_ohm': real(options['resistance_ohm'], 'R en Ω', positive=True),
                'capacitance_f': real(options['capacitance_f'], 'C en F', positive=True),
                'stages': integer(options.get('stages', 1), 'Etapas', maximum=MAX_DIRECT_ORDER)}
    if operation == 'discretize_bilinear':
        if options.keys() != {'period_s'}:
            raise ValueError('Indicá el período de la bilineal en segundos.')
        return {'period_s': real(options['period_s'], 'El período en segundos', positive=True)}
    if operation == 'fixed_realize':
        return FixedFilterRequest.from_document(options).document()
    if options.keys() != {'role'} or options['role'] not in _SIGNAL_ROLES:
        raise ValueError('Elegí output, reference o storage_reference.')
    return options


def accepts_source(operation, info, position, options):
    if operation == 'fixed_signal':
        return (info.get('data_kind') == 'fixed_filter' and info.get('verified') is True
                and options['role'] in info['signals'])
    if operation == 'discretize_bilinear':
        return info['kind'] == 'system' and info.get('domain') == 'analog'
    if position == 0:
        return info['kind'] == 'signal' and info.get('domain') == 'discrete' and info.get('data_kind') == 'temporal'
    return info['kind'] == 'system' and info.get('domain') == 'digital' and not info.get('advance')


def _coefficients(info):
    return max(info['numerator_count'], info['denominator_count'])


def plan_step(operation, options, inputs):
    if not all(accepts_source(operation, info, index, options) for index, info in enumerate(inputs)):
        raise ValueError('Elegí una entrada compatible. La realización necesita una secuencia temporal y un H(z) causal.')
    if operation == 'design_rc':
        count = options['stages']+1
        return {'kind': 'system', 'domain': 'analog', 'numerator_count': count if options['kind']=='highpass' else 1,
                'denominator_count': count,
                'sample_period_s': None}, 4096+512*count, 0
    if operation == 'discretize_bilinear':
        source, = inputs
        count = _coefficients(source)
        if count > MAX_DIRECT_ORDER+1:
            raise ResourceLimitError('El filtro excede el orden de la realización directa.')
        return {**source, 'domain': 'digital', 'sample_period_s': options['period_s'], 'sos_count': 0,
                'advance': 0, 'numerator_count': count, 'denominator_count': count,
                'coefficient_counts_exact': False, 'denominator_has_feedback': None}, 8192+512*count, 512*count
    if operation == 'fixed_signal':
        return inputs[0]['signals'][options['role']], 0, 0
    source, filter_ = inputs
    request = FixedFilterRequest.from_document(options)
    count = source['count']+request.tail
    if count > MAX_SAMPLES:
        raise ResourceLimitError(f'La realización admite hasta {MAX_SAMPLES} muestras con la cola incluida.')
    if filter_.get('coefficient_counts_exact', True):
        states = validate_realization_size(filter_['numerator_count'], filter_['denominator_count'],
                                          filter_.get('sos_count', 0), count, request)
        trace = states*count if request.trace_states else 0
    else:
        # Exact cancellation in the bilinear mapping can reduce this provisional order.
        trace = min(MAX_TRACE_CODES, 2*(_coefficients(filter_)-1)*count) if request.trace_states else 0
    description = {field:source[field] for field in ('kind','domain','data_kind','units','comparison_traits')}
    if 'origin' in source:
        description.update(origin=source['origin'],step=1)
    description['count'] = count
    if (declared := source.get('physical_clock')) is not None:
        from .system_clock import input_period_clock, reindex_clock

        clock = input_period_clock(filter_.get('sample_period_s'), declared, source['count'])
        description['physical_clock'] = reindex_clock(clock, 0, count)
    return {'kind': 'calculation', 'data_kind': 'fixed_filter', 'verified': True,
            'signals': {role: description for role in _SIGNAL_ROLES}}, 32768+256*count+128*trace, (
                16*source['count']+512*_coefficients(filter_)
            )


def _store_transfer(project, transfer, title, parents, specification, context, **details):
    checkpoint = context.checkpoint
    digest = content_digest(transfer, checkpoint)
    origins = tuple(project.record_digest(key, checkpoint) for key in parents)
    key = project.add(transfer, title=title, operation=title, parents=parents, verification=(digest, origins, checkpoint))
    data = {'schema': 1, 'operation': specification['operation'], 'application_version': __version__,
            'settings': specification, 'request_sha256': settings_digest(specification), **details}
    report = project.add(data, title=title+' · método', operation=title, parents=(key,),
                         verification=(encoded_digest('calculation', data, checkpoint), (digest,), checkpoint))
    return key, report


def run_step(project, operation, options, keys, context):
    if operation == 'design_rc':
        transfer = context.run(lambda: rc(options['kind'], options['resistance_ohm'],
                                          options['capacitance_f'], options['stages']))
        return _store_transfer(project, transfer, 'Diseño RC', (), {'operation': operation, **options}, context,
                               time_constant_s=options['resistance_ohm']*options['capacitance_f'])
    if operation == 'discretize_bilinear':
        from .bilinear_mapping import convert

        parent, = keys
        source = project.get(parent)
        require_causal_roc(source)
        if np.trim_zeros(source.b,'f').size > source.a.size:
            raise ValueError('La discretización para realizar en punto fijo requiere una H(s) propia.')
        order = max(len(source.a), len(source.b))
        transfer, procedure, expression = context.run(lambda: convert(source, options['period_s']),
                                                      work_bytes=16384*order**2)
        return _store_transfer(project, transfer, 'Discretización bilineal', (parent,),
                               {'operation': operation, **options}, context, procedure=procedure,
                               expression=expression, period_s=transfer.sample_period_s)
    if operation == 'fixed_signal':
        header = project._records[keys[0]]
        project._verify_record(header, context.checkpoint, {})
        identifier = header['data']['calculated_data'].get(options['role'], {}).get('result_id')
        if identifier not in header['parents'] or project.describe(identifier)['kind'] != 'signal':
            raise ValueError('La referencia temporal no está disponible como un registro finito.')
        return (identifier,)
    source_id, system_id = keys
    system, source = project.get(system_id), project.get(source_id)
    request = FixedFilterRequest.from_document(options)
    try:
        result = execute_filter(system, source, request, context=context)
    except OverflowError as exc:
        raise ValueError(str(exc)) from exc
    receipt = store_fixed_filter(project, system, source, result, system_id=system_id, source_id=source_id, context=context)
    return (receipt['result_id'], receipt['system_id'], receipt['signal_id'], *receipt['references'].values())
