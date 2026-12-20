"""Headless access to experimental records using the shared project format."""

from argparse import ArgumentParser
from dataclasses import asdict
from pathlib import Path

from . import session
from .cli_session import add_execution_arguments, add_output_arguments, add_session_arguments, load_input, load_signal_file, run_command
from .experimental_editing import EDIT_TITLES, edit_clocked_record
from .experimental_generation import GeneratorPlan, generate_signal
from .experimental_measurements import measure_record, normalize_record
from .input_files import read_json
from .model import Signal
from .project import Project


def _generate(args, execution):
    if args.request.resolve() == args.output.resolve():
        raise ValueError('Usá una ruta distinta para el proyecto de salida.')
    settings = read_json(args.request, checkpoint=execution.checkpoint, max_bytes=65536)
    if not isinstance(settings, dict):
        raise ValueError('La solicitud de generación debe ser un objeto JSON.')
    result = generate_signal(GeneratorPlan(**settings), block_size=args.block_size, execution=execution)
    project = Project()
    key = project.add(result, operation='Generar registro experimental')
    session.save(args.output, project, session.empty_workspace(), checkpoint=execution.checkpoint)
    return {'result_id': key, 'sample_count': len(result.values), 'sample_rate_hz': result.metadata['sample_rate_hz']}


def _operate(args, execution):
    project, workspace, source = load_input(args, execution)
    reference_id = getattr(args, 'reference_record', None)
    if args.operation == 'sigmf-export':
        from .iq_encoding import IQEncoding
        from .sigmf_storage import save_sigmf
        if args.session is not None and args.session.resolve() == args.output.resolve():
            raise ValueError('Usá una salida diferente al archivo de proyecto.')
        return save_sigmf(source, args.output, IQEncoding(args.datatype, args.scale, args.code_offset), execution=execution)
    if args.operation == 'measure':
        result = measure_record(source, maximum_peaks=args.peaks, zero_component=args.zero_component, execution=execution)
        label = 'Medidas de registro experimental'
    elif args.operation == 'normalize':
        result = normalize_record(source, args.mode, target=args.target, execution=execution)
        label = 'Normalizar registro experimental'
    elif args.operation in ('stft-reconstruct', 'stft-frame'):
        from .experimental_time_frequency import analyze_stft, stft_frame_signal, synthesize_stft
        from .stft_profiles import plan_stft, sample_rate
        plan = plan_stft(len(source.values),rate=sample_rate(source),profile=args.profile,
            length=args.length,overlap=args.overlap,nfft=args.nfft,boundary=args.boundary,
            window=args.window,beta=args.beta)
        length, overlap, nfft, frames = plan.length, plan.overlap, plan.nfft, plan.frames
        if args.operation == 'stft-frame' and not 1 <= args.frame <= frames:
            raise ValueError(f'Elegí una ventana entre 1 y {frames}.')
        if (args.operation == 'stft-frame' and args.frequency_unit=='hz' and source.domain=='discrete'
                and source.metadata.get('sample_rate_hz') is None):
            raise ValueError('Registrá Fs para expresar las frecuencias de la ventana en Hz.')
        transform = analyze_stft(source, length, overlap, nfft, args.window, args.beta,
                                 boundary=args.boundary, execution=execution)
        if args.operation == 'stft-reconstruct':
            result = synthesize_stft(transform, execution=execution)
            label = 'Reconstrucción por STFT'
        else:
            hz = args.frequency_unit == 'hz'
            result = stft_frame_signal(transform,args.frame-1,physical=hz,hz=hz,phase=args.phase,density=args.density)
            label = 'Densidad STFT de una ventana' if args.density else 'Espectro STFT de una ventana'
    elif args.operation == 'filter-record':
        from .experimental_dsp import filter_record
        if args.session is None:
            raise ValueError('Usá una sesión que contenga el registro y el sistema digital.')
        reference_id = args.system_record
        result = filter_record(source,project.get(reference_id),block_size=args.block_size,execution=execution)
        label = 'Filtrado causal de un registro por bloques'
    elif args.operation == 'convert':
        from .experimental_dsp import ConversionPlan, convert_record
        from .multirate_stream import PolyphasePlan
        rate_plan = (PolyphasePlan(args.up, args.down, args.taps, args.rate_phase) if args.taps
                     else PolyphasePlan.antialias(args.up, args.down, phase=args.rate_phase))
        plan = ConversionPlan(args.mode, args.offset_hz, rate_plan, phase_rad=args.phase_rad,
                              output_origin=args.output_origin)
        result = convert_record(source, plan, flush=args.flush, execution=execution)
        label = f'Conversión digital de frecuencia · {args.mode.upper()}'
    else:
        from .wavelet_study import WaveletRequest, study_wavelet
        denoise = args.operation == 'wavelet-denoise'
        if reference_id and not args.session:
            raise ValueError('Usá --reference-record con un proyecto de entrada en --session.')
        reference = project.get(reference_id) if reference_id else None
        request = WaveletRequest('denoise' if denoise else 'reconstruct', args.wavelet, args.extension,
                                 args.level, args.selection, args.detail, args.mode if denoise else 'soft',
                                 args.threshold if denoise else None)
        result = study_wavelet(source, request, reference=reference, execution=execution).signal
        label = 'Reducción de ruido por wavelets' if denoise else 'Reconstrucción por wavelets'
    parent = args.record or project.add(source, operation='Registro de entrada')
    parents = (parent, reference_id) if reference_id and reference_id != parent else (parent,)
    from .operation_provenance import content_digest, encoded_digest
    checkpoint = execution.checkpoint
    digest = encoded_digest('calculation',result,checkpoint) if isinstance(result,dict) else content_digest(result,checkpoint)
    verification = digest, tuple(project.record_digest(key,checkpoint) for key in parents), checkpoint
    key = project.add(result, title=label, operation=label, parents=parents, verification=verification)
    session.save(args.output, project, workspace, checkpoint=execution.checkpoint)
    return {'source_id': parent, 'result_id': key}


