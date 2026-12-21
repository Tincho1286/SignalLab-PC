"""Reproducible statistical studies over verified signals and existing engines."""

import json
import math

from .communications_data import MAX_SEED, integer, real
from .descriptive_statistics import PROJECTIONS
from .dsp_application import PSDRequest, accepts_causal_fir, estimate_psd, is_causal_fir, stage_signal
from .monte_carlo import CampaignSpec, Scenario, run_inline_campaign, store_campaign
from .monte_carlo_bootstrap import bootstrap_record
from .probability import Distribution, generate_realizations, store_realizations
from .spectral_scaling import bounded, restore_scalar
from .statistical_inference import FIT_FAMILIES, fit_distribution
from .statistics_results import store_statistics


NAMES = {'random_iid':'Generar un proceso de muestras independientes', 'stat_fit':'Ajustar una distribución',
         'psd':'Estimar densidad espectral', 'monte_carlo_fir':'Simular la marginal del proceso filtrado',
         'bootstrap_uncertainty':'Estimar incertidumbre por remuestreo'}
ARITIES = {'random_iid':(0,), 'stat_fit':(1,), 'psd':(1,), 'monte_carlo_fir':(4,), 'bootstrap_uncertainty':(1,)}


def _level(value):
    level=real(value,'Nivel de confianza',positive=True)
    if level>=1:
        raise ValueError('El nivel de confianza debe ser menor que uno.')
    return level


def _seed(value):
    return integer(value,'Semilla',minimum=0,maximum=MAX_SEED)


def _draw_parameters(options):
    if not {'family','parameters','count','seed'}<=options.keys()<={
            'family','parameters','count','seed','origin','rate_hz','amplitude_units'}:
        raise ValueError('Indicá familia, parámetros de la distribución, cantidad y semilla.')
    law=Distribution(options['family'],options['parameters'])
    rate=options.get('rate_hz')
    units=options.get('amplitude_units')
    if units is not None and (not isinstance(units,str) or not units.strip() or len(units)>64):
        raise ValueError('La unidad de amplitud requiere hasta 64 caracteres de texto.')
    return {'family':law.family,'parameters':dict(law.parameters),
            'count':integer(options['count'],'Muestras',maximum=(1<<63)-1),
            'seed':_seed(options['seed']),'origin':integer(options.get('origin',0),'Índice inicial',
                                                         minimum=-(1<<63),maximum=(1<<63)-1),
            'rate_hz':None if rate is None else real(rate,'Frecuencia de muestreo',positive=True),
            'amplitude_units':units.strip() if units is not None else None}


def _fit_parameters(options):
    if not {'family'}<=options.keys()<={'family','estimator','component','trials','confidence','iid'}:
        raise ValueError('Indicá la familia y los parámetros de ajuste de la distribución.')
    name=options['family']
    estimator=options.get('estimator','ml')
    component=options.get('component','real')
    iid=options.get('iid',False)
    confidence=options.get('confidence')
    trials=options.get('trials')
    if not isinstance(name,str) or estimator not in FIT_FAMILIES.get(name,()) or component not in PROJECTIONS:
        raise ValueError('La familia, el estimador o la componente no son compatibles.')
    if type(iid) is not bool or confidence is not None and not iid:
        raise ValueError('El intervalo de un ajuste requiere declarar observaciones independientes.')
    if trials is not None and name!='binomial':
        raise ValueError('Los ensayos por observación corresponden al ajuste binomial.')
    return {'family':name,'estimator':estimator,'component':component,'iid':iid,
            'confidence':None if confidence is None else _level(confidence),
            'trials':None if trials is None else integer(trials,'Ensayos por observación')}


