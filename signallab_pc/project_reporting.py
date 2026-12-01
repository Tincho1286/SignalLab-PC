"""Rebuild scientific reports from a saved Project without loading Qt."""

from base64 import b64encode
from html import escape
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from . import __version__
from .atomic_file import atomic_text_file, write_json
from .execution import ExecutionContext
from .filters import Transfer
from .model import Signal
from .project_catalog import STATUS_LABELS
from .result_summary import Section, Summary, calculation_summary, operation_label, signal_summary, transfer_summary
from .state_space import StateModel


_MAX_SECTIONS = 64
_TABLE_SAMPLES = 16
_FIGURE_POINTS = 360
_FIGURE_LIMIT = 4
_FIELDS = {
    'definition':'Definición', 'request':'Solicitud', 'settings':'Parámetros', 'specification':'Especificación',
    'metrics':'Métricas', 'theoretical':'Referencia teórica', 'synchronization':'Sincronización',
    'diagnostics':'Diagnósticos', 'conditions':'Condiciones', 'scope':'Alcance',
    'summaries':'Estimaciones por escenario', 'differences':'Diferencias entre configuraciones',
    'status':'Estado registrado', 'settings_sha256':'SHA-256 de la configuración',
    'checkpoint':'Punto de control', 'planned':'Corridas planificadas',
    'cas_inputs':'Entradas desde CAS',
    'adaptation':'Adaptación con fuente y carga', 'link_budget':'Presupuesto de enlace',
    'eb_n0_db':'Eb/N₀ (dB)', 'bit_rate_bps':'Tasa bruta (bit/s)', 'formula':'Conversión a banda base',
    'comparison_basis':'Datos comunes a la comparación',
    'period_s':'Período de muestreo (s)', 'procedure':'Pasos de la conversión',
    'total_error':'Error de la realización con respecto al original',
    'arithmetic_error':'Error de la aritmética en punto fijo',
    'estimate':'Estimación', 'interval':'Intervalo', 'confidence':'Nivel de confianza',
    'standard_error':'Error estándar', 'seed':'Semilla', 'replicas':'Réplicas',
    'report_sha256':'SHA-256 del informe de origen', 'request_sha256':'SHA-256 de la solicitud',
    'application_version':'Versión del cálculo', 'provenance':'Procedencia del motor',
}
_STYLE = """html {color:#152137;background:#eef1f6} body {max-width:66rem;margin:1.5rem auto;
padding:0 1.2rem;font:16px/1.54 system-ui,sans-serif} article,header {background:#fff;padding:1rem 1.6rem;
margin:1rem 0;border:1px solid #cad3de;border-radius:.5rem} h1,h2,h3 {line-height:1.2} a {color:#164b86}
table {width:100%;border-collapse:collapse;margin:.6rem 0} td,th {text-align:left;padding:.35rem;overflow-wrap:anywhere;
border-bottom:1px solid #dce3ec;vertical-align:top} pre,code {white-space:pre-wrap;overflow-wrap:anywhere}
pre {background:#eef3f8;padding:.75rem} figure {margin:1rem 0} img {max-width:100%;height:auto}
figcaption,.meta {color:#43536b} p {white-space:pre-line} @media print {html {background:#fff}
article,header {padding:0;border:none} figure {break-inside:avoid}}"""


def _preview(value, depth=0):
    """Keep list and text previews bounded without evaluating stored formulas."""
    if isinstance(value,str):
        return value if len(value)<=8192 else value[:8192]+' … (vista parcial)'
    if depth>=8 and isinstance(value,(list,tuple,dict)):
        return 'Estructura anidada · consultar el registro'
    if isinstance(value,dict):
        if 'dtype' in value and 'shape' in value:
            return {'shape':value['shape'],'dtype':value['dtype'],'alcance':'valores en el registro'}
        rows={}
        for index,(key,field) in enumerate(value.items()):
            if index>=64:
                rows['…']=f'{len(value)-index} campos en el registro'
                break
            rows[key]=_preview(field,depth+1)
        return rows
    if isinstance(value,(list,tuple)):
        preview=[_preview(item,depth+1) for item in value[:64]]
        if len(value)>64:
            preview.append(f'… {len(value)-64} elementos en el registro')
        return preview
    return value


