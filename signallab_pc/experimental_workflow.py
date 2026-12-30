"""Finite experimental nodes for the existing transactional workflow planner."""

from dataclasses import asdict
from math import tau, isclose

from .experimental_dsp import MAX_FILTER_ORDER, ConversionPlan, OscillatorState, convert_record, filter_record
from .experimental_comparison import record_reference
from .experimental_editing import select_interval
from .experimental_generation import GeneratorPlan, MAX_RECORD_SAMPLES, generate_signal
from .workflow_capabilities import WorkflowParameterError
from .experimental_measurements import measure_record, normalize_record
from .experimental_signal import ExperimentalClock, MAX_BLOCK_SAMPLES, _finite
from .experimental_time_frequency import STFT_WINDOWS, analyze_stft, stft_layout, stft_frame_signal, synthesize_stft
from .multirate_stream import MAX_BLOCK,MAX_OUTPUT,MAX_PRODUCTS,PolyphasePlan
from .operation_provenance import content_digest, encoded_digest
from .resources import ResourceLimitError
from .signal_semantics import comparison_traits
from .system_clock import reindex_clock
from .wavelet_study import WaveletRequest, study_wavelet
from .experimental_wavelets import wavelet_level


NAMES = {
    'exp_generate': 'Generar un registro experimental',
    'exp_interval': 'Seleccionar un intervalo de muestras',
    'exp_convert': 'Convertir frecuencia y tasa (DDC/DUC)',
    'exp_measure': 'Medir un registro experimental',
    'exp_normalize': 'Normalizar un registro',
    'exp_wavelet': 'Reconstruir o reducir ruido con wavelets',
    'exp_stft': 'Analizar o reconstruir con STFT',
    'exp_filter': 'Filtrar un registro por bloques',
}
ARITIES = {name: (0,) if name == 'exp_generate' else (1,) for name in NAMES}
ARITIES['exp_wavelet'] = (1, 2)
ARITIES['exp_filter'] = (2,)


def generation_plan(options):
    settings = dict(options)
    if 'tones' in settings and isinstance(settings['tones'], (list, tuple)):
        tones = []
        for tone in settings['tones']:
            if isinstance(tone, dict):
                if tone.keys() != {'amplitude', 'frequency_hz', 'phase_rad'}:
                    raise ValueError('Cada tono requiere amplitud, frecuencia y fase.')
                tone = (tone['amplitude'], tone['frequency_hz'], tone['phase_rad'])
            tones.append(tone)
        settings['tones'] = tones
    try:
        plan = GeneratorPlan(**settings)
    except TypeError as error:
        raise ValueError('Revisá los parámetros del generador experimental.') from error
    if plan.samples > MAX_RECORD_SAMPLES:
        raise ResourceLimitError('La generación supera el máximo de un registro finito.')
    return plan


def conversion_plan(options):
    return ConversionPlan(options['mode'], options['offset_hz'],
                          PolyphasePlan.antialias(options['up'], options['down'], phase=options['phase']),
                          phase_rad=options['phase_rad'], output_origin=options['output_origin'])


