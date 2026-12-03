"""Inspect projects and execute shared operations without opening the desktop."""
from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_execution_arguments, add_output_arguments, run_command, timeout_seconds
from .comparison_application import ComparisonRequest, comparison_request, run_comparison, store_comparison
from .input_files import read_json
from .project_catalog import metadata_text, search_text
from .project import Project
from .workflow_application import MAX_DOCUMENT_BYTES, WorkflowDefinition, run_workflow, validate_workflow, workflow_definition


def _inspect(args, context):
    project,_=session.load(args.session,checkpoint=context.checkpoint)
    records=[]
    words=search_text(args.query).split()
    for header in project.headers(include_archived=not args.active_only):
        context.checkpoint()
        if args.group is not None and args.group!=header.get('organization',{}).get('group',''):
            continue
        match=search_text(' '.join((header['title'],header['operation'],metadata_text(header))))
        if not all(word in match for word in words):
            continue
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
    receipt = {'result_id':key,'request_sha256':result.document['request_sha256'],'metrics':result.document['metrics']}
    if 'experimental_basis' in result.document:
        receipt['experimental_basis'] = result.document['experimental_basis']
    return receipt


def _workflow(args, context):
    if args.output is not None and any(
            path is not None and path.resolve()==args.output.resolve() for path in (args.definition,args.bindings)):
        raise ValueError('El flujo y sus asignaciones requieren rutas distintas del proyecto de salida.')
    if args.session is None:
        if args.workflow_record is not None:
            raise ValueError('Para repetir un flujo guardado indicá el proyecto con --session.')
        project,workspace=Project(),session.empty_workspace()
    else:
        project,workspace=session.load(args.session,checkpoint=context.checkpoint)
    bindings=None
    if args.workflow_record is not None:
        definition,bindings=workflow_definition(project,args.workflow_record)
    else:
        definition=WorkflowDefinition(read_json(args.definition,checkpoint=context.checkpoint,max_bytes=MAX_DOCUMENT_BYTES))
    if args.bindings is not None:
        bindings=read_json(args.bindings,checkpoint=context.checkpoint,max_bytes=MAX_DOCUMENT_BYTES)
    if bindings is None and definition.inputs:
        raise ValueError('Al usar --definition indicá también --bindings.')
    if bindings is None:
        bindings={}
    if args.validate_only:
        return validate_workflow(project,definition,bindings,context=context)
    receipt=run_workflow(project,definition,bindings,context=context)
    session.save(args.output,project,workspace,checkpoint=context.checkpoint)
    return {'result_id':receipt.result_id,'outputs':dict(receipt.outputs)}


def _organize(args, context):
    if args.changes.resolve()==args.output.resolve():
        raise ValueError('Separá el documento de cambios del proyecto de salida.')
    project,workspace=session.load(args.session,checkpoint=context.checkpoint)
    changes=read_json(args.changes,checkpoint=context.checkpoint,max_bytes=16*1024)
    if not isinstance(changes,dict) or not changes or changes.keys()-{'title','group','description','tags','archived'}:
        raise ValueError('El documento de cambios admite nombre, grupo, descripción, etiquetas y estado de archivo.')
    project.organize(args.result_id,**changes)
    session.save(args.output,project,workspace,checkpoint=context.checkpoint)
    return {'result_id':args.result_id}


def _remove(args, context):
    if args.session.resolve()==args.output.resolve() or args.output.exists():
        raise ValueError('Guardá el proyecto depurado en un archivo nuevo.')
    project,workspace=session.load(args.session,checkpoint=context.checkpoint)
    project.remove_unreferenced(args.result_id,workspace=workspace,checkpoint=context.checkpoint)
    session.save(args.output,project,workspace,checkpoint=context.checkpoint)
    return {'removed_id':args.result_id}


def _report(args, context):
    from .project_reporting import export_report
    if args.session.resolve()==args.output.resolve():
        raise ValueError('El informe y el proyecto de origen requieren rutas distintas.')
    project,_=session.load(args.session,checkpoint=context.checkpoint)
    document=export_report(project,args.result_id,args.output,context=context,figures=not args.no_figures)
    return {'result_id':args.result_id,'records':len(document['records']),'output':str(args.output)}


