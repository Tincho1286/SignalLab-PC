"""Validated conversion and provenance between CAS and the numerical engines."""

from collections import OrderedDict
from dataclasses import asdict, dataclass, replace
import json
import math
from threading import Lock

import numpy as np
import sympy as sp

from .cas_domains import bare
from .cas_engine import restore
from .cas_result_status import UNAVAILABLE_FOR_REUSE
from .execution import ExecutionContext
from .expression_dialects import to_numeric
from .matrix_document import decode_pairs,encode_pairs
from .numeric_formula import MAX_FORMULA_LENGTH, compile_numeric_formula


_SCALAR_OPERATIONS={'differentiate','integrate','root'}
_MAX_SCALAR_SOURCE=16*MAX_FORMULA_LENGTH
_MAX_MATRIX_SOURCE=2*1024**2

# Cache only small, successful wire conversions. Project records, proofs and
# numerical executions are always read or computed anew. Store immutable bytes
# so that callers cannot mutate another worksheet's intervals or metadata.
_CONVERSION_LIMIT = 32
_PAIR_BYTES = 64 * 1024
_conversions = OrderedDict()
_conversion_lock = Lock()


def cas_answer(project,key):
    value=project.get(key)
    answer=value.get('cas_answer') if isinstance(value,dict) else None
    if not isinstance(answer,dict):
        raise ValueError('Elegí un resultado guardado del CAS.')
    return answer


def _read(answer,*,limit):
    source=answer.get('encoded_value')
    status=answer.get('result_status','unknown')
    if status=='asymptotic' or isinstance(source,str) and 'Order(' in source:
        raise ValueError('El desarrollo conserva un término de orden. Elegí explícitamente el polinomio truncado para calcular una aproximación.')
    if not isinstance(status,str) or status in UNAVAILABLE_FOR_REUSE or not isinstance(source,str) or not source or len(source)>limit:
        raise ValueError('El destino requiere un resultado definido y dentro del tamaño admitido.')
    value=restore(source)
    condition=answer.get('domain_condition')
    if condition:
        if not isinstance(condition,str) or len(condition)>limit:
            raise ValueError('La condición de validez del CAS supera el tamaño admitido.')
        condition=restore(condition)
    elif (frequency:=answer.get('frequency_condition')) not in (None,'True'):
        from .symbolic import parse
        if not isinstance(frequency,str) or len(frequency)>limit:
            raise ValueError('La condición de frecuencia del CAS supera el tamaño admitido.')
        condition=parse(frequency)
    else:
        condition=sp.true
    if not isinstance(condition,sp.logic.boolalg.Boolean):
        raise ValueError('La condición de validez del CAS es inválida.')
    return value,bare(condition)


def _bounds(domain):
    if domain is sp.S.Reals:
        return ((-math.inf,math.inf),)
    spans=domain.args if isinstance(domain,sp.Union) else (domain,)
    if len(spans)>8 or not all(isinstance(span,sp.Interval) for span in spans):
        raise ValueError('El método numérico requiere intervalos reales que pueda comprobar.')

    def bound(endpoint,opened,lower):
        if endpoint in (sp.oo,-sp.oo):
            return float(endpoint)
        value=float(endpoint)
        if not math.isfinite(value):
            raise ValueError('El límite del dominio excede el rango numérico.')
        exact=sp.Rational(*value.as_integer_ratio())
        if isinstance(endpoint,sp.Float):
            endpoint=sp.Rational(endpoint)
        relation=(exact>endpoint if opened else exact>=endpoint) if lower else (
            exact<endpoint if opened else exact<=endpoint)
        if relation is sp.false:
            value=math.nextafter(value,math.inf if lower else -math.inf)
        elif relation is not sp.true:
            raise ValueError('No se pudo verificar un extremo del dominio real.')
        if not math.isfinite(value):
            raise ValueError('El dominio excede el rango numérico.')
        return value

    intervals=tuple((bound(span.start,span.left_open,True),bound(span.end,span.right_open,False))
                    for span in spans)
    if any(low>=high for low,high in intervals):
        raise ValueError('El dominio carece de un intervalo utilizable en doble precisión.')
    return intervals


def _nonzero_factors(value, symbol):
    """Reduce finite, nonzero conditions without expanding powers or losing poles."""
    if value.is_Mul:
        return value.args
    if value.func is sp.Abs:
        return value.args
    if value.is_Pow and isinstance(value.exp, sp.Rational) and value.exp != 0:
        # Negative powers exclude the base's zeros as poles, positive ones as zeros.
        return (value.base,)
    if value.func in (sp.sinh, sp.cosh):
        # Only for real rational arguments. For instance cosh(i*x) has real zeros.
        from .cas_algebra import _degree_bound
        numerator, denominator = value.args[0].as_numer_denom()
        real = sp.Dummy(real=True)
        for part in (numerator, denominator):
            try:
                if _degree_bound(part, symbol) > 8:
                    return None
            except ValueError:
                return None
            if part.xreplace({symbol:real}).is_real is not True:
                return None
        return (denominator, numerator) if value.func is sp.sinh else (denominator,)
    return None


