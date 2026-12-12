"""Project workflow adapters shared by the desktop, Python API and CLI."""

from . import __version__
from .communications_data import integer, real
from .communications_experiment import (experiment_signal_clocks, experiment_signal_sizes,
                                        experiment_working_set, run_experiment)
from .communications_storage import decode_bits, decode_experiment_spec, load_experiment, store_experiment
from .execution import ExecutionContext
from .operation_provenance import encoded_digest
from .rf_application import RFRequest, run_rf, store_rf
from .rf_communications import RF_FLAT_LINK, RFFlatLinkRequest, calibrate_experiment, project_rf_flat_link
from .rf_line import _grid
from .rf_storage import (MAX_RF_FREQUENCIES, frequency_grid_fingerprint, load_network,
                         port_reference_signature, stored_cascade_grid)


NAMES = {
    'rf_match': 'Diseñar una red de adaptación',
    'rf_cascade': 'Conectar redes RF en cascada',
    RF_FLAT_LINK: 'Presupuesto de enlace desde red RF',
    'communications_link': 'Simular enlace digital',
    'communications_from_rf': 'Simular enlace digital con presupuesto RF',
    'communications_compare': 'Comparar BER, SER y EVM',
    'communications_signal': 'Seleccionar una señal I/Q del enlace',
}
ARITIES = {'rf_match': (0,), 'rf_cascade': (2,), RF_FLAT_LINK: (1,),
           'communications_link': (0, 1), 'communications_from_rf': (1, 2),
           'communications_compare': (2,), 'communications_signal': (1,)}
_SIGNAL_ROLES=('symbols','pilot','upsampled','tx','matched','observed','channel_output','awgn')


def parameters(operation, options):
    if operation == 'rf_match':
        if options.keys() != {'design', 'solution'} or not isinstance(options['design'], dict):
            raise ValueError('Indicá el diseño de adaptación y el índice de la solución elegida desde 0.')
        spec = RFRequest('match', options['design'])
        return {'design': spec.parameters, 'solution': integer(options['solution'], 'La solución', minimum=0)}
    if operation == 'rf_cascade':
        renormalize = options.get('renormalize_internal', False)
        if options.keys()-{'renormalize_internal'} or type(renormalize) is not bool:
            raise ValueError('La cascada admite renormalize_internal como booleano.')
        return {'renormalize_internal': renormalize}
    if operation == RF_FLAT_LINK:
        return RFFlatLinkRequest.from_parameters(options).parameters()
    if operation == 'communications_compare':
        if options:
            raise ValueError('La comparación usa las mediciones guardadas en ambos experimentos.')
        return {}
    if operation == 'communications_signal':
        if options.keys()!={'role'} or options['role'] not in _SIGNAL_ROLES:
            raise ValueError('Elegí una señal I/Q guardada del experimento.')
        return options
    if options.keys() != {'specification'}:
        raise ValueError('La simulación digital requiere la especificación del experimento.')
    spec = decode_experiment_spec(options['specification'])
    if spec.channel_pipeline is not None and spec.channel_pipeline.external_names:
        raise ValueError('El flujo de enlace admite cadenas cuyos canales no requieran señales externas.')
    return {'specification': spec.document()}


def accepts_source(operation, info, position, options=None):
    kind = info.get('data_kind')
    if operation in (RF_FLAT_LINK, 'rf_cascade'):
        return kind == 'rf_network' and info.get('ports') == 2 and info.get('verified') is True
    if operation == 'communications_compare':
        return (kind == 'communications_experiment' and info.get('verified') is True
                and info.get('status','measured') == 'measured')
    if operation == 'communications_signal':
        return kind=='communications_experiment' and info.get('verified') is True and options['role'] in info['signals']
    if operation == 'communications_from_rf' and position == 0:
        return kind == RF_FLAT_LINK and info.get('verified') is True
    return kind == 'communications_bits'


def cascade_source_description(project, key, context):
    info=project.describe(key)
    if accepts_source('rf_cascade',info,0):
        grid, references = stored_cascade_grid(project._records[key]['data'], context)
        info.update(frequency_grid_sha256=grid, port_references=references)
    return info