def _scalogram(args, execution):
    from .experimental_wavelets import analyze_cwt
    from .operation_provenance import content_digest
    from .wavelet_study import save_scalogram, scalogram_scales

    if args.output.suffix.lower() != '.npz' or args.output.resolve() == (args.session or args.signal).resolve():
        raise ValueError('Elegí un archivo NPZ de salida distinto de la entrada.')
    _, _, source = load_input(args, execution)
    scales = scalogram_scales(args.wavelet, args.min_scale, args.max_scale, args.scales)
    surface = analyze_cwt(source, scales, wavelet=args.wavelet, execution=execution)
    save_scalogram(args.output, surface, source_digest=content_digest(source, execution.checkpoint), execution=execution)
    return {'output': str(args.output), 'samples': len(surface.coordinates), 'scales': len(surface.scales),
            'frequency_units': surface.metadata['frequency_units']}


def _edit(args, execution):
    from .operation_provenance import content_digest

    project, workspace, source = load_input(args, execution)
    operation = args.operation
    options = {name: getattr(args, name) for name in args.settings}
    second_id = getattr(args, 'second_record', None)
    other = None
    if second_id is not None:
        if args.session is None:
            raise ValueError('Usá --second-record con una sesión de entrada.')
        other = project.get(second_id)
    if (path := getattr(args, 'secondary_signal', None)) is not None:
        if path.resolve() == args.output.resolve():
            raise ValueError('Elegí una sesión de salida distinta de las señales de entrada.')
        other = load_signal_file(path, execution)
    if other is not None and not isinstance(other, Signal):
        raise ValueError('El segundo registro debe ser una señal.')
    result = edit_clocked_record(operation, source, other=other, execution=execution, **options)
    title = EDIT_TITLES[operation]
    result.name = title + ' · ' + source.name
    checkpoint = execution.checkpoint
    primary_id = args.record or project.add(source,operation='Registro de entrada')
    if other is not None and second_id is None:
        second_id = project.add(other,operation='Segundo registro de entrada')
    parents = tuple(dict.fromkeys(key for key in (primary_id, second_id) if key))
    verification = (content_digest(result, checkpoint), tuple(project.record_digest(key, checkpoint) for key in parents),
                    checkpoint)
    key = project.add(result, operation=title, parents=parents, verification=verification)
    session.save(args.output, project, workspace, checkpoint=checkpoint)
    return {'source_id': primary_id, 'result_id': key, 'sample_count': len(result.values)}


