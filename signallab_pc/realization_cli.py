"""Compile a saved realization diagram to an internal state model."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments,run_command
from .input_files import read_json
from .project import Project
from .realization_graph import RealizationGraph
from .realization_state import compile_realization,store_realization_model


def _execute(args, context):
    if args.diagram.resolve() == args.output.resolve():
        raise ValueError('Elegí un archivo de salida distinto del diagrama.')
    diagram = RealizationGraph.from_document(read_json(args.diagram,checkpoint=context.checkpoint))
    result = compile_realization(diagram,period_s=args.period,context=context)
    project = Project()
    receipt = store_realization_model(project,result,context=context)
    session.save(args.output,project,session.empty_workspace(),before_commit=context.checkpoint,
                 checkpoint=context.checkpoint)
    return receipt


def main(argv):
    parser = ArgumentParser(prog='signallab-pc realization',description='Compilar un diagrama lineal.')
    parser.add_argument('--diagram',type=Path,required=True,help='Diagrama de realización editable JSON.')
    parser.add_argument('--period',type=float,help='Período discreto en segundos si no figura en el diagrama.')
    add_output_arguments(parser)
    return run_command(parser,argv,_execute,'No se pudo compilar el diagrama')
