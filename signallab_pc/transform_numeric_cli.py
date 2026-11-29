"""Evaluate or invert a rational transform without the Workbench."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments,run_command
from .filters import Transfer
from .input_files import read_json
from .project import Project
from .transform_numeric_application import TransformNumericRequest,run_transform_numeric,store_transform_numeric


def _execute(args,context):
    source=args.system if args.system is not None else args.session
    if args.output.resolve() in (args.request.resolve(),source.resolve()):
        raise ValueError('Usá una salida distinta de ambos archivos de entrada.')
    request=TransformNumericRequest.from_document(read_json(args.request,checkpoint=context.checkpoint))
    if args.session is not None:
        project,workspace=session.load(args.session,checkpoint=context.checkpoint)
        system=project.get(args.record)
    else:
        project,workspace=Project(),session.empty_workspace()
        system=Transfer.from_document(read_json(args.system,checkpoint=context.checkpoint))
    execution=run_transform_numeric(system,request,context=context)
    receipt=store_transform_numeric(project,execution,system_id=args.record,context=context)
    session.save(args.output,project,workspace,before_commit=context.checkpoint,checkpoint=context.checkpoint)
    return receipt


def main(argv):
    parser=ArgumentParser(prog='signallab-pc transform-numeric',description='Evaluación e inversión de transformadas racionales.')
    sources=parser.add_mutually_exclusive_group(required=True)
    sources.add_argument('--system',type=Path,help='Archivo JSON de la transferencia.')
    sources.add_argument('--session',type=Path,help='Sesión con una transferencia registrada.')
    parser.add_argument('--record',help='Identificador de la transferencia en la sesión.')
    parser.add_argument('--request',type=Path,required=True,help='Solicitud de cálculo numérico (esquema 1).')
    add_output_arguments(parser)
    return run_command(parser,argv,_execute,'No se pudo calcular la transformada numérica')
