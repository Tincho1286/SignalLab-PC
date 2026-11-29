"""Headless analysis and discretization of a model from a SignalLab session."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, run_command
from .input_files import read_json
from .state_application import StateRequest, run_state, store_state
from .state_simulation import SimulationRequest,run_state_simulation,store_state_simulation


def _execute(args, context):
    if args.output.resolve() in (args.request.resolve(), args.session.resolve()):
        raise ValueError('La salida debe ser un archivo nuevo, distinto de ambas entradas.')
    document = read_json(args.request, checkpoint=context.checkpoint)
    project, workspace = session.load(args.session, checkpoint=context.checkpoint)
    model = project.get(args.record)
    operation=document.get('operation') if isinstance(document,dict) else None
    if operation=='multirate':
        from .multirate_simulation import CascadeRequest,run_cascade,store_cascade

        keys=(args.record,*args.stage)
        models=(model,*(project.get(key) for key in args.stage))
        sources=tuple(project.get(key) for key in args.input)
        execution=run_cascade(models,sources,CascadeRequest.from_document(document),context=context)
        receipt=store_cascade(project,execution,model_ids=keys,source_ids=args.input,context=context)
    elif args.stage:
        raise ValueError('--stage se usa sólo para las etapas adicionales de una cascada multitasa.')
    elif operation=='simulate':
        request = SimulationRequest.from_document(document)
        sources = tuple(project.get(key) for key in args.input)
        execution = run_state_simulation(model,sources,request,context=context)
        receipt = store_state_simulation(project,execution,model_id=args.record,source_ids=args.input,context=context)
        receipt['outputs'] = {str(index)+':'+family:list(values) for (index,family),values in receipt['outputs'].items()}
    elif operation=='frequency':
        from .state_frequency_application import StateFrequencyRequest,run_state_frequency,store_state_frequency

        if args.input:raise ValueError('Los registros de entrada sólo se usan para simular.')
        execution=run_state_frequency(model,StateFrequencyRequest.from_document(document),context=context)
        receipt=store_state_frequency(project,execution,model_id=args.record,context=context)
    else:
        if args.input:
            raise ValueError('Los registros de entrada sólo se usan para simular.')
        request = StateRequest.from_document(document)
        execution = run_state(model, request, context=context)
        receipt = store_state(project, execution, model_id=args.record, context=context)
    session.save(args.output, project, workspace, before_commit=context.checkpoint, checkpoint=context.checkpoint)
    return receipt


def main(argv):
    parser = ArgumentParser(prog='signallab-pc state', description='Análisis, simulación, discretización y diseño de control y observadores.')
    parser.add_argument('--request', type=Path, required=True, help='Solicitud JSON de esquema 1.')
    parser.add_argument('--session', type=Path, required=True, help='Sesión o proyecto con el modelo de estado.')
    parser.add_argument('--record', required=True, help='Identificador del modelo dentro de la sesión.')
    parser.add_argument('--input',action='append',default=[],help='Registro de señal para un canal de entrada. Repetí por canal.')
    parser.add_argument('--stage',action='append',default=[],help='Registro de otro modelo multitasa, en orden desde la segunda etapa.')
    add_output_arguments(parser)
    return run_command(parser, argv, _execute, 'No se pudo completar la operación de estados')