def plan_step(operation, options, descriptions):
    if not all(accepts_source(operation, info, index, options) for index, info in enumerate(descriptions)):
        if operation == 'communications_compare':
            raise ValueError('Elegí dos experimentos verificados con recepción válida para comparar BER, SER y EVM.')
        if operation == 'communications_signal' and descriptions[0].get('data_kind') == 'communications_experiment':
            raise ValueError('La corrida no produjo la señal I/Q solicitada o su configuración impide generarla.')
        raise ValueError('Los registros del proyecto no corresponden al tipo de entrada del enlace.')
    calculated = {'kind': 'calculation', 'verified': True}
    if operation in ('rf_match', 'rf_cascade'):
        if operation == 'rf_match':
            frequencies = options['design'].get('frequencies_hz')
            if not isinstance(frequencies, list):
                raise ValueError('La adaptación requiere la rejilla de frecuencias en Hz.')
            count = integer(len(frequencies), 'La cantidad de frecuencias RF', maximum=MAX_RF_FREQUENCIES)
            grid=frequency_grid_fingerprint(_grid(frequencies,positive=True))
            source = real(options['design'].get('source_ohm'), 'Impedancia de referencia del diseño en Ω', positive=True)
            references = (port_reference_signature(source),)*2
        else:
            first, second = (integer(info['count'], 'La cantidad de frecuencias RF', maximum=MAX_RF_FREQUENCIES)
                             for info in descriptions)
            grid,other_grid=(info['frequency_grid_sha256'] for info in descriptions)
            if first != second or grid != other_grid:
                raise ValueError('Las rejillas en Hz deben coincidir. Podés interpolar en la banda común.')
            count = first
            left, right = (info['port_references'] for info in descriptions)
            if left[1] != right[0] and not options['renormalize_internal']:
                raise ValueError('Las referencias en la conexión difieren. Elegí renormalizar el enlace interno.')
            references = left[0], right[1]
        # Include the RF record, its report and possible alternate solutions of the matching problem.
        decoded = 320*count if operation == 'rf_cascade' else 0
        return {**calculated, 'data_kind': 'rf_network', 'ports': 2, 'count': count,
                'frequency_grid_sha256':grid, 'port_references':references}, 65_536 + 640*count, decoded
    if operation == RF_FLAT_LINK:
        integer(descriptions[0]['count'], 'La cantidad de frecuencias RF', maximum=MAX_RF_FREQUENCIES)
        return {**calculated, 'data_kind': RF_FLAT_LINK}, 16_384, 0
    if operation == 'communications_compare':
        return {**calculated, 'data_kind': 'communications_comparison'}, 16_384, 0
    if operation == 'communications_signal':
        return descriptions[0]['signals'][options['role']],0,0
    spec = decode_experiment_spec(options['specification'])
    bit_source = descriptions[-1] if descriptions and descriptions[-1].get('data_kind') == 'communications_bits' else None
    if bit_source is not None and (type(bit_source['count']) is not int or bit_source['count'] != spec.bit_count):
        raise ValueError('La cantidad de bits del registro debe coincidir con la especificación.')
    stages = 0 if spec.channel_pipeline is None else len(spec.channel_pipeline.stages)
    sizes=experiment_signal_sizes(spec,calibrated=operation=='communications_from_rf')
    clocks = experiment_signal_clocks(spec, sizes)
    from .experimental_comparison import record_reference
    reference = record_reference({'communications_representation': 'complex_baseband', 'amplitude_units': '1'})
    signals = {
        role: {'kind':'signal', 'domain':'discrete', 'count':sizes[role], 'units':'n', 'data_kind':'temporal',
               'comparison_traits':('1',None,None,None,None), 'origin':0, 'step':1, **clock,
               'experimental_reference': reference,
               'physical_clock': clock if 'time_start_s' in clock else None}
        for role, clock in clocks.items()
    }
    # The estimate holds the staged payload through publication, separately from each engine's scratch budget.
    return {**calculated, 'data_kind': 'communications_experiment','signals':signals}, 16_384 + (
        2 + stages
    ) * experiment_working_set(spec), 3 * spec.bit_count if bit_source is not None else 0


def _measurements(report):
    metrics = report.get('metrics')
    if not isinstance(metrics, dict):
        raise ValueError('El experimento carece de una recepción válida para calcular BER, SER y EVM.')
    keys = ('ber', 'ser', 'evm')
    values = [metrics[key][field] for key, field in zip(keys, ('value', 'value', 'percent'), strict=True)]
    if any(type(value) not in (int, float) for value in values):
        raise ValueError('La comparación requiere métricas BER, SER y EVM medibles.')
    alignment = metrics['specification']
    window = tuple(alignment[key] for key in ('transmitted_start', 'received_start', 'symbol_count'))
    basis = (window, metrics['ber']['evaluated'], metrics['ser']['evaluated'], metrics['excluded_padding_bits'],
             metrics['evm']['amplitude_units'])
    return dict(zip(keys, values, strict=True)), basis


