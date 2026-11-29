"""Headless analysis and discretization of a model from a SignalLab session."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, run_command
from .input_files import read_json
from .state_application import StateRequest, run_state, store_state


def _execute(args, context):
    if args.output.resolve() in (args.request.resolve(), args.session.resolve()):
        raise ValueError('La salida debe ser un archivo nuevo, distinto de ambas entradas.')
    request = StateRequest.from_document(read_json(args.request, checkpoint=context.checkpoint))
    project, workspace = session.load(args.session, checkpoint=context.checkpoint)
    model = project.get(args.record)
    execution = run_state(model, request, context=context)
    receipt = store_state(project, execution, model_id=args.record, context=context)
    session.save(args.output, project, workspace, before_commit=context.checkpoint, checkpoint=context.checkpoint)
    return receipt


def main(argv):
    parser = ArgumentParser(prog='signallab-pc state', description='Análisis y discretización de modelos de estado.')
    parser.add_argument('--request', type=Path, required=True, help='Solicitud JSON de esquema 1.')
    parser.add_argument('--session', type=Path, required=True, help='Sesión o proyecto con el modelo de estado.')
    parser.add_argument('--record', required=True, help='Identificador del modelo dentro de la sesión.')
    add_output_arguments(parser)
    return run_command(parser, argv, _execute, 'No se pudo completar la operación de estados')
