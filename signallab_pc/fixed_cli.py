"""Execute a fixed-point request in the headless SignalLab CLI."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, load_input, run_command
from .fixed_application import FixedRequest, run_fixed, store_fixed
from .fixed_filter import FixedFilterRequest, execute_filter, store_fixed_filter, store_fixed_filter_sweep, sweep_accumulator
from .fixed_quantization import QuantizationSpec, quantify, store_quantization
from .filters import Transfer
from .input_files import read_json
from .operation_provenance import settings_digest
from .project import Project


def _execute(args, context):
    if args.output.resolve() == args.request.resolve():
        raise ValueError('Usá un archivo de salida distinto de la entrada.')
    document = read_json(args.request, checkpoint=context.checkpoint)
    operation = document.get('operation') if isinstance(document, dict) else None
    if operation == 'realize':
        return _realize(args, document, context)
    if args.system is not None or args.system_record is not None:
        raise ValueError('Los filtros de entrada se usan con la operación realize.')
    if operation == 'quantize':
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


def _realize(args, document, context):
    if (not {'schema','operation','request'} <= document.keys()
            or document.keys() - {'schema','operation','request','accumulator_widths'} or type(document['schema']) is not int
            or document['schema'] != 1):
        raise ValueError('La realización requiere schema 1, operation y request.')
    widths = document.get('accumulator_widths')
    if 'accumulator_widths' in document and (not isinstance(widths, list) or not widths):
        raise ValueError('Indicá los anchos del acumulador como una lista no vacía.')
    if args.signal is None and args.session is None:
        raise ValueError('Indicá --signal o --session con --record para cargar la entrada.')
    if args.system_record is None and args.system is None or args.system_record is not None and args.session is None:
        raise ValueError('Indicá --system con un archivo H(z) o --system-record dentro de la sesión.')
    if args.system is not None and args.output.resolve() == args.system.resolve():
        raise ValueError('Usá un archivo de salida distinto del filtro.')
    request = FixedFilterRequest.from_document(document['request'])
    project,workspace,source = load_input(args,context)
    system = (project.get(args.system_record) if args.system_record is not None
              else Transfer.from_document(read_json(args.system,checkpoint=context.checkpoint)))
    try:
        if widths is None:
            result = execute_filter(system,source,request,context=context)
            receipt = store_fixed_filter(project,system,source,result,system_id=args.system_record,
                                         source_id=args.record,context=context)
        else:
            results = sweep_accumulator(system,source,request,tuple(widths),context=context)
            receipt = store_fixed_filter_sweep(project,system,source,results,system_id=args.system_record,
                                               source_id=args.record,context=context)
    except OverflowError as exc:
        raise ValueError(str(exc)) from exc
    session.save(args.output,project,workspace,before_commit=context.checkpoint,checkpoint=context.checkpoint)
    return receipt


def main(argv):
    parser = ArgumentParser(prog='signallab-pc fixed', description='Aritmética exacta de punto fijo.')
    parser.add_argument('--request', type=Path, required=True, help='Solicitud JSON de punto fijo.')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--signal', type=Path, help='Señal SignalLab en JSON o .slbin para cuantizar.')
    source.add_argument('--session', type=Path, help='Proyecto existente para cuantizar uno de sus registros.')
    parser.add_argument('--record', help='Identificador del registro de señal dentro de --session.')
    system = parser.add_mutually_exclusive_group()
    system.add_argument('--system',type=Path,help='Filtro H(z) en JSON.')
    system.add_argument('--system-record',help='Identificador de un filtro H(z) dentro de --session.')
    add_output_arguments(parser)
    return run_command(parser, argv, _execute, 'No se pudo completar la operación de punto fijo')