def _export_signal(args, context):
    from .storage import save_signal_file

    if args.session.resolve() == args.output.resolve():
        raise ValueError('La señal exportada requiere una ruta distinta del proyecto.')
    project, _ = session.load(args.session, checkpoint=context.checkpoint)
    description = project.describe(args.result_id)
    if description['kind'] != 'signal':
        raise ValueError('Elegí el identificador de una señal del proyecto.')
    count = description['count']
    with context.reserve(32 * count):
        save_signal_file(project.get(args.result_id), args.output, execution=context)
    return {'result_id': args.result_id, 'samples': count, 'output': str(args.output)}


def _campaign(args, context):
    from .project_campaign import prepare_campaign
    if args.prior is not None and args.session is None:
        raise ValueError('Al reanudar un registro indicá también el proyecto en --session.')
    folder=args.manifest.parent.resolve()
    if args.output.resolve().is_relative_to(folder):
        raise ValueError('Guardá el proyecto fuera de la carpeta nativa de campaña.')
    if args.csv is not None and (args.csv.resolve().is_relative_to(folder) or
                                 any(path is not None and path.resolve()==args.csv.resolve()
                                     for path in (args.session,args.output))):
        raise ValueError('Guardá el CSV fuera de la campaña y en una ruta distinta de las sesiones.')
    if args.session is None:
        project,workspace=Project(),session.empty_workspace()
    else:
        project,workspace=session.load(args.session,checkpoint=context.checkpoint)
    result=prepare_campaign(project,args.manifest,prior=args.prior,context=context)
    if args.csv is not None:
        result.export_csv(args.csv)
    result.publish(project)
    session.save(args.output,project,workspace,checkpoint=context.checkpoint)
    return result.receipt()


def _from_cas(args, context):
    from .cas_numerical import run_cas_matrix, run_cas_scalar
    from .matrix_application import store_matrix
    from .numerical_application import store_numerical

    if args.request.resolve()==args.output.resolve():
        raise ValueError('Separá la solicitud de la sesión de salida.')
    document=read_json(args.request,checkpoint=context.checkpoint,max_bytes=128*1024)
    if (not isinstance(document,dict) or type(document.get('schema')) is not int or document['schema']!=1
            or document.get('kind') not in ('matrix','scalar')):
        raise ValueError('La solicitud de CAS requiere el esquema 1 y el tipo matrix o scalar.')
    project,workspace=session.load(args.session,checkpoint=context.checkpoint)
    if document['kind']=='matrix':
        if not {'operation'}<=document.keys() or document.keys()-{'schema','kind','operation','rcond'}:
            raise ValueError('La solicitud matricial requiere operation y admite rcond.')
        if 'rcond' in document and type(document['rcond']) not in (float,int):
            raise ValueError('rcond requiere una tolerancia numérica.')
        sources={'a':args.result_id}
        if args.rhs is not None:
            sources['b']=args.rhs
        execution,proof=run_cas_matrix(project,document,sources,context=context)
        result=store_matrix(project,execution,context=context,source_proofs=proof)
    else:
        if args.rhs is not None or set(document)!={'schema','kind','operation','method','settings'}:
            raise ValueError('La solicitud escalar requiere operation, method y settings.')
        request={key:value for key,value in document.items() if key!='kind'}
        execution,proof=run_cas_scalar(project,args.result_id,request,context=context)
        result=store_numerical(project,execution,context=context,source_proofs=proof)
    session.save(args.output,project,workspace,checkpoint=context.checkpoint)
    return {'result_id':result,'request_sha256':execution.document['request_sha256']}