def _sections(summary):
    if summary is None:
        return []
    return [{'title':section.title,'paragraphs':[_preview(text) for text in section.paragraphs],
             'rows':[[str(k),_preview(str(v))] for k,v in section.rows],
             'formulas':[{'expression':_preview(formula.expression),'text':_preview(formula.text)}
                         for formula in section.formulas]}
            for section in summary.sections]


def _signal_data(value, *, graph):
    from .signal_plot import plot_indices

    def samples(indices):
        axis=value.origin+value.step*indices if value.domain!='discrete' else int(value.origin)+indices
        return [[coordinate.item(),float(sample.real),float(sample.imag)]
                for coordinate,sample in zip(axis,value.values[indices],strict=True)]

    count=len(value.values)
    unit=value.metadata.get('amplitude_units','')
    axis='k' if value.units in ('bin k','k') else value.units
    table={'columns':[axis or 'Coordenada','Parte real','Parte imaginaria'],
           'values':samples(np.arange(min(count,_TABLE_SAMPLES))),'count':count}
    if not graph:
        return table,None
    metadata={field:value.metadata[field] for field in
              ('operation','dft_order','discrete_spectrum','method','input_interpolation','distribution')
              if field in value.metadata}
    from .distributions import dirac_terms
    return table,{'domain':value.domain,'units':value.units,'amplitude_units':unit,
                  'metadata':metadata,'count':count,'has_impulses':bool(dirac_terms(value)),
                  'values':samples(plot_indices(value.values,_FIGURE_POINTS))}


def _calculation_content(value):
    fields={}
    if isinstance(value.get('report'),dict):
        fields.update({label:_preview(value['report'][key]) for key,label in _FIELDS.items()
                       if key in value['report']})
    fields.update({label:_preview(value[key]) for key,label in _FIELDS.items() if key in value})
    answer=value.get('cas_answer')
    if isinstance(answer,dict):
        fields.update({label:_preview(answer[key]) for key,label in
                       (('text','Resultado CAS'),('notices','Hipótesis y condiciones'),('expression','Expresión guardada'))
                       if answer.get(key) is not None})
    notes=value.get('report')
    return fields,_preview(notes) if isinstance(notes,str) else ''


def _record(project, header, parents, context, *, graph):
    key=header['id']
    info=project.describe(key)
    count=info.get('count',0)
    estimate=4096
    if info['kind']=='signal':
        estimate+=40*count
    elif info['kind']=='system':
        estimate+=128*(info['numerator_count']+info['denominator_count'])
    with context.reserve(estimate):
        value=project.get(key)
        summary=None
        table=figure=None
        fields={}
        notes=''
        if isinstance(value,Signal):
            summary=signal_summary(value,header['operation'])
            table,figure=_signal_data(value,graph=graph)
            fields={label:_preview(value.metadata[field]) for field,label in (
                ('amplitude_units','Unidad de amplitud'),('input_clock','Reloj de la señal de origen'),
                ('dft_provenance','Parámetros DFT'),('sample_rate_hz','Frecuencia de muestreo (Hz)'),
                ('time_start_s','Primer instante (s)'),('symbol_rate_hz','Tasa de símbolos (símbolos/s)'),
                ('samples_per_symbol','Muestras por símbolo'),('center_frequency_hz','Frecuencia central (Hz)'),
                ('core_provenance','Parámetros de cálculo'),('convention','Convención')) if field in value.metadata}
        elif isinstance(value,Transfer):
            summary=transfer_summary(value)
        elif isinstance(value,StateModel):
            fields={'Período de muestreo (s)':value.dt}
            for name in ('A','B','C','D'):
                matrix=getattr(value,name)
                fields[name]={'shape':list(matrix.shape),'first_values':[
                    [float(item.real),float(item.imag)] for item in matrix.flat[:_TABLE_SAMPLES]]}
        elif info.get('data_kind')=='rf_network':
            fields={label:_preview(value[field]) for field,label in (
                ('representation','Representación'),('wave_convention','Convención de ondas'),
                ('reference_unit','Unidad de impedancia de referencia'),('port_names','Puertos'),
                ('data_sha256','SHA-256 de matrices'),('frequencies','Puntos de frecuencia')) if field in value}
        else:
            summary=calculation_summary(value)
            fields,notes=_calculation_content(value)
            if 'amplitude_units' in value:
                fields['Unidad de amplitud de entrada']=value['amplitude_units']
            if not (summary or fields or notes):
                fields['Datos del cálculo']=_preview({k:v for k,v in value.items() if k!='calculated_data'})
        context.checkpoint()
        return {'header':header,'inputs':list(parents),'description':info,'sections':_sections(summary),
                'fields':fields,'notes':notes,'table':table,'figure':figure}