def parameters(operation, options):
    if operation == 'exp_filter':
        block = options.get('block_size',8192)
        if options.keys()-{'block_size'} or type(block) is not int or not 1 <= block <= MAX_BLOCK_SAMPLES:
            raise WorkflowParameterError('block_size', f'Muestras por bloque. Elegí un entero entre 1 y '
                                         f'{MAX_BLOCK_SAMPLES}. Por ejemplo, 8192.')
        return {'block_size':block}
    if operation == 'exp_stft':
        values = dict(mode='reconstruct', window_length=None, overlap=None, nfft=None, window='hann', beta=5.,
                      boundary='centered', frame=1, spectral_phase='global', frequency_unit='angular')
        options = dict(options)
        for old, new in (('length','window_length'),('phase','spectral_phase')):
            if old in options:
                if new in options:
                    raise ValueError('Cada parámetro de STFT debe aparecer una sola vez.')
                options[new] = options.pop(old)
        if options.keys()-values.keys():
            raise ValueError('Revisá los parámetros STFT de la etapa.')
        values.update(options)
        if (values['mode'] not in ('reconstruct','frame','density') or values['window'] not in STFT_WINDOWS
                or values['boundary'] not in ('centered','tail') or values['spectral_phase'] not in ('global','local')
                or values['frequency_unit'] not in ('angular','hz')):
            raise ValueError('Elegí una salida, ventana, modo de bordes y ejes compatibles con STFT.')
        for label, title, minimum in (('window_length', 'Longitud de ventana', 2),
                                      ('overlap', 'Solape en muestras', 0),
                                      ('nfft', 'Puntos de FFT por ventana', 2),
                                      ('frame', 'Número de ventana', 1)):
            value = values[label]
            if value is None and label!='frame':
                continue
            if type(value) is not int or value < minimum:
                raise WorkflowParameterError(label, f'{title}. Usá un entero mayor o igual a {minimum}.')
        values['beta'] = _finite(values['beta'], 'β de Kaiser')
        if not 0 <= values['beta'] <= 30:
            raise WorkflowParameterError('beta', 'β de Kaiser debe estar entre 0 y 30.')
        return values
    if operation == 'exp_wavelet':
        try:
            return asdict(WaveletRequest(**options))
        except TypeError as error:
            raise ValueError('Revisá los parámetros del estudio wavelet.') from error
    if operation == 'exp_generate':
        generation_plan(options)
        return options
    if operation == 'exp_interval':
        start, stop = options.get('first_sample', 0), options.get('stop_sample')
        if options.keys()-{'first_sample', 'stop_sample'}:
            raise ValueError('El intervalo usa desplazamientos enteros [inicio, fin).')
        if type(start) is not int or start < 0:
            raise WorkflowParameterError('first_sample', 'Inicio del intervalo. Usá 0 para la primera muestra '
                                         'o un entero positivo para empezar más adelante.')
        if stop is not None and (type(stop) is not int or stop <= start):
            raise WorkflowParameterError('stop_sample', f'Fin del intervalo. Elegí un entero mayor que {start}. '
                                         'El fin queda fuera del tramo. Desmarcá «Indicar valor» para llegar al final.')
        return {'first_sample': start, 'stop_sample': stop}
    if operation == 'exp_convert':
        settings = dict(mode='ddc', offset_hz=0., up=1, down=1, phase=0, phase_rad=0., output_origin=0, flush=False)
        if options.keys()-settings.keys() or type(options.get('flush', False)) is not bool:
            raise ValueError('La conversión requiere parámetros DDC/DUC y un modo de vaciado válido.')
        settings.update(options)
        conversion_plan(settings)
        return settings
    if operation == 'exp_measure':
        peaks = options.get('maximum_peaks', 20)
        zero = options.get('zero_component')
        if options.keys()-{'maximum_peaks', 'zero_component'} or type(peaks) is not int or not 0 <= peaks <= 1024:
            raise ValueError('Elegí hasta 1024 picos.')
        if zero not in (None, 'real', 'imag'):
            raise ValueError('Para cruces por cero elegí la parte real o imaginaria.')
        return {'maximum_peaks': peaks, 'zero_component': zero}
    if operation!='exp_normalize':
        raise ValueError('La operación experimental no pertenece al catálogo de flujos.')
    mode = options.get('mode', 'peak')
    if options.keys()-{'mode', 'target'} or mode not in ('peak', 'energy', 'power'):
        raise ValueError('Normalizá por pico, energía o potencia.')
    return {'mode': mode, 'target': _finite(options.get('target', 1.), 'Objetivo', positive=True)}


_UNIFORM_OPERATIONS = {'exp_interval', 'exp_convert', 'exp_filter', 'exp_stft'}


def accepts_source(operation, info, position, options=None):
    if operation in _UNIFORM_OPERATIONS and position == 0 and (
            info.get('irregular_time_grid') or (info.get('physical_clock') or {}).get('irregular_time_grid')):
        return False
    if operation == 'exp_filter' and position==1:
        return (info['kind']=='system' and info.get('domain')=='digital' and not info.get('advance',0)
                and info.get('roc_mode') in (None,'right'))
    if operation == 'exp_stft':
        return info['kind'] == 'signal' and info.get('domain') in ('discrete','continuous') and info.get('data_kind') == 'temporal'
    if operation == 'exp_wavelet':
        return (info['kind'] == 'signal' and info.get('domain') in ('discrete', 'continuous')
                and info.get('data_kind') == 'temporal' and (position == 0 or (options or {}).get('mode') == 'denoise'))
    temporal = info['kind'] == 'signal' and info.get('domain') == 'discrete' and info.get('data_kind') == 'temporal'
    required = operation in ('exp_interval', 'exp_convert', 'exp_filter')
    return temporal and (not required or (info.get('physical_clock') or {}).get('sample_rate_hz') is not None)