def _sigmf_import(args, execution):
    from .sigmf_storage import copy_sigmf, open_sigmf
    recording = open_sigmf(args.input, rate_override=args.rate, execution=execution)
    if args.operation == 'sigmf-copy':
        return copy_sigmf(recording, args.output, execution=execution)
    if args.output.resolve() in (recording.path, recording.data_path):
        raise ValueError('Usá una salida distinta a los archivos SigMF de entrada.')
    result = recording.read_signal(start=args.start, stop=args.stop, execution=execution)
    project = Project()
    reference_id=project.add(recording.reference(),title='Referencia SigMF',operation='Importar grabación')
    key = project.add(result, operation='Importar intervalo SigMF',parents=[reference_id])
    session.save(args.output, project, session.empty_workspace(), checkpoint=execution.checkpoint)
    return {'result_id': key, 'reference_id':reference_id,'reference': recording.reference()}


def _raw_import(args,execution):
    from .raw_iq_application import RawIqRequest,archive_raw_record
    request=RawIqRequest(args.datatype,args.rate,args.center_hz,args.scale,args.code_offset,
                         args.first_index,args.start_s,args.units)
    return archive_raw_record(args.input,args.output,request,max_bytes=args.data_bytes,execution=execution)


def _discover(args, execution):
    from .sdr_device import SdrError
    from .sdr_isolation import discover_isolated_soapy
    from .sdr_virtual import VIRTUAL_DESCRIPTOR
    execution.checkpoint()
    status = None
    try:
        devices = discover_isolated_soapy(args.driver,python=args.driver_python,execution=execution)
    except SdrError as error:
        devices = ()
        status = {'code': error.code, 'message': str(error)}
    execution.checkpoint()
    return {'devices': [asdict(device) for device in (VIRTUAL_DESCRIPTOR, *devices)], 'driver_status': status}


def _capture(args, execution):
    from .iq_encoding import IQEncoding
    from .sdr_acquisition import AcquisitionOptions, acquire, virtual_tone_source
    from .sdr_device import SdrConfiguration, SdrError
    from .sdr_isolation import IsolatedSoapySdr, discover_isolated_soapy
    from .sdr_virtual import VirtualSdr
    from .sigmf_storage import open_sigmf
    archive = args.output.suffix.lower() == '.sigmf'
    representation = 'iq'
    try:
        if args.device is not None:
            if args.rate is None or args.center_hz is None:
                raise ValueError('Indicá Fs y frecuencia central para la recepción con un equipo físico.')
            descriptor = next((device for device in discover_isolated_soapy(args.driver,python=args.driver_python,execution=execution) if device.identity == args.device), None)
            if descriptor is None:
                raise ValueError('El identificador ya no está en los dispositivos detectados.')
            device = IsolatedSoapySdr(descriptor,python=args.driver_python,execution=execution)
            rate, center = args.rate, args.center_hz
        elif args.replay is not None:
            recording = open_sigmf(args.replay, rate_override=args.rate, execution=execution)
            if args.output.resolve() in (recording.path, recording.data_path):
                raise ValueError('La salida requiere una ruta distinta al SigMF de entrada.')
            context = recording.index.captures[0].context
            representation = context.representation
            rate = context.clock.sample_rate_hz
            center = args.center_hz if args.center_hz is not None else context.center_hz
            device = VirtualSdr(recording, playback=args.playback)
        else:
            rate = args.rate if args.rate is not None else 1e6
            center = args.center_hz if args.center_hz is not None else 0.
            device = None
        samples = args.samples if archive or args.samples is not None or args.duration is not None else 262144
        options = AcquisitionOptions(samples=samples,
                                     duration_s=args.duration, maximum_wall_s=args.wall_seconds, timeout_ms=args.read_timeout,
                                     data_bytes=args.data_bytes)
        request = SdrConfiguration(center, rate, bandwidth_hz=args.bandwidth, gain_db=args.gain,
                                   agc=args.agc, antenna=args.antenna, channel=args.channel, buffer_samples=args.buffer_samples)
        if device is None:
            device = virtual_tone_source(request, options, playback=args.playback)
        datatype = args.datatype or ('cf32_le' if representation == 'iq' else 'rf32_le')
        result = acquire(device, request, options, path=args.output if archive else None,
                         encoding=IQEncoding(datatype) if archive else None, execution=execution)
    except SdrError as error:
        raise ValueError(str(error)) from error
    keys = []
    source_id=None
    if not archive:
        project = Project()
        if result.source_reference is not None:
            source_id=project.add(result.source_reference,title='Referencia SigMF de origen',operation='Reproducir grabación')
        keys = [project.add(record, operation='Captura RX',parents=[source_id] if source_id else []) for record in result.records]
        session.save(args.output, project, session.empty_workspace(), checkpoint=execution.checkpoint)
    return {'result_ids': keys, 'reference': result.reference, 'source_reference':result.source_reference,
            'source_reference_id':source_id,'configuration': asdict(result.configuration),
            'telemetry': asdict(result.telemetry), 'capture': asdict(result.continuity),
            'queue': asdict(result.queue), 'rx_refill': result.rx_refill, 'finish': result.finish_reason}


