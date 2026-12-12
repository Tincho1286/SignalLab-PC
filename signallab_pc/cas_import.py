"""Build exact CAS objects from mathematical result payloads in the isolated worker."""
import re,unicodedata,copy
import sympy as sp
from .cas_engine import Calculator,empty_state,restore,encode,present_result
from .cas_result_status import classify
from .signal_notation import source as signal_source


NONFINITE={'NaN':sp.nan,'+infinity':sp.oo,'-infinity':-sp.oo}


def _number(value):
    if isinstance(value,dict) and set(value)=={'nonfinite'}:
        try:return NONFINITE[value['nonfinite']]
        except KeyError as exc:raise ValueError('Marcador numérico desconocido en el resultado guardado.') from exc
    return sp.Integer(value) if isinstance(value,(int,bool)) else sp.Float(value,17)


def _complex(pair):return _number(pair[0])+sp.I*_number(pair[1])


def _expression(text):
    if re.search(r'\b(?:CRootOf|RootOf|RootSum)\s*\(',text):raise ValueError('Este resultado antiguo no conserva la raíz algebraica para CAS. Recalculalo con esta versión para exportarlo exactamente.')
    calculator=Calculator(empty_state())
    calculator.locals={'n':sp.Symbol('n',integer=True),'k':sp.Symbol('k',integer=True),'t':sp.Symbol('t',real=True),'w':sp.Symbol('w',real=True),'tau':sp.Symbol('tau',real=True)}
    value=calculator.parse(text)
    if calculator.undefined:raise ValueError('La expresión contiene funciones sin definición: '+', '.join(sorted(calculator.undefined)))
    return value,sp.And(*calculator.domain_restrictions)


def _symbol(name):
    name=''.join(c for c in unicodedata.normalize('NFKD',str(name)) if not unicodedata.combining(c))
    name=re.sub('[^A-Za-z0-9_]','_',name)
    return sp.Symbol(name if re.match('[A-Za-z]',name) else 'dato_'+name)


def _value(data,notices):
    kind=data['kind']
    if kind=='encoded':notices.extend(data.get('conditions',[]));return restore(data['encoded'])
    if kind=='expression':
        notices.extend(data.get('conditions',[]))
        if data.get('variable') in ('n','k'):notices.append('La expresión de origen usa un índice entero. Los supuestos y definiciones de la hoja CAS se aplicarán al operar con este resultado.')
        from .cas_domains import bare
        if data.get('encoded'):
            value,condition=restore(data['encoded']),sp.true
        else:
            if data.get('numeric_source'):
                notices.append('Se importó la expresión numérica disponible; sus decimales son aproximaciones, no coeficientes algebraicos exactos.')
            value,condition=_expression(data.get('numeric_source') or data['source'])
        if data.get('domain_condition'):
            condition=sp.And(condition,bare(restore(data['domain_condition'])))
        elif data.get('variable')=='w' and data.get('frequency_condition') not in (None,'True'):
            from .symbolic import parse
            condition=sp.And(condition,bare(parse(data['frequency_condition'])))
        if condition is not sp.true:
            data['domain_condition']=encode(condition)
            notices.append('Condición de validez de la fórmula: '+str(condition)+'.')
        return value
    if kind=='number':return _number(data['value'])
    if kind=='complex':return _complex(data['value'])
    if kind=='matrix':return sp.Matrix(data['rows'],data['cols'],[_complex(v) for v in data['values']])
    if kind=='system':
        from .system_algebra import polynomial
        digital=data['domain']=='digital';v=sp.Symbol('z' if digital else 's')
        notices.append('Transferencia con los coeficientes numéricos almacenados; no se inventa una representación racional exacta de sus decimales.')
        if data.get('roc') is not None:notices.append('ROC registrada del sistema: '+str(data['roc'])+'. Forma parte de su interpretación; la expresión CAS sola no impone el soporte.')
        if data.get('period') is not None:notices.append('Período físico del sistema: T='+str(data['period'])+' s.')
        return (v**data.get('advance',0) if digital else 1)*polynomial(list(map(_complex,data['b'])),v)/polynomial(list(map(_complex,data['a'])),v)
    if kind=='samples':
        matrix=sp.Matrix([[_number(x),_complex(y)] for x,y in zip(data['axis'],data['values'])])
        notices.append('Matriz de datos almacenados: primera columna = eje ('+data['units']+'); segunda = valor complejo. Cada fila conserva una muestra. Ejemplo de acceso: rN[0,1].')
        if data.get('dirac'):
            notices.append('Los pesos Dirac se conservan aparte; no son alturas de las muestras.')
            return {_symbol('muestras'):matrix,_symbol('dirac'):sp.Matrix([[_number(t),_complex(w)] for t,w in data['dirac']])}
        return matrix
    if kind=='states':
        notices.append('Tupla de matrices en orden (A, B, C, D). Usá rN[0], rN[1], rN[2] y rN[3].'+(' T='+str(data['period'])+' s.' if data.get('period') is not None else ' Modelo continuo.'))
        return tuple(_value({'kind':'matrix',**matrix},notices) for matrix in data['matrices'])
    if kind=='measures':
        notices.extend(data.get('conditions',[]))
        notices.append('Cada medida tiene una clave. Por ejemplo, usá rN[energy] para obtener la energía.')
        return {_symbol(k):_number(v['approximation']) if 'approximation' in v else _expression(v['expression'])[0]
                for k,v in data['items'].items()}
    if kind=='mapping':
        result = {}
        for label,item in data['items'].items():
            key = _symbol(label)
            if key in result:
                raise ValueError(f'Los nombres de origen coinciden como {key} en CAS. Renombrá esos campos antes de importar.')
            result[key] = _value(item,notices)
        return result
    if kind=='list':return [_value(v,notices) for v in data['items']]
    raise ValueError('Este tipo de resultado no tiene una representación CAS disponible.')


def import_result(request):
    state=copy.deepcopy(request.get('state') or empty_state());cell=int(request['cell'])
    data=dict(request['payload'])
    notices=list(data.get('conditions',()))
    value=_value(data,notices);encoded=encode(value);restore(encoded)
    state['results'][str(cell)]=encoded;state['ans']=cell
    expression=sp.sstr(value) if isinstance(value,sp.Expr) else None
    from .cas_context import imported,remember
    context=imported(data,value,notices,encoded=encoded)
    status,qualifiers=classify(value,conditioned=bool(context.get('domain_condition') or context.get('system_context')),
                              approximate=bool(data.get('numeric_source') or data.get('numeric_origin')))
    if status=='approximate' or 'approximate' in qualifiers:context['numeric_origin']=True
    remember(state,cell,context)
    calculator=Calculator(state)
    from .cas_assumptions import descriptions
    plain,view,presentation_notices=present_result(value);notices.extend(presentation_notices)
    return {**context,'state':state,'encoded_value':encoded,'text':plain,'presentation':view,
            'result_status':status,'result_qualifiers':qualifiers,
            'expression':expression,'symbols':sorted(str(v) for v in value.free_symbols) if isinstance(value,(sp.Basic,sp.MatrixBase)) else [],
            'provenance':copy.deepcopy(request['payload'].get('provenance')),'notices':list(dict.fromkeys(notices)),'assumptions':descriptions(calculator.assumptions),'variables':[(k,str(v)) for k,v in calculator.variables.items()],
            'functions':[(name+'('+', '.join(params)+')',str(body)) for name,(params,body) in calculator.functions.items()]}