def _domain(condition, symbol):
    def permitted(term):
        if term is sp.true:
            return sp.S.Reals
        if term is sp.false:
            return sp.S.EmptySet
        if term.func is sp.And:
            return sp.Intersection(*(permitted(part) for part in term.args))
        if term.func is sp.Or:
            return sp.Union(*(permitted(part) for part in term.args))
        if isinstance(term,sp.Contains) and term.args[0]==symbol:
            return term.args[1]
        if isinstance(term,sp.Unequality) and (term.rhs==0 or term.lhs==0):
            factors=_nonzero_factors(term.lhs if term.rhs==0 else term.rhs,symbol)
            if factors is not None:
                return sp.Intersection(*(permitted(sp.Ne(part,0)) for part in factors))
        if isinstance(term,sp.core.relational.Relational) and (
                term.lhs==symbol and not term.rhs.free_symbols or term.rhs==symbol and not term.lhs.free_symbols):
            return term.as_set()
        if isinstance(term,(sp.Equality,sp.Unequality)) and term.free_symbols=={symbol}:
            # A nonzero quotient excludes zeros of both numerator and
            # denominator. Keep poles even if a later reduction cancels them.
            from .cas_algebra import _degree_bound
            numerator,denominator=(term.lhs-term.rhs).as_numer_denom()
            try:
                degree=max(_degree_bound(p,symbol) for p in (numerator,denominator))
            except ValueError:
                degree=None
            if degree is not None and degree<=8:
                zeros=sp.solveset(numerator,symbol,domain=sp.S.Reals)
                poles=sp.solveset(denominator,symbol,domain=sp.S.Reals)
                if all(s is sp.S.Reals or s is sp.EmptySet or isinstance(s,sp.FiniteSet)
                       for s in (zeros,poles)):
                    if isinstance(term,sp.Equality):
                        return zeros-poles
                    return sp.S.Reals-sp.Union(zeros,poles)
        raise ValueError('La condición del CAS debe reducirse a intervalos reales de la variable antes de enviarla.')

    return _bounds(sp.S.Reals.intersect(permitted(condition)))


def _metadata(answer):
    return {'source_status':answer.get('result_status','unknown'),
            'source_qualifiers':list(answer.get('result_qualifiers',())),
            'conditions':list(answer.get('notices',())),'assumptions':[list(row) for row in answer.get('assumptions',())]}


@dataclass(frozen=True, slots=True)
class ScalarInput:
    expression: str
    original: str
    variable: str
    units: str
    intervals: tuple
    metadata: dict
    equation: bool

    def guarded(self, interval=None):
        spans=self.intervals if interval is None else (interval,)
        if spans==((-math.inf,math.inf),):
            return self.expression
        pieces=[]
        for low,high in spans:
            clauses=[]
            if math.isfinite(low):
                clauses.append(f'x >= {low!r}')
            if math.isfinite(high):
                clauses.append(f'x <= {high!r}')
            pieces.append('(' + ' and '.join(clauses) + ')')
        return f'Piecewise(({self.expression}, {" or ".join(pieces)}))'


def _scalar_input(answer,*,allow_equation=False):
    value,condition=_read(answer,limit=_MAX_SCALAR_SOURCE)
    equation=isinstance(value,sp.Equality)
    original=sp.sstr(value)
    if equation:
        if not allow_equation:
            raise ValueError('Usá la búsqueda de raíces para enviar esta ecuación como residuo.')
        value=value.lhs-value.rhs
    if not isinstance(value,sp.Expr) or value.has(sp.Sum,sp.Integral,sp.Derivative,sp.DiracDelta,sp.nan,sp.zoo,sp.oo,-sp.oo):
        raise ValueError('Ingresá una expresión escalar evaluada y finita.')
    symbols=value.free_symbols | condition.free_symbols
    names={item.name for item in symbols}
    coordinate=answer.get('coordinate_variable')
    variable=next(iter(names)) if len(names)==1 else coordinate or 'x'
    if answer.get('system_context') or len(names)>1 or coordinate not in (None,'',variable) or variable in ('s','z','n','k') or any(
            item.is_integer is True or item.is_real is False for item in symbols):
        raise ValueError('Este destino admite una sola coordenada real continua.')
    units=answer.get('frequency_units','') if variable=='w' else 's' if variable in ('t','tau') else ''
    if units not in ('','s','rad/s','rad/muestra'):
        raise ValueError('La expresión tiene unidades incompatibles para el cálculo numérico.')
    intervals=_domain(condition,sp.Symbol(variable))
    translated=to_numeric(sp.sstr(value.xreplace({item:sp.Symbol('x') for item in value.free_symbols})),
                          keep_piecewise=True)
    metadata=_metadata(answer)
    metadata['domain_condition']=sp.sstr(condition)
    source=ScalarInput(translated,original,variable,units,intervals,metadata,equation)
    compile_numeric_formula(source.guarded(),('x',))
    return source


