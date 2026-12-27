"""A Qt-independent application service for calculation and equation solving."""

from dataclasses import dataclass
import math

import numpy as np

from .execution import ExecutionContext
from .numeric_formula import MAX_FORMULA_LENGTH, compile_numeric_formula
from .numerical_calculus import DERIVATIVE_KINDS, MAX_AXES, differentiate, integrate_numeric
from .numerical_interpolation import MAX_INTERPOLATION_NODES, MAX_INTERPOLATION_POINTS, MAX_INLINE_PIECES, interpolate_samples
from .numerical_optimization import Constraint, optimize
from .numerical_pde import MAX_POISSON_AXIS, MAX_SPACE_NODES, FieldEvolution, evolve_field, solve_poisson
from .numerical_roots import solve_scalar_root, solve_system_root
from .operation_provenance import encoded_digest, settings_digest
from .result_journal import snapshot
from .result_summary import number

_SETTINGS = {
    'differentiate': {'kind','point','step','direction'},
    'integrate': {'bounds','size','points','atol','rtol','max_evaluations'},
    'root': {'initial','interval','derivative','xtol','rtol','ftol','max_iterations'},
    'system': {'initial','jacobian','xtol','ftol','max_evaluations'},
    'field': {'length','width','height','nodes','nodes_y','coefficient','dt','steps',
              'boundary','boundary_values','record_every'},
    'interpolate': {'nodes','samples','start','stop','count','extrapolate','degree','penalty'},
    'optimize': {'initial','bounds','gradient','hessian','constraints','tolerance',
                 'feasibility_tolerance','max_iterations','max_evaluations'},
}
_ROOT_REASONS = {
    'residual': 'Residuo dentro de tolerancia.',
    'no-sign-change': 'El intervalo carece de cambio de signo.',
    'step-with-large-residual': 'Paso o intervalo pequeño, con residuo aún fuera de tolerancia.',
    'iteration-limit': 'Se alcanzó el límite de iteraciones.',
    'singular-update': 'La pendiente para el próximo paso es singular.',
    'out-of-range-update': 'El próximo paso excede el rango numérico.',
    'evaluation-limit': 'Se alcanzó el límite de evaluaciones.',
    'solver-stopped': 'El método híbrido se detuvo con residuo fuera de tolerancia.',
}


def _freeze(value, depth=0, limit=MAX_AXES):
    if type(value) in (str,int,float):
        if isinstance(value,str) and len(value) > MAX_FORMULA_LENGTH:
            raise ValueError('Una opción de texto supera la longitud admitida.')
        if isinstance(value,float) and not math.isfinite(value):
            raise ValueError('Usá los textos inf o -inf para límites infinitos de integración.')
        if type(value) is int and value.bit_length() > 64:
            raise ValueError('Una opción entera excede el rango admitido.')
        return value
    if type(value) in (tuple,list) and depth < 2 and len(value) <= limit:
        return tuple(_freeze(item,depth+1) for item in value)
    raise ValueError('Una opción tiene dimensiones o tipo no admitidos.')


def _formula(source, count):
    aliases = ('x',) if count == 1 else ('x','y')
    compile_one = compile_numeric_formula(source,(*aliases,*(f'x{i+1}' for i in range(count))))
    return lambda *values: compile_one(*values[:len(aliases)],*values)


def _bound(value):
    if type(value) not in (int,float) and value not in ('-inf','inf'):
        raise ValueError('Usá límites reales o los textos inf y -inf.')
    return float(value)


