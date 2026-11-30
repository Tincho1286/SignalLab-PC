"""Inspect projects and execute shared operations without opening the desktop."""
from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, run_command, timeout_seconds
from .comparison_application import ComparisonRequest, comparison_request, run_comparison, store_comparison
from .input_files import read_json


def _inspect(args, context):
    project,_=session.load(args.session,checkpoint=context.checkpoint)
    records=[]
    for header in project.headers():
        context.checkpoint()
        records.append({**header,'description':project.describe(header['id'])})
    return {'schema':1,'records':records}


def _compare(args, context):
    if args.request is not None and args.request.resolve()==args.output.resolve():
        raise ValueError('La solicitud de comparación y el proyecto de salida requieren rutas distintas.')
    project,workspace=session.load(args.session,checkpoint=context.checkpoint)
    if args.comparison_record is not None:
        request=comparison_request(project,args.comparison_record)
    else:
        request=ComparisonRequest.from_document(read_json(args.request,checkpoint=context.checkpoint))
    result=run_comparison(project,request,context=context)
    key=store_comparison(project,result,context=context)
    session.save(args.output,project,workspace,checkpoint=context.checkpoint)
    return {'result_id':key,'request_sha256':result.document['request_sha256'],'metrics':result.document['metrics']}


def main(argv):
    parser=ArgumentParser(prog='signallab-pc project',description='Inspección y ejecución reproducible de proyectos SignalLab.')
    commands=parser.add_subparsers(dest='command',required=True)
    inspect=commands.add_parser('inspect',help='Listar resultados, metadatos y procedencia.')
    inspect.add_argument('--session',type=Path,required=True)
    inspect.add_argument('--timeout',type=timeout_seconds)
    inspect.set_defaults(execute=_inspect,max_work_bytes=None)
    compare=commands.add_parser('compare',help='Comparar dos registros y guardar el resultado.')
    compare.add_argument('--session',type=Path,required=True)
    source=compare.add_mutually_exclusive_group(required=True)
    source.add_argument('--request',type=Path,help='Solicitud JSON de comparación.')
    source.add_argument('--record',dest='comparison_record',help='Identificador de una comparación reproducible que ya está guardada.')
    add_output_arguments(compare)
    compare.set_defaults(execute=_compare)
    return run_command(parser,argv,None,'No se pudo completar la operación del proyecto')
