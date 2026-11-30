"""Execute an expression-based initial-value problem without Qt."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, run_command
from .input_files import read_json
from .ode_application import OdeRequest, run_ode, store_ode
from .project import Project


def _execute(args, context):
    if args.request.resolve() == args.output.resolve():
        raise ValueError('Elegí archivos distintos para la solicitud y la sesión de salida.')
    request = OdeRequest.from_document(read_json(args.request,checkpoint=context.checkpoint))
    execution = run_ode(request,context=context)
    project = Project()
    receipt = store_ode(project,execution,context=context)
    session.save(args.output,project,session.empty_workspace(),before_commit=context.checkpoint,
                 checkpoint=context.checkpoint)
    return receipt


def main(argv):
    parser = ArgumentParser(prog='signallab-pc ode',description='Integración numérica de problemas de valor inicial.')
    parser.add_argument('--request',type=Path,required=True,help='Solicitud de EDO de esquema 1.')
    add_output_arguments(parser)
    return run_command(parser,argv,_execute,'No se pudo integrar la ecuación diferencial')
