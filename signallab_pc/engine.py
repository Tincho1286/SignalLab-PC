"""Motor matemático mínimo de la primera entrega; no ejecuta texto Python."""

import ast
import operator

import numpy as np

from .model import Signal
from .resources import ensure_working_set
from .chebyshev_basis import numeric_term


_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: np.divide, ast.Pow: lambda a, b: np.power(np.asarray(a, dtype=np.complex128), b), ast.Mod: lambda a,b:np.remainder(_real_argument(a),_real_argument(b)), ast.BitAnd:np.logical_and, ast.BitOr:np.logical_or}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Not:np.logical_not, ast.Invert:np.logical_not}


def _numeric_indicator(value):
    # Comparisons and rectangular signals can be masks or 0/1 amplitudes.
    # NumPy's boolean addition is logical OR, and subtraction is undefined.
    if isinstance(value, (bool, np.bool_)):
        return int(value)
    if isinstance(value, np.ndarray) and value.dtype == np.bool_:
        return value.astype(np.float64)
    return value


def _real_argument(value):
    value=np.asarray(value)
    if np.iscomplexobj(value):
        if np.any(value.imag!=0):raise ExpressionError('Esta operación requiere argumentos reales.')
        value=value.real
    return value


def _inverse_trig(value,kind):
    # On the real branch cuts, use the same principal values as the CAS.
    value=np.asarray(value,dtype=complex)
    result=(np.arcsin if kind=='asin' else np.arccos)(value)
    return np.where((value.imag==0)&(value.real>1),np.conj(result),result)


def _special_function(name, component=None):
    def evaluate(value):
        from scipy import special
        if component is None:
            return getattr(special,name)(value)
        return getattr(special,name)(np.asarray(value,dtype=np.complex128))[component]
    return evaluate


_FUNCS = {"sin": np.sin, "cos": np.cos, "tan": np.tan, "exp": np.exp,
          "sqrt": lambda v: np.sqrt(np.asarray(v, dtype=np.complex128)),
          "abs": np.abs, "log": lambda v: np.log(np.asarray(v, dtype=np.complex128)),
          "ln": lambda v: np.log(np.asarray(v, dtype=np.complex128)),
          "sinh": np.sinh, "cosh": np.cosh, "tanh": np.tanh, "sign": np.sign,
          "asin": lambda v:_inverse_trig(v,'asin'), "acos": lambda v:_inverse_trig(v,'acos'), "atan": np.arctan,
          "re": np.real, "im": np.imag, "conj": np.conjugate,
          "floor": lambda v:np.floor(_real_argument(v)), "ceiling": lambda v:np.ceil(_real_argument(v)), "ceil": lambda v:np.ceil(_real_argument(v)),
          "heaviside": lambda v, edge=.5: np.heaviside(_real_argument(v), _real_argument(edge)),
          "step": lambda v: _real_argument(v) >= 0,
          "impulse": lambda v: np.asarray(v) == 0,
          "dirac": lambda v: np.asarray(v) == 0,
          "diracdelta": lambda v: np.asarray(v) == 0,
          "erf": _special_function('erf'), "erfc": _special_function('erfc'),
          "erfi": _special_function('erfi'), "ei": _special_function('expi'),
          "gamma": _special_function('gamma'), "si": _special_function('sici',0), "ci": _special_function('sici',1),
          "fresnels": _special_function('fresnel',0), "fresnelc": _special_function('fresnel',1),
          "sinc": np.sinc, "chebyshevt":numeric_term}


from .hyperbolic import NUMERIC as _HYPERBOLIC
_FUNCS.update(_HYPERBOLIC)
_PERIODIC = {'repeat','repeatsamples','pulsetrain','impulsetrain'}


class ExpressionError(ValueError):
    pass