def _psd_parameters(options):
    if options.keys()-{'rate','method','segment','overlap','window','beta','remove_mean','sidedness'}:
        raise ValueError('La densidad espectral contiene parámetros desconocidos.')
    method=options.get('method','welch')
    side=options.get('sidedness','two-sided')
    detrend=options.get('remove_mean',False)
    window=options.get('window','hann' if method=='welch' else 'boxcar')
    if (method not in ('welch','bartlett','periodogram') or side not in ('one-sided','two-sided')
            or window not in ('boxcar','hann','hamming','blackman','kaiser') or type(detrend) is not bool):
        raise ValueError('Elegí un estimador PSD, ventana, lateralidad y remoción de media válidos.')
    segment=integer(options.get('segment',256),'Longitud del segmento')
    overlap=integer(options.get('overlap',segment//2 if method=='welch' else 0),'Solape',minimum=0,maximum=segment-1)
    beta=real(options.get('beta',5. if window=='kaiser' else 0.),'Beta',minimum=0)
    if (method=='bartlett' and (overlap or window!='boxcar') or method=='periodogram' and overlap
            or window!='kaiser' and beta):
        raise ValueError('Bartlett usa ventana rectangular y el periodograma usa un solo segmento. Beta corresponde a Kaiser.')
    rate=options.get('rate')
    return {'rate':None if rate is None else real(rate,'Fs en Hz',positive=True),'method':method,
            'segment':segment,'overlap':overlap,'window':window,'beta':beta,'remove_mean':detrend,'sidedness':side}


def _bootstrap_parameters(options):
    if not {'seed','block_length'}<=options.keys()<={'seed','block_length','replicas','metric','confidence',
                                                    'iid','low','high'}:
        raise ValueError('Indicá semilla y longitud de bloque para el bootstrap.')
    block=integer(options['block_length'],'Longitud del bloque')
    iid=options.get('iid',False)
    if type(iid) is not bool or iid!=(block==1):
        raise ValueError('Un bloque de una muestra requiere declarar independencia. Para dependencia usá bloques mayores.')
    metric=options.get('metric','mean')
    if metric not in ('mean','variance','probability'):
        raise ValueError('El bootstrap admite media, varianza o probabilidad.')
    low,high=options.get('low'),options.get('high')
    if metric=='probability':
        low,high=real(low,'Extremo inferior'),real(high,'Extremo superior')
        if high<low:
            raise ValueError('Ordená los extremos del evento.')
    elif low is not None or high is not None:
        raise ValueError('Los extremos corresponden a la probabilidad de un evento.')
    return {'seed':_seed(options['seed']),'block_length':block,'iid':iid,'metric':metric,
            'replicas':integer(options.get('replicas',1000),'Réplicas',minimum=2,maximum=(1<<32)-1),
            'confidence':_level(options.get('confidence',.95)),'low':low,'high':high}


def parameters(operation, options):
    readers={'random_iid':_draw_parameters,'stat_fit':_fit_parameters,'psd':_psd_parameters,
             'bootstrap_uncertainty':_bootstrap_parameters}
    if operation in readers:
        return readers[operation](options)
    if not {'seed'}<=options.keys()<={'seed','samples','replicas','batch','confidence','metric'}:
        raise ValueError('El Monte Carlo de la marginal requiere semilla y admite muestras y réplicas.')
    metric=options.get('metric','variance')
    if metric not in ('mean','variance'):
        raise ValueError('El estudio de la marginal admite media o varianza.')
    replicas=integer(options.get('replicas',128),'Réplicas',minimum=2,maximum=(1<<32)-1)
    return {'seed':_seed(options['seed']),'samples':integer(options.get('samples',128),'Muestras por réplica',
                                                         minimum=2 if metric=='variance' else 1),
            'replicas':replicas,'batch':integer(options.get('batch',min(16,replicas)),'Réplicas por bloque',
                                              maximum=(1<<32)-1),
            'confidence':_level(options.get('confidence',.95)),'metric':metric}


def accepts_source(operation, info, position, _options=None):
    if operation=='monte_carlo_fir':
        if position==0:
            return (info.get('data_kind')=='distribution_fit' and info.get('family')=='normal'
                    and info.get('verified') is True)
        if position==1:
            return accepts_causal_fir(info)
        if position==3:
            return info['kind']=='signal' and info.get('data_kind')=='density' and info.get('units')=='Hz'
    temporal=info['kind']=='signal' and info.get('data_kind')=='temporal'
    return temporal and (operation=='stat_fit' or info.get('domain')=='discrete')


def plan_step(operation, options, inputs):
    if not all(accepts_source(operation,info,index,options) for index,info in enumerate(inputs)):
        raise ValueError('La entrada no tiene el tipo científico requerido por la etapa estadística.')
    calculated={'kind':'calculation'}
    if operation=='random_iid':
        traits=(options['amplitude_units'],None,None,None,None)
        clock = {} if options['rate_hz'] is None else {'sample_rate_hz':options['rate_hz'],'time_start_s':0.0}
        return {'kind':'signal','domain':'discrete','data_kind':'temporal','units':'n',
                'count':options['count'],'comparison_traits':traits,'origin':options['origin'],'step':1,
                'physical_clock':clock},4096+48*options['count'],0
    if operation=='stat_fit':
        return {**calculated,'data_kind':'distribution_fit','family':options['family'],'verified':True},8192,16*inputs[0]['count']
    if operation=='monte_carlo_fir':
        decoded=160*inputs[1]['numerator_count']+16*sum(row['count'] for row in inputs[2:])
        return calculated,32768+128*options['replicas'],decoded
    count=inputs[0]['count']
    if operation=='bootstrap_uncertainty':
        if options['block_length']>=count:
            raise ValueError('El bloque bootstrap debe ser más corto que el registro.')
        return calculated,8192+64*options['replicas'],16*count
    from .system_clock import require_uniform_grid
    require_uniform_grid(inputs[0].get('physical_clock') or inputs[0])
    segment=count if options['method']=='periodogram' else options['segment']
    if segment>count:
        raise ValueError('El segmento de PSD debe caber en el registro.')
    clock = inputs[0].get('physical_clock')
    recorded = inputs[0].get('sample_rate_hz', (clock or {}).get('sample_rate_hz'))
    if clock is not None or recorded is not None or options['rate'] is not None:
        from .fourier import psd_sample_rate
        psd_sample_rate(options['rate'], recorded)
    unit=inputs[0]['comparison_traits'][0]
    side='two-sided' if options['sidedness']=='two-sided' else 'one-sided'
    bins=segment if side=='two-sided' else segment//2+1
    return {'kind':'signal','domain':'frequency','data_kind':'density','units':'Hz','count':bins,
            'comparison_traits':(None,None,None,(False,(unit or 'amplitude')+'²/Hz',side),None)},4096+64*bins,16*count


def _verify(project, identifier, context, cache):
    row=project._records[identifier]
    if 'verified_provenance' not in row:
        raise ValueError('El estudio requiere resultados de origen con procedencia verificada.')
    project._verify_record(row,context.checkpoint,cache)
    return row


def _check_marginal_lineage(fit, filtered, density_parents, system_id, filtered_id):
    fit_parents, component=fit
    filtered_parents, mode=filtered
    if (len(fit_parents)!=1 or component!='real' or filtered_parents!=(fit_parents[0],system_id)
            or density_parents!=(filtered_id,) or mode!='valid'):
        raise ValueError('Vinculá el ajuste de la entrada real, su filtro FIR en modo valid y la PSD de esa misma salida.')


def _saved_inputs(row, field):
    data=row['data']
    settings=data.get('metadata',{}).get('core_provenance',{}) if field=='mode' else data
    return tuple(row['parents']), settings.get(field)


def validate_marginal_workflow(project, sources, bindings, planned):
    """Check known links for both existing project records and earlier workflow steps."""
    def identifier(label):
        return ('record',bindings[label]) if label in bindings else ('step',label)

    def inputs(label, field=None):
        if label in planned:
            step=planned[label]
            return tuple(map(identifier,step.sources)), step.options.get(field)
        parents, value=_saved_inputs(project._records[bindings[label]],field)
        return tuple(('record',key) for key in parents), value

    fit,system,filtered,density=sources
    _check_marginal_lineage(inputs(fit,'component'),inputs(filtered,'mode'),inputs(density)[0],
                            identifier(system),identifier(filtered))


def _marginal_campaign(project, keys, options, context):
    fit_id,system_id,filtered_id,density_id=keys
    cache={}
    fit,record,density=(_verify(project,key,context,cache) for key in (fit_id,filtered_id,density_id))
    _check_marginal_lineage(_saved_inputs(fit,'component'),_saved_inputs(record,'mode'),tuple(density['parents']),
                            system_id,filtered_id)
    source=_verify(project,fit['parents'][0],context,cache)
    law=source['data']['metadata'].get('distribution',{})
    fitted=fit['data']['estimated_distribution']['parameters']
    system=project.get(system_id)
    if (source['data']['metadata'].get('operation')!='probability_realization'
            or law.get('family')!='normal' or not is_causal_fir(system) or any(system.b.imag)):
        raise ValueError('La marginal del FIR requiere una entrada gaussiana IID acreditada y coeficientes reales.')
    mean=math.fsum(system.b.real)*fitted['mean']
    deviation=math.hypot(*system.b.real)*fitted['std']
    spectrum=project.get(density_id)
    if (spectrum.metadata.get('core_provenance',{}).get('operation')!='psd'
            or not spectrum.metadata.get('density_units','').endswith('/Hz')):
        raise ValueError('La salida requiere una PSD con densidad por Hz y procedencia verificable.')
    scaled,exponent=bounded(spectrum.values)
    spectral_power=restore_scalar(math.fsum(scaled.real),exponent,spectrum.step)
    if not math.isfinite(spectral_power):
        raise ValueError('La potencia integrada en el espectro excede el rango numérico.')
    details={'operation':'fir_gaussian_marginal','amplitude_units':source['data']['metadata'].get('amplitude_units'),
             'source_model':'Distribución normal ajustada a las muestras IID de entrada.',
             'output_mean':mean,'output_std':deviation,
             'empirical_psd_power':spectral_power,
             'sample_rate_hz':spectrum.metadata['sample_rate_hz'],
             'scope':('Cada observación simulada es una salida a régimen tomada de una realización independiente. '
                      'El intervalo de Monte Carlo es condicional al ajuste y al FIR, y no mide la incertidumbre '
                      'de la trayectoria correlacionada. La integral de la PSD conserva la ventana y la remoción de media elegidas.')}
    if not any(system.b.real):
        details['output_model']='Masa puntual en cero por filtro de ganancia nula.'
        model=Distribution('bernoulli',{'p':0.})
    else:
        model=Distribution('normal',{'mean':mean,'std':deviation})
    spec=CampaignSpec((Scenario('Marginal gaussiana del FIR',model),),**options,
                      scientific_context=json.dumps(details,allow_nan=False))
    return store_campaign(project,run_inline_campaign(spec,context),parents=keys,execution=context)


def run_step(project, operation, options, keys, context):
    if operation=='random_iid':
        law=Distribution(options['family'],options['parameters'])
        records=generate_realizations(law,options['count'],options['seed'],origin=options['origin'],
                                     rate=options['rate_hz'],amplitude_units=options['amplitude_units'],execution=context)
        model,sources=store_realizations(project,law.document(),records,context)
        return sources[0],model
    if operation=='monte_carlo_fir':
        return (_marginal_campaign(project,keys,options,context),)
    source=project.get(keys[0])
    if operation=='psd':
        signal=estimate_psd(PSDRequest(source,**options),context)
        return (stage_signal(project,signal,parents=keys,execution=context),)
    options=dict(options)
    unit=source.metadata.get('amplitude_units')
    if operation=='stat_fit':
        options['level']=options.pop('confidence')
        report=fit_distribution(source,**options,execution=context)
        title='Ajuste de distribución'
    else:
        options.pop('iid')
        report=bootstrap_record(source,**options,execution=context)
        if report['metric']=='probability':
            report['metric_units']='1'
        elif isinstance(unit,str) and unit:
            report['metric_units']=unit+'²' if report['metric']=='variance' else unit
        title='Incertidumbre por bootstrap'
    report['amplitude_units']=unit
    _,key=store_statistics(project,report,((source,keys[0],()),),title,execution=context)
    return (key,)