def build_report(project, key, *, context=None, figures=True):
    """Collect a consistent snapshot and the actual stored inputs of its root."""
    ctx=context if context is not None else ExecutionContext()
    ctx.checkpoint(0)
    snapshot=project.snapshot()
    headers={row['id']:row for row in snapshot.headers()}
    if key not in headers:
        raise ValueError('El registro del informe ya no está en el proyecto.')
    dependencies=snapshot.dependencies()
    included={}
    pending=[key]
    while pending:
        ctx.checkpoint()
        current=pending.pop()
        if current not in included:
            included[current]=None
            pending.extend(reversed(dependencies[current]))
    selected=list(included)[:_MAX_SECTIONS]
    targets=[]
    if figures:
        roots=[key,*dependencies[key],*selected]
        targets=list(dict.fromkeys(item for item in roots if item in selected
                                   and headers[item]['kind']=='signal'))[:_FIGURE_LIMIT]
    records=[]
    for index,item in enumerate(selected):
        records.append(_record(snapshot,headers[item],dependencies[item],ctx,graph=item in targets))
        ctx.checkpoint(min(95,95*(index+1)//len(selected)))
    return {'format':'signallab-report','schema':1,'renderer_version':__version__,'root':key,
            'records':records,'omitted_records':len(included)-len(selected)}


def _chart(data):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from .signal_plot import configure_signal_axis, is_discrete_plot, plot_samples

    source=SimpleNamespace(domain=data['domain'],units=data['units'],metadata=data['metadata'])
    rows=data['values']
    xs=np.asarray([row[0] for row in rows])
    real,imag=(np.asarray([row[index] for row in rows]) for index in (1,2))
    complex_signal=bool(np.any(imag))
    fig=Figure(figsize=(7.2,3.5 if complex_signal else 2.5),layout='constrained',dpi=110)
    canvas=FigureCanvasAgg(fig)
    axes=fig.subplots(2 if complex_signal else 1,1,sharex=True,squeeze=False).ravel()
    unit=' ('+str(data['amplitude_units'])+')' if data['amplitude_units'] else ''
    for axis,values,label in zip(axes,(real,imag),('Parte real','Parte imaginaria')):
        plot_samples(axis,xs,values,discrete=is_discrete_plot(source),color='#245fa5',source=source)
        axis.set_ylabel(label+unit,usetex=False,parse_math=False)
        axis.grid(alpha=.2)
    configure_signal_axis(axes[-1],source)
    axes[-1].xaxis.label.set_usetex(False)
    axes[-1].xaxis.label.set_parse_math(False)
    output=BytesIO()
    canvas.print_png(output)
    fig.clear()
    return b64encode(output.getvalue()).decode('ascii')


def _html_table(rows):
    return '<table><tbody>'+''.join('<tr><th>'+escape(str(key))+'</th><td>'+escape(str(value))+'</td></tr>'
                                      for key,value in rows)+'</tbody></table>'


def _html_article(record, anchors):
    header=record['header']
    info=record['description']
    status=STATUS_LABELS[info.get('status','unknown')]
    proof=header.get('verified_provenance')
    metadata=header.get('organization',{})
    body=[f"<article id=\"{anchors[header['id']]}\"><h2>{escape(header['title'])}</h2>",
          '<p class="meta">'+escape(operation_label(header['operation'])+' · '+status)+'</p>']
    if metadata.get('description'):
        body.append('<p>'+escape(metadata['description'])+'</p>')
    for section in record['sections']:
        body.append('<h3>'+escape(section['title'])+'</h3>')
        body.extend('<p>'+escape(str(text))+'</p>' for text in section['paragraphs'] if text)
        if section['rows']:
            body.append(_html_table(section['rows']))
        for formula in section['formulas']:
            body.append('<pre>'+escape(formula['text'])+'</pre>')
    for label,field in record['fields'].items():
        body.append('<details><summary>'+escape(label)+'</summary><pre>'+
                    escape(field if isinstance(field,str) else json.dumps(field,ensure_ascii=False,indent=2))+
                    '</pre></details>')
    if record['notes']:
        body.append('<p>'+escape(record['notes'])+'</p>')
    table=record['table']
    if table:
        body.append(f"<h3>Valores · {len(table['values'])} de {table['count']}</h3><table>")
        body.append('<thead><tr>'+''.join('<th>'+escape(column)+'</th>' for column in table['columns'])+'</tr></thead><tbody>')
        body.extend('<tr>'+''.join('<td>'+escape(str(value))+'</td>' for value in row)+'</tr>' for row in table['values'])
        body.append('</tbody></table>')
    figure=record['figure']
    if figure:
        caption=f"{len(figure['values'])} de {figure['count']} valores del registro."
        if figure['has_impulses']:
            caption+=' Se grafica la parte regular. Los pesos Dirac figuran por separado.'
        body.append('<figure><img alt="Gráfico de las muestras registradas" src="data:image/png;base64,'+
                    _chart(figure)+'"><figcaption>'+escape(caption)+'</figcaption></figure>')
    body.append('<h3>Procedencia</h3>')
    rows=[('Identificador',header['id']),('Fecha registrada',header.get('created',''))]
    if proof:
        rows.append(('Huella científica registrada',proof['content']))
    body.append(_html_table(rows))
    if record['inputs']:
        body.append('<ul>')
        for key in record['inputs']:
            body.append(f'<li><a href="#{anchors[key]}"><code>{escape(key)}</code></a></li>'
                        if key in anchors else '<li><code>'+escape(key)+'</code></li>')
        body.append('</ul>')
    return ''.join(body)+'</article>'


def export_report(project, key, path, *, context=None, figures=True):
    """Write HTML or structured JSON using the existing atomic writer."""
    ctx=context if context is not None else ExecutionContext()
    suffix=Path(path).suffix.lower()
    if suffix not in ('.html','.json'):
        raise ValueError('Elegí un informe HTML o JSON.')
    document=build_report(project,key,context=ctx,figures=figures)
    records=document['records']
    if suffix=='.json':
        write_json(path,document,checkpoint=ctx.checkpoint)
        return document
    anchors={row['header']['id']:f'record-{index}' for index,row in enumerate(records)}
    title=escape(records[0]['header']['title'])
    with atomic_text_file(path,before_commit=ctx.checkpoint) as stream:
        stream.write('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'+
                     '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'">'+
                     '<title>'+title+'</title><style>'+_STYLE+'</style></head><body><header><h1>'+title+'</h1>'+
                     '<p>Informe científico · SignalLab PC '+escape(document['renderer_version'])+'</p>'+
                     '<p>Los datos completos se conservan en el proyecto. Las huellas identifican el contenido registrado.</p>')
        if document['omitted_records']:
            stream.write(f"<p>{document['omitted_records']} dependencias adicionales figuran en el proyecto.</p>")
        stream.write('</header>')
        for record in records:
            ctx.checkpoint()
            stream.write(_html_article(record,anchors))
        stream.write('</body></html>')
    return document