@dataclass(frozen=True, slots=True)
class NumericalRequest:
    operation: str
    method: str
    expressions: tuple[str, ...]
    settings: tuple[tuple, ...]

    def __post_init__(self):
        if (not isinstance(self.operation,str) or self.operation not in _SETTINGS
                or not isinstance(self.method,str) or not self.method or len(self.method)>32):
            raise ValueError('La solicitud requiere una operación y un método.')
        minimum = 0 if self.operation=='interpolate' else 1
        if (not isinstance(self.expressions,(tuple,list)) or not minimum <= len(self.expressions) <= MAX_AXES
                or any(not isinstance(expr,str) or not expr.strip() or len(expr)>MAX_FORMULA_LENGTH
                       for expr in self.expressions)):
            raise ValueError('Ingresá una o más expresiones matemáticas de longitud válida.')
        if not isinstance(self.settings,(tuple,list)) or any(
            not isinstance(pair,(tuple,list)) or len(pair)!=2 or not isinstance(pair[0],str)
            for pair in self.settings
        ):
            raise ValueError('Las opciones requieren pares de nombre y valor.')
        settings = dict(self.settings)
        if len(settings) != len(self.settings) or settings.keys() - _SETTINGS[self.operation]:
            raise ValueError('Una opción está duplicada o no corresponde a la operación.')
        object.__setattr__(self,'expressions',tuple(self.expressions))
        frozen={}
        for key,value in settings.items():
            if key=='extrapolate' and type(value) is bool:
                frozen[key]=value
            else:
                limit=MAX_INTERPOLATION_NODES if self.operation=='interpolate' and key in ('nodes','samples') else MAX_AXES
                frozen[key]=_freeze(value,limit=limit)
        object.__setattr__(self,'settings',tuple(sorted(frozen.items())))

    def document(self):
        return {'schema':1,'operation':self.operation,'method':self.method,'expressions':list(self.expressions),
                'settings':snapshot(dict(self.settings),None)}

    @classmethod
    def from_document(cls,document):
        if (not isinstance(document,dict) or set(document) != {'schema','operation','method','expressions','settings'}
                or type(document['schema']) is not int or document['schema'] != 1
                or not isinstance(document['settings'],dict)):
            raise ValueError('La solicitud de cálculo numérico requiere el esquema 1.')
        return cls(document['operation'],document['method'],document['expressions'],
                   tuple(document['settings'].items()))


@dataclass(frozen=True, slots=True)
class NumericalExecution:
    result: object
    document: dict
    digest: str


def _calculate(request, options, ctx):
    operation, method = request.operation,request.method
    if operation == 'field':
        return _field(request,options,ctx)
    if operation == 'interpolate':
        return _interpolate(request,options,ctx)
    if operation == 'optimize':
        return _optimization(request,options,ctx)
    if operation == 'root':
        if len(request.expressions) != 1:
            raise ValueError('La búsqueda escalar requiere una expresión.')
        derivative = options.pop('derivative',None)
        return solve_scalar_root(_formula(request.expressions[0],1),method=method,context=ctx,
                                 derivative=None if derivative is None else _formula(derivative,1),**options)
    location = {'differentiate':'point','integrate':'bounds','system':'initial'}[operation]
    if location not in options or not isinstance(options[location],tuple):
        raise ValueError('Completá las coordenadas, el intervalo o la estimación inicial.')
    domain = options.pop(location)
    dimensions = len(domain)
    if not 1 <= dimensions <= MAX_AXES:
        raise ValueError('La dimensión del problema no está dentro del perfil.')
    if operation == 'system' and (method != 'hybrid' or len(request.expressions) != dimensions):
        raise ValueError('El método híbrido requiere una ecuación por incógnita.')
    evaluators = [_formula(source,dimensions) for source in request.expressions]
    if operation == 'differentiate':
        kind = options.pop('kind', 'gradient')
        if kind not in DERIVATIVE_KINDS:
            raise ValueError('La variante de derivación no está disponible.')
        if kind != 'jacobian' and len(evaluators) != 1:
            raise ValueError('La operación requiere una única expresión escalar.')
        function = (lambda *values:[fn(*values) for fn in evaluators]) if kind=='jacobian' else evaluators[0]
        return differentiate(function,domain,kind=kind,method=method,context=ctx,**options)
    if operation == 'integrate':
        if len(evaluators) != 1 or any(not isinstance(pair,tuple) or len(pair)!=2 for pair in domain):
            raise ValueError('Ingresá una expresión y un par de límites por variable.')
        bounds = tuple(tuple(map(_bound,pair)) for pair in domain)
        return integrate_numeric(evaluators[0],bounds,method=method,context=ctx,**options)
    entries = options.pop('jacobian',None)
    jac = None
    if entries is not None:
        if not isinstance(entries,tuple) or len(entries)!=dimensions or any(
            not isinstance(row,tuple) or len(row)!=dimensions for row in entries
        ):
            raise ValueError('El Jacobiano requiere una matriz cuadrada de fórmulas.')
        derivatives = [[_formula(value,dimensions) for value in row] for row in entries]
        jac = lambda *values:[[evaluate(*values) for evaluate in row] for row in derivatives]
    return solve_system_root(lambda *values:[fn(*values) for fn in evaluators],domain,context=ctx,jacobian=jac,**options)


