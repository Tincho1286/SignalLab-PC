"""Prepare typed result data for the CAS without evaluating mathematics in the UI."""
from dataclasses import is_dataclass,asdict
import math
import numpy as np
from .model import Signal
from .filters import Transfer
from .state_space import StateModel
from .result_expressions import ExpressionResult, expression_result
from .resources import ensure_working_set


_SAVED_ANSWER_FIELDS=(
    'text','presentation','notices','expression','symbols','assumptions','calculation_notes','provenance',
    'frequency_units','frequency_condition','coordinate_variable','origin_conditions','context_rewrite','system_context','periodic_fourier_pair',
    'domain_condition','domain_symbols','domain_condition_implicit','domain_condition_analysis','result_status','result_qualifiers','sample_record','state_record',
)


def saved_answer(answer,state,cell):
    return {**{name:answer[name] for name in _SAVED_ANSWER_FIELDS if name in answer},
            'encoded_value':state['results'][str(cell)]}


def _result_reference(value):
    if len(value)==1:
        key=value.get('result_id',value.get('record'))
        if isinstance(key,str):return key
    return None


def _marked_number(value):
    return set(value)=={'nonfinite'} and value['nonfinite'] in ('NaN','+infinity','-infinity')


def _typed_snapshot(value):
    return set(value)=={'type','data'} and value['type'] in ('signal','system','state_space')


def _unavailable_formula(value):
    result=value.get('result')
    return isinstance(result,dict) and (
        result.get('evaluated') is False or 'transfer' in result or bool(result.get('branches'))
    )


def _equation_definition(value):
    request=value.get('request',{})
    result=value.get('result',{})
    if (isinstance(request,dict) and request.get('operation') in ('ode','difference_equation') and isinstance(result,dict)
            and result.get('evaluated') is False and result.get('cas_encoded')):
        conditions=tuple(result[name] for name in ('condition','scope') if result.get(name))
        return ExpressionResult(result['result'],result['output_variable'],conditions)
    return None


def _conditional_transform(value):
    """A conditional transform can enter the worksheet as a whole.

    It is not a single transfer function or a choice of ROC.
    """
    result=value.get('result')
    if not isinstance(result,dict) or result.get('evaluated') is not True:return None
    branches=result.get('branches')
    encoded=result.get('cas_piecewise_encoded')
    if (result.get('output_variable')!='z' or not isinstance(encoded,str) or not encoded
            or not isinstance(branches,(tuple,list)) or len(branches)<2
            or not isinstance(result.get('result'),str) or not isinstance(value.get('request',{}),dict)):
        return None
    return ExpressionResult(result['result'],'z',('Cada rama conserva su condición. Asigná los parámetros antes de invertir la transformada.',))


def can_send(value):
    if isinstance(value,(Signal,Transfer,StateModel)):return True
    if isinstance(value,dict):
        if 'cas_answer' in value:
            answer=value['cas_answer']
            return isinstance(answer,dict) and (bool(answer.get('encoded_value')) or expression_result(value) is not None)
        if expression_result(value) is not None or _equation_definition(value) is not None or _conditional_transform(value) is not None:return True
        if _unavailable_formula(value):return False
    if is_dataclass(value):return can_send(asdict(value))
    if isinstance(value,(int,float,complex,np.number,np.ndarray)):return True
    if isinstance(value,dict) and value.get('format')=='signallab-expression-grid':return False
    if isinstance(value,dict):
        return _result_reference(value) is not None or _typed_snapshot(value) or _marked_number(value) or any(
            can_send(v) for k,v in value.items() if k not in ('request','report','specifications')
        )
    if isinstance(value,(tuple,list)):return any(can_send(v) for v in value)
    return False