def main(argv):
    parser=ArgumentParser(prog='signallab-pc project',description='Inspección y ejecución reproducible de proyectos SignalLab.')
    commands=parser.add_subparsers(dest='command',required=True)
    inspect=commands.add_parser('inspect',help='Listar resultados, metadatos y procedencia.')
    inspect.add_argument('--session',type=Path,required=True)
    inspect.add_argument('--query',default='',help='Buscar por nombre, operación, descripción o etiqueta.')
    inspect.add_argument('--group',help='Filtrar por grupo exacto.')
    inspect.add_argument('--active-only',action='store_true',help='Excluir resultados archivados.')
    inspect.add_argument('--timeout',type=timeout_seconds)
    inspect.set_defaults(execute=_inspect,max_work_bytes=None)
    compare=commands.add_parser('compare',help='Comparar dos registros y guardar el resultado.')
    compare.add_argument('--session',type=Path,required=True)
    source=compare.add_mutually_exclusive_group(required=True)
    source.add_argument('--request',type=Path,help='Solicitud JSON de comparación.')
    source.add_argument('--record',dest='comparison_record',help='Identificador de una comparación reproducible que ya está guardada.')
    add_output_arguments(compare)
    compare.set_defaults(execute=_compare)
    workflow=commands.add_parser('workflow',help='Validar, ejecutar o repetir un flujo de proyecto.')
    workflow.add_argument('--session',type=Path,help='Proyecto con las entradas o la corrida anterior.')
    source=workflow.add_mutually_exclusive_group(required=True)
    source.add_argument('--definition',type=Path,help='Definición JSON del flujo.')
    source.add_argument('--record',dest='workflow_record',help='Identificador de una ejecución guardada.')
    workflow.add_argument('--bindings',type=Path,help='Objeto JSON que asigna entradas a registros del proyecto.')
    action=workflow.add_mutually_exclusive_group(required=True)
    action.add_argument('--output',type=Path,help='Ruta de la sesión resultante.')
    action.add_argument('--validate-only',action='store_true',help='Comprobar entradas y recursos estimados sin calcular.')
    add_execution_arguments(workflow)
    workflow.set_defaults(execute=_workflow)
    organize=commands.add_parser('organize',help='Editar los datos de catálogo de un resultado.')
    organize.add_argument('--session',type=Path,required=True)
    organize.add_argument('--record',dest='result_id',required=True)
    organize.add_argument('--changes',type=Path,required=True,help='Cambios en JSON.')
    add_output_arguments(organize)
    organize.set_defaults(execute=_organize)
    remove=commands.add_parser('remove',help='Guardar una copia sin un resultado que ya no se usa.')
    remove.add_argument('--session',type=Path,required=True)
    remove.add_argument('--record',dest='result_id',required=True)
    add_output_arguments(remove)
    remove.set_defaults(execute=_remove)
    report=commands.add_parser('report',help='Regenerar un informe científico en HTML o JSON.')
    report.add_argument('--session',type=Path,required=True)
    report.add_argument('--record',dest='result_id',required=True)
    report.add_argument('--no-figures',action='store_true',help='Generar solo tablas, fórmulas y procedencia.')
    add_output_arguments(report)
    report.set_defaults(execute=_report)
    export = commands.add_parser('export-signal', help='Exportar una señal en JSON, CSV, SLBIN o NPY.')
    export.add_argument('--session', type=Path, required=True)
    export.add_argument('--record', dest='result_id', required=True)
    add_output_arguments(export)
    export.set_defaults(execute=_export_signal)
    campaign=commands.add_parser('campaign',help='Incorporar o reanudar una campaña guardada.')
    campaign.add_argument('--manifest',type=Path,required=True,help='Manifiesto monte-carlo.json o campaign.json.')
    campaign.add_argument('--session',type=Path,help='Proyecto anterior.')
    campaign.add_argument('--resume-record',dest='prior',help='Identificador guardado que se quiere reanudar.')
    campaign.add_argument('--csv',type=Path,help='Exportar las corridas o réplicas verificadas.')
    add_output_arguments(campaign)
    campaign.set_defaults(execute=_campaign)
    cas=commands.add_parser('from-cas',help='Ejecutar un método numérico a partir de resultados CAS guardados.')
    cas.add_argument('--session',type=Path,required=True)
    cas.add_argument('--record',dest='result_id',required=True)
    cas.add_argument('--rhs-record',dest='rhs',help='Matriz CAS para el lado derecho B.')
    cas.add_argument('--request',type=Path,required=True,help='Operación numérica compatible en JSON.')
    add_output_arguments(cas)
    cas.set_defaults(execute=_from_cas)
    return run_command(parser,argv,None,'No se pudo completar la operación del proyecto')
