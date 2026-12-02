"""Presentation metadata and scientific status for the shared result catalog."""

from unicodedata import combining, normalize

from .cas_result_status import LABELS as CAS_STATUS


STATUS_LABELS = {
    **CAS_STATUS,
    'unknown':'Validez sin clasificar',
    'estimated':'Estimación',
    'measured':'Medido sobre el registro',
    'invalid':'Resultado inválido',
    'incomplete':'Resultado incompleto',
}


def _text(value, limit, field, *, required=False):
    if field=='descripción' and isinstance(value,str):
        value=value.replace('\r\n','\n')
    if (not isinstance(value,str) or len(value)>limit or (required and not value.strip())
            or any(ord(ch)<32 and not (field=='descripción' and ch in '\n\t') for ch in value)):
        raise ValueError(f'Revisá {field}. Se admiten hasta {limit} caracteres de texto.')
    return value.strip()


def title_text(value):
    return _text(value,160,'el nombre',required=True)


def organization(value):
    if not isinstance(value,dict) or value.keys()-{'group','description','tags','archived'}:
        raise ValueError('La organización del resultado tiene campos desconocidos.')
    archived=value.get('archived',False)
    tags=value.get('tags',[])
    if type(archived) is not bool or not isinstance(tags,(list,tuple)) or len(tags)>12:
        raise ValueError('El estado de archivo debe ser booleano y se admiten hasta 12 etiquetas.')
    cleaned={}
    for tag in tags:
        tag=_text(tag,48,'la etiqueta',required=True)
        cleaned.setdefault(search_text(tag),tag)
    return {'group':_text(value.get('group',''),80,'el grupo'),
            'description':_text(value.get('description',''),2000,'descripción'),
            'tags':list(cleaned.values()),'archived':archived}


def search_text(value):
    return ''.join(ch for ch in normalize('NFKD',value.casefold()) if not combining(ch))


def metadata_text(record):
    meta=record.get('organization',{})
    return ' '.join([meta.get('group',''),meta.get('description',''),*meta.get('tags',())])


def can_resume_campaign(value):
    if not isinstance(value,dict):
        return False
    if value.get('operation')=='project_campaign':
        return type(value.get('schema')) is int and value['schema']==1 and value.get('kind') in (
            'monte_carlo','communications_sweep')
    return value.get('operation')=='monte_carlo' and value.get('campaign_mode')!='inline' and {
        'settings_sha256','replicate_sha256','replicate_summaries','replicas'}<=value.keys()


def replay_action(value, *, verified):
    """Offer only actions that the corresponding saved-record reader can start."""
    if not isinstance(value, dict):
        return None
    operation = value.get('operation')
    if operation == 'project_workflow':
        return 'workflow' if verified and type(value.get('schema')) is int and value['schema'] == 1 else None
    if can_resume_campaign(value) and (operation != 'project_campaign' or verified):
        return 'campaign'
    return None


def result_status(data):
    """Classify known producer contracts and leave unknown historic records unclassified."""
    if isinstance(cas:=data.get('cas_answer'),dict):
        status=cas.get('result_status')
        qualifiers=cas.get('result_qualifiers')
        return (status if isinstance(status,str) and status in CAS_STATUS else 'unknown',
                tuple(tag for tag in qualifiers if isinstance(tag,str) and tag in CAS_STATUS)
                if isinstance(qualifiers,list) else ())
    if isinstance(status:=data.get('scientific_status'),str) and status in STATUS_LABELS:
        return status,()
    result=data.get('result')
    kind=data.get('kind')
    operation=data.get('operation')
    if operation=='result_comparison':
        metrics=data.get('metrics')
        if not isinstance(metrics,dict):
            return 'unknown',()
        impulses=data.get('impulses')
        common=metrics.get('count',0)
        if isinstance(impulses,dict) and isinstance(weights:=impulses.get('metrics'),dict):
            common=common or weights.get('count',0)
        return ('approximate' if common else 'incomplete'),()
    if operation=='communications_comparison' and isinstance(data.get('comparison_basis'),dict):
        return 'measured',()
    if operation in ('rf_flat_link','rf_baseband_calibration') and isinstance(data.get('conditions'),list):
        return 'conditioned',()
    if operation=='bootstrap' and {'estimate','standard_error','replicate_estimates','input_hashes'}<=data.keys():
        return 'estimated',()
    if operation=='monte_carlo' and {'specification','settings_sha256','summaries'}<=data.keys():
        return ('incomplete' if data.get('status')=='incomplete' else 'estimated'),()
    if data.get('format')=='signallab-communications' and kind=='experiment':
        report=data.get('report')
        if isinstance(report,dict):
            return ('measured' if isinstance(report.get('metrics'),dict) else 'incomplete'),()
    if kind in ('numerical-method','numerical-transform') and isinstance(result,dict):
        converged=result.get('converged')
        if isinstance(converged,dict) and converged.get('dtype')=='bool':
            flags=converged.get('values',[])
            converged=bool(flags) and all(flag is True for flag in flags)
        if kind=='numerical-method' and isinstance(request:=data.get('request'),dict) and request.get('operation')=='integrate':
            converged=result.get('value') is not None
        return ('incomplete' if converged is False else 'approximate'),()
    if isinstance(result,dict):
        if result.get('convergence_empty') is True:
            return ('conditioned' if result.get('boundary_dtft') or result.get('boundary_fourier') else 'undefined'),()
        if result.get('evaluated') is False:
            return 'pending',()
        if result.get('display_numeric') is True:
            return 'approximate',()
    if {'energy','average_power','rms','sample_count'}<=data.keys():
        return 'measured',()
    return 'unknown',()
