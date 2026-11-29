"""Run an LTI loop study on a rational system from a saved project."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments,run_command
from .input_files import read_json
from .loop_application import LoopRequest,run_loop,store_loop


def _execute(args,context):
    if args.request.resolve()==args.output.resolve():
        raise ValueError('Elegí archivos distintos para la solicitud y el resultado.')
    request=LoopRequest.from_document(read_json(args.request,checkpoint=context.checkpoint))
    project,workspace=session.load(args.session,checkpoint=context.checkpoint)
    run=run_loop(project.get(args.record),request,context=context)
    receipt=store_loop(project,run,source_id=args.record,context=context)
    session.save(args.output,project,workspace,before_commit=context.checkpoint,checkpoint=context.checkpoint)
    return receipt


def main(argv):
    parser=ArgumentParser(prog='signallab-pc loop',description='Estudios de lazo LTI SISO.')
    parser.add_argument('--request',type=Path,required=True,help='Solicitud de estudio en JSON, esquema 1.')
    parser.add_argument('--session',type=Path,required=True,help='Proyecto o sesión SignalLab existente.')
    parser.add_argument('--record',required=True,help='Identificador de la transferencia en la sesión.')
    add_output_arguments(parser)
    return run_command(parser,argv,_execute,'No se pudo completar el estudio de lazo')
