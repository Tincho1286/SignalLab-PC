"""Headless access to experimental records using the shared project format."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, add_session_arguments, load_input, run_command
from .experimental_generation import GeneratorPlan, generate_signal
from .experimental_measurements import measure_record, normalize_record
from .input_files import read_json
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
    elif args.operation == 'stft-reconstruct':
        from .experimental_time_frequency import reconstruct_stft, spectrogram
        surface = spectrogram(source, length=args.length, overlap=args.overlap, nfft=args.nfft,
                              window=args.window, boundary=args.boundary, frequency_unit='rad',
                              scale='amplitude', execution=execution)
        result = reconstruct_stft(surface, execution=execution)
        label = 'Reconstrucción por STFT'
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
        from .experimental_wavelets import decompose_wavelet, denoise_wavelet, reconstruct_wavelet
        decomposition = decompose_wavelet(source, wavelet=args.wavelet, level=args.level, extension=args.extension, execution=execution)
        if args.operation == 'wavelet-denoise':
            result = denoise_wavelet(decomposition, mode=args.mode, threshold=args.threshold, execution=execution)
            label = 'Reducción de ruido por wavelets'
        else:
            result = reconstruct_wavelet(decomposition, execution=execution)
            label = 'Reconstrucción por wavelets'
    parent = args.record or project.add(source, operation='Registro de entrada')
    key = project.add(result, title=label, operation=label, parents=(parent,))
    session.save(args.output, project, workspace, checkpoint=execution.checkpoint)
    return {'source_id': parent, 'result_id': key}


def _sigmf_import(args, execution):
    from .sigmf_storage import copy_sigmf, open_sigmf
    recording = open_sigmf(args.input, rate_override=args.rate, execution=execution)
    if args.operation == 'sigmf-copy':
        return copy_sigmf(recording, args.output, execution=execution)
    if args.output.resolve() in (recording.path, recording.data_path):
        raise ValueError('Usá una salida distinta a los archivos SigMF de entrada.')
    result = recording.read_signal(start=args.start, stop=args.stop, execution=execution)
    project = Project()
    key = project.add(result, operation='Importar intervalo SigMF')
    session.save(args.output, project, session.empty_workspace(), checkpoint=execution.checkpoint)
    return {'result_id': key, 'reference': recording.reference()}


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
    stft = commands.add_parser('stft-reconstruct', help='Comprobá síntesis por STFT y solapamiento de ventanas.')
    stft.add_argument('--length', type=int, required=True)
    stft.add_argument('--overlap', type=int, required=True)
    stft.add_argument('--nfft', type=int, required=True)
    stft.add_argument('--window', choices=('boxcar', 'hann', 'hamming', 'blackman', 'bartlett', 'kaiser'), default='hann')
    stft.add_argument('--boundary', choices=('tail', 'centered'), default='centered')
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
    for command, help_text in (('wavelet-reconstruct', 'Reconstruí una descomposición wavelet.'),
                               ('wavelet-denoise', 'Reducí ruido mediante umbralización wavelet.')):
        wavelet = commands.add_parser(command, help=help_text)
        wavelet.add_argument('--wavelet', choices=('haar', 'db2', 'db4', 'sym4', 'coif1'), default='db4')
        wavelet.add_argument('--level', type=int)
        wavelet.add_argument('--extension', choices=('symmetric', 'periodization', 'zero', 'reflect'), default='symmetric')
        if command == 'wavelet-denoise':
            wavelet.add_argument('--mode', choices=('hard', 'soft'), default='soft')
            wavelet.add_argument('--threshold', type=float)
        add_session_arguments(wavelet)
        wavelet.set_defaults(execute=_operate)
    return run_command(parser, argv, lambda args, context: args.execute(args, context), 'No se pudo completar el experimento')
