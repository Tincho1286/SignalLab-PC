"""Execute a fixed-point request in the headless SignalLab CLI."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, load_input, run_command
from .fixed_application import FixedRequest, run_fixed, store_fixed
from .fixed_quantization import QuantizationSpec, quantify, store_quantization
from .input_files import read_json
from .operation_provenance import settings_digest
from .project import Project


def _execute(args, context):
    if args.output.resolve() == args.request.resolve():
        raise ValueError('Usá un archivo de salida distinto de la entrada.')
    document = read_json(args.request, checkpoint=context.checkpoint)
    if isinstance(document, dict) and document.get('operation') == 'quantize':
        return _quantize(args, document, context)
    if args.signal is not None or args.session is not None:
        raise ValueError('Los archivos de señal se usan con la operación quantize.')
    request = FixedRequest.from_document(document)
    try:
        result = run_fixed(request, context=context)
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError(str(exc)) from exc
    project = Project()
    key = store_fixed(project, result, context=context)
    session.save(args.output, project, session.empty_workspace(), before_commit=context.checkpoint,
                 checkpoint=context.checkpoint)
    return {'result_id': key, 'request_sha256': settings_digest(request.document())}


def _quantize(args, document, context):
    if (set(document) != {'schema', 'operation', 'profiles'} or type(document['schema']) is not int
            or document['schema'] != 1 or not isinstance(document['profiles'], list)):
        raise ValueError('La cuantización requiere schema 1, operation y una lista profiles.')
    if args.signal is None and args.session is None:
        raise ValueError('Indicá --signal o --session con --record para cuantizar.')
    profiles = [QuantizationSpec.from_document(value) for value in document['profiles']]
    project, workspace, source = load_input(args, context)
    try:
        results = quantify(source, profiles, context=context)
    except OverflowError as exc:
        raise ValueError(str(exc)) from exc
    receipt = store_quantization(project, source, results, source_id=args.record, context=context)
    session.save(args.output, project, workspace, before_commit=context.checkpoint, checkpoint=context.checkpoint)
    return receipt


def main(argv):
    parser = ArgumentParser(prog='signallab-pc fixed', description='Aritmética exacta de punto fijo.')
    parser.add_argument('--request', type=Path, required=True, help='Solicitud JSON de punto fijo.')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--signal', type=Path, help='Señal SignalLab en JSON o .slbin para cuantizar.')
    source.add_argument('--session', type=Path, help='Proyecto existente para cuantizar uno de sus registros.')
    parser.add_argument('--record', help='Identificador del registro de señal dentro de --session.')
    add_output_arguments(parser)
    return run_command(parser, argv, _execute, 'No se pudo completar la operación de punto fijo')
