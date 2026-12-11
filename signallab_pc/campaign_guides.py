"""Join each Monte Carlo statistic to the active probability model's guidance."""

import json
from functools import lru_cache

from .library_content import data_root
from .probability import FAMILIES


@lru_cache(maxsize=1)
def _fixtures():
    return json.loads((data_root() / 'campaign-examples.json').read_text(encoding='utf-8'))['models']


def _case(family, metric):
    fixture = _fixtures()[family]
    values = fixture['parameters']
    expected = fixture['expected'][metric]
    data = fixture['data']
    if metric == 'probability':
        low, high = fixture['event']
        data += f' Evento cerrado desde {low} hasta {high}.'
    form = {'metric': metric, 'family': family, 'axis': 0,
            **{f'distribution_{name}': value for name, value in values.items()},
            'samples': '128', 'replicas': '32', 'batch': '8', 'seed': '42', 'confidence': '95',
            'width': '', 'common': False, 'directory': ''}
    if metric == 'probability':
        form.update(low=low, high=high)
    condition = _moment_requirement(family, metric)
    impossible = family == 'cauchy' and metric != 'probability'
    return (data, expected, condition, form, impossible)


def campaign_examples():
    metrics = {'mean': ('media', 'Media'), 'variance': ('varianza', 'Varianza'),
               'probability': ('evento', 'Probabilidad de un evento')}
    for family, model in FAMILIES.items():
        for metric, (key, name) in metrics.items():
            data, expected, condition, form, impossible = _case(family, metric)
            yield {'id': f'campana-{key}-{family.replace("_","-")}',
                   'title': f'{name} · {model.label}', 'tool': ['statistical_experiment','campaign'],
                   'category': 'Estadística y estimación',
                   'statement': f'Compará simulación y teoría en un modelo {model.label}.',
                   'objective': ('Comprobar qué ocurre cuando falta el momento poblacional requerido.' if impossible else
                                 'Comprobar el valor teórico de referencia y leer la dispersión de la estimación.'),
                   'data': data+' Semilla 42, 32 réplicas de 128 observaciones y confianza del 95 %.', 'form': form,
                   'procedure': 'Cargá el ejemplo, elegí una carpeta vacía y pulsá Simular.',
                   'expected': expected, 'conditions': condition or 'Las observaciones se simulan de forma independiente.',
                   'interpretation': ('La validación explica el límite del modelo. La frecuencia de un intervalo sigue definida.' if impossible else
                                      'Compará el estimado acumulado con la referencia del informe. La diferencia entre ambos es un error de simulación que depende de los datos generados.')}


def campaign_guide_rows(rows):
    source = data_root() / 'operations' / 'distribution-models.json'
    catalog = json.loads(source.read_text(encoding='utf-8'))
    population = {guide['when']['distribution']: guide for guide in catalog['guides']
                  if guide['when'].get('method') == 'population'}
    for row in rows:
        if not row.get('campaign_families'):
            yield row
            continue
        metric = row['when']['metric']
        for family, model in FAMILIES.items():
            key = 'gaussian' if family == 'normal' else family
            model_notes = next(text for heading, text in population[key]['blocks']
                               if heading == 'Qué representa la variable')
            labels, details = _parameters(family, catalog['field_sets'][key])
            data, expected, model_limits, _, _ = _case(family, metric)
            if metric == 'probability':
                model_notes += (' Los extremos del evento incluyen su masa en este modelo discreto.' if model.discrete else
                                ' En este modelo continuo, un intervalo de ancho cero tiene probabilidad cero.')
            yield {**row, 'id': f"{row['id']}-{family.replace('_','-')}",
                   'title': f"{row['title']} · {model.label}",
                   'when': {**row['when'], 'family': family},
                   'fields': {**row.get('fields', {}), **details},
                   'field_labels': {**row.get('field_labels', {}), **labels},
                   'field_groups': {'Distribución elegida': ['family', *labels], **row['field_groups']},
                   'blocks': [['Modelo de las muestras', model_notes], *row['blocks']],
                   'example': data+' '+expected,
                   'limits': ' '.join(part for part in (row['limits'], model_limits) if part)}


def _parameters(family, authored):
    fields, labels = {}, {}
    for name, _, _ in FAMILIES[family].parameters:
        key = next((key for key in (f'{family}.{name}', name) if key in authored['fields']), name)
        if family == 'uniform':
            label, text = {
                'low': ('Límite inferior', 'Borde inferior a del intervalo de la distribución.'),
                'high': ('Límite superior', 'Borde superior b de la distribución. Debe cumplir b > a.'),
            }[name]
        else:
            if family == 'bernoulli':
                key = 'probability'
            label, text = authored['field_labels'][key], authored['fields'][key]
            if family == 'bernoulli':
                label = 'Probabilidad de éxito'
            if family == 'normal' and name == 'mean':
                label = 'Media de la distribución'
        fields[f'distribution_{name}'] = text
        labels[f'distribution_{name}'] = label
    return labels, fields


def _moment_requirement(family, metric):
    if metric == 'probability':
        return ''
    order = 2 if metric == 'mean' else 4
    if family == 'student_t':
        return f'Para este estudio, ingresá grados de libertad superiores a {order}.'
    if family == 'f':
        return f'Para este estudio, los grados de libertad del denominador deben superar {2*order}.'
    if family == 'cauchy':
        return 'Cauchy carece del momento requerido. Para esta distribución podés simular la frecuencia de un evento.'
    return ''