def _capture_instrument(args, execution):
    from .instrument_application import ScopeRequest, read_scope
    from .instrument_scpi import InstrumentError

    try:
        request = ScopeRequest(args.channel, args.max_points, args.timeout_ms, args.visa_resource, args.backend)
        result = read_scope(request, execution=execution,driver_python=args.driver_python)
    except InstrumentError as error:
        raise ValueError(str(error)) from error
    project = Project()
    key = project.add(result.signal, operation='Capturar traza instrumental')
    session.save(args.output, project, session.empty_workspace(), checkpoint=execution.checkpoint)
    return {'result_id': key, 'device': asdict(result.identity), 'profile': result.profile,
            'channel': result.channel, 'simulated': result.simulated, 'sample_count': len(result.signal.values),
            'data_sha256': result.data_sha256}


def _transmit(args, execution):
    from .experimental_signal import SampleBlock
    from .sdr_device import SdrConfiguration,SdrError
    from .sdr_isolation import IsolatedSoapySdr,discover_isolated_soapy
    from .sdr_virtual import VirtualSdr
    from .sdr_transmission import transmit_record,validate_burst
    if args.confirm_transmission is not True:
        raise ValueError('La ráfaga requiere --confirm-transmission para cada ejecución.')
    project,workspace,source=load_input(args,execution)
    clock=SampleBlock.from_signal(source,stop=1).context
    physical=args.device is not None
    if physical and (args.center_hz is None or args.gain is None):
        raise ValueError('Para TX físico indicá explícitamente --center-hz y --gain.')
    center=args.center_hz if args.center_hz is not None else clock.center_hz
    request=SdrConfiguration(center,clock.clock.sample_rate_hz,bandwidth_hz=args.bandwidth,
                             gain_db=args.gain if physical else 0.,antenna=args.antenna if physical else None,
                             channel=args.channel if physical else 0,buffer_samples=args.buffer_samples)
    validate_burst(source,request,args.maximum_seconds,physical=physical)
    try:
        if physical:
            descriptor=next((item for item in discover_isolated_soapy(args.driver,python=args.driver_python,execution=execution)
                             if item.identity==args.device),None)
            if descriptor is None:raise ValueError('El dispositivo TX ya no aparece en el inventario.')
            device=IsolatedSoapySdr(descriptor,python=args.driver_python,execution=execution)
        else:
            device=VirtualSdr()
        result=transmit_record(device,source,request,confirmed=True,maximum_seconds=args.maximum_seconds,execution=execution)
    except SdrError as error:
        raise ValueError(str(error)) from error
    parent=args.record or project.add(source,operation='Registro de ráfaga TX')
    key=project.add(result.receipt,title='Comprobante SDR de ráfaga',operation='Ráfaga SDR',parents=[parent])
    received=project.add(result.loopback,operation='RX de loopback digital',parents=[parent,key]) if result.loopback is not None else None
    session.save(args.output,project,workspace,checkpoint=execution.checkpoint)
    return {'result_id':key,'loopback_id':received,**result.receipt}


def _instrument_devices(args, execution):
    from .instrument_virtual import VirtualInstrument

    endpoints = (dict(address=VirtualInstrument.endpoint, simulated=True),)
    if args.visa:
        from .instrument_scpi import InstrumentError
        from .instrument_isolation import discover_isolated_visa
        try:
            devices = discover_isolated_visa(backend=args.backend,python=args.driver_python,execution=execution)
        except InstrumentError as error:
            raise ValueError(str(error)) from error
        endpoints += tuple(dict(address=device, simulated=False) for device in devices)
    return {'devices': endpoints}