def evaluate_expression(expression: str, x: np.ndarray) -> np.ndarray:
    """Evalúa una expresión real/complexa con x, pi, e y funciones permitidas."""
    source = expression.strip().replace("^", "**")
    if not source:
        raise ExpressionError("Escribí una expresión, por ejemplo cos(pi*x/4).")
    try:
        from .math_source import normalize
        source=normalize(source)
        tree = ast.parse(source, mode="eval")
        node_count = sum(1 for _ in ast.walk(tree))
        coordinates = np.asarray(x, dtype=float)
        ensure_working_set(coordinates.size, live_arrays=max(4, node_count + 3))
        axis_names={'x','t','n','k','w'}
        constant=not any(isinstance(node,ast.Name) and node.id.lower() in axis_names or isinstance(node,(ast.IfExp,ast.Compare,ast.BoolOp)) or isinstance(node,ast.Constant) and isinstance(node.value,bool) or isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id.lower() in ('where','step','impulse','dirac','diracdelta','heaviside','kroneckerdelta') for node in ast.walk(tree))
        raw_coordinates=np.asarray(x)
        if not constant and raw_coordinates.size and np.issubdtype(raw_coordinates.dtype,np.integer) and max(abs(int(raw_coordinates.min())),abs(int(raw_coordinates.max())))>2**53:
            raise ExpressionError('La evaluación numérica de la fórmula requiere índices exactamente representables (|n| ≤ 2^53).')
        with np.errstate(all="ignore"):
            if constant:
                from .scalar_expression import constant_value
                result=constant_value(source)
            else:result = _visit(tree.body, coordinates)
        arr = np.asarray(result, dtype=np.complex128)
        if arr.ndim == 0:
            arr = np.full(np.asarray(x).shape, arr, dtype=np.complex128)
        if arr.shape != np.asarray(x).shape:
            arr = np.broadcast_to(arr, np.asarray(x).shape).astype(np.complex128)
        pole_syntax=any(isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Div,ast.Pow)) or isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id.lower() in ('tan','tanh','sech','csch','coth') for node in ast.walk(tree))
        if pole_syntax and not constant:
            from .singularities import numeric_expression,reject_finite_poles
            exact,variable=numeric_expression(source)
            arr=reject_finite_poles(exact,variable,coordinates,arr)
        if np.any(~np.isfinite(arr)):
            from .singularities import numeric_expression,repair_values
            from .calculation_notes import expression_source
            with expression_source(source):
                exact,variable=numeric_expression(source)
                arr=repair_values(exact,variable,coordinates,arr)
        return arr
    except ExpressionError:
        raise
    except Exception as exc:
        raise ExpressionError(f"No se pudo evaluar la expresión: {exc}") from exc