def _field(request,options,ctx):
    equation = request.method
    expected = {'heat':1,'wave':2,'laplace':1,'poisson':2}
    if equation not in expected or len(request.expressions)!=expected[equation]:
        raise ValueError('La ecuación requiere fórmulas de estado inicial, velocidad, fuente o contorno según corresponda.')
    time_dependent = equation in ('heat','wave')
    limit = MAX_SPACE_NODES if time_dependent else MAX_POISSON_AXIS
    nodes = options.pop('nodes',None)
    rows = options.pop('nodes_y',None) if not time_dependent else None
    if (type(nodes) is not int or not 3<=nodes<=limit
            or (not time_dependent and (type(rows) is not int or not 3<=rows<=limit))):
        raise ValueError(f'Ingresá de 3 a {limit} nodos por eje.')
    axes = ('length',) if time_dependent else ('width','height')
    if not all(name in options for name in axes):
        raise ValueError('Completá la longitud o el ancho y el alto del dominio.')
    if time_dependent and not {'coefficient', 'dt', 'steps'} <= options.keys():
        raise ValueError('Completá el coeficiente, el paso temporal y la cantidad de pasos.')
    try:
        sizes = [float(options[name]) for name in axes]
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('Las dimensiones del dominio deben ser positivas y finitas.') from exc
    if not all(math.isfinite(value) and value>0 for value in sizes):
        raise ValueError('Las dimensiones del dominio deben ser positivas y finitas.')
    functions = [_formula(source,len(axes)) for source in request.expressions]
    x = np.linspace(0,sizes[0],nodes)

    def sample():
        if time_dependent:
            fields = [np.empty(nodes,dtype=complex) for _ in functions]
            for field,function in zip(fields,functions,strict=True):
                for i,value in enumerate(x):
                    if i%128==0:ctx.checkpoint()
                    field[i]=function(value)
            return fields
        y = np.linspace(0,sizes[1],rows)
        source,boundary = np.zeros((rows,nodes),dtype=complex),np.zeros((rows,nodes),dtype=complex)
        for j,ordinate in enumerate(y):
            ctx.checkpoint()
            if j in (0,rows-1):
                boundary[j]=[functions[-1](value,ordinate) for value in x]
            else:
                boundary[j,0],boundary[j,-1] = functions[-1](x[0],ordinate),functions[-1](x[-1],ordinate)
                if equation=='poisson':
                    source[j,1:-1] = [functions[0](value,ordinate) for value in x[1:-1]]
        return source,boundary

    fields = ctx.run(sample,work_bytes=4096+64*nodes*(rows or 1))
    if time_dependent:
        return evolve_field(equation,fields[0],velocity=fields[1] if equation=='wave' else None,context=ctx,**options)
    return solve_poisson(*fields,context=ctx,**options)