def _matrix_input(answer, *, context=None):
    from .numerical_linear import MAX_DIMENSION
    ctx=context or ExecutionContext()
    value,condition=_read(answer,limit=_MAX_MATRIX_SOURCE)
    if (not isinstance(value,sp.MatrixBase) or not 1<=value.rows<=MAX_DIMENSION
            or not 1<=value.cols<=MAX_DIMENSION or value.free_symbols or condition is not sp.true):
        raise ValueError('Elegí una matriz de constantes sin condiciones pendientes.')
    with ctx.reserve(4096+80*value.rows*value.cols):
        result=np.empty(value.shape,dtype=np.complex128)
        for index,item in enumerate(value):
            ctx.checkpoint()
            if item.is_number is not True or item.is_finite is not True:
                raise ValueError('Cada entrada de matriz debe ser un número finito.')
            parts=[]
            for part in item.as_real_imag():
                try:
                    numeric=float(part)
                except (OverflowError,TypeError) as error:
                    raise ValueError('Un coeficiente de la matriz está fuera del rango numérico.') from error
                if not math.isfinite(numeric) or numeric==0 and part.is_zero is False:
                    raise ValueError('Un coeficiente de la matriz está fuera del rango numérico.')
                parts.append(numeric)
            result.flat[index]=complex(*parts)
    return result


def convert_worker_input(request):
    ctx=ExecutionContext(max_work_bytes=request.get('max_work_bytes'))
    if request.get('kind')=='matrix':
        return {'matrix':encode_pairs(_matrix_input(request['answer'],context=ctx))}
    result=asdict(_scalar_input(request['answer'],allow_equation=request.get('allow_equation') is True))
    result['intervals']=[[bound if math.isfinite(bound) else None for bound in pair] for pair in result['intervals']]
    return result


def _convert(answer,kind,context,**settings):
    from .symbolic_process import run_request

    ctx=context or ExecutionContext()
    limit=_MAX_MATRIX_SOURCE if kind=='matrix' else _MAX_SCALAR_SOURCE
    if any(isinstance(value,str) and len(value)>limit for value in (
            answer.get('encoded_value'),answer.get('domain_condition'),answer.get('frequency_condition'))):
        raise ValueError('El resultado del CAS supera el tamaño admitido para este destino.')
    fields=('encoded_value','domain_condition','frequency_condition','result_status','result_qualifiers',
            'notices','assumptions','coordinate_variable','frequency_units','system_context')
    relevant={name:answer[name] for name in fields if name in answer}
    request={'operation':'cas_numeric_input','kind':kind,'answer':relevant,'max_work_bytes':ctx.max_work_bytes,**settings}
    ctx.checkpoint()
    encoded=relevant.get('encoded_value')
    if not isinstance(encoded,str) or len(encoded)>_PAIR_BYTES:
        return run_request(request,check=ctx.checkpoint)
    key=json.dumps(request,separators=(',',':')).encode('ascii')
    if len(key)>_PAIR_BYTES:
        return run_request(request,check=ctx.checkpoint)
    with _conversion_lock:
        cached=_conversions.get(key)
        if cached is not None:
            _conversions.move_to_end(key)
    if cached is not None:
        result=json.loads(cached)
        ctx.checkpoint()
        return result
    result=run_request(json.loads(key),check=ctx.checkpoint)
    ctx.checkpoint()
    if 'calculation_notes' not in result and len(result.get('matrix',()))<=256:
        payload=json.dumps(result,separators=(',',':')).encode('ascii')
        if len(key)+len(payload)<=_PAIR_BYTES:
            with _conversion_lock:
                _conversions[key]=payload
                _conversions.move_to_end(key)
                if len(_conversions)>_CONVERSION_LIMIT:
                    _conversions.popitem(last=False)
    return result


def scalar_input(answer,*,allow_equation=False,context=None):
    converted=_convert(answer,'scalar',context,allow_equation=allow_equation)
    converted['intervals']=tuple(
        (-math.inf if low is None else low,math.inf if high is None else high)
        for low,high in converted['intervals'])
    return ScalarInput(**converted)


