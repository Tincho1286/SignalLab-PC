"""Single library catalog; educational data are independent of Qt rendering."""
from pathlib import Path
import json,re,unicodedata
from functools import lru_cache

CATEGORIES=('Fundamentos de señales','Señales continuas y discretas','Operaciones y transformaciones de señales','Sistemas LTI','Convolución y correlación','Series y transformadas de Fourier','Transformadas de Laplace y Z','Muestreo y reconstrucción','Análisis de sistemas','Diseño de filtros FIR e IIR','Ecuaciones diferenciales y en diferencias','Procesamiento digital de señales','Señales aleatorias','Herramientas matemáticas complementarias','RF y microondas','Comunicaciones digitales','Estadística y estimación','Ingeniería experimental','Flujos')

from .library_content import data_root


def example_records():
    document=json.loads((data_root()/'examples.json').read_text(encoding='utf-8'))
    if document.get('version')!=1:raise ValueError('Versión de ejemplos no compatible.')
    examples=document['examples'];seen=set()
    from .workspaces import ROUTES
    for value in examples:
        for field in ('id','title','category','tool','statement','objective','request','procedure','expected','conditions','interpretation','variable'):
            if not value.get(field):raise ValueError('Falta '+field+' en el ejemplo.')
        if value['id'] in seen or not re.fullmatch('[a-z0-9-]+',value['id']):raise ValueError('Identificador de ejemplo inválido o repetido.')
        seen.add(value['id'])
        if value['category'] not in CATEGORIES or tuple(value['tool']) not in ROUTES:raise ValueError('Destino de ejemplo no disponible.')
    return examples


@lru_cache(maxsize=1)
def guided_example_records():
    from .campaign_guides import campaign_examples
    from .workspaces import ROUTES

    document = json.loads((data_root()/'guided-examples.json').read_text(encoding='utf-8'))
    if document.get('version') != 1:
        raise ValueError('Versión de ejemplos de formulario no compatible.')
    seen = {example['id'] for example in example_records()}
    examples = (*document['examples'], *campaign_examples())
    for example in examples:
        names = ('id', 'title', 'category', 'statement', 'objective', 'data', 'procedure',
                 'expected', 'conditions', 'interpretation')
        if (any(not isinstance(example.get(name), str) or not example[name].strip() for name in names)
                or not isinstance(example.get('form'), dict) or not example['form']
                or tuple(example['tool']) not in ROUTES or example['category'] not in CATEGORIES
                or not re.fullmatch('[a-z0-9-]+', example['id']) or example['id'] in seen):
            raise ValueError('Ejemplo de formulario inválido o duplicado.')
        seen.add(example['id'])
    return examples


def example_operation(example, operations):
    """Link a complete example to the same variant as its form."""
    requested = example.get('guide',example['id'])
    for operation in operations:
        if operation.key == requested:
            return operation.key
    if 'guide' in example:
        raise ValueError(f'El ejemplo {example["id"]} apunta a una guía que no existe en su herramienta.')

    settings = example.get('form',{})
    compatible = [operation for operation in operations
                  if all(name not in settings or settings[name] == value
                         for name,value in operation.when.items())]
    if not compatible:
        return None
    specificity = max(len(operation.when) for operation in compatible)
    most_specific = [operation for operation in compatible if len(operation.when) == specificity]
    if len(most_specific) == 1 and most_specific[0].when.keys() <= settings.keys():
        return most_specific[0].key
    return None


def category(section):
    route=section.get('route');kind=route[1] if route else '';task=route[2] if route else None
    if route is None and not section.get('reference'):
        from .library_titles import CONCEPT_CATEGORIES
        # Concepts have an authored subject, not a category guessed from a word
        # in their title. New concepts must explicitly choose their subject.
        return CATEGORIES[CONCEPT_CATEGORIES[section['title']]]
    if kind=='expression_measures':return CATEGORIES[1]
    if kind=='course_tools':
        if task in ('fir','iir','analog','convert','phase','gain'):return CATEGORIES[9]
        if task in ('bandpass_sampling','mapping'):return CATEGORIES[7]
        return CATEGORIES[5]
    if kind=='dsp_extensions':return CATEGORIES[4] if task=='blocks' else CATEGORIES[5]
    if kind=='rf':return CATEGORIES[5] if task=='spectral' else 'RF y microondas'
    if kind in ('sdr_capture','instrument_scope','experimental_generate','experimental_wavelet'):return 'Ingeniería experimental'
    if kind=='communications':return CATEGORIES[15]
    if kind in ('estimation','statistical_experiment'):return CATEGORIES[16]
    if kind=='difference_equation' or kind=='symbolic' and task==4:return CATEGORIES[10]
    if kind in ('transform_lab','transform_numeric','symbolic'):return CATEGORIES[6]
    if kind in ('random','random_correlation','random_model'):return CATEGORIES[12]
    if kind in ('sampling','rational_resampling','converter'):return CATEGORIES[7]
    if kind in ('system_analysis','state_space'):return CATEGORIES[8]
    if kind in ('frequency_filter','fir_window') or kind=='systems' and task in (0,1,2,6,7):return CATEGORIES[9]
    if 'correlation' in kind or 'convolution' in kind or kind=='basic' and task in ('convolve','correlate','circular','continuous_convolve','continuous_convolution','continuous_correlation'):return CATEGORIES[4]
    if kind in ('fourier','fourier_symbolic','dtft_symbolic','inverse_dtft') or kind=='basic' and task in ('dft','idft'):return CATEGORIES[5]
    if kind=='dsp_extensions' or kind=='course_tools':return CATEGORIES[11]
    if kind in ('systems','interconnection'):return CATEGORIES[3]
    if kind in ('signal_product','time_transform'):return CATEGORIES[2]
    if kind in ('signal_editor','window_signal','basic'):return CATEGORIES[1]
    if section.get('reference') or kind=='cas' or kind.startswith('numerical_'):return CATEGORIES[13]
    title=section['title'].casefold()
    for word,index in [('aleator',12),('muestre',7),('alias',7),('fourier',5),('laplace',6),('convergencia',6),('lti',3),('filtro',9),('convol',4),('correl',4),('estado',8)]:
        if word in title:return CATEGORIES[index]
    return CATEGORIES[0]



