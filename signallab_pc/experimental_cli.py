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
    if args.operation == 'measure':
        result = measure_record(source, maximum_peaks=args.peaks, zero_component=args.zero_component, execution=execution)
        label = 'Medidas de registro experimental'
    else:
        result = normalize_record(source, args.mode, target=args.target, execution=execution)
        label = 'Normalizar registro experimental'
    parent = args.record or project.add(source, operation='Registro de entrada')
    key = project.add(result, title=label, operation=label, parents=(parent,))
    session.save(args.output, project, workspace, checkpoint=execution.checkpoint)
    return {'source_id': parent, 'result_id': key}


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
    return run_command(parser, argv, lambda args, context: args.execute(args, context), 'No se pudo completar el experimento')