def matrix_input(answer,*,context=None):
    from .numerical_linear import MAX_DIMENSION
    return decode_pairs(_convert(answer,'matrix',context)['matrix'],MAX_DIMENSION)


def _with_context(execution, sources, context):
    from .operation_provenance import encoded_digest
    scalar=sources.get('expression')
    if scalar:
        variable=scalar['variable']
        unit=' ('+scalar['units']+')' if scalar['units'] else ''
        summary=f"Variable del CAS · {variable}{unit}, representada por x.\n\nCondición · {scalar['domain_condition']}"
    else:
        summary='Matrices del CAS convertidas a complex128 · '+', '.join(key.upper() for key in sources)
    document={**execution.document,'cas_inputs':sources,'report':execution.document['report']+'\n\n'+summary}
    return replace(execution,document=document,digest=encoded_digest('calculation',document,context.checkpoint))


def run_cas_matrix(project, request, sources, *, context=None):
    from .matrix_application import MatrixRequest,run_matrix
    ctx=context or ExecutionContext()
    inputs={}
    arrays={}
    proof=[]
    for slot,key in sources.items():
        if slot not in ('a','b'):
            raise ValueError('La fuente CAS debe asignarse a la matriz A o B.')
        answer=cas_answer(project,key)
        array=matrix_input(answer,context=ctx)
        arrays[slot]=array
        inputs[slot]={**_metadata(answer),'conversion':'complex128','shape':list(array.shape)}
        proof.append((key,project.record_digest(key,ctx.checkpoint)))
    if isinstance(request,MatrixRequest):
        current={'a':request.matrix,'b':request.rhs}
        if any(not np.array_equal(current[slot],array) for slot,array in arrays.items()):
            raise ValueError('La matriz actual difiere del resultado CAS que figura como procedencia.')
    else:
        request=MatrixRequest(request['operation'],arrays['a'],arrays.get('b'),request.get('rcond'))
    execution=run_matrix(request,context=ctx)
    return _with_context(execution,inputs,ctx),proof


def run_cas_scalar(project, key, request, *, context=None):
    from .numerical_application import NumericalRequest,_bound,run_numerical
    ctx=context or ExecutionContext()
    operation=request.operation if isinstance(request,NumericalRequest) else request['operation']
    if operation not in _SCALAR_OPERATIONS:
        raise ValueError('El resultado admite derivación, integración o búsqueda escalar de raíces.')
    source=scalar_input(cas_answer(project,key),allow_equation=operation=='root',context=ctx)
    if not isinstance(request,NumericalRequest):
        request=NumericalRequest.from_document({**request,'expressions':[source.expression]})
    if request.expressions!=(source.expression,):
        raise ValueError('La fórmula actual difiere del resultado CAS que figura como procedencia.')
    settings=dict(request.settings)
    if request.operation=='integrate':
        bounds=settings.get('bounds',())
        if not isinstance(bounds,tuple) or len(bounds)!=1 or not isinstance(bounds[0],tuple) or len(bounds[0])!=2:
            raise ValueError('La integración desde el CAS requiere un par de límites para su coordenada.')
        coordinates=tuple(map(_bound,bounds[0]))
    elif request.operation=='differentiate':
        coordinates=settings.get('point',())
        if not isinstance(coordinates,tuple) or len(coordinates)!=1:
            raise ValueError('La derivación desde el CAS requiere un punto para su única coordenada.')
    else:
        coordinates=settings.get('interval') or settings.get('initial',())
        if type(coordinates) in (int,float):
            coordinates=(coordinates,)
    if not isinstance(coordinates,tuple) or not all(type(value) in (int,float) for value in coordinates):
        raise ValueError('Ingresá coordenadas reales para evaluar la expresión CAS.')
    span=next(((low,high) for low,high in source.intervals
               if coordinates and all(low<=value<=high for value in coordinates)),None)
    if span is None:
        raise ValueError('Los puntos o límites deben quedar en un mismo intervalo válido de la expresión CAS.')
    guarded=replace(request,expressions=(source.guarded(span),))
    proof=[(key,project.record_digest(key,ctx.checkpoint))]
    inputs={'expression':{**source.metadata,'original':source.original,'variable':source.variable,'units':source.units,
                          'converted_to':'x','intervals':[[bound if math.isfinite(bound) else None for bound in pair]
                                                         for pair in source.intervals],
                          'selected_interval':[bound if math.isfinite(bound) else None for bound in span]}}
    return _with_context(run_numerical(guarded,context=ctx),inputs,ctx),proof