def payload(value,window=None,seen=None):
    seen=set() if seen is None else seen
    if isinstance(value,dict):
        if value.get('format')=='signallab-expression-grid':raise ValueError('Este registro contiene posiciones no definidas. Enviá la expresión algebraica al CAS; no se descartan las filas N/D.')
        if isinstance(value.get('cas_answer'),dict) and value['cas_answer'].get('encoded_value'):
            answer=value['cas_answer'];return {'kind':'encoded','encoded':answer['encoded_value'],'conditions':answer.get('notices',[]),'provenance':answer.get('provenance'),'frequency_units':answer.get('frequency_units',''),'frequency_condition':answer.get('frequency_condition','True'),'coordinate_variable':answer.get('coordinate_variable'),'system_context':answer.get('system_context'),'domain_condition':answer.get('domain_condition'),'context_rewrite':answer.get('context_rewrite'),'periodic_fourier_pair':answer.get('periodic_fourier_pair'),'sample_record':answer.get('sample_record'),'state_record':answer.get('state_record'),'numeric_origin':answer.get('result_status')=='approximate' or 'approximate' in answer.get('result_qualifiers',())}
        conditional=_conditional_transform(value)
        expression=conditional or expression_result(value) or _equation_definition(value)
        if expression is not None:
            from .result_expressions import frequency_validity
            from .transform_context import result_roc,result_period
            from .cas_system_context import origin
            result=value.get('result',{})
            encoded=result.get('cas_encoded')
            if conditional:
                encoded=result['cas_piecewise_encoded']
                if result.get('cas_domain_condition') and result.get('cas_closed_branches'):
                    encoded=result['cas_closed_branches']
            return {'kind':'expression','source':expression.source,'variable':expression.variable,'conditions':list(expression.conditions),'system_roc':None if conditional else result_roc(value),'period':result_period(value),'system_origin':origin(value),
                    'domain_condition':result.get('cas_domain_condition'),
                    'encoded':encoded,'numeric_source':expression.numerical_source,'frequency_units':expression.units,'frequency_condition':frequency_validity(value),'numeric_origin':value.get('kind')=='numerical-method','provenance':{name:result[name] for name in ('input_definition','calculation_notes','calculation_status','periodic_fourier_source') if name in result}}
        if _unavailable_formula(value):return None
        if isinstance(value.get('result'),dict) and value['result'].get('operation')=='signal_measures_numerical':
            measures=value['result']
            return {'kind':'measures','items':{name:{'approximation':measures[name]}
                    for name in ('energy','mean_square','rms')},
                    'conditions':[measures['scope']],'numeric_origin':True}
        if isinstance(value.get('result'),dict) and value['result'].get('operation')=='signal_measures_expression':
            data={name:{'expression':value['result'][name]['exact']} for name in ('energy','mean_square','rms')}
            return {'kind':'measures','items':data,'conditions':[value['result']['scope'],value['result']['classification']]}
        if value.get('operation')=='result_comparison' and value.get('schema')==1:
            return payload({'metrics':value['metrics'],'impulses':value.get('impulses')},window,seen)
        if value.get('kind') in ('numerical-method','numerical-matrix'):
            role='study' if value['kind']=='numerical-matrix' else 'result'
            converted=payload({role:value.get(role)},window,seen)
            if converted is not None:
                converted.update(numeric_origin=True,conditions=['Resultado numérico en doble precisión.'],
                                 provenance={name:value[name] for name in ('request_sha256','cas_inputs') if name in value})
            return converted
        if 'calculated_data' in value:return payload(value['calculated_data'],window,seen)
    def pairs(values):return [[float(complex(v).real),float(complex(v).imag)] for v in values]
    if isinstance(value,Transfer):
        return {'kind':'system','b':pairs(value.b),'a':pairs(value.a),'domain':value.domain,'advance':value.advance,'period':value.sample_period_s,'roc':value.roc}
    if isinstance(value,Signal):
        ensure_working_set(int(value.values.size),bytes_per_sample=2048,live_arrays=4)
        from .cas_dft import describe
        from .distributions import dirac_terms
        return {'kind':'samples','axis':[int(v) if value.domain=='discrete' else float(v) for v in value.axis],
                'values':pairs(value.values),'units':value.units,'domain':value.domain,
                'dirac':[[float(t),[float(w.real),float(w.imag)]] for t,w in dirac_terms(value)],
                'sample_record':describe(value),
                'numeric_origin':value.metadata.get('calculation_status')=='approximate'}
    if isinstance(value,StateModel):
        matrices=(value.A,value.B,value.C,value.D)
        ensure_working_set(sum(matrix.size for matrix in matrices),bytes_per_sample=2048,live_arrays=4)
        return {'kind':'states','name':value.name,'matrices':[{'rows':v.shape[0],'cols':v.shape[1],'values':pairs(v.reshape(-1))} for v in matrices],'period':value.dt}
    if is_dataclass(value):value=asdict(value)
    if isinstance(value,np.ndarray):
        ensure_working_set(value.size,bytes_per_sample=2048,live_arrays=4)
        if value.ndim<=2:
            return {'kind':'matrix','rows':value.shape[0] if value.ndim else 1,'cols':value.shape[1] if value.ndim==2 else 1,'values':pairs(value.reshape(-1))}
        value=value.tolist()
    if isinstance(value,np.generic):value=value.item()
    if isinstance(value,complex):return {'kind':'complex','value':[value.real,value.imag]}
    if isinstance(value,(bool,int,float)):
        if isinstance(value,float) and not math.isfinite(value):return {'kind':'expression','source':'oo' if value>0 else '-oo' if value<0 else 'nan','conditions':[]}
        return {'kind':'number','value':value}
    if isinstance(value,dict):
        key=_result_reference(value)
        if key is not None and window is not None:
            if key in seen:raise ValueError('Referencia circular en los resultados.')
            return payload(window.project.get(key),window,seen|{key})
        if _typed_snapshot(value):
            from .project import decode
            return payload(decode(value['type'],value['data']),window,seen)
        if _marked_number(value):return {'kind':'number','value':value}
        if set(value)=={'real','imag'}:return {'kind':'complex','value':[value['real'],value['imag']]}
        if set(value)>={'shape','values'} and 'dtype' in value:
            shape=value['shape']
            if len(shape)<=2:return {'kind':'matrix','rows':shape[0] if shape else 1,'cols':shape[1] if len(shape)==2 else 1,'values':[v if isinstance(v,list) else [v,0] for v in value['values']]}
        items={}
        for key,item in value.items():
            if key in ('request','report','type','operation','scope','classification','specifications'):continue
            converted=payload(item,window,seen)
            if converted is not None:items[str(key)]=converted
        return {'kind':'mapping','items':items} if items else None
    if isinstance(value,(tuple,list)):
        items=[payload(v,window,seen) for v in value];items=[v for v in items if v is not None]
        return {'kind':'list','items':items} if items else None
    return None


def send_to_cas(window,key=None,*,value=None,label=None):
    from PySide6.QtWidgets import QMessageBox
    try:
        if value is None:
            if key is None:raise ValueError('Calculá o seleccioná un resultado primero.')
            value=window.project.get(key)
        data=payload(value,window)
        if data is None:raise ValueError('Este resultado requiere una expresión evaluada o datos numéricos para enviarse al CAS.')
        if key is not None and data.get('kind')=='expression' and data.get('variable')=='z' and data.get('period') is None:data['period']=window.project.sample_period(key)
        if label is None:
            label=next((r['title'] for r in window.project.headers() if r['id']==key),getattr(value,'name','Resultado calculado'))
        origin=window.capture_handoff() if hasattr(window,'capture_handoff') else None
        window.open_cas();page=window.pages[window.current_operation]
        if origin is None:
            page.import_result(data,label,key)
        else:
            def loaded(cell):
                window.finish_handoff(origin,f'{label} disponible en CAS como r{cell}',key,worksheet=page.workspace)
            page.import_result(data,label,key,on_loaded=loaded)
    except (ValueError,TypeError,KeyError,MemoryError,OverflowError) as exc:QMessageBox.warning(window,'No se pudo enviar al CAS',str(exc))