def _interpolate(request,options,ctx):
    if request.expressions:
        raise ValueError('La interpolación recibe pares de nodo y muestra.')
    nodes=options.pop('nodes',None)
    pairs=options.pop('samples',None)
    if (not isinstance(nodes,tuple) or not isinstance(pairs,tuple) or len(nodes)!=len(pairs) or len(nodes)<2
            or any(type(node) not in (int,float) for node in nodes)
            or any(not isinstance(pair,tuple) or len(pair)!=2 or any(type(part) not in (int,float) for part in pair)
                   for pair in pairs)):
        raise ValueError('Cargá nodos reales y pares [real, imaginaria] para sus muestras.')
    count=options.pop('count',501)
    start,stop=_bound(options.pop('start',nodes[0])),_bound(options.pop('stop',nodes[-1]))
    if type(count) is not int or not 2<=count<=MAX_INTERPOLATION_POINTS or not all(map(math.isfinite,(start,stop,stop-start))) or start>=stop:
        raise ValueError('La cuadrícula requiere un intervalo creciente y entre 2 y 100.000 puntos.')
    q=np.linspace(start,stop,count)
    if np.any(np.diff(q)<=0):
        raise ValueError('El intervalo no permite distinguir las consultas con esta precisión.')
    return interpolate_samples(nodes,tuple(complex(*pair) for pair in pairs),q,
                               method=request.method,context=ctx,**options)


def _optimization(request,options,ctx):
    method=request.method
    initial=options.get('initial',())
    size=1 if method=='bounded' else len(initial) if isinstance(initial,tuple) else 0
    if not 1<=size<=MAX_AXES:
        raise ValueError('Cargá una estimación inicial por variable.')
    if method!='least_squares' and len(request.expressions)!=1:
        raise ValueError('El método requiere una sola función objetivo.')
    objectives=[_formula(expr,size) for expr in request.expressions]
    objective=(lambda *x:[fn(*x) for fn in objectives]) if method=='least_squares' else objectives[0]
    bounds=options.pop('bounds',None)
    if bounds is not None:
        if not isinstance(bounds,tuple) or len(bounds)!=size or any(not isinstance(row,tuple) or len(row)!=2 for row in bounds):
            raise ValueError('Cargá un par de límites por variable.')
        options['bounds']=tuple(tuple(map(_bound,row)) for row in bounds)
    constraints=options.pop('constraints',())
    if not isinstance(constraints,tuple) or any(not isinstance(row,tuple) or len(row)!=2
                                                or row[0] not in ('eq','ineq') for row in constraints):
        raise ValueError('Las restricciones requieren tipo eq o ineq y una fórmula.')
    options['constraints']=tuple(Constraint(_formula(expr,size),kind) for kind,expr in constraints)
    gradient=options.pop('gradient',None)
    if gradient is not None:
        if not isinstance(gradient,tuple) or len(gradient)!=size:
            raise ValueError('Cargá una expresión de gradiente por variable.')
        slopes=[_formula(expr,size) for expr in gradient]
        options['gradient']=lambda *x:[fn(*x) for fn in slopes]
    hessian=options.pop('hessian',None)
    if hessian is not None:
        if not isinstance(hessian,tuple) or len(hessian)!=size or any(not isinstance(row,tuple) or len(row)!=size for row in hessian):
            raise ValueError('El Hessiano requiere una matriz cuadrada de fórmulas.')
        second=[[_formula(expr,size) for expr in row] for row in hessian]
        options['hessian']=lambda *x:[[fn(*x) for fn in row] for row in second]
    return optimize(objective,method=method,context=ctx,**options)


