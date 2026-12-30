"""CAS con entrada AST restringida; se ejecuta en proceso separado cancelable."""
import ast
import re
import math
import sympy as sp
from .resources import ensure_working_set
from .impulse_pairs import impulse
from .chebyshev_basis import symbolic_term

T = sp.Symbol("t", real=True)
S = sp.Symbol("s")
Z = sp.Symbol("z")
N = sp.Symbol("n", integer=True)
W = sp.Symbol("w", real=True)
TAU = sp.Symbol("tau", real=True)
SYMBOLS = {"t": T, "x": T, "s": S, "z": Z, "n": N, "w": W, "omega": W, "tau": TAU, "pi": sp.pi, "e": sp.E,
           "i": sp.I, "j": sp.I, "oo": sp.oo, "infinity": sp.oo, "zoo":sp.zoo,"nan":sp.nan,"true": sp.true, "false": sp.false}
FUNCTIONS = {"sinc": lambda x:sp.Piecewise((sp.S.One,sp.Eq(x,0)),(sp.sin(sp.pi*x)/(sp.pi*x),True)), "ceil":sp.ceiling, "ceiling":sp.ceiling, "floor":sp.floor, "sign":sp.sign,"sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "exp": sp.exp, "log": sp.log,
             "asin":sp.asin, "acos":sp.acos, "atan":sp.atan, "tanh":sp.tanh, "ln": sp.log, "polylog":sp.polylog, "lerchphi":sp.lerchphi, "mod":sp.Mod, "eq":sp.Eq, "ne":sp.Ne, "erf": sp.erf, "erfc": sp.erfc, "sqrt": sp.sqrt, "abs": sp.Abs, "sinh": sp.sinh, "cosh": sp.cosh,
             "min":sp.Min, "max":sp.Max, "arg":sp.arg, "heaviside": sp.Heaviside, "diracdelta": impulse, "dirac": impulse,
             "step": lambda x:sp.Heaviside(x,1), "impulse": impulse, "kroneckerdelta":sp.KroneckerDelta, "piecewise": sp.Piecewise, "where":lambda condition,value,otherwise:sp.Piecewise((value,condition),(otherwise,True)), "conj": sp.conjugate, "re": sp.re, "im": sp.im}


from .hyperbolic import symbolic_functions
FUNCTIONS.update(symbolic_functions())
FUNCTIONS['chebyshevt']=symbolic_term
FUNCTIONS.update({name.lower():getattr(sp,name) for name in ('expint','Ei','Si','Ci','erfi','gamma','fresnelc','fresnels')})
from .periodic_signals import SYMBOLIC_FUNCTIONS as periodic_functions
FUNCTIONS.update(periodic_functions)


def _polynomial_argument(value):
    """Evaluate plain arithmetic before trigonometric assumptions inspect it."""
    if not isinstance(value, sp.Expr):
        return None
    if value.is_Atom:
        return value
    if value.func in (sp.Add, sp.Mul):
        args = [_polynomial_argument(arg) for arg in value.args]
        return None if None in args else value.func(*args)
    if value.func == sp.Pow:
        base, exponent = value.args
        if exponent == -1 and base.is_Rational and base != 0:
            return 1/base
        if base.is_Symbol and exponent.is_Integer and exponent >= 0:
            return value
    # Preserve arguments with potential removable singularities for the
    # callers that inspect their original real or integer domain.
    return None