def _visit(node, x):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, complex)):
        return node.value
    if isinstance(node, ast.Name):
        key = node.id.lower()
        if key in {"x", "t", "n", "k", "w"}:
            return x
        if key == "pi":
            return np.pi
        if key == "e":
            return np.e
        if key == "i":
            return 1j
        raise ExpressionError(f"Nombre no permitido: {node.id}")
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        if isinstance(node.op,ast.Mult):
            factors=[]
            def flatten(value):
                if isinstance(value,ast.BinOp) and isinstance(value.op,ast.Mult):flatten(value.left);flatten(value.right)
                else:factors.append(value)
            flatten(node)
            gates=[value for value in factors if isinstance(value,ast.Call) and isinstance(value.func,ast.Name) and value.func.id.lower() in ('step','impulse','dirac','diracdelta','heaviside','kroneckerdelta','pulsetrain','impulsetrain')]
            if gates:
                # A supported signal is zero outside its support. Do not first
                # overflow an exponential there and then multiply infinity by 0.
                remaining=[value for value in factors if value not in gates]
                if remaining:
                    weight=np.ones(np.asarray(x).shape,dtype=np.complex128)
                    for gate in gates:weight*=_visit(gate,x)
                    active=weight!=0;answer=np.zeros(weight.shape,dtype=np.complex128)
                    if np.any(active):
                        product=np.ones(np.count_nonzero(active),dtype=np.complex128)
                        for value in remaining:product*=_visit(value,np.asarray(x)[active])
                        if np.any(~np.isfinite(product)):
                            ordinary='*'.join('('+ast.unparse(value)+')' for value in remaining)
                            product=evaluate_expression(ordinary,np.asarray(x)[active])
                        answer[active]=weight[active]*product
                    return answer
        left, right = _visit(node.left, x), _visit(node.right, x)
        if isinstance(node.op, (ast.BitAnd, ast.BitOr)):
            return _BIN[type(node.op)](left, right)
        return _BIN[type(node.op)](_numeric_indicator(left), _numeric_indicator(right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        operand = _visit(node.operand, x)
        if isinstance(node.op, (ast.UAdd, ast.USub)):
            operand = _numeric_indicator(operand)
        return _UNARY[type(node.op)](operand)
    if isinstance(node, ast.Compare):
        comparisons = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt,
                       ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne}
        left = _visit(node.left, x)
        result = np.ones(np.asarray(x).shape, dtype=bool)
        for operation, operand in zip(node.ops, node.comparators):
            if type(operation) not in comparisons: raise ExpressionError("Comparación no permitida.")
            right = _visit(operand, x)
            if not isinstance(operation,(ast.Eq,ast.NotEq)):
                first,second=_real_argument(left),_real_argument(right)
            else:first,second=left,right
            result &= comparisons[type(operation)](first, second)
            left = right
        return result
    if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
        result = np.full(np.asarray(x).shape, isinstance(node.op, ast.And), dtype=bool)
        for value in node.values:
            result = np.logical_and(result, _visit(value, x)) if isinstance(node.op, ast.And) else np.logical_or(result, _visit(value, x))
        return result
    if isinstance(node, ast.IfExp):
        return _piecewise(node.test, node.body, node.orelse, x)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
        name=node.func.id.lower()
        if name in _PERIODIC:return _periodic_call(name,node.args,x)
        if name=='mod' and len(node.args)==2:
            return _BIN[ast.Mod](*[_visit(arg,x) for arg in node.args])
        if name in ('min', 'max'):
            if not node.args:
                raise ExpressionError('Min y Max requieren al menos un argumento real.')
            combine = np.minimum if name == 'min' else np.maximum
            value = _real_argument(_visit(node.args[0], x))
            for argument in node.args[1:]:
                value = combine(value, _real_argument(_visit(argument, x)))
            return value
        if name == "where" and len(node.args) == 3:
            return _piecewise(*node.args, x)
        if node.func.id.lower()=='heaviside' and len(node.args)==2:
            return _FUNCS['heaviside'](*[_visit(arg,x) for arg in node.args])
        if node.func.id.lower() in ('dirac','diracdelta','impulse') and len(node.args)==2:
            order=np.asarray(_visit(node.args[1],x))
            if np.any(order!=0):raise ExpressionError('Las derivadas de Dirac no son muestras discretas. Usá diferencias de impulsos o el cálculo continuo algebraico.')
            return _FUNCS['impulse'](_visit(node.args[0],x))
        if node.func.id.lower()=='kroneckerdelta' and len(node.args)==2:
            return np.asarray(_visit(node.args[0],x))==np.asarray(_visit(node.args[1],x))
        fn = _FUNCS.get(node.func.id.lower())
        if fn is None or len(node.args) != 1:
            raise ExpressionError("Función no permitida; disponibles: " + ", ".join(_FUNCS))
        return fn(_numeric_indicator(_visit(node.args[0], x)))
    raise ExpressionError("La expresión contiene sintaxis no admitida.")


def _periodic_call(name, args, x):
    from .periodic_signals import period_value, sample_phase, start_value, width_value
    from .scalar_expression import exact_constant, numerical_value

    def exact(node):
        return exact_constant(ast.unparse(node))

    if name=='repeatsamples':
        if len(args) not in (3,4) or not isinstance(args[0],ast.Name) or args[0].id.lower() not in ('n','t') or not isinstance(args[2],ast.Tuple) or not args[2].elts:
            raise ExpressionError('Usá RepeatSamples(n, inicio, (valores,)) o RepeatSamples(t, inicio, (valores,), paso).')
        discrete=args[0].id.lower()=='n'
        origin=start_value(exact(args[1]),discrete=discrete)
        step=period_value(exact(args[3]),discrete=discrete) if len(args)==4 else exact_constant('1')
        samples=np.array([numerical_value(exact(node)) for node in args[2].elts])
        count=samples.size
        if discrete:
            if step!=1 or np.any(x!=np.floor(x)):
                raise ExpressionError('El período discreto se evalúa en índices enteros y con paso 1.')
            phase=np.remainder(np.remainder(x.astype(np.int64),count)-int(origin)%count,count).astype(np.intp)
            return samples[phase]
        spacing=numerical_value(step).real
        period=count*spacing
        if not np.isfinite(period):raise ExpressionError('El período de las muestras excede el rango numérico.')
        phase=sample_phase(x-numerical_value(origin).real,period)/spacing
        indexes=np.minimum(np.floor(phase).astype(np.intp),count-1)
        ratio=phase-indexes
        return (1-ratio)*samples[indexes]+ratio*samples[(indexes+1)%count]

    if name=='repeat':
        if len(args) not in (3,4) or not isinstance(args[1],ast.Name) or args[1].id.lower() not in ('n','t'):
            raise ExpressionError('Usá Repeat(f, n, N, inicio) o Repeat(f, t, T, inicio). El inicio es opcional.')
        variable=args[1].id.lower()
        other={'n','t','x','w','k'}-({variable,'x'} if variable=='t' else {variable})
        if any(isinstance(node,ast.Name) and node.id.lower() in other for node in ast.walk(args[0])):
            raise ExpressionError('El tramo debe usar la misma variable temporal que Repeat.')
        discrete=variable=='n'
        period=numerical_value(period_value(exact(args[2]),discrete=discrete)).real
        origin=numerical_value(start_value(exact(args[3]),discrete=discrete)).real if len(args)==4 else 0
        return evaluate_expression(ast.unparse(args[0]),origin+sample_phase(x-origin,period))

    if len(args)!=(3 if name=='pulsetrain' else 2):
        raise ExpressionError('Usá PulseTrain(variable, período, ancho) o ImpulseTrain(variable, período).')
    discrete=any(isinstance(node,ast.Name) and node.id.lower() in ('n','k') for node in ast.walk(args[0]))
    exact_period=period_value(exact(args[1]),discrete=discrete)
    period=numerical_value(exact_period).real
    coordinate=_real_argument(_visit(args[0],x))
    phase=sample_phase(coordinate,period)
    if name=='impulsetrain':
        if not discrete:raise ExpressionError('Cargá el tren de Dirac como una señal continua para conservar posición y peso.')
        return phase==0
    width=numerical_value(width_value(exact(args[2]),exact_period,discrete=discrete)).real
    if width==period:return np.ones_like(phase,dtype=bool)
    tolerance=np.minimum(4*np.spacing(np.abs(coordinate)),period*1e-8)
    return phase<width-tolerance


def sequence_from_expression(expression: str, origin: int, count: int, *, name="x") -> Signal:
    if isinstance(origin, bool) or not isinstance(origin, (int, np.integer)):
        raise ValueError("El índice inicial debe ser un entero.")
    if isinstance(count, bool) or not isinstance(count, (int, np.integer)) or int(count) < 1:
        raise ValueError("La cantidad debe ser un entero positivo.")
    origin, count = int(origin), int(count)
    limit = np.iinfo(np.int64)
    if origin < limit.min or origin + count - 1 > limit.max:
        raise ValueError("El eje excede el rango de índices enteros de 64 bits.")
    ensure_working_set(count, live_arrays=6)
    indices = np.arange(origin, origin + count, dtype=np.int64)
    from .calculation_notes import capture
    with capture() as records:values = evaluate_expression(expression, indices)
    result=Signal(values, origin, 1.0, "n", name, "discrete", expression)
    if records:result.metadata["calculation_notes"]=list(records.values())
    return result


def sequence_parts(text):
    source = text.strip()
    if source.startswith("[") and source.endswith("]"):source=source[1:-1]
    fields = [part.strip() for part in source.replace(";", ",").replace("\n", ",").split(",") if part.strip()]
    if not fields:
        raise ValueError("Ingresá al menos una muestra separada por comas.")
    return fields


def sequence_from_values(text: str, origin: int, *, name="x") -> Signal:
    if isinstance(origin, bool) or not isinstance(origin, (int, np.integer)):
        raise ValueError("El índice inicial debe ser un entero.")
    fields=sequence_parts(text)
    limit = np.iinfo(np.int64)
    if int(origin) < limit.min or int(origin) + len(fields) - 1 > limit.max:
        raise ValueError("El eje excede el rango de índices enteros de 64 bits.")
    ensure_working_set(len(fields), live_arrays=5)
    values=[]
    from .numeric_input import constant_value
    for index,part in enumerate(fields,1):
        try:
            try:value=complex(part.replace("i","j").replace("I","j"))
            except ValueError:value=constant_value(part)
            values.append(value)
        except ValueError as exc:raise ValueError(f'Muestra {index} ({part}): {exc}') from exc
    return Signal(np.asarray(values), int(origin), 1.0, "n", name, "discrete", "lista ingresada")


def replace_sample(signal: Signal, index: int, value: complex) -> Signal:
    if index < 0 or index >= signal.values.size:
        raise IndexError("El índice seleccionado no existe en la señal.")
    values = signal.values.copy()
    values[index] = value
    return signal.copy_with(values=values)




def _piecewise(condition, left, right, coordinates):
    """Evalúa únicamente la rama seleccionada; where(x==0,0,1/x) no divide por cero."""
    mask = np.broadcast_to(np.asarray(_visit(condition, coordinates), dtype=bool), np.asarray(coordinates).shape)
    result = np.empty(mask.shape, dtype=np.complex128)
    for selected, expression in ((mask, left), (~mask, right)):
        if np.any(selected):
            result[selected] = _visit(expression, np.asarray(coordinates)[selected])
    return result
