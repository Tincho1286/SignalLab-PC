"""Project adapters for state realization, feedback, simulation and sensitivity."""

from dataclasses import replace
import math

import numpy as np

from .communications_data import integer, real
from .loop_application import LoopRequest, run_loop, sensitivity_report, store_loop
from .matrix_document import decode_pairs
from .operation_provenance import content_digest, settings_digest
from .realization import realize_system
from .resources import ResourceLimitError
from .state_application import StateRequest, run_state, store_state
from .state_grid import validate_input_axes
from .state_modes import MAX_PBH_STATES
from .state_simulation import SimulationRequest, run_state_simulation, store_state_simulation
from .state_space import StateModel


NAMES = {'state_from_transfer':'Realizar transferencia en espacio de estados',
         'state_feedback':'Diseñar realimentación de estados', 'state_feedback_model':'Recuperar lazo cerrado',
         'state_simulate':'Simular modelo con entradas registradas',
         'state_trajectory':'Seleccionar trayectoria', 'state_actuator_sensitivity':'Sensibilidad en el actuador'}
ARITIES = {name:(1,) for name in NAMES}
ARITIES['state_simulate'] = tuple(range(2,25))
_FAMILIES = ('outputs','inputs','states')


def parameters(operation, options):
    if operation=='state_feedback':
        request=StateRequest.from_document(options)
        if request.operation not in ('place','lqr'):
            raise ValueError('El flujo de realimentación admite asignación de polos o LQR.')
        return request.document()
    if operation=='state_simulate':
        return SimulationRequest.from_document(options).document()
    if operation=='state_feedback_model':
        if options:
            raise ValueError('El modelo de lazo cerrado conserva todos los parámetros del diseño.')
        return {}
    if operation=='state_trajectory':
        if options.keys()!={'component','family','channel'} or options['family'] not in _FAMILIES:
            raise ValueError('Elegí el componente, la familia de variables y el canal.')
        return {**options,'component':integer(options['component'],'Componente',minimum=0,maximum=2),
                'channel':integer(options['channel'],'Canal',minimum=1)}
    if operation=='state_actuator_sensitivity':
        if options.keys()!={'omega_rad'}:
            raise ValueError('Ingresá las frecuencias angulares en omega_rad.')
        grid=LoopRequest('sensitivity',{'gain':1},options['omega_rad']).frequencies
        if any(x>=y for x,y in zip(grid,grid[1:])):
            raise ValueError('Las frecuencias deben ser crecientes y distintas.')
        return {'omega_rad':list(grid)}
    if options.keys()-{'period_s'}:
        raise ValueError('La realización desde H(z) admite un período físico opcional en segundos.')
    return ({'period_s':real(options['period_s'],'Período en segundos',positive=True)} if options else {})


def _trajectory_group(options):
    return f"{options['component']}:{options['family']}"


def _trajectory_description(info, options):
    rows=info.get('signals',{}).get(_trajectory_group(options),())
    index=options['channel']-1
    return rows[index] if index<len(rows) else None


def accepts_source(operation, info, position, options):
    if operation=='state_from_transfer':
        return info['kind']=='system' and not info.get('advance')
    if operation=='state_trajectory':
        return (info.get('data_kind')=='state_trajectories' and info.get('verified') is True
                and _trajectory_description(info,options) is not None)
    if operation in ('state_actuator_sensitivity','state_feedback_model'):
        return (info.get('data_kind')=='state_feedback_design' and info.get('verified') is True
                and (operation=='state_feedback_model' or info['model']['inputs']==1))
    if position==0:
        return info['kind']=='state_space'
    return (info['kind']=='signal' and info.get('data_kind')=='temporal'
            and info.get('domain') in ('discrete','continuous'))


def _model_count(model):
    n,m,p=(model[key] for key in ('states','inputs','outputs'))
    return (n+m)*(n+p)


def _period(info, options):
    saved=info.get('sample_period_s')
    period=options.get('period_s')
    if info['domain']=='analog':
        if period is not None:
            raise ValueError('H(s) continua no admite un período. Discretizá el modelo explícitamente.')
        return None
    if saved is not None:
        if period is not None and not math.isclose(saved,period,rel_tol=1e-12):
            raise ValueError('El período indicado difiere del registrado en H(z).')
        return saved
    if period is None:
        raise ValueError('La transferencia digital requiere un período en segundos para construir el modelo.')
    return period


def _simulation_descriptions(model, sources, options):
    request=SimulationRequest.from_document(options)
    if len(sources)!=model['inputs'] or any(row['domain']!=model['domain'] for row in sources):
        raise ValueError('Indicá una señal temporal del mismo dominio por cada entrada del modelo.')
    count=sources[0]['count']
    if any(row['count']!=count for row in sources):
        raise ValueError('Los canales deben tener la misma cantidad de muestras.')
    domain=model['domain']
    base={'kind':'signal','data_kind':'temporal','domain':domain,'count':count,
          'units':'s' if domain=='continuous' else 'n','comparison_traits':(None,)*5}
    if all({'origin','step'}<=row.keys() for row in sources):
        step,origin,start=validate_input_axes(model['sample_period_s'],sources)
        base.update(origin=origin,step=1 if domain=='discrete' else step,
                    sample_rate_hz=1/step,time_start_s=start)
    inputs=[{**base,'comparison_traits':(row['comparison_traits'][0],None,None,None,None)} for row in sources]
    components=3 if request.separate else 1
    groups={'outputs':[base]*model['outputs'],'states':[base]*model['states'],'inputs':inputs}
    typed={'kind':'calculation','data_kind':'state_trajectories','verified':True,
           'signals':{f'{index}:{name}':rows for index in range(components) for name,rows in groups.items()}}
    trajectories=components*(model['states']+model['inputs']+model['outputs'])
    return typed,32768+64*count*trajectories+160*_model_count(model),16*count*len(sources)+160*_model_count(model)