def _summary(result, operation):
    if operation=='optimize':
        lines=['Convergencia local acreditada' if result.converged else 'Candidato con diagnóstico',
               'Punto · '+', '.join(map(number,result.point)),'Objetivo · '+number(result.objective),
               'Violación máxima de restricciones · '+number(result.violation),
               f'Evaluaciones del objetivo · {result.evaluations}',result.reason]
        if result.stationarity is not None:
            lines.append('Residuo de estacionariedad proyectado · '+number(result.stationarity))
        if result.minimum_curvature is not None:
            lines.append('Menor autovalor del Hessiano · '+number(result.minimum_curvature))
        if result.dual_violation is not None:
            lines += ['Violación de signo de multiplicadores · '+number(result.dual_violation),
                      'Residuo de complementariedad · '+number(result.complementarity)]
        lines.append('El diagnóstico corresponde al punto y método evaluados. La estacionariedad por sí sola no determina si el punto es un mínimo.')
        return '\n\n'.join(lines)
    if operation=='interpolate':
        lines=['Aproximación polinómica' if result.method=='polynomial' else 'Interpolación de datos',
               'Residuo máximo en los nodos · '+number(result.node_residual),
               'Razón entre separaciones mínima y máxima · '+number(result.node_spacing_ratio),
               f'Puntos fuera del intervalo · {np.count_nonzero(result.extrapolated)}']
        if result.condition is not None:
            lines.append('Condición del ajuste · '+number(result.condition))
        return '\n\n'.join(lines+list(result.warnings))
    if operation=='field':
        if isinstance(result,FieldEvolution):
            lines=[f'Campo de {result.equation}',f'Nodos espaciales · {len(result.space)}',
                   f'Cuadros guardados · {len(result.time)}',f'Paso temporal · {number(result.dt)} s',
                   f'Relación de estabilidad · {number(result.cfl)} / {number(result.cfl_limit)}',
                   'El resultado es una aproximación del campo en nodos espaciales e instantes discretos.']
            if result.mass is not None:
                lines.append('Cambio de la integral espacial · '+number(result.mass[-1]-result.mass[0]))
            return '\n\n'.join(lines)
        return ('Campo en un rectángulo con contorno Dirichlet\n\n'
                f'Malla · {len(result.x)} × {len(result.y)}\n\n'
                f'Residuo máximo del operador discreto · {number(result.residual_max)}\n\n'
                f'Residuo relativo · {number(result.residual_relative)}\n\n'
                'El resultado es una aproximación del campo en los nodos de la malla.')
    evaluations = f'Evaluaciones de la función · {result.evaluations}'
    if operation == 'differentiate':
        return ('Derivación numérica\n\n'+evaluations+'\n\n'
                f'Mayor indicador de refinamiento · {number(float(np.max(result.indicator)))}')
    if operation == 'integrate':
        details = [result.reason,evaluations]
        if result.value is not None:
            details += ['Integral aproximada · '+number(result.value),'Indicador de error · '+number(result.indicator)]
        if result.coarse_value is not None:
            details.append('Aproximación en la malla inicial · '+number(result.coarse_value))
        return '\n\n'.join(details)
    status = 'Raíz dentro de tolerancia' if result.converged else 'Estimación sin convergencia acreditada'
    lines = [status,_ROOT_REASONS[result.reason],evaluations,
             'Estimación · '+', '.join(map(number,result.estimate)),
             'Residuo máximo · '+number(float(np.max(abs(result.residual))))]
    if result.iterations is not None:
        lines.append(f'Iteraciones · {result.iterations}')
    return '\n\n'.join(lines)


def run_numerical(request, *, context=None):
    ctx = context if context is not None else ExecutionContext()
    ctx.checkpoint()
    result = _calculate(request,dict(request.settings),ctx)
    request_doc = request.document()
    entries = (result.coordinates.size if request.operation in ('root','system')
               else result.values.size if request.operation in ('field','interpolate')
               else result.history.size if request.operation=='optimize' else 256)
    if request.operation=='interpolate':
        entries+=3*result.model.nodes.size+result.model.coefficients.size
    with ctx.reserve(4096+384*entries):
        document = {'schema':1,'kind':'numerical-method','request':request_doc,
                    'request_sha256':settings_digest(request_doc),'result':snapshot(result,None),
                    'report':_summary(result,request.operation)}
        if request.operation=='interpolate':
            model=result.model
            if model.piece_count<=MAX_INLINE_PIECES:
                document['result'].update(model.expression_fields())
            else:
                document['result'].update(scope=model.scope(),evaluated=False)
        return NumericalExecution(result,document,encoded_digest('calculation',document,ctx.checkpoint))


def store_numerical(project, execution, *, context=None, tool=None, source_proofs=()):
    ctx = context if context is not None else ExecutionContext()
    sources=dict(source_proofs)
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        title='Interpolación y ajuste' if execution.document['request']['operation']=='interpolate' else 'Método numérico'
        return staged.add(execution.document,title=title,
                          operation=execution.document['request']['operation'],tool=tool,parents=sources,
                          verification=(execution.digest,tuple(sources.values()),ctx.checkpoint))