def compare_communications(project, left_id, right_id, *, context=None):
    """Compare paired quality measurements for the same transmitted payload and setup."""
    if left_id == right_id:
        raise ValueError('Elegí dos experimentos de comunicaciones distintos.')
    context = context or ExecutionContext()
    snapshot = project.snapshot()
    left, right = (load_experiment(snapshot, key, context, verify_sources=True) for key in (left_id, right_id))
    if any(getattr(left.specification, attr) != getattr(right.specification, attr)
           for attr in ('constellation', 'pulse', 'symbol_rate_hz', 'synchronization', 'bit_count')):
        raise ValueError('La comparación requiere la misma constelación, pulso, reloj y configuración del receptor.')
    if (left.specification.synchronization.mode=='estimated'
            and (left.specification.pilot_symbols != right.specification.pilot_symbols
                 or left.report['provenance']['stream_seeds'][1] != right.report['provenance']['stream_seeds'][1])):
        raise ValueError('La comparación con sincronismo estimado requiere los mismos pilotos.')
    original = left.report['provenance']['input_bits_sha256']
    if original != right.report['provenance']['input_bits_sha256']:
        raise ValueError('La comparación pareada requiere los mismos bits transmitidos.')
    a, expected = _measurements(left.report)
    b, observed = _measurements(right.report)
    if expected != observed:
        raise ValueError('Los experimentos deben evaluar el mismo tramo, cantidad de símbolos y referencia de EVM.')
    difference = {name: b[name] - a[name] for name in a}
    document = {
        'schema': 1, 'operation': 'communications_comparison', 'application_version': __version__,
        'metrics': {'baseline': a, 'variant': b, 'difference': difference, 'units': {
            'ber': 'fracción', 'ser': 'fracción', 'evm': 'puntos porcentuales para la diferencia'}},
        'comparison_basis': {'input_bits_sha256': original, 'evaluated_bits': expected[1],
                             'evaluated_symbols': expected[2]},
        'conditions': ['Diferencias observadas B − A sobre el mismo registro. No se infiere un intervalo para la diferencia.'],
        'report': (f"BER {a['ber']:.6g} → {b['ber']:.6g}\nSER {a['ser']:.6g} → {b['ser']:.6g}"
                   f"\nEVM {a['evm']:.6g} % → {b['evm']:.6g} %"),
    }
    parents = (left_id, right_id)
    checkpoint = context.checkpoint
    proof = encoded_digest('calculation', document, checkpoint), tuple(
        snapshot.record_digest(key, checkpoint) for key in parents
    ), checkpoint
    return project.add(document, title='Comparación de calidad del enlace', operation='Comparar BER, SER y EVM',
                       parents=parents, verification=proof)


def run_step(project, operation, options, keys, context):
    if operation == 'rf_match':
        result = run_rf(RFRequest('match', options['design']), context=context)
        index = integer(options['solution'], 'La solución', minimum=0, maximum=len(result.data['responses'])-1)
        receipt = store_rf(project, result, context=context)
        choices = [receipt['product_id'], *receipt['alternative_ids']]
        return choices[index], receipt['result_id']
    if operation == 'rf_cascade':
        snapshots = tuple(load_network(project, key, context=context) for key in keys)
        result = run_rf(RFRequest('cascade', options), snapshots, context=context)
        receipt = store_rf(project, result, source_ids=keys, context=context)
        return receipt['product_id'], receipt['result_id']
    if operation == RF_FLAT_LINK:
        return (project_rf_flat_link(project, keys[0], RFFlatLinkRequest.from_parameters(options), context=context),)
    if operation == 'communications_compare':
        return (compare_communications(project, *keys, context=context),)
    if operation == 'communications_signal':
        experiment=load_experiment(project,keys[0],context,verify_sources=True)
        identifier=experiment.records.get(options['role'])
        if identifier is None or project.describe(identifier)['kind']!='signal':
            raise ValueError('La corrida no produjo la señal I/Q indicada. Revisá la recepción y el modelo del canal.')
        return (identifier,)
    spec = decode_experiment_spec(options['specification'])
    rf_link = None
    if operation == 'communications_from_rf':
        rf_link, *keys = keys
        spec, _ = calibrate_experiment(project, rf_link, spec, context=context)
    bit_record = keys[0] if keys else None
    bits = None if bit_record is None else decode_bits(project._records[bit_record]['data'], context)
    result = run_experiment(spec, bits=bits, execution=context)
    return (store_experiment(project, result, context, bit_record=bit_record, rf_link_record=rf_link),)