def data_description(request):
    lines=['Expresión: '+request['expression']]
    if 'coefficients' in request:lines.append('Coeficientes a₀, a₁, …: '+', '.join(request['coefficients']))
    if 'initial' in request:lines.append(('Valores anteriores y[n₀−1], y[n₀−2], …: ' if request['operation']=='difference_equation' else 'Datos iniciales y(0−), y′(0−), …: ')+', '.join(request['initial']))
    if 'start' in request:lines.append('Índice inicial n₀: '+str(request['start']))
    if 'count' in request:lines.append('Muestras del gráfico: '+str(request['count']))
    if 'roc' in request:lines.append('ROC: interior a los polos.' if request['roc']=='left' else 'ROC: exterior a los polos.')
    if 'laplace_roc' in request:lines.append('Interpretación bilateral; ROC a la izquierda de los polos.')
    if request.get('domain')=='digital':lines.append('Variable z; interpretación y ROC indicadas en el enunciado.')
    return '\n'.join(lines)


def sections():
    from .cas_reference import cas_sections
    from .function_reference import function_sections
    from .learning_content import concept_sections
    from .help_content import sections as tools
    from .desktop_help import ARTICLE_ID,FIGURES_ID,sections as desktop
    from .workspaces import ROUTES
    from .operation_guides import operation_guides
    guides = operation_guides()
    values=desktop()+cas_sections()+function_sections()+concept_sections()+tools()
    tool_sections = {}
    for section in values:
        route=section.get('route')
        section.setdefault('article_id','tool:'+str(route[1])+':'+str(route[2]) if route else 'reference:'+section['title'])
        section['category']=category(section)
        section['content_kind']='reference' if section.get('reference') else 'tool' if route else 'concept'
        if section['content_kind']=='tool':
            section.setdefault('related',[]).extend([(ARTICLE_ID,'Interfaz de trabajo'),(FIGURES_ID,'Gráficos y cursores')])
            section['operations'] = guides.get(tuple(route[1:3]), ())
            tool_sections[route] = section
            if not section.get('references'):
                section['references'] = tuple(dict.fromkeys(reference for guide in section['operations']
                                                             for reference in guide.references))
    for example in (*example_records(), *guided_example_records()):
        route=ROUTES[tuple(example['tool'])]
        guided = 'form' in example
        inputs = example['data'] if guided else data_description(example['request'])
        procedure = 'Procedimiento' if guided else 'Procedimiento verificado'
        result = 'Resultado esperado' if guided else 'Relación matemática'
        values.append(dict(title='Ejemplo: '+example['title'],article_id='example:'+example['id'],category=example['category'],route=route,content_kind='example',example=example,blocks=[('Enunciado',example['statement']),('Objetivo',example['objective']),('Datos',inputs),(procedure,example['procedure']),(result,example['expected']),('Condiciones',example['conditions']),('Interpretación',example['interpretation'])]))
        if section := tool_sections.get(route):
            identifier = example['id']
            section.setdefault('examples',[]).append((identifier,example['title']))
            guide_key = example_operation(example,section['operations'])
            if guide_key:
                section.setdefault('examples_by_operation',{}).setdefault(guide_key,[]).append(identifier)
    from .workflow_examples import sections as studies
    values.extend(studies())
    from .workflow_help import sections as workflow_guides
    values.extend(workflow_guides())
    for section in values:
        section['purpose']=section.get('purpose') or section['blocks'][0][1]
        section['usage']=section.get('usage') or (section['blocks'][1][1] if len(section['blocks'])>1 else section['purpose'])
    from .library_titles import apply
    apply(values)
    from .library_content import read_data
    tools_by_key={tuple(value['route'][1:3]):value for value in values if value.get('route') and value.get('content_kind')=='tool'}
    seen=set()
    for relation in read_data('relations.json','relations'):
        source=tuple(relation['key']);targets=list(map(tuple,relation['targets']))
        if source in seen or source not in tools_by_key or len(targets)!=len(set(targets)) or any(target not in tools_by_key for target in targets):raise ValueError('Referencia cruzada inválida o duplicada en la biblioteca.')
        seen.add(source);tools_by_key[source].setdefault('related',[]).extend((tools_by_key[target]['article_id'],tools_by_key[target]['title']) for target in targets)
    for reference in (page for page in values if page.get('tools')):
        targets = [tuple(key) for key in reference['tools']]
        if len(targets) != len(set(targets)) or any(key not in tools_by_key for key in targets):
            raise ValueError('La referencia de funciones enlaza a una herramienta desconocida o repetida.')
        for key in targets:
            tool = tools_by_key[key]
            reference.setdefault('related', []).append((tool['article_id'],tool['title']))
            tool.setdefault('related', []).append((reference['article_id'],reference['title']))
    order={'concept':0,'tool':1,'example':2,'reference':3}
    values.sort(key=lambda value:(CATEGORIES.index(value['category']),order[value['content_kind']],value['title']))
    return values
