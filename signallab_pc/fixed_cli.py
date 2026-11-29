"""Execute a fixed-point request in the headless SignalLab CLI."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, run_command
from .fixed_application import FixedRequest, run_fixed, store_fixed
from .input_files import read_json
from .operation_provenance import settings_digest
from .project import Project


def _execute(args, context):
    if args.output.resolve() == args.request.resolve():
        raise ValueError('Usá un archivo de salida distinto de la entrada.')
    request = FixedRequest.from_document(read_json(args.request, checkpoint=context.checkpoint))
    try:
        result = run_fixed(request, context=context)
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError(str(exc)) from exc
    project = Project()
    key = store_fixed(project, result, context=context)
    session.save(args.output, project, session.empty_workspace(), before_commit=context.checkpoint,
                 checkpoint=context.checkpoint)
    return {'result_id': key, 'request_sha256': settings_digest(request.document())}


def main(argv):
    parser = ArgumentParser(prog='signallab-pc fixed', description='Aritmética exacta de punto fijo.')
    parser.add_argument('--request', type=Path, required=True, help='Solicitud JSON de punto fijo.')
    add_output_arguments(parser)
    return run_command(parser, argv, _execute, 'No se pudo completar la operación de punto fijo')
