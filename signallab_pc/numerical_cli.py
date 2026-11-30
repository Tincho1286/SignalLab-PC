"""Execute numerical calculus and root-finding requests without Qt."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, run_command
from .input_files import read_json
from .numerical_application import NumericalRequest, run_numerical, store_numerical
from .project import Project


def _execute(args, context):
    if args.request.resolve() == args.output.resolve():
        raise ValueError('Elegí archivos distintos para la solicitud y el resultado.')
    request = NumericalRequest.from_document(read_json(args.request,checkpoint=context.checkpoint))
    result = run_numerical(request,context=context)
    project = Project()
    key = store_numerical(project,result,context=context)
    session.save(args.output,project,session.empty_workspace(),before_commit=context.checkpoint,
                 checkpoint=context.checkpoint)
    return {'result_id':key,'request_sha256':result.document['request_sha256']}


def main(argv):
    parser = ArgumentParser(prog='signallab-pc numerical',description='Cálculo numérico, ecuaciones y campos en mallas regulares.')
    parser.add_argument('--request',type=Path,required=True,help='Solicitud numérica de esquema 1.')
    add_output_arguments(parser)
    return run_command(parser,argv,_execute,'No se pudo completar el método numérico')