def _plan_conversion(source, options):
    plan = conversion_plan(options)
    rate = source['physical_clock']['sample_rate_hz']
    ratio = plan.rate_plan
    output_rate = _finite(rate*(ratio.up/ratio.down), 'Fs convertida', positive=True)
    OscillatorState.start(rate if plan.mode == 'ddc' else output_rate, plan.offset_hz, plan.phase_rad)
    size = plan.output_count(source['count'], flush=options['flush'])
    clock = {'sample_rate_hz': output_rate}
    if (time := source['physical_clock'].get('time_start_s')) is not None:
        time += (ratio.phase/ratio.up)/rate
        clock['time_start_s'] = time
    ExperimentalClock(output_rate, plan.output_origin, clock.get('time_start_s')).validate(plan.output_origin, size)
    return clock, plan.output_origin, size


def _stft_layout(count, options):
    return stft_layout(count,length=options['window_length'],overlap=options['overlap'],
                       nfft=options['nfft'],boundary=options['boundary'])


def plan_step(operation, options, inputs):
    if operation in _UNIFORM_OPERATIONS and inputs:
        from .system_clock import require_uniform_grid
        require_uniform_grid(inputs[0])
        require_uniform_grid(inputs[0].get('physical_clock') or {})
    if operation == 'exp_generate':
        plan = generation_plan(options)
        clock, count = plan.context.clock, plan.samples
        data = dict(kind='signal', domain='discrete', origin=clock.anchor_index, step=1, units='n', count=count,
                    data_kind='temporal', comparison_traits=(plan.units, None, None, None, None),
                    physical_clock={'sample_rate_hz': clock.sample_rate_hz, 'time_start_s': clock.anchor_time_s},
                    experimental_reference=record_reference(plan.context.signal_metadata(clock.anchor_index)))
        return data, 4096+64*count, 0
    if operation == 'exp_filter':
        source,system = inputs
        if not accepts_source(operation,source,0) or not accepts_source(operation,system,1):
            raise ValueError('El filtrado requiere una secuencia con Fs y un sistema digital causal.')
        order=max(system['numerator_count'],system['denominator_count'])-1
        if order>MAX_FILTER_ORDER or source['count']>MAX_RECORD_SAMPLES:
            raise ResourceLimitError('El orden del filtro o el registro supera el límite finito.')
        rate = _finite(source['physical_clock']['sample_rate_hz'],'Fs',positive=True)
        period = system.get('sample_period_s')
        if period is not None and not isclose(period,1/rate,rel_tol=1e-12):
            raise ValueError('El período del filtro difiere del reloj del flujo.')
        output = dict(source)
        output['comparison_traits'] = (source['comparison_traits'][0] or 'arbitrary',None,None,None,None)
        reference = dict(source.get('experimental_reference',{}))
        representation = reference.get('representation') or 'iq'
        if representation!='iq' and system.get('complex_coefficients') is not False:
            reference['calibration_watts_per_unit2']=None
            representation='iq' if system.get('complex_coefficients') else None
        reference['representation']=representation
        output['experimental_reference']=reference
        return output,8192+64*source['count']+128*order,8192+16*source['count']+160*(order+1)
    if operation == 'exp_wavelet':
        source = inputs[0]
        if any(not accepts_source(operation, entry, index, options) for index, entry in enumerate(inputs)):
            raise ValueError('Elegí una señal temporal. La segunda entrada solo se usa como referencia al reducir ruido.')
        if len(inputs) == 2:
            fields = ('domain', 'units', 'origin', 'step', 'count', 'physical_clock', 'comparison_traits')
            contexts=[entry.get('experimental_reference',{}) for entry in inputs]
            if (any(source.get(field) != inputs[1].get(field) for field in fields)
                    or any(contexts[0].get(field)!=contexts[1].get(field) for field in
                           ('representation','center_hz','calibration_watts_per_unit2'))):
                raise ValueError('La referencia limpia debe compartir eje, reloj y unidad con la entrada.')
        count = source['count']
        _,level=wavelet_level(count,options['wavelet'],options['level'],options['extension'])
        if options['selection']=='detail' and options['detail']>level:
            raise ValueError('El detalle elegido no forma parte de la descomposición.')
        return dict(source), 8192+64*count, 4096+16*count*len(inputs)
    source, = inputs
    if not accepts_source(operation, source, 0):
        raise ValueError('Usá un registro temporal discreto. Selección y conversión requieren Fs.')
    count = source['count']
    decoded = 4096+16*count
    if operation == 'exp_stft':
        _, _, nfft, frames = _stft_layout(count,options)
        mode = options['mode']
        if mode == 'reconstruct':
            return dict(source), 8192+64*count, decoded
        if options['frame'] > frames:
            raise ValueError(f'La ventana seleccionada debe estar entre 1 y {frames}.')
        clock = source.get('physical_clock') or {}
        unit = options['frequency_unit']
        if unit == 'hz' and source['domain'] == 'discrete' and clock.get('sample_rate_hz') is None:
            raise ValueError('Registrá Fs para expresar las frecuencias de la ventana en Hz.')
        units = 'Hz' if unit == 'hz' else 'rad/s' if source['domain']=='continuous' else 'rad/muestra'
        rate = (1/_finite(source.get('step'),'Paso temporal',positive=True) if source['domain']=='continuous' else
                _finite(clock.get('sample_rate_hz'),'Fs',positive=True) if unit=='hz' else 1.)
        step = _finite((rate/nfft) * (1. if unit=='hz' else tau),'Separación de bins',positive=True)
        amplitude = (source.get('comparison_traits') or (None,))[0] or 'arbitrary'
        data_kind = 'density' if mode=='density' else 'spectrum'
        meta = dict(operation='spectral_density' if mode=='density' else 'stft', amplitude_units=amplitude,
                    density_units=f'{amplitude}² / {units}', sidedness='two-sided')
        if mode=='density':
            meta['normalization']=('|FFT(x*w)|² / (Fs*sum(w²))' if unit=='hz' else
                '|FFT(x*w)|² / (2*pi*Fs*sum(w²)); Fs=1 for rad/sample')
        else:
            meta['normalization']='FFT(x_segment * window) / sum(window)'
            meta['phase_reference']=('local segment index starts at zero' if options['spectral_phase']=='local' else
                'time relative to first input sample' if unit=='hz' and source['domain']=='discrete' and clock.get('time_start_s') is None
                else 'original temporal coordinates')
        return dict(kind='signal',domain='frequency',units=units,count=nfft,step=step,origin=-(nfft//2)*step,
                    data_kind=data_kind,comparison_traits=comparison_traits('frequency',data_kind,meta)), 8192+64*nfft, decoded
    if operation == 'exp_measure':
        return {'kind': 'calculation'}, 8192+320*options['maximum_peaks']+(count*192 if options['zero_component'] else 0), decoded
    output = dict(source)
    if operation == 'exp_interval':
        first = options['first_sample']
        stop = options['stop_sample'] if options['stop_sample'] is not None else count
        if not 0 <= first < stop <= count:
            raise ValueError('El intervalo pedido no está contenido en el registro.')
        output.update(origin=source.get('origin', 0)+first, count=stop-first,
                      physical_clock=reindex_clock(source['physical_clock'], first, stop-first))
    elif operation == 'exp_convert':
        clock, origin, size = _plan_conversion(source, options)
        output.update(origin=origin, count=size, units='n', physical_clock=clock)
        output['comparison_traits'] = (source['comparison_traits'][0] or 'arbitrary', None, None, None, None)
        reference = dict(source.get('experimental_reference', {}))
        center = reference.get('center_hz')
        shift = options['offset_hz'] if options['mode'] == 'ddc' else -options['offset_hz']
        calibration=reference.get('calibration_watts_per_unit2') if reference.get('representation')=='iq' else None
        reference.update(representation='iq', bandwidth_hz=None, calibration_watts_per_unit2=calibration,
                         amplitude_units=output['comparison_traits'][0], center_hz=None if center is None else _finite(center+shift,'Centro convertido'))
        output['experimental_reference'] = reference
    else:
        traits = comparison_traits('discrete', 'temporal', {
            'amplitude_units': '1', 'normalization': {'mode': options['mode'], 'target': options['target'],
                'source_amplitude_units': source['comparison_traits'][0] or 'arbitrary'},
        })
        output['comparison_traits'] = traits
        output['experimental_reference'] = dict(source.get('experimental_reference', {}), amplitude_units='1',
                                               calibration_watts_per_unit2=None)
    return output, 4096+64*output['count'], decoded


def work_bytes(operation,options,inputs,output):
    """Conservative engine workspace in addition to retained and decoded records."""
    count=output['count'] if operation=='exp_generate' else inputs[0]['count']
    if operation=='exp_generate':
        return 64*count+128*min(count,8192)
    if operation=='exp_interval':return 32*output['count']
    if operation=='exp_measure':return count*(256 if options['zero_component'] else 144)
    if operation=='exp_normalize':return count*128
    if operation=='exp_stft':
        _,_,nfft,frames=_stft_layout(count,options)
        cells=nfft*frames
        return 64*cells+128*count+96*nfft
    if operation=='exp_wavelet':
        return count*320
    if operation=='exp_filter':
        system=inputs[1]
        state=max(system['numerator_count'],system['denominator_count'],2*system.get('sos_count',0))
        return count*64+80*min(count,options['block_size'])+64*state
    if operation=='exp_convert':
        plan=conversion_plan(options).rate_plan
        taps=len(plan.taps)
        per_sample=(taps+plan.up-1)//plan.up
        per_block=min(MAX_OUTPUT,MAX_PRODUCTS//per_sample)
        block=min(count,MAX_BLOCK,8192,max(1,(per_block-1)*plan.down//plan.up))
        out=min(output['count'],max((block*plan.up+plan.down-1)//plan.down+1,
                                   (taps+plan.down-1)//plan.down if options['flush'] else 0))
        # Source mix, polifásico, output mix and the held concatenation.
        return 64*output['count']+120*block+96*(block+taps+plan.history_limit+out)+136*out
    raise ValueError('Operación experimental desconocida.')


def run_step(project, operation, options, keys, context):
    checkpoint = context.checkpoint
    source = project.get(keys[0]) if keys else None
    if operation == 'exp_generate':
        output = generate_signal(generation_plan(options), execution=context)
    elif operation == 'exp_interval':
        output = select_interval(source, options['first_sample'], options['stop_sample'], execution=context)
    elif operation == 'exp_convert':
        output = convert_record(source, conversion_plan(options), flush=options['flush'], execution=context)
    elif operation == 'exp_filter':
        output = filter_record(source,project.get(keys[1]),execution=context,**options)
    elif operation == 'exp_measure':
        output = measure_record(source, **options, execution=context)
    elif operation == 'exp_wavelet':
        reference = project.get(keys[1]) if len(keys) == 2 else None
        output = study_wavelet(source, WaveletRequest(**options), reference=reference, execution=context).signal
    elif operation == 'exp_stft':
        length, overlap, nfft, _ = _stft_layout(len(source.values),options)
        transform = analyze_stft(source,length,overlap,nfft,options['window'],options['beta'],
                                 boundary=options['boundary'],execution=context)
        if options['mode'] == 'reconstruct':
            output = synthesize_stft(transform,execution=context)
        else:
            hz = options['frequency_unit'] == 'hz'
            output = stft_frame_signal(transform,options['frame']-1,physical=hz,hz=hz,
                                       phase=options['spectral_phase'],density=options['mode']=='density')
    else:
        output = normalize_record(source, **options, execution=context)
    digest = (encoded_digest('calculation', output, checkpoint) if isinstance(output, dict)
              else content_digest(output, checkpoint))
    parent_keys = tuple(dict.fromkeys(keys))
    parents = tuple(project.record_digest(key, checkpoint) for key in parent_keys)
    return (project.add(output, title=NAMES[operation], operation=operation, parents=parent_keys,
                        verification=(digest, parents, checkpoint)),)