def parse(expression):
    source = expression.strip().replace("π", "pi").replace("−", "-").replace("^", "**")
    source = re.sub(r"(?<=[0-9.)])\s*[iIjJ]\b", "*i", source)
    from .math_source import normalize
    source=normalize(source)
    tree = ast.parse(source, mode="eval")
    nodes = sum(1 for _ in ast.walk(tree))
    ensure_working_set(nodes, bytes_per_sample=1024, live_arrays=8)
    def visit(node):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool): return sp.true if node.value else sp.false
            if isinstance(node.value, int): return sp.Integer(node.value)
            if isinstance(node.value, float):
                from .scalar_expression import exact_decimal
                return exact_decimal(ast.get_source_segment(source, node))
        if isinstance(node, ast.Name):
            key = node.id.lower()
            if key in SYMBOLS: return SYMBOLS[key]
            if node.id.isascii() and node.id.isalpha() and not node.id.startswith("_"):
                return sp.Symbol(node.id)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand); return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add): return sp.Add(left,right,evaluate=False)
            if isinstance(node.op, ast.Sub): return sp.Add(left,-right,evaluate=False)
            if isinstance(node.op, ast.Mult): return sp.Mul(left,right,evaluate=False)
            if isinstance(node.op, ast.Div): return sp.Mul(left,sp.Pow(right,-1,evaluate=False),evaluate=False)
            if isinstance(node.op, ast.Pow): return sp.Pow(left,right,evaluate=False)
            if isinstance(node.op, ast.Mod): return sp.Mod(left,right)
            if isinstance(node.op, ast.BitAnd):return sp.And(left,right)
            if isinstance(node.op, ast.BitOr):return sp.Or(left,right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Invert,ast.Not)):return sp.Not(visit(node.operand))
        if isinstance(node, ast.Tuple): return tuple(visit(item) for item in node.elts)
        if isinstance(node, ast.BoolOp) and isinstance(node.op,(ast.And,ast.Or)):
            return (sp.And if isinstance(node.op,ast.And) else sp.Or)(*(visit(v) for v in node.values))
        if isinstance(node, ast.Compare) and len(node.ops)>1:
            operands=[node.left,*node.comparators]
            return sp.And(*(visit(ast.Compare(left=operands[i],ops=[op],comparators=[operands[i+1]])) for i,op in enumerate(node.ops)))
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, right = visit(node.left), visit(node.comparators[0])
            functions = {ast.Lt: sp.Lt, ast.LtE: sp.Le, ast.Gt: sp.Gt, ast.GtE: sp.Ge, ast.Eq: sp.Eq, ast.NotEq: sp.Ne}
            if type(node.ops[0]) in functions: return functions[type(node.ops[0])](left,right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            fn = FUNCTIONS.get(node.func.id.lower())
            if fn is not None:
                args=tuple(visit(arg) for arg in node.args)
                if fn in (sp.sin,sp.cos,sp.tan) and len(args)==1:
                    if not isinstance(args[0],sp.Expr):
                        raise ValueError(f'{node.func.id} requiere un argumento escalar. Usá una expresión por tramos para convertir condiciones en valores.')
                    argument = _polynomial_argument(args[0])
                    return fn(args[0] if argument is None else argument,evaluate=False)
                try:return fn(*args)
                except TypeError as exc:
                    raise ValueError(f'Revisá la cantidad y el tipo de argumentos de {node.func.id}.') from exc
        raise ValueError("Sintaxis no admitida. Use fórmulas matemáticas; no se admiten atributos, índices ni código Python.")
    result=visit(tree.body)
    if isinstance(result,tuple):
        raise ValueError('Ingresá una expresión escalar. Las tuplas solo se admiten dentro de funciones como Piecewise.')
    from .impulse_pairs import complete_products
    return complete_products(result)


def scalar_formula(source):
    value=parse(source) if isinstance(source,str) else source
    if not isinstance(value,sp.Expr):
        raise ValueError('Ingresá una expresión escalar. Para aplicar una condición usá una fórmula por tramos con where.')
    validate_divisors(value)
    return value


def validate_divisors(value):
    """Reject undefined global quotients before algebra erases their domain."""
    nodes=sp.preorder_traversal(value)
    for node in nodes:
        if isinstance(node,sp.Piecewise):
            nodes.skip()
            continue
        if not isinstance(node,sp.Pow) or node.exp.is_negative is not True:continue
        base=node.base
        if base.free_symbols:
            if not base.is_Add:continue
            zero=sp.Add(*base.args)==0
        else:
            zero=base.is_zero is True or (base.is_zero is None and sp.count_ops(base)<32 and sp.simplify(base)==0)
        if zero:raise ValueError('El denominador es idénticamente cero. Revisá la división antes de calcular.')


def execute(request):
    from .transform_status import OPERATIONS,finalize,merge_notes
    if request.get('operation') not in OPERATIONS:return _execute(request)
    from .calculation_notes import capture
    with capture() as records:result=_execute(request)
    if 'input_definition' not in result and request.get('expression') is not None:
        from .expression_definition import prepare
        variable=Z if request['operation']=='z_inverse_expression' else S
        definition=prepare(request['expression'],variable,'complex',conditions=request.get('input_conditions',()))
        result['input_definition']=definition.metadata()
    result['calculation_notes']=merge_notes(result.get('calculation_notes',[]),records.values())
    result=finalize(result)
    if not result.get('procedure'):
        from .procedure import transform_records
        from .auxiliary import presentation
        result['procedure'],notice=presentation('Registro del procedimiento',lambda:transform_records(request,result),lambda:[])
        if notice:result['derivation_notice']=notice
    return result


def _system_analysis(request, *, from_formula=False):
    domain=request['domain']
    if domain not in ('analog','digital'):raise ValueError('Dominio de sistema inválido.')
    from .cas_engine import encode
    from .scalar_expression import exact_constant,numerical_value
    from .system_algebra import coefficient_domain,polynomial,retain_domain
    restrictions=[]
    b=[exact_constant(v,parameters=True,restrictions=restrictions) for v in request['b']]
    a=[exact_constant(v,parameters=True,restrictions=restrictions) for v in request['a']]
    if not b:raise ValueError('Ingresá al menos un coeficiente en el numerador. Para ganancia nula usá 0.')
    if not a or all(v==0 for v in a):raise ValueError('El denominador no puede ser nulo.')
    if any(v.has(S,Z,T,N,sp.oo,sp.zoo,sp.nan) for v in b+a):raise ValueError('Los coeficientes deben ser constantes finitas o parámetros.')
    if domain=='digital' and a[0]==0:raise ValueError('La representación digital requiere a0 distinto de cero.')
    variable=S if domain=='analog' else Z
    advance=request.get('advance',0)
    if type(advance) is not int or advance<0 or (domain!='digital' and advance):
        raise ValueError('El avance debe ser un entero no negativo de un sistema digital.')
    numerator=polynomial(b,variable)*variable**advance
    denominator=polynomial(a,variable)
    expression=sp.cancel(numerator/denominator)
    # Only an explicit z⁻¹ coefficient vector commits to a nonzero a0.
    # In a rational formula a parameter may lower the denominator degree
    # and introduce an advance without making the transfer undefined.
    require_a0 = domain == 'digital' and not from_formula
    validity=sp.And(coefficient_domain(a,digital=require_a0),*restrictions)
    result={'operation':'system_analysis','domain':domain,'evaluated':True,
            'output_variable':str(variable),'cas_encoded':encode(expression)}
    if advance:
        result['advance']=advance
    if request.get('algebra_only'):
        return retain_domain(result,validity)
    result.update({'original_numerator':str(numerator),'original_denominator':str(denominator),
            'transfer':str(expression),'factored':str(sp.factor(expression)),
            'coefficient_convention':'descending powers of s' if domain=='analog' else 'ascending powers of z^-1',
            'exact_b':[str(v) for v in b],'exact_a':[str(v) for v in a],
            'scope':'Representación algebraica de los coeficientes ingresados. Simplificar H no prueba estabilidad interna ni identifica una ROC.',
            'parameters':sorted({str(v) for coefficient in b+a for v in coefficient.free_symbols})})
    from .procedure import step
    condition=str(sp.Ne(denominator,0))
    quotient=f'({numerator}) / ({denominator})'
    convention='Potencias descendentes de s' if domain=='analog' else 'Potencias ascendentes de z⁻¹'
    if advance:
        convention+=f'. El factor z^{advance} adelanta la respuesta {advance} muestra'+('s' if advance!=1 else '')+'.'
    result['procedure']=[step('Construir los polinomios','Aplicar la convención de coeficientes',None,quotient,conditions=convention,source='symbolic.system_analysis'),
        step('Simplificar la transferencia','Cancelación algebraica exacta',quotient,expression,conditions=condition,interpretation='No se infiere estabilidad interna ni una ROC de una cancelación.',source='sympy.cancel')]
    retain_domain(result,validity)
    if not result['parameters']:
        normalizer=next(v for v in a if v!=0)
        try:
            numeric=[numerical_value(sp.cancel(v/normalizer)) for v in b+a]
        except ValueError as exc:
            result['numeric_notice']='La definición algebraica se calculó; no se obtuvo una realización numérica: '+str(exc)
            result['frequency_notice']=result['numeric_notice']
        else:
            result['numeric_b']=[[v.real,v.imag] for v in numeric[:len(b)]]
            result['numeric_a']=[[v.real,v.imag] for v in numeric[len(b):]]
    if request.get('impulse') and domain=='analog':
        impulse=sp.inverse_laplace_transform(expression,S,T)
        result['causal_impulse']=str(impulse)
        result['impulse_evaluated']=not impulse.has(sp.InverseLaplaceTransform)
    return result


def _execute(request):
    operation = request["operation"]
    if operation == 'system_realization':
        from .realization_graph import RealizationGraph

        graph = RealizationGraph.from_document(request['diagram'])
        if graph.domain != request['domain']:
            raise ValueError('El diagrama pertenece a otro dominio.')
        expression = str(graph.transfer())
        result = execute({**request, 'operation': 'system_formula', 'expression': expression})
        result.update(operation=operation, diagram_expression=expression,
                      scope='Relación entrada–salida del diagrama con estado inicial nulo.')
        return result
    if operation=='frequency_definition':
        from .fourier_bands import frequency_definition
        return frequency_definition(request)
    if operation=='roc_regions':
        from .roc_regions import regions
        return regions(request)
    if operation=='difference_equation_numerical':
        from .difference_equations import numerical
        return numerical(request)
    if operation=="difference_equation":
        from .difference_equations import solve
        return solve(request)
    if operation=='cas_import':
        from .cas_import import import_result
        return import_result(request)
    if operation=='cas_numeric_input':
        from .cas_numerical import convert_worker_input
        return convert_worker_input(request)
    if operation=='cas_sample_record':
        from .cas_dft import export_record
        return export_record(request)
    if operation=='cas_state_record':
        from .cas_states import export_model
        return export_model(request)
    if operation=='fourier_series':
        from .series_algebra import execute as series
        return series(request)
    if operation=='discrete_fourier_series':
        from .series_algebra import discrete_coefficients
        return discrete_coefficients(request)
    if operation=="cas_worksheet":
        from .cas_engine import calculate
        return calculate(request)
    if operation=='direct_transform_numerical':
        from .transform_direct_numerical import calculate
        return calculate(request)
    if operation=='continuous_series_numerical':
        from .fourier_numerical import series
        return series(request)
    if operation == 'fourier_numerical':
        from .fourier_numerical import calculate
        return calculate(request)
    if operation=='signal_measures_numerical':
        from .measures_numerical import calculate
        return calculate(request)
    if operation in ("signal_measures_expression","signal_measures_window"):
        from .measures_symbolic import measure_expression,sample_measure_expression
        return (measure_expression if operation=="signal_measures_expression" else sample_measure_expression)(request)
    if operation in ('inverse_dtft_expression','inverse_dtft_samples'):
        from .inverse_dtft_algebra import inverse_expression,sample_expression
        return (inverse_expression if operation=='inverse_dtft_expression' else sample_expression)(request)
    if operation in ('z_expression','z_inverse_expression'):
        from .z_algebra import direct,inverse
        return (direct if operation=='z_expression' else inverse)(request)
    if operation in ("laplace", "inverse_laplace") and request.get("interpretation") == "bilateral":
        from .laplace_algebra import direct, inverse, require_source_roc

        if operation == "laplace":
            return direct(request)
        result = inverse(request)
        if request.get('source_roc_condition'):
            from .cas_engine import restore
            expression = request['expression']
            value = expression if isinstance(expression,sp.Expr) else parse(expression)
            require_source_roc(value,result,restore(request['source_roc_condition']))
        return result
    expression = request.get("expression", "")
    if operation == 'dtft_expression':
        from .expression_definition import prepare,attach
        lower=sp.simplify(parse(request.get('lower','0')));upper=sp.simplify(parse(request.get('upper','oo')))
        if lower!= -sp.oo and not isinstance(lower,sp.Integer):raise ValueError('El límite inferior debe ser entero o -oo.')
        if upper!=sp.oo and not isinstance(upper,sp.Integer):raise ValueError('El límite superior debe ser entero u oo.')
        if lower>upper:raise ValueError('El límite inferior supera al superior.')
        if lower.is_finite and upper.is_finite:ensure_working_set(int(upper-lower+1),bytes_per_sample=1024,live_arrays=8)
        definition=prepare(expression,N,'discrete',(lower,upper),request.get('input_conditions',()));value=definition.expression
        if value.has(W,T,S,Z):raise ValueError('La secuencia usa n y no puede contener variables temporales continuas o de frecuencia.')
        from .series_algebra import tone_dtft
        tones=tone_dtft(value,N,W,lower,upper)
        if tones is not None:
            bilateral=lower==-sp.oo and upper==sp.oo
            from .periodic_generalized import SCOPE
            return attach({'operation':'dtft_expression','result':str(tones),'condition':'True','output_variable':'w',
                'evaluated':True,'method':'periodic_spectrum' if bilateral else 'periodic_abel_limit',
                'frequency_units':'rad/muestra','convention':'X(w) = sum x[n] exp(-i*w*n)',
                'scope':'Espectro de líneas: se suman los tonos equivalentes módulo 2π.' if bilateral else SCOPE},definition,exact=tones)
        if lower==-sp.oo and upper==sp.oo:
            from .periodic_signals import cycle_dtft, discrete_cycle
            cycle=discrete_cycle(value,N)
            if cycle is not None:
                result=cycle_dtft(cycle,W)
                return attach({'operation':'dtft_expression','result':str(result),'condition':'True',
                    'output_variable':'w','evaluated':not result.has(sp.Sum),'method':'periodic_spectrum',
                    'frequency_units':'rad/muestra','convention':'X(w) = sum x[n] exp(-i*w*n)',
                    'scope':'Espectro de líneas. Cada peso se obtiene de un período de la secuencia.'},definition,exact=result)
            from .dtft_pairs import windowed_periodic_spectrum
            windowed=windowed_periodic_spectrum(value)
            if windowed is not None:
                return attach({'operation':'dtft_expression','result':str(windowed),'condition':'True','output_variable':'w',
                    'evaluated':True,'method':'windowed_periodic_spectrum','frequency_units':'rad/muestra',
                    'convention':'X(w) = sum x[n] exp(-i*w*n)',
                    'scope':'Las muestras del tramo afectado dan una suma finita. Si existe una repetición común a ambos lados, sus líneas se suman a la corrección continua.'},definition,exact=windowed)
            from .dtft_pairs import direct as dtft_pairs
            spectrum=dtft_pairs(value)
            if spectrum is not None:
                return attach({'operation':'dtft_expression','result':str(spectrum),'condition':'True','output_variable':'w','evaluated':True,'method':'sinc_rectangle_pair','frequency_units':'rad/muestra','convention':'X(w) = sum x[n] exp(-i*w*n); w is 2*pi-periodic','scope':'Se aplicaron el par sinc/rectángulo, la linealidad, el desplazamiento y la traslación en frecuencia, conservando las muestras definidas por continuidad. Las imágenes espectrales se suman cuando se superponen. El espectro es 2π-periódico; en cada salto toma el promedio de los límites laterales.'},definition,exact=spectrum)
        from .periodic_generalized import SCOPE,discrete_spectrum
        generalized=discrete_spectrum(value,N,W,Z,lower,upper)
        if generalized is not None:
            return attach({'operation':'dtft_expression','result':str(generalized),'condition':'True','output_variable':'w',
                'evaluated':True,'method':'periodic_abel_limit','frequency_units':'rad/muestra',
                'convention':'X(w) = sum x[n] exp(-i*w*n), como distribución','scope':SCOPE},definition,exact=generalized)
        from .z_direct_pairs import direct_pairs, growing_tail, ordinary_boundary
        try:pair=direct_pairs(value,lower,upper)
        except (sp.PolynomialError,NotImplementedError):pair=None
        if pair is not None and not pair['empty'] and sp.simplify(pair['condition'].subs(Z,sp.exp(sp.I*W))) is sp.true:
            result=sp.simplify(pair['result'].subs(Z,sp.exp(sp.I*W)))
            return attach({'operation':'dtft_expression','result':str(result),'condition':'True','output_variable':'w','evaluated':not result.has(sp.Sum,sp.oo,sp.zoo,sp.nan),'method':'shared_discrete_pairs','frequency_units':'rad/muestra','convention':'X(w) = sum x[n] exp(-i*w*n); w is 2*pi-periodic','scope':'Se usa la misma secuencia de índices enteros que en Z, incluyendo sus valores por continuidad. La evaluación z=exp(i*w) se aplica sólo cuando las condiciones calculadas permiten todo el círculo unitario.'},definition,exact=result)
        if pair is not None:
            boundary=ordinary_boundary(pair,W)
            if boundary is not None:
                result,condition=boundary
                return attach({'operation':'dtft_expression','result':str(result),'condition':str(condition),'output_variable':'w','evaluated':True,'method':'certified_boundary_pairs','frequency_units':'rad/muestra',
                    'convention':'X(w) = sum x[n] exp(-i*w*n); w is 2*pi-periodic',
                    'scope':'La convergencia sobre el círculo unitario se comprueba por separado de la ROC abierta de Z. Las potencias recíprocas utilizan convergencia absoluta o el criterio de Dirichlet fuera de las frecuencias resonantes indicadas. No se sustituye z=exp(i*w) sin comprobar la convergencia de la serie ordinaria.'},definition,exact=result,condition=condition)
            if pair['periodic_tail']:
                series=sp.Sum(value*sp.exp(-sp.I*W*N),(N,lower,upper))
                return attach({'operation':'dtft_expression','result':str(series),'condition':'False','evaluated':False,
                    'output_variable':'w','frequency_units':'rad/muestra',
                    'convention':'X(w) = sum x[n] exp(-i*w*n)',
                    'scope':'Al menos una cola periódica no nula sigue repitiéndose. Los sumandos no tienden a cero. La DTFT ordinaria diverge y su versión generalizada requiere además un valor principal.'},definition)
        if growing_tail(value,lower,upper):
            series=sp.Sum(value*sp.exp(-sp.I*W*N),(N,lower,upper))
            return attach({'operation':'dtft_expression','result':str(series),'condition':'False','evaluated':False,
                'output_variable':'w','frequency_units':'rad/muestra','method':'divergent_tail',
                'convention':'X(w) = sum x[n] exp(-i*w*n)',
                'scope':'La DTFT ordinaria diverge. En uno de los extremos las muestras crecen en módulo. El factor exponencial tiene módulo uno y los sumandos no tienden a cero para ninguna frecuencia real.'},definition)
        term=sp.simplify(value*sp.exp(-sp.I*W*N))
        result=sp.simplify(sp.summation(term,(N,lower,upper)))
        if result.has(sp.Sum) and term!=0:
            ratio=sp.simplify(term.subs(N,N+1)/term)
            if not ratio.has(N,sp.nan,sp.zoo,sp.oo):
                if lower.is_finite and upper==sp.oo:
                    condition=sp.simplify(sp.Abs(ratio)<1)
                    closed=sp.simplify(term.subs(N,lower)/(1-ratio))
                    if condition==sp.true:result=closed
                    elif condition!=sp.false:result=sp.Piecewise((closed,condition),(result,True))
                elif lower==-sp.oo and upper.is_finite:
                    condition=sp.simplify(sp.Abs(ratio)>1)
                    closed=sp.simplify(term.subs(N,upper)/(1-1/ratio))
                    if condition==sp.true:result=closed
                    elif condition!=sp.false:result=sp.Piecewise((closed,condition),(result,True))
        return attach({'operation':'dtft_expression','result':str(result),'condition':'True','output_variable':'w',
                'evaluated':not result.has(sp.Sum),'frequency_units':'rad/muestra',
                'convention':'X(w) = sum x[n] exp(-i*w*n); w is 2*pi-periodic',
                'scope':'Secuencia indicada entre límites inclusivos; cero fuera si los límites son finitos. Las condiciones y ramas de convergencia permanecen dentro de la expresión.'},definition,exact=result)
    if operation in ('fourier_angular','inverse_fourier_angular'):
        from .periodic_fourier import has_nonzero_periodic_tail,periodic_fourier_pair,windowed_periodic_fourier
        from .periodic_generalized import SCOPE,continuous_spectrum
        from .periodic_signals import ImpulseTrain, PVCot
        frequency=sp.Dummy('frequency',real=True)
        from .expression_definition import prepare,attach
        inverse=operation=='inverse_fourier_angular'
        principal_inverse=sp.S.Zero
        definition=prepare(expression,W if inverse else T,'frequency' if inverse else 'continuous',(-sp.oo,sp.oo),request.get('input_conditions',()),'integration_interval');value=definition.integral_expression()
        if value.has(T if inverse else W):raise ValueError('La entrada contiene la variable de salida; usá otro nombre para ese parámetro.')
        if value.free_symbols & {S,Z,N}:
            raise ValueError('Fourier continua usa w en la inversa y t en la directa. Para una secuencia en n usá DTFT.')
        if inverse:
            from .inverse_frequency_domain import require_inverse_domain
            require_inverse_domain(request,value,sp.S.Reals,W)
            if request.get('periodic_fourier_source'):
                input_signal=prepare(request['periodic_fourier_source'],T,'continuous')
                original=input_signal.integral_expression()
                pair=periodic_fourier_pair(original,T,W)
                def matches_spectrum(spectrum):
                    if isinstance(expression,sp.Expr):return spectrum==expression or sp.simplify(spectrum-value)==0
                    return parse(str(spectrum))==parse(expression)
                if pair is not None and matches_spectrum(pair[0]):
                    exact=pair[1]
                    return attach({'operation':operation,'result':str(exact),'condition':'True','evaluated':True,
                        'output_variable':'t','frequency_units':'rad/s','method':'periodic_fourier_pair',
                        'convention':'x(t) = integral X(w) exp(i*w*t) dw / (2*pi)',
                        'scope':'Se recupera la señal que genera estas líneas. En un salto se toma el promedio de ambos límites laterales. El espectro no distingue cambios en instantes aislados.'},definition,exact=exact)
                spectrum=(continuous_spectrum(original,T,W) if value.has(PVCot) or original.has(ImpulseTrain)
                          else windowed_periodic_fourier(original,T,W))
                if spectrum is not None and (matches_spectrum(spectrum) or sp.simplify(spectrum-value)==0):
                    recovered=input_signal.expression
                    return attach({'operation':operation,'result':str(recovered),'condition':'True','evaluated':True,
                        'output_variable':'t','frequency_units':'rad/s','method':'periodic_source_inverse',
                        'convention':'x(t) = integral X(w) exp(i*w*t) dw / (2*pi)',
                        'scope':'Se recupera la señal temporal que generó el espectro. En los instantes aislados se conserva el valor de la definición de origen.'},definition,exact=recovered)
            if value.has(sp.exp) and not value.has(PVCot, ImpulseTrain, sp.DiracDelta):
                from .laplace_impulse_inverse import ImpulsePoleLine, inverse_impulse_laplace

                try:
                    train = inverse_impulse_laplace(definition.expression.subs(W, S/sp.I), S, T, mode='line')
                except ImpulsePoleLine:
                    train = None
                if train is not None:
                    exact = train[0]
                    return attach({'operation':operation,'result':str(exact),'condition':'True','evaluated':True,
                        'output_variable':'t','frequency_units':'rad/s','method':'impulse_geometric_series',
                        'convention':'x(t) = integral X(w) exp(i*w*t) dw / (2*pi)',
                        'scope':'Se desarrolla el espectro como suma de exponenciales de frecuencia. Cada término determina el instante y el área de un impulso.'},definition,exact=exact)
            if value.has(PVCot):
                from .periodic_comb_inverse import inverse_principal_spectrum
                principal=inverse_principal_spectrum(value,W,T)
                if principal is None:
                    raise ValueError('Para invertir este valor principal continuo, usá el espectro guardado en Resultados desde Fourier directa.')
                principal_inverse,value=principal
            from .fourier_bands import inverse_bands
            records=[];exact=inverse_bands(value,W,T,discrete=False,trace=records)
            if exact is not None:
                exact+=principal_inverse
                return attach({'procedure':records,'operation':operation,'result':str(exact),'condition':'True','evaluated':True,
                    'output_variable':'t','frequency_units':'rad/s',
                    'convention':'x(t) = integral X(w) exp(i*w*t) dw / (2*pi)',
                    'scope':'Inversa por integración de bandas y pares de Fourier. Los valores aislados de frecuencia tienen medida nula.'},definition,exact=exact)
            # A rational spectrum is the restriction of a Laplace expression
            # to Re(s)=0. Use the same ROC and pole-side logic as Laplace.
            if value.free_symbols == {W} and value.is_rational_function(W):
                from .cas_engine import restore
                from .laplace_algebra import PoleOnInversionLine, inverse as inverse_laplace
                try:
                    rational_inverse = inverse_laplace({'expression':value.subs(W,S/sp.I), 'laplace_roc':'line', 'sigma':'0'})
                except PoleOnInversionLine as error:
                    raise ValueError('La inversa ordinaria requiere confirmar que el eje imaginario esté dentro de la ROC. Revisá los polos sobre el eje y definí el espectro generalizado si corresponde.') from error
                except ValueError:
                    pass  # The generic Fourier engine can still try this expression.
                else:
                    exact=restore(rational_inverse['cas_encoded'])+principal_inverse
                    return attach({'operation':operation,'result':str(exact),'condition':'True','evaluated':True,
                        'output_variable':'t','frequency_units':'rad/s','method':'laplace_on_imaginary_axis',
                        'convention':'x(t) = integral X(w) exp(i*w*t) dw / (2*pi)',
                        'scope':'Se invierte la expresión racional tomando s=i·ω. La ROC contiene el eje imaginario; los polos a cada lado determinan qué términos son derechos e izquierdos.'},definition,exact=exact)
        else:
            pair=periodic_fourier_pair(value,T,W)
            if pair is not None:
                exact=pair[0]
                return attach({'operation':operation,'result':str(exact),'condition':'True','evaluated':True,
                    'output_variable':'w','frequency_units':'rad/s','method':'periodic_fourier_pair',
                    'periodic_fourier_source':str(expression),
                    'convention':'X(w) = integral x(t) exp(-i*w*t) dt',
                    'scope':'Cada componente con período T aporta líneas separadas por 2π/T. Las líneas que coinciden suman sus áreas.'},definition,exact=exact)
            windowed=windowed_periodic_fourier(value,T,W,retain_integrals=True)
            if windowed is not None:
                evaluated=not windowed.has(sp.Integral)
                return attach({'operation':operation,'result':str(windowed),'condition':'True','evaluated':evaluated,
                    'output_variable':'w','frequency_units':'rad/s','method':'windowed_periodic_fourier',
                    'periodic_fourier_source':str(expression),
                    'convention':'X(w) = integral x(t) exp(-i*w*t) dt',
                    'scope':('Se integra exactamente la parte afectada por el recorte. Si queda una repetición común a ambos lados, sus líneas se suman a la corrección continua.'
                             if evaluated else 'Se identificó el soporte de la señal y se conservan las integrales pendientes. Podés usar el método numérico para aproximarlas.')},definition,exact=windowed)
            generalized=continuous_spectrum(value,T,W)
            if generalized is not None:
                scope=SCOPE if generalized.has(PVCot) else 'Se conserva el área de cada impulso y se suman los aportes de los intervalos activos del tren.'
                return attach({'operation':operation,'result':str(generalized),'condition':'True','evaluated':True,
                    'output_variable':'w','frequency_units':'rad/s','method':'periodic_abel_limit' if generalized.has(PVCot) else 'impulse_train_spectrum',
                    'periodic_fourier_source':str(expression),'convention':'X(w) = integral x(t) exp(-i*w*t) dt',
                    'scope':scope},definition,exact=generalized)
            if has_nonzero_periodic_tail(value,T):
                integral=sp.Integral(value*sp.exp(-sp.I*W*T),(T,-sp.oo,sp.oo))
                return attach({'operation':operation,'result':str(integral),'condition':'False','evaluated':False,
                    'output_variable':'w','frequency_units':'rad/s',
                    'convention':'X(w) = integral x(t) exp(-i*w*t) dt',
                    'scope':'La integral ordinaria no converge porque una cola periódica no nula sigue repitiéndose. La transformada generalizada requiere también un valor principal.'},definition)
        from .impulse_pairs import fourier_pairs
        from .fourier_ordinary_pairs import pairs as ordinary_pairs
        records=[]
        ordinary,regular=ordinary_pairs(value,W if inverse else T,T if inverse else W,inverse=inverse,trace=records)
        known,regular=fourier_pairs(regular,W if inverse else T,T if inverse else W,inverse=inverse)
        known+=ordinary+principal_inverse
        if not inverse and regular.has(sp.Piecewise):
            from .periodic_fourier import finite_harmonic_spectrum
            spectrum = finite_harmonic_spectrum(regular, T, W)
            if spectrum is not None:
                from .procedure import step
                records.append(step('Armónicos de soporte finito',
                    'Integrar cada exponencial sobre su intervalo y conservar el valor en resonancia',
                    regular, spectrum, source='periodic_fourier.finite_harmonic_spectrum'))
                known += spectrum
                regular = sp.S.Zero
        if regular==0:answer=(sp.S.Zero,sp.true)
        elif inverse:
            answer=sp.inverse_fourier_transform(regular.subs(W,2*sp.pi*frequency),frequency,T,noconds=False)
        else:
            answer=sp.fourier_transform(regular,T,frequency,noconds=False)
        if isinstance(answer,tuple):result,condition=answer
        else:result,condition=answer,sp.true
        condition=sp.sympify(condition)
        if not inverse:
            result=result.subs(frequency,W/(2*sp.pi));condition=condition.subs(frequency,W/(2*sp.pi))
        # Certified pairs already preserve readable shifts and modulation.
        # A global simplify can spend minutes combining these into one fraction.
        result=sp.Add(result,known) if regular==0 else sp.simplify(result+known)
        evaluated=not result.has(sp.FourierTransform,sp.InverseFourierTransform,sp.Integral,sp.oo,sp.zoo,sp.nan)
        from .procedure import step
        records.append(step('Resultado de Fourier','Reunir pares reconocidos y la parte calculada por el motor',value,result,conditions=condition,interpretation='Las manipulaciones internas no registradas de SymPy no se reconstruyen.',source='symbolic._execute'))
        return attach({'procedure':records,'operation':operation,'result':str(result),'condition':str(condition),
                'evaluated':evaluated,'output_variable':'t' if inverse else 'w',
                'convention':'x(t) = integral X(w) exp(i*w*t) dw / (2*pi)' if inverse else 'X(w) = integral x(t) exp(-i*w*t) dt',
                'frequency_units':'rad/s','scope':'Transformada bilateral. Las condiciones simbólicas acompañan la expresión; no se asume soporte causal.'},definition,exact=result,condition=condition)
    if operation == 'expression_grid':
        import numpy as np
        from .operations import _finite_output
        from .sampling import positive_integer
        variable={'t':T,'w':W}.get(request['variable'])
        if variable is None:raise ValueError('Elegí t o w como variable de muestreo.')
        if request.get('encoded'):
            from .cas_engine import restore
            value=restore(request['encoded'])
        else:value=parse(expression)
        if not isinstance(value,sp.Expr):
            raise ValueError('La gráfica requiere una expresión escalar, no una lista ni una condición.')
        from .periodic_signals import ImpulseTrain,PVCot
        if value.has(sp.FourierTransform,sp.InverseFourierTransform,sp.Integral,sp.Sum):
            raise ValueError('Una transformada o integral pendiente no se puede graficar.')
        principal=value.has(PVCot)
        distribution=value.has(sp.DiracDelta,ImpulseTrain,PVCot)
        if distribution and not request.get('allow_distribution'):
            raise ValueError('Una distribución no se puede convertir en muestras ordinarias.')
        if principal and (variable!=W or not request.get('allow_undefined')):
            raise ValueError('Para graficar un valor principal, usá la vista de frecuencia con posiciones no definidas.')
        condition=parse(request.get('condition','True'))
        if not isinstance(condition,sp.logic.boolalg.Boolean) or isinstance(condition,sp.Symbol):
            raise ValueError('La condición de la gráfica debe ser una comparación lógica.')
        parameters=(value.free_symbols|condition.free_symbols)-{variable}
        if parameters:raise ValueError('Asigná valores a los parámetros: '+', '.join(sorted(str(p) for p in parameters)))
        count=positive_integer(request['count'], 'Cantidad de puntos')
        start=float(request['start']);stop=float(request['stop'])
        if count<2 or not math.isfinite(start) or not math.isfinite(stop) or stop<=start:raise ValueError('Indicá una rejilla finita creciente con al menos dos puntos.')
        width=stop-start
        if not math.isfinite(width):raise ValueError('La amplitud de la rejilla excede el rango numérico disponible.')
        ensure_working_set(count,live_arrays=16)
        grid=np.linspace(start,stop,count)
        if np.any(np.diff(grid)<=0):raise ValueError('La rejilla no se distingue con la precisión disponible.')
        extra={}
        poles=[]
        from .singularities import exact_grid_axis,angular_coordinate
        axis=angular_coordinate if variable==W else lambda point:sp.Rational(str(point))
        if distribution or 'start_exact' in request or 'stop_exact' in request:
            from .scalar_expression import exact_constant,numerical_value
            lower=exact_constant(request.get('start_exact',str(start)))
            upper=exact_constant(request.get('stop_exact',str(stop)))
            if lower.is_real is not True or upper.is_real is not True or float(lower)!=start or float(upper)!=stop:
                raise ValueError('Los límites de la figura deben coincidir con la ventana numérica.')
            if 'start_exact' in request and 'stop_exact' in request:
                axis=exact_grid_axis(grid,lower,upper)
        if distribution:
            from .impulse_pairs import distribution_parts
            from .distributions import attach_terms
            right_open=request.get('periodic_frequency') and sp.simplify(upper-lower-2*sp.pi)==0
            value,lines=distribution_parts(value,variable,lower,upper,right_open=right_open)
            if principal:
                from .periodic_generalized import principal_projection
                value,poles=principal_projection(value,variable,lower,upper)
                extra['principal_value_poles']=[float(point) for point in poles]
            terms=[]
            for position,weight in lines:
                valid=sp.simplify(condition.subs(variable,position))
                if valid is sp.false:continue
                if valid is not sp.true:raise ValueError('No se pudo verificar la condición en una línea espectral.')
                terms.append((float(position),numerical_value(weight)))
            extra=attach_terms({**extra,'distribution':True,'lines_only':value==0},terms)
        if request.get('allow_undefined'):
            from .analytic_frequency import _sample,grid_condition_mask
            eligible=grid_condition_mask(condition,variable,grid,axis)
            grid_ulp=max(math.ulp(start),math.ulp(stop))
            max_tolerance=width/(4*(count-1))
            for pole in poles:
                point=float(pole)
                index=int(np.searchsorted(grid,point))
                for neighbor in (index-1,index):
                    if 0<=neighbor<count:
                        tolerance=min(max_tolerance,8*max(grid_ulp,math.ulp(point),math.ulp(grid[neighbor])))
                        if abs(grid[neighbor]-point)<=tolerance:eligible[neighbor]=False
            values=np.full(grid.shape,complex(np.nan,np.nan))
            if eligible.any():values[eligible]=_sample(value.xreplace({variable:W}),grid[eligible],repair=True,axis=axis)
            valid=eligible&np.isfinite(values)
            return dict(format='signallab-expression-grid',schema_version=1,operation='expression_grid',
                samples=[[float(v.real),float(v.imag)] if good else None for v,good in zip(values,valid)],valid=valid.tolist(),
                origin=start,step=width/(count-1),variable=request['variable'],expression=expression,condition=str(condition),
                undefined_count=int(np.count_nonzero(~valid)),scope=(('El gráfico se abre en cada polo del valor principal. ' if principal else '')+('Los impulsos se indican por posición y área. ' if distribution else '')+'N/D indica que la parte ordinaria no está definida en ese punto.'),**extra)
        if condition is not sp.true:raise ValueError('Esta expresión tiene condiciones. Usá la vista de valores condicionados para conservar las posiciones N/D.')
        from .singularities import sample_symbolic
        values=sample_symbolic(value,variable,grid,axis=axis)
        if values.ndim==0:values=np.full(count,values,dtype=np.complex128)
        if values.shape!=(count,):raise ValueError('La expresión no produjo un valor por punto.')
        values=_finite_output(values,'La evaluación de la expresión')
        return {'operation':'expression_grid','samples':[[float(v.real),float(v.imag)] for v in values],
                'origin':start,'step':width/(count-1),'variable':request['variable'],'expression':expression,
                'scope':'Ventana de la expresión. Los impulsos conservan su posición y área.' if distribution else 'Muestras de la expresión indicada en una ventana finita.',**extra}
    if operation == 'convolution_numerical':
        from .convolution_numerical import calculate
        return calculate(request)
    if operation in ('continuous_correlation','continuous_convolution'):
        from .continuous_algebra import calculate
        return calculate(request)
    if operation == 'system_frequency_expression':
        from .periodic_signals import ImpulseTrain,PVCot
        from .system_algebra import parameter_domain,retain_domain
        domain=request['domain']
        if domain not in ('analog','digital'):raise ValueError('Dominio de sistema inválido.')
        expr=parse(expression)
        if not isinstance(expr,sp.Expr):
            raise ValueError('Ingresá una respuesta escalar de frecuencia. Para definir bandas usá una fórmula por tramos.')
        if expr.has(T,N,S,Z):raise ValueError('La respuesta en frecuencia usa w, en rad/muestra o rad/s según el dominio.')
        if expr.has(sp.DiracDelta,ImpulseTrain,PVCot):raise ValueError('Una distribución espectral requiere Fourier algebraica. La respuesta de un filtro usa valores ordinarios de H(w).')
        if expr in (sp.zoo,sp.nan,sp.oo,-sp.oo):raise ValueError('La respuesta no define un valor ordinario finito. Revisá la fórmula y sus condiciones.')
        validate_divisors(expr)
        pending=expr.has(sp.Sum,sp.Integral,sp.Derivative,sp.Limit)
        result=dict(operation=operation,domain=domain,model_kind='frequency',transfer=str(expr),factored=str(expr),evaluated=not pending,output_variable='w',frequency_units='rad/muestra' if domain=='digital' else 'rad/s',
            parameters=sorted(map(str,expr.free_symbols-{W})),scope='Respuesta en frecuencia definida directamente en w. No implica una transformada Z o Laplace en una región abierta ni una realización finita con coeficientes b/a.')
        return retain_domain(result,parameter_domain(expr,W))
    if operation == "system_formula":
        from .cas_engine import encode
        from .system_algebra import parameter_domain,retain_domain
        from .periodic_signals import ImpulseTrain, PVCot
        domain=request['domain']
        if domain not in ('analog','digital'):raise ValueError('Dominio de sistema inválido.')
        variable=S if domain=='analog' else Z
        raw=parse(expression)
        if not isinstance(raw,sp.Expr):
            raise ValueError('Ingresá una función de transferencia escalar en s o z.')
        if raw.has(T,N,W,Z if domain=='analog' else S):raise ValueError('Usá s para H(s) o z para H(z), sin variables temporales ni la variable del otro dominio.')
        restriction=parameter_domain(raw,variable)
        expr=sp.cancel(raw)
        if expr.has(sp.DiracDelta,ImpulseTrain,PVCot):raise ValueError('Una distribución corresponde a Fourier algebraica. H(s) y H(z) requieren valores ordinarios.')
        if expr.has(sp.zoo,sp.nan,sp.oo,-sp.oo):raise ValueError('La fórmula del sistema contiene un valor no finito.')
        if not expr.is_rational_function(variable):
            pending=expr.has(sp.Sum,sp.Integral,sp.Derivative,sp.Limit)
            result=dict(operation='system_formula',domain=domain,model_kind='expression',transfer=str(expr),factored=str(expr),evaluated=not pending,output_variable=str(variable),
                parameters=sorted(map(str,expr.free_symbols-{variable})),
                scope='Sistema conservado como expresión no racional. El análisis en frecuencia evalúa la fórmula y conserva las condiciones de origen. No se convierte automáticamente a coeficientes b/a ni se inventa una realización finita.')
            return retain_domain(result,restriction)
        numerator,denominator=sp.fraction(expr)
        b=sp.Poly(numerator,variable).all_coeffs();a=sp.Poly(denominator,variable).all_coeffs()
        advance=max(0,len(b)-len(a)) if domain=='digital' else 0
        if domain=='digital':b=[sp.S.Zero]*max(0,len(a)-len(b))+b
        result=_system_analysis(dict(domain=domain,b=b,a=a,advance=advance,impulse=request.get('impulse',False)),from_formula=True)
        result.update(transfer=str(expr),cas_encoded=encode(expr),factored=str(sp.factor(expr)),advance=advance,scope=('Expresión racional ingresada. Las potencias de z positivas y negativas se convierten algebraicamente; una fórmula sola no fija la ROC ni prueba estabilidad interna tras cancelaciones.' if domain=='digital' else 'Expresión racional en s. La fórmula no fija por sí sola causalidad ni prueba estabilidad interna tras cancelaciones.'))
        return retain_domain(result,restriction)
    if operation == "system_analysis":
        return _system_analysis(request)
    if operation == "laplace":
        from .expression_definition import prepare,attach
        from .cas_engine import encode
        from .laplace_algebra import convergence_condition,divergent_pole,roc_fields
        from .cas_integrals import NonintegrablePole

        definition=prepare(expression,T,'continuous',(sp.S.Zero,sp.oo),request.get('input_conditions',()),'unilateral_0minus');value=definition.integral_expression()
        if value.has(S,N,Z,W):raise ValueError('Laplace directa: ingresá x(t) usando t. Para una expresión en s elegí Inversa.')
        from .impulse_pairs import unilateral_laplace
        try:
            result, plane, condition = unilateral_laplace(value, T, S)
        except NonintegrablePole as error:
            return divergent_pole(definition,value,error,bilateral=False)
        scope = "Laplace unilateral: se integra desde 0− hasta infinito. El soporte anterior a cero queda fuera de la integral."
        region = convergence_condition(plane,sp.oo)
        empty = condition is sp.false or region is sp.false
        if empty:
            scope = "La integral unilateral no converge. Revisá las singularidades y el crecimiento de la señal para t≥0."
        answer = {"operation":"Laplace unilateral", "result":str(result), "convergence_abscissa":str(plane),
                  "condition":str(condition), "output_variable":"s",
                  "scope":scope,
                  "evaluated":not empty and not result.has(sp.LaplaceTransform,sp.Integral,sp.oo,sp.zoo,sp.nan),
                  "convergence_empty":empty}
        if answer['evaluated']:
            answer.update(roc_fields(plane,sp.oo),roc_condition_encoded=encode(region))
            answer['convergence'] = answer['roc']
        elif not empty and plane == -sp.oo:
            answer['convergence_abscissa'] = 'No determinada'
            answer['convergence'] = 'No determinada'
        return attach(answer,definition,exact=result,condition=sp.And(condition,region))
    if operation == "inverse_laplace":
        from .cas_engine import encode

        value=scalar_formula(expression)
        if value.has(T,N,Z,W):raise ValueError('Laplace inversa: ingresá X(s) usando s. Para una expresión en t elegí Directa.')
        from .laplace_impulse_inverse import inverse_impulse_laplace

        train=inverse_impulse_laplace(value,S,T,unilateral=True)
        if train is not None:
            waveform,lower,_=train
            return {'operation':'Laplace inversa','result':str(waveform),'cas_encoded':encode(waveform),
                    'output_variable':'t','evaluated':True,'method':'impulse_geometric_series',
                    'convergence_abscissa':str(lower),
                    'scope':'La serie de desplazamientos se desarrolla desde t=0⁻. Cada término aporta un impulso con su área exacta.'}
        from .numeric_modes import laplace_numeric
        numeric_result=laplace_numeric(value,S,T)
        if numeric_result is not None:return numeric_result
        result = sp.inverse_laplace_transform(value, S, T)
        from .partial_fractions import coefficient_condition

        condition = coefficient_condition((result,),coordinate=T)
        return {"operation": "Laplace inversa", "result": str(result), "output_variable":"t", "cas_encoded":encode(result),
                "cas_domain_condition":encode(condition),
                "scope":"Se usa la convención unilateral. Para determinar una señal bilateral, elegí su región de convergencia.",
                "evaluated":not result.has(sp.InverseLaplaceTransform,sp.Integral,sp.zoo,sp.nan)}
    if operation == "z_finite":
        origin_value=sp.simplify(parse(str(request["origin"])))
        if not isinstance(origin_value,sp.Integer):raise ValueError("El primer índice debe ser un entero exacto.")
        origin=int(origin_value)
        if not len(request['samples']):raise ValueError('La transformada Z necesita al menos una muestra.')
        samples = [sp.Rational(str(real))+sp.I*sp.Rational(str(imag)) for real,imag in request["samples"]]
        ensure_working_set(len(samples), bytes_per_sample=1024, live_arrays=8)
        terms = [value*Z**(-(origin+index)) for index,value in enumerate(samples) if value != 0]
        result = sp.Add(*terms)
        support = [origin+index for index,value in enumerate(samples) if value != 0]
        from .expression_definition import Definition,attach
        sequence=sp.Add(*[value*sp.KroneckerDelta(N,origin+index) for index,value in enumerate(samples) if value!=0])
        definition=Definition("Secuencia finita",sequence,N,"discrete",(sp.Integer(origin),sp.Integer(origin+len(samples)-1)),conditions=tuple(request.get("input_conditions",())))
        return attach({"operation": "Z de registro finito", "result": str(result), "evaluated":True,"output_variable":"z",
                "roc_finite_plane": "Todo z finito salvo z=0" if support and max(support)>0 else "Todo z finito",
                "infinity_included": not support or min(support)>=0,
                "scope": "Cero fuera del soporte; los decimales representan las muestras almacenadas"},definition)
    if operation == "inverse_z":
        from .z_inverse import rational_prefix
        return rational_prefix(request)
    if operation=='ode_numerical':
        from .ode_equations import numerical
        return numerical(request)
    if operation == "ode":
        from .ode_equations import solve
        return solve(request)
    raise ValueError("Operación simbólica desconocida.")