def main(argv=None):
    parser = ArgumentParser(prog='signallab-pc experiment', description='Generá y medí registros de ingeniería experimental.')
    commands = parser.add_subparsers(dest='operation', required=True)
    generate = commands.add_parser('generate', help='Generá un registro a partir de un plan JSON.')
    generate.add_argument('--request', type=Path, required=True)
    generate.add_argument('--block-size', type=int, default=8192)
    add_output_arguments(generate)
    generate.set_defaults(execute=_generate)
    measure = commands.add_parser('measure', help='Calculá medidas de un registro almacenado.')
    measure.add_argument('--peaks', type=int, default=20)
    measure.add_argument('--zero-component', choices=('real', 'imag'))
    add_session_arguments(measure)
    measure.set_defaults(execute=_operate)
    normalize = commands.add_parser('normalize', help='Normalizá por amplitud, energía o potencia.')
    normalize.add_argument('--mode', choices=('peak', 'energy', 'power'), default='peak')
    normalize.add_argument('--target', type=float, default=1.0)
    add_session_arguments(normalize)
    normalize.set_defaults(execute=_operate)
    edits = {name: commands.add_parser(name, help=EDIT_TITLES[name])
             for name in ('concatenate','repeat','delay','gain','envelope')}
    for name in ('concatenate','envelope'):
        auxiliary = edits[name].add_mutually_exclusive_group(required=True)
        auxiliary.add_argument('--second-record', help='Identificador de la segunda señal dentro de --session.')
        auxiliary.add_argument('--secondary-signal', type=Path, help='Archivo de la segunda señal.')
    edits['concatenate'].add_argument('--placement', choices=('contiguous','append'), default='contiguous')
    edits['repeat'].add_argument('--repetitions', type=int, required=True)
    edits['delay'].add_argument('--delay-samples', type=float, required=True)
    edits['delay'].add_argument('--half-length', type=int, default=32)
    edits['delay'].add_argument('--beta', type=float, default=8.6)
    edits['gain'].add_argument('--amplitude', type=float, default=1.)
    edits['gain'].add_argument('--phase-rad', type=float, default=0.)
    edit_settings = {'concatenate': ('placement',), 'repeat': ('repetitions',),
                     'delay': ('delay_samples','half_length','beta'), 'gain': ('amplitude','phase_rad'), 'envelope': ()}
    for name, command in edits.items():
        add_session_arguments(command)
        command.set_defaults(execute=_edit, settings=edit_settings[name])
    for name, description in (('stft-reconstruct','Comprobá síntesis por STFT y solapamiento de ventanas.'),
                              ('stft-frame','Extraé un espectro o densidad bilateral de una ventana.')):
        stft = commands.add_parser(name, help=description)
        from .stft_profiles import PROFILES
        stft.add_argument('--profile',choices=tuple(PROFILES),default='auto',help='Perfil para parámetros no especificados.')
        stft.add_argument('--length', type=int, help='Longitud de ventana (automática si se omite).')
        stft.add_argument('--overlap', type=int, help='Solapamiento (automático si se omite).')
        stft.add_argument('--nfft', type=int, help='Puntos de FFT (automático si se omite).')
        stft.add_argument('--window', choices=('boxcar', 'hann', 'hamming', 'blackman', 'bartlett', 'kaiser'), default='hann')
        stft.add_argument('--beta', type=float, default=5., help='Parámetro de forma de la ventana Kaiser.')
        stft.add_argument('--boundary', choices=('tail', 'centered'), default='centered')
        if name == 'stft-frame':
            stft.add_argument('--frame', type=int, default=1, help='Número de ventana desde 1.')
            stft.add_argument('--frequency-unit', choices=('angular','hz'), default='angular')
            stft.add_argument('--phase', choices=('global','local'), default='global')
            stft.add_argument('--density', action='store_true', help='Devuelve densidad en lugar de los coeficientes complejos.')
        add_session_arguments(stft)
        stft.set_defaults(execute=_operate)
    conversion = commands.add_parser('convert', help='Mezclá y cambiá la tasa mediante DDC o DUC.')
    conversion.add_argument('--mode', choices=('ddc', 'duc'), required=True)
    conversion.add_argument('--offset-hz', type=float, required=True)
    conversion.add_argument('--up', type=int, default=1)
    conversion.add_argument('--down', type=int, default=1)
    conversion.add_argument('--rate-phase', type=int, default=0)
    conversion.add_argument('--phase-rad', type=float, default=0.0)
    conversion.add_argument('--output-origin', type=int, default=0)
    conversion.add_argument('--taps', type=float, nargs='+')
    conversion.add_argument('--flush', action='store_true')
    add_session_arguments(conversion)
    conversion.set_defaults(execute=_operate)
    filtering = commands.add_parser('filter-record', help='Aplicá un sistema digital causal por bloques con memoria.')
    filtering.add_argument('--system-record', required=True, help='Identificador del sistema guardado en --session.')
    filtering.add_argument('--block-size', type=int, default=8192, help='Muestras por bloque.')
    add_session_arguments(filtering)
    filtering.set_defaults(execute=_operate)
    export = commands.add_parser('sigmf-export', help='Exportá un registro a un archivo .sigmf.')
    export.add_argument('--datatype', default='cf64_le')
    export.add_argument('--scale', type=float, default=1.)
    export.add_argument('--code-offset', type=float, default=0.)
    add_session_arguments(export)
    export.set_defaults(execute=_operate)
    for name in ('sigmf-import', 'sigmf-copy'):
        sigmf = commands.add_parser(name, help='Verificá un archivo SigMF y guardá el intervalo o una copia.')
        sigmf.add_argument('--input', type=Path, required=True)
        sigmf.add_argument('--rate', type=float, help='Fs explícita si falta la tasa en la metadata.')
        if name == 'sigmf-import':
            sigmf.add_argument('--start', type=int, default=0, help='Primer desplazamiento de muestra incluido.')
            sigmf.add_argument('--stop', type=int, help='Desplazamiento final excluido.')
        add_output_arguments(sigmf)
        sigmf.set_defaults(execute=_sigmf_import)
    raw=commands.add_parser('raw-import',help='Importá códigos binarios I/Q o reales en un archivo SigMF sin recodificarlos.')
    raw.add_argument('--input',type=Path,required=True)
    raw.add_argument('--datatype',required=True,help='Formato explícito, p. ej. ci16_le, cf32_be, cu8 o rf64_le.')
    raw.add_argument('--rate',type=float,required=True,help='Fs conocida del archivo, en Hz.')
    raw.add_argument('--center-hz',type=float,help='Frecuencia central conocida; sin este parámetro se conserva desconocida.')
    raw.add_argument('--scale',type=float,default=1.,help='Factor de conversión: (código - desplazamiento) × escala.')
    raw.add_argument('--code-offset',type=float,default=0.)
    raw.add_argument('--first-index',type=int,default=0)
    raw.add_argument('--start-s',type=float,help='Tiempo de la primera muestra, si está registrado.')
    raw.add_argument('--units',help='Unidades conocidas de amplitud; por defecto códigos enteros sin escala o arbitrarias.')
    raw.add_argument('--data-bytes',type=int,default=64*1024**3)
    add_output_arguments(raw)
    raw.set_defaults(execute=_raw_import)
    discover = commands.add_parser('sdr-devices', help='Buscá equipos SDR disponibles y consultá el driver.')
    discover.add_argument('--driver')
    discover.add_argument('--driver-python',help='Ruta absoluta al entorno con SoapySDR.')
    add_execution_arguments(discover)
    discover.set_defaults(execute=_discover)
    capture = commands.add_parser('capture', help='Grabá un tramo RX virtual, SigMF reproducido o un equipo detectado.')
    source = capture.add_mutually_exclusive_group()
    source.add_argument('--device', help='Identificador físico obtenido de sdr-devices.')
    source.add_argument('--replay', type=Path, help='Grabación SigMF para reproducir en el dispositivo virtual.')
    capture.add_argument('--driver')
    capture.add_argument('--driver-python',help='Ruta absoluta al entorno con SoapySDR.')
    capture.add_argument('--playback', choices=('accelerated', 'nominal'), default='accelerated')
    capture.add_argument('--rate', type=float)
    capture.add_argument('--center-hz', type=float)
    capture.add_argument('--gain', type=float)
    capture.add_argument('--bandwidth', type=float)
    capture.add_argument('--antenna')
    capture.add_argument('--channel', type=int, default=0)
    capture.add_argument('--agc', action='store_true')
    capture.add_argument('--buffer-samples', type=int, default=8192)
    capture.add_argument('--samples', type=int)
    capture.add_argument('--duration', type=float)
    capture.add_argument('--wall-seconds', type=float, default=10.)
    capture.add_argument('--read-timeout', type=int, default=100)
    capture.add_argument('--datatype', help='Codificación SigMF. Por omisión conserva real o I/Q en flotante de 32 bits.')
    capture.add_argument('--data-bytes', type=int, default=64*1024**3)
    add_output_arguments(capture)
    capture.set_defaults(execute=_capture)
    burst=commands.add_parser('transmit-burst',help='Ejecutá una sola ráfaga confirmada; por defecto, loopback digital.')
    burst.add_argument('--confirm-transmission',action='store_true',help='Autoriza una única ráfaga con estos parámetros.')
    burst.add_argument('--device',help='Identificador físico detectado; requiere autorización explícita de TX.')
    burst.add_argument('--driver')
    burst.add_argument('--driver-python',help='Ruta absoluta al entorno con SoapySDR.')
    burst.add_argument('--center-hz',type=float)
    burst.add_argument('--gain',type=float,help='Ganancia manual TX en dB, obligatoria para equipo físico.')
    burst.add_argument('--bandwidth',type=float)
    burst.add_argument('--channel',type=int,default=0)
    burst.add_argument('--antenna')
    burst.add_argument('--buffer-samples',type=int,default=8192)
    burst.add_argument('--maximum-seconds',type=float,default=.25)
    add_session_arguments(burst)
    burst.set_defaults(execute=_transmit)
    instrument = commands.add_parser('instrument-capture', help='Guardá una traza del osciloscopio virtual o un equipo VISA explícito.')
    instrument.add_argument('--visa-resource', help='Recurso completo de un Tektronix MDO3000 conectado.')
    instrument.add_argument('--backend', choices=('ivi', 'py'), default='ivi')
    instrument.add_argument('--driver-python', help='Ruta absoluta al intérprete Python con PyVISA.')
    instrument.add_argument('--channel', choices=('CH1', 'CH2', 'CH3', 'CH4'))
    instrument.add_argument('--max-points', type=int, default=1_048_576)
    instrument.add_argument('--timeout-ms', type=int, default=3000)
    add_output_arguments(instrument)
    instrument.set_defaults(execute=_capture_instrument)
    instruments = commands.add_parser('instrument-devices', help='Listá el simulador y, bajo pedido, los recursos VISA.')
    instruments.add_argument('--visa', action='store_true')
    instruments.add_argument('--backend', choices=('ivi', 'py'), default='ivi')
    instruments.add_argument('--driver-python', help='Ruta absoluta al intérprete Python con PyVISA.')
    add_execution_arguments(instruments)
    instruments.set_defaults(execute=_instrument_devices)
    cwt = commands.add_parser('wavelet-cwt', help='Guardá el escalograma complejo y sus ejes en un NPZ.')
    cwt.add_argument('--wavelet', choices=('cmor1.5-1.0', 'morl', 'mexh'), default='cmor1.5-1.0')
    cwt.add_argument('--min-scale', type=float, default=2.)
    cwt.add_argument('--max-scale', type=float, default=32.)
    cwt.add_argument('--scales', type=int, default=32)
    add_session_arguments(cwt, output_help='Archivo NPZ del escalograma.')
    cwt.set_defaults(execute=_scalogram)
    for command, help_text in (('wavelet-reconstruct', 'Reconstruí una descomposición wavelet.'),
                               ('wavelet-denoise', 'Reducí ruido mediante umbralización wavelet.')):
        wavelet = commands.add_parser(command, help=help_text)
        wavelet.add_argument('--wavelet', choices=('haar', 'db2', 'db4', 'sym4', 'coif1'), default='db4')
        wavelet.add_argument('--level', type=int)
        wavelet.add_argument('--extension', choices=('symmetric', 'periodization', 'zero', 'reflect'), default='symmetric')
        wavelet.add_argument('--selection', choices=('all','detail') if command == 'wavelet-denoise' else ('all','detail','approximation'), default='all')
        wavelet.add_argument('--detail', type=int, default=1)
        if command == 'wavelet-denoise':
            wavelet.add_argument('--mode', choices=('hard', 'soft'), default='soft')
            wavelet.add_argument('--threshold', type=float)
            wavelet.add_argument('--reference-record', help='Identificador de la señal limpia dentro de --session.')
        add_session_arguments(wavelet)
        wavelet.set_defaults(execute=_operate)
    return run_command(parser, argv, lambda args, context: args.execute(args, context), 'No se pudo completar el experimento')
