"""Run a matrix request and write a reusable SignalLab session."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, run_command
from .input_files import read_json
from .matrix_application import MatrixRequest, run_matrix, store_matrix
from .project import Project


def _execute(args, context):
    if args.request.resolve() == args.output.resolve():
        raise ValueError('Elegí archivos distintos para la solicitud y la sesión de salida.')
    request = MatrixRequest.from_document(read_json(args.request,checkpoint=context.checkpoint))
    execution = run_matrix(request,context=context)
    project = Project()
    key = store_matrix(project,execution,context=context)
    session.save(args.output,project,session.empty_workspace(),before_commit=context.checkpoint,
                 checkpoint=context.checkpoint)
    return {'result_id':key,'request_sha256':execution.document['request_sha256']}


def main(argv):
    parser = ArgumentParser(prog='signallab-pc matrix',description='Álgebra lineal numérica con diagnóstico de rango.')
    parser.add_argument('--request',type=Path,required=True,help='Solicitud matricial de esquema 1.')
    add_output_arguments(parser)
    return run_command(parser,argv,_execute,'No se pudo completar la operación de álgebra lineal')