def plan_step(operation, options, inputs):
    if not all(accepts_source(operation,info,index,options) for index,info in enumerate(inputs)):
        raise ValueError('El registro de origen no es compatible con esta operación de estados.')
    first=inputs[0]
    if operation=='state_from_transfer':
        period=_period(first,options)
        states=2*first.get('sos_count',0) or max(first['numerator_count'],first['denominator_count'])-1
        if states>128:
            raise ResourceLimitError('El flujo admite hasta 128 estados al realizar una transferencia.')
        model={'kind':'state_space','domain':'continuous' if period is None else 'discrete',
               'states':states,'inputs':1,'outputs':1,'sample_period_s':period}
        return model,4096+160*_model_count(model),512*(states+1)
    if operation=='state_feedback':
        model_cost=160*_model_count(first)
        return {'kind':'calculation','data_kind':'state_feedback_design','verified':True,'model':first}, (
            8192+2*model_cost),model_cost
    if operation=='state_actuator_sensitivity':
        return {'kind':'calculation'},32768+1024*len(options['omega_rad']),160*_model_count(first['model'])
    if operation=='state_feedback_model':
        return first['model'],0,0
    if operation=='state_trajectory':
        return _trajectory_description(first,options),0,0
    return _simulation_descriptions(first,inputs[1:],options)


def _verified_result(project, key, context):
    row=project._records[key]
    project._verify_record(row,context.checkpoint,{})
    return row


def _feedback_gain(document, states):
    gain=document['diagnostics']['gain']
    if gain['shape']!=[1,states] or len(gain['values'])!=states:
        raise ValueError('La ganancia guardada debe actuar sobre todos los estados de un solo actuador.')
    if gain['dtype']=='complex128':
        values=decode_pairs([gain['values']],MAX_PBH_STATES)
    elif gain['dtype']=='float64' and all(type(value) in (int,float) for value in gain['values']):
        values=np.array([gain['values']],dtype=complex)
    else:
        raise ValueError('La ganancia guardada no tiene un formato numérico admitido.')
    if not np.isfinite(values).all():
        raise ValueError('La ganancia guardada debe ser finita.')
    return values


def _actuator_sensitivity(project,key,options,context):
    row=_verified_result(project,key,context)
    parent=row['parents'][0]
    plant=project.get(parent)
    gain=_feedback_gain(row['data'],plant.states)
    loop_model=StateModel(plant.A,plant.B,gain,[[0]],plant.dt,'Retorno del actuador Kx/u')
    transfer=context.run(loop_model.to_transfer,work_bytes=8192+4096*plant.states**2)
    checkpoint=context.checkpoint
    parents=(parent,key)
    transfer_id=project.add(transfer,operation='Abrir lazo en el actuador',parents=parents,
                            verification=(content_digest(transfer,checkpoint),tuple(
                                project.record_digest(item,checkpoint) for item in parents),checkpoint))
    study=run_loop(transfer,LoopRequest('sensitivity',{'gain':1},options['omega_rad']),context=context)
    report=sensitivity_report(study.result,title='Sensibilidad en el actuador del sistema realimentado',
                              interpretation=('El retorno abierto es L = K·(qI−A)⁻¹·B, con q = s o z. '
                                              'Para u = v − Kx, S = u/v y T = Kx/v. Estas razones corresponden '
                                              'al actuador y al retorno de estados.'))
    document={**study.document,'report':report,'scope':'Actuador único con realimentación completa de estados.',
              'topology':{'command':'u = v − Kx','break':'actuator','coordinate':'s' if plant.dt is None else 'z',
                          'design_request_sha256':settings_digest(row['data']['request'])}}
    receipt=store_loop(project,replace(study,report=report,document=document),source_id=transfer_id,context=context)
    return (receipt['result_id'],transfer_id,*receipt['systems'].values())


def run_step(project,operation,options,keys,context):
    first=keys[0]
    if operation=='state_from_transfer':
        transfer=project.get(first)
        realization=realize_system(transfer)
        period=_period(project.describe(first),options)
        model=context.run(lambda:realization.to_model(period),work_bytes=4096+512*realization.states**2)
        checkpoint=context.checkpoint
        proof=content_digest(model,checkpoint),(project.record_digest(first,checkpoint),),checkpoint
        return (project.add(model,operation='Realizar H en espacio de estados',parents=keys,verification=proof),)
    if operation=='state_feedback':
        execution=run_state(project.get(first),StateRequest.from_document(options),context=context)
        receipt=store_state(project,execution,model_id=first,context=context)
        return receipt['report_id'],receipt['result_id']
    if operation=='state_feedback_model':
        row=_verified_result(project,first,context)
        reference=row['data']['calculated_data']['result']['result_id']
        if reference not in row['parents'] or project.describe(reference)['kind']!='state_space':
            raise ValueError('El diseño no conserva un modelo válido del lazo cerrado.')
        return (reference,)
    if operation=='state_actuator_sensitivity':
        return _actuator_sensitivity(project,first,options,context)
    if operation=='state_trajectory':
        row=_verified_result(project,first,context)
        references=row['data']['calculated_data']['trajectories']
        reference=references[_trajectory_group(options)][options['channel']-1]['result_id']
        if reference not in row['parents'] or project.describe(reference)['kind']!='signal':
            raise ValueError('La trayectoria indicada no pertenece al informe.')
        return (reference,)
    model,*sources=(project.get(key) for key in keys)
    execution=run_state_simulation(model,sources,SimulationRequest.from_document(options),context=context)
    receipt=store_state_simulation(project,execution,model_id=first,source_ids=keys[1:],context=context)
    return (receipt['report_id'],)
