"""General worksheet CAS, using mathematical ASTs and an isolated SymPy worker."""
import ast,io,math,re,tokenize
import sympy as sp
from sympy.core.function import FunctionClass,AppliedUndef
from sympy.core.relational import Relational
from sympy.functions.special.hyper import TupleArg
from sympy.integrals.risch import NonElementaryIntegral
from .resources import ensure_working_set
from .impulse_pairs import impulse
from .cas_domains import bare, substitute, scoped_result, intrinsic_system_domain, function_domain
from .cas_calculus import (characteristic, compare, eigenvectors, gradient, hessian, jacobian, linear_solve, matrix_rank_condition,
                           numeric_root_seed)
from .cas_result_status import classify, explicit_function
from .cas_algebra import COMPLEX_COMMANDS, POLYNOMIAL_COMMANDS
from .cas_dft import COMMANDS as FINITE_FOURIER_COMMANDS
from .cas_series import COMMANDS as SERIES_COMMANDS
from .cas_transforms import COMMANDS as TRANSFORM_COMMANDS
from .cas_signal_products import FORMULA_COMMANDS as SIGNAL_FORMULAS, SAMPLE_COMMANDS as SIGNAL_RECORDS
from .cas_lti import COMMANDS as LTI_COMMANDS
from .cas_equations import COMMANDS as LINEAR_EQUATIONS
from .cas_states import COMMANDS as STATE_COMMANDS
from .chebyshev_basis import symbolic_term


SERIALIZED_CONSTANTS={name:getattr(sp,name) for name in ('EulerGamma','Catalan','GoldenRatio','TribonacciConstant')}


CONSTANTS={'pi':sp.pi,'e':sp.E,'i':sp.I,'j':sp.I,'oo':sp.oo,'infinity':sp.oo,
    'zoo':sp.zoo,'nan':sp.nan,'true':sp.true,'false':sp.false,
    'reals':sp.S.Reals,'complexes':sp.S.Complexes,'integers':sp.S.Integers,
    'naturals':sp.S.Naturals,'naturals0':sp.S.Naturals0,'emptyset':sp.S.EmptySet,
    **{name.lower():value for name,value in SERIALIZED_CONSTANTS.items()}}
FUNCTIONS={name:getattr(sp,name) for name in ('sin','cos','tan','asin','acos','atan','atan2',
    'sinh','cosh','tanh','asinh','acosh','atanh','exp','expint','log','polylog','lerchphi','sqrt','factorial','binomial','gamma','erf','erfc','erfi',
    'simplify','expand','factor','cancel','together','apart','trigsimp','expand_trig','powsimp',
    'diff','integrate','limit','series','summation','product','dsolve','nsolve','laplace_transform','inverse_laplace_transform',
    'gcd','lcm','factorint','floor','ceiling','sign','conjugate')}
FUNCTIONS.update({'sinc':lambda x:sp.Piecewise((sp.S.One,sp.Eq(x,0)),(sp.sin(sp.pi*x)/(sp.pi*x),True)),'abs':sp.Abs,'ln':sp.log,'re':sp.re,'im':sp.im,'conj':sp.conjugate,
    'arg':sp.arg,'min':sp.Min,'max':sp.Max,'mod':sp.Mod,'ceil':sp.ceiling,'and':sp.And,'or':sp.Or,'not':sp.Not,'piecewise':sp.Piecewise,'where':lambda condition,value,otherwise:sp.Piecewise((value,condition),(otherwise,True)),'heaviside':sp.Heaviside,'diracdelta':impulse,'dirac':impulse,'impulse':impulse,
    'step':lambda value:sp.Heaviside(value,1),'kroneckerdelta':sp.KroneckerDelta,
    'integral':sp.Integral,'derivative':sp.Derivative,'sum':sp.summation,'prod':sp.product,
    'matrix':sp.Matrix,'vector':lambda value:sp.Matrix(value),'det':lambda a:a.det(),
    'inv':lambda a:a.inv(),'transpose':lambda a:a.T,'rank':lambda a:sp.Integer(a.rank()),
    'trace':lambda a:a.trace(),'eigenvalues':lambda a:a.eigenvals(),'nullspace':lambda a:a.nullspace(),
    'rref':lambda a:a.rref(),'diag':sp.diag,'eye':sp.eye,'zeros':sp.zeros,'ones':sp.ones,
    'eq':lambda a,b:sp.Eq(a,b,evaluate=False),'ne':lambda a,b:sp.Ne(a,b,evaluate=False)})
FUNCTIONS.update({'int':sp.integrate,'derive':sp.diff,'chebyshevt':symbolic_term,
    'gradient':gradient,'jacobian':jacobian,'hessian':hessian,'charpoly':characteristic,'eigenvectors':eigenvectors,
    'linear_solve':linear_solve,'compare':compare,
    'trig2exp':lambda value: value.applyfunc(lambda entry:entry.rewrite(sp.exp)) if isinstance(value,sp.MatrixBase) else value.rewrite(sp.exp),
    'exp2trig':lambda value:value.replace(lambda v:v.func==sp.exp,lambda v:sp.cos(v.args[0]/sp.I)+sp.I*sp.sin(v.args[0]/sp.I))})
from .hyperbolic import symbolic_functions
FUNCTIONS.update(symbolic_functions())
FUNCTIONS.update({name.lower():getattr(sp,name) for name in ('Ei','Si','Ci','fresnelc','fresnels')})
from .periodic_signals import ImpulseTrain, PVCot, SYMBOLIC_FUNCTIONS as periodic_functions
FUNCTIONS.update(periodic_functions)
SCOPED_COMMANDS=TRANSFORM_COMMANDS.keys() | SERIES_COMMANDS | SIGNAL_FORMULAS | LTI_COMMANDS | LINEAR_EQUATIONS | STATE_COMMANDS
SPECIAL={'assume','solve','solve_real','linsolve','solve_in','poly_roots','approx','evalf','exact','subst','purge','ans'} | SCOPED_COMMANDS | FINITE_FOURIER_COMMANDS | SIGNAL_RECORDS | POLYNOMIAL_COMMANDS | COMPLEX_COMMANDS
NAME=re.compile(r'[A-Za-z][A-Za-z0-9_]*\Z')


def empty_state():return {'version':1,'variables':{},'functions':{},'results':{},'ans':None,'assumptions':{}}


# Only mathematical SymPy constructors are accepted when restoring worker state.
# No eval, pickle, parse_expr or sympify is applied to user/state strings.
HEADS={name:value for name,value in vars(sp).items() if isinstance(value,type) and issubclass(value,sp.Basic)}
HEADS.update(MutableDenseMatrix=sp.MutableDenseMatrix,ImmutableDenseMatrix=sp.ImmutableDenseMatrix)
HEADS[sp.CRootOf.__name__]=sp.CRootOf
HEADS['ImpulseTrain']=ImpulseTrain
HEADS['PVCot']=PVCot
from sympy.functions.elementary.piecewise import ExprCondPair
HEADS['ExprCondPair']=ExprCondPair
HEADS['TupleArg']=TupleArg
HEADS['NonElementaryIntegral']=NonElementaryIntegral


def _read_mapping(node, visit):
    """Validate keys after mathematical evaluation, before any value is lost."""
    result={}
    for key,item in zip(node.keys,node.values):
        if key is None:
            raise ValueError('Escribí cada reemplazo como clave: valor.')
        name=visit(key)
        try:
            repeated=name in result
        except TypeError as exc:
            raise ValueError('La clave debe ser inmutable. Usá un símbolo o un número.') from exc
        if repeated:
            raise ValueError('Hay claves matemáticas repetidas. Asigná un único valor a cada clave.')
        result[name]=visit(item)
    return result


def restore(source):
    tree=ast.parse(source,mode='eval');ensure_working_set(sum(1 for _ in ast.walk(tree)),bytes_per_sample=512,live_arrays=4)
    def visit(node):
        if isinstance(node,ast.Constant) and isinstance(node.value,(int,float,bool)):
            if isinstance(node.value,float) and not math.isfinite(node.value):raise ValueError('Estado numérico no finito.')
            return node.value
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):return -visit(node.operand)
        if isinstance(node,(ast.List,ast.Tuple)):
            values=[visit(item) for item in node.elts];return values if isinstance(node,ast.List) else tuple(values)
        if isinstance(node,ast.Dict):return _read_mapping(node,visit)
        if isinstance(node,ast.Name):
            if node.id in SERIALIZED_CONSTANTS:return SERIALIZED_CONSTANTS[node.id]
            if node.id.lower() in CONSTANTS:return CONSTANTS[node.id.lower()]
        if isinstance(node,ast.Call):
            if isinstance(node.func,ast.Name) and node.func.id in ('Symbol','Dummy','Function','Float'):
                if not node.args or not isinstance(node.args[0],ast.Constant) or not isinstance(node.args[0].value,str):raise ValueError('Estado simbólico inválido.')
                text=node.args[0].value
                if node.func.id=='Float':
                    if not re.fullmatch(r'[+\-0-9.eE]+',text):raise ValueError('Decimal inválido.')
                elif not re.fullmatch(r'_?[A-Za-z][A-Za-z0-9_]*',text):raise ValueError('Nombre simbólico inválido.')
                kwargs={item.arg:visit(item.value) for item in node.keywords}
                if any(key is None or key.startswith('_') for key in kwargs):raise ValueError('Estado simbólico inválido.')
                if node.func.id!='Float' and any(not isinstance(value,bool) and not (node.func.id=='Dummy' and key=='dummy_index' and isinstance(value,int)) for key,value in kwargs.items()):raise ValueError('Supuesto inválido.')
                return getattr(sp,node.func.id)(text,*[visit(arg) for arg in node.args[1:]],**kwargs)
            fn=HEADS.get(node.func.id) if isinstance(node.func,ast.Name) else visit(node.func)
            if fn is None or not (isinstance(node.func,ast.Name) or isinstance(fn,FunctionClass)):raise ValueError('Constructor simbólico no disponible.')
            if node.keywords:raise ValueError('Estado simbólico inválido.')
            args=[visit(arg) for arg in node.args]
            # srepr omits evaluate=False. Replaying an equation must not
            # collapse its two sides into a truth value on worksheet reload.
            if fn in (sp.Eq,sp.Ne,sp.Lt,sp.Le,sp.Gt,sp.Ge):
                return fn(*args,evaluate=False)
            return fn(*args)
        raise ValueError('El estado contiene una construcción no matemática.')
    return visit(tree.body)


def encode(value):
    if isinstance(value,dict):return '{'+','.join(encode(k)+':'+encode(v) for k,v in value.items())+'}'
    if isinstance(value,list):return '['+','.join(encode(v) for v in value)+']'
    if isinstance(value,tuple):return '('+','.join(encode(v) for v in value)+(',' if len(value)==1 else '')+')'
    if isinstance(value,sp.MatrixBase):
        # Matrix entries already hold canonical SymPy trees. Skip the second
        # ordering pass on every sum while keeping the same constructors.
        return sp.srepr(value,order='none')
    return sp.srepr(value)


def normalize(source,functions,variables):
    source=source.strip().rstrip(';').replace('π',' pi ').replace('∞',' oo ').replace('−','-').replace('×','*').replace('÷','/').replace('²','^2').replace('³','^3').replace('^','**')
    source=re.sub(r'(?<![<>=!:])=(?!=)','==',source)
    raw=list(tokenize.generate_tokens(io.StringIO(source).readline))
    if sum(token.type==tokenize.NEWLINE for token in raw)>1:raise ValueError('Usá una expresión por entrada. Para partir una fórmula en líneas, mantenela dentro de paréntesis o corchetes.')
    tokens=[token for token in raw if token.type not in (tokenize.NL,tokenize.NEWLINE,tokenize.INDENT,tokenize.DEDENT,tokenize.ENDMARKER)]
    result=[];previous=None
    for token in tokens:
        if previous is not None:
            left=previous.type in (tokenize.NUMBER,tokenize.NAME) or previous.string in (')',']')
            right=token.type in (tokenize.NUMBER,tokenize.NAME) or token.string=='('
            call=previous.type==tokenize.NAME and previous.string.lower() not in CONSTANTS and token.string=='(' and (previous.string.lower() in FUNCTIONS or previous.string.lower() in SPECIAL or previous.string in functions or previous.string not in variables and previous.string not in {'x','t','s','z','n','w','k'})
            boolean=previous.string in ('and','or','not') or token.string in ('and','or','not')
            if left and right and not call and not boolean:result.append((tokenize.OP,'*'))
        result.append((token.type,token.string));previous=token
    return tokenize.untokenize(result)


class Calculator:
    def __init__(self,state):
        self.state=state;self.variables={name:restore(value) for name,value in state['variables'].items()}
        self.functions={name:(value['parameters'],restore(value['body'])) for name,value in state['functions'].items()}
        self.assumptions=state.setdefault('assumptions',{});self.assumption_changes=set()
        self.contexts=[];self.domain_restrictions=[];self.referenced_axes=set();self.coordinate_symbols={}
        self.locals={};self.undefined=set();self._resolving=set();self.numeric_root=False;self.approximation_requested=False
        self.frequency_axis_removed=False;self.removed_coordinates=set()
        self.operation_notices=[]
        self.display_form=None
        self._resolved={}

    def resolve(self,value):
        if isinstance(value,list):return [self.resolve(v) for v in value]
        if isinstance(value,tuple):return tuple(self.resolve(v) for v in value)
        if isinstance(value,dict):return {self.resolve(k):self.resolve(v) for k,v in value.items()}
        if isinstance(value,(sp.Basic,sp.MatrixBase)):
            replacements={symbol:self.name(symbol.name) for symbol in value.free_symbols}
            if any(old!=new for old,new in replacements.items()):value=substitute(value,list(replacements.items()))
        return value

    def resolve_condition(self,condition,parameters=None):
        """Resolve hidden operands through the same path as visible symbols."""
        parameters=parameters or {}
        replacements=[]
        for symbol in sorted(condition.free_symbols,key=sp.default_sort_key):
            if symbol in parameters:
                value=parameters[symbol]
            elif symbol.name in self.variables and symbol.name not in self.locals:
                value=self.name(symbol.name)
            else:
                continue
            if not isinstance(value,sp.Expr):
                raise ValueError('La condición de dominio requiere un valor escalar para '+symbol.name+'.')
            replacements.append((symbol,bare(value)))
        # A global value introduced here can contain a symbol with the
        # same name as a formal parameter. Substitute both simultaneously.
        resolved=bare(substitute(condition,replacements))
        # Simplification can remove an operand from the value entirely.
        # Its current assumptions still constrain reuse of the old formula.
        assumed={s:self.name(s.name) for s in resolved.free_symbols
                 if s.name in self.assumptions and s.name not in self.variables and s.name not in self.locals}
        if assumed:
            if resolved.xreplace(assumed) is sp.false:
                return sp.false
            from .cas_assumptions import solution_domain
            for term in sp.And.make_args(resolved):
                if isinstance(term,sp.Contains) and term.args[0] in assumed:
                    current=solution_domain(assumed[term.args[0]],self.assumptions)
                    if current.intersect(term.args[1]) is sp.EmptySet:
                        return sp.false
        return resolved

    def recall_domain(self,context):
        self.contexts.append(context)
        from .cas_context import coordinate_domain
        coordinate=context.get('coordinate_variable')
        domain=coordinate_domain(coordinate)
        if domain is not None:
            symbol=sp.Symbol(coordinate)
            value=self.name(coordinate) if coordinate in self.variables and coordinate not in self.locals else symbol
            if not isinstance(value,sp.Expr):
                raise ValueError('La coordenada '+coordinate+' requiere un valor escalar.')
            self.domain_restrictions.append(sp.Contains(bare(value),domain))
        if context.get('domain_condition'):
            condition=restore(context['domain_condition'])
        elif context.get('frequency_condition') not in (None,'True'):
            from .symbolic import parse
            condition=bare(parse(context['frequency_condition']))
        else:return
        self.domain_restrictions.append(self.resolve_condition(condition))

    def name(self,name):
        if name=='w':self.referenced_axes.add(name)
        if name in self.locals:return self.locals[name]
        if name.lower() in CONSTANTS:return CONSTANTS[name.lower()]
        if name.lower()=='ans':
            if self.state['ans'] is None:raise ValueError('Todavía no hay un resultado para ans.')
            self.recall_domain(self.state.get('result_contexts',{}).get(str(self.state['ans']),{}))
            return self.resolve(restore(self.state['results'][str(self.state['ans'])]))
        if re.fullmatch(r'r[0-9]+',name):
            if name[1:] not in self.state['results']:raise ValueError(name+' no tiene un resultado válido.')
            self.recall_domain(self.state.get('result_contexts',{}).get(name[1:],{}))
            return self.resolve(restore(self.state['results'][name[1:]]))
        if not NAME.fullmatch(name):raise ValueError('Usá nombres de letras, números y guion bajo, comenzando con una letra.')
        if name in self.variables:
            if name in self._resolving:raise ValueError('Hay una definición circular en '+name+'. Purgá ese nombre antes de usarlo.')
            # Dependencies may appear both in a formula and in its domain.
            # Replay the condition inside each argument's own logical scope.
            key=(name,tuple(self.locals.items()))
            if key in self._resolved:
                value,condition=self._resolved[key]
                self.domain_restrictions.append(condition)
                return value
            self._resolving.add(name)
            try:
                first=len(self.domain_restrictions)
                self.recall_domain(self.state.get('name_contexts',{}).get(name,{}))
                value=self.resolve(self.variables[name])
                condition=sp.And(*self.domain_restrictions[first:])
                self.domain_restrictions[first:]=[condition]
                self._resolved[key]=(value,condition)
                return value
            finally:self._resolving.remove(name)
        from .cas_assumptions import symbol,solution_domain
        value=self.coordinate_symbols.get(name) if name not in self.assumptions else None
        if value is None:value=symbol(name,self.assumptions)
        if name in self.assumptions:
            self.domain_restrictions.append(sp.Contains(sp.Symbol(name),solution_domain(value,self.assumptions)))
        return value

    def parse(self,source):
        self._resolved.clear()
        source=normalize(source,self.functions,self.variables)
        try:tree=ast.parse(source,mode='eval')
        except SyntaxError as exc:raise ValueError('Revisá paréntesis y operadores. Usá una expresión por cálculo y := para asignar.') from exc
        ensure_working_set(sum(1 for _ in ast.walk(tree)),bytes_per_sample=1024,live_arrays=8)
        from .cas_context import coordinate_domain
        for node in ast.walk(tree):
            if not isinstance(node,ast.Name):continue
            name=node.id
            if name.lower()=='ans' or re.fullmatch(r'r[0-9]+',name):
                cell=self.state.get('ans') if name.lower()=='ans' else name[1:]
                context=self.state.get('result_contexts',{}).get(str(cell),{})
            else:context=self.state.get('name_contexts',{}).get(name,{})
            coordinate=context.get('coordinate_variable')
            domain=coordinate_domain(coordinate)
            if domain is not None:
                self.coordinate_symbols[coordinate]=sp.Symbol(coordinate,integer=True) if domain is sp.S.Integers else sp.Symbol(coordinate,real=True)
        from .scalar_expression import exact_decimal as decimal
        def collect(node):
            start=len(self.domain_restrictions)
            value=visit(node)
            condition=sp.And(*self.domain_restrictions[start:])
            del self.domain_restrictions[start:]
            return value,condition

        def scoped_arguments(key,nodes):
            if key not in {'integrate','int','integral','sum','summation','prod','product'} or len(nodes)<2:
                return [collect(arg) for arg in nodes]
            # A definite iterator owns its symbol, even when the worksheet has
            # assigned a value to the same spelling. Limits are evaluated in
            # the surrounding scope, from outermost to innermost.
            limits=list(nodes[1:]);flat=len(nodes)==4 and isinstance(nodes[1],ast.Name)
            if flat:limits=[ast.Tuple(elts=limits)]
            outer=self.locals;self.locals=outer.copy();prepared=[]
            try:
                for limit in reversed(limits):
                    if isinstance(limit,(ast.Tuple,ast.List)) and len(limit.elts)==3 and isinstance(limit.elts[0],ast.Name):
                        name=limit.elts[0].id
                        lower,lo_domain=collect(limit.elts[1]);upper,hi_domain=collect(limit.elts[2])
                        index=sp.Symbol(name,integer=True) if key in {'sum','summation','prod','product'} else sp.Symbol(name)
                        self.locals[name]=index
                        prepared.append(((index,lower,upper),sp.And(lo_domain,hi_domain)))
                    else:prepared.append(collect(limit))
                return [collect(nodes[0]),*reversed(prepared)]
            finally:self.locals=outer

        def visit(node):
            if isinstance(node,ast.Constant):
                if isinstance(node.value,bool):return sp.true if node.value else sp.false
                if isinstance(node.value,int):return sp.Integer(node.value)
                if isinstance(node.value,float):return decimal(ast.get_source_segment(source,node))
                if isinstance(node.value,complex):
                    text=ast.get_source_segment(source,node)
                    return decimal(text[:-1])*sp.I
            if isinstance(node,ast.Name):return self.name(node.id)
            if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.Not,ast.Invert)):
                return sp.Not(visit(node.operand))
            if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
                value=visit(node.operand);return -value if isinstance(node.op,ast.USub) else value
            if isinstance(node,ast.BinOp):
                a,b=visit(node.left),visit(node.right)
                if isinstance(node.op,ast.Add):return a+b
                if isinstance(node.op,ast.Sub):return a-b
                if isinstance(node.op,ast.Mult):return a*b
                if isinstance(node.op,ast.Div):
                    if isinstance(b,sp.Expr):self.domain_restrictions.append(sp.Ne(bare(b),0))
                    return a/b
                if isinstance(node.op,ast.Pow):
                    if isinstance(a,sp.Expr) and isinstance(b,sp.Expr):
                        if b.is_negative is True:self.domain_restrictions.append(sp.Ne(bare(a),0))
                        elif b.free_symbols and b.is_nonnegative is not True:
                            exponent=bare(b)
                            self.domain_restrictions.append(sp.Or(sp.Ne(bare(a),0),sp.Eq(exponent,0),
                                sp.And(sp.Eq(sp.im(exponent),0),sp.re(exponent)>0)))
                    if isinstance(a,sp.MatrixBase) and isinstance(b,sp.Integer) and b<0 and a.free_symbols:
                        if a.rows!=a.cols:raise ValueError('La potencia inversa requiere una matriz cuadrada.')
                        self.domain_restrictions.append(sp.Ne(bare(a.det()),0))
                    if isinstance(a,sp.Integer) and isinstance(b,sp.Integer) and b>0:
                        estimated=max(1,abs(int(a)).bit_length())*b//8+1
                        ensure_working_set(int(estimated),bytes_per_sample=1,live_arrays=4)
                    return a**b
                if isinstance(node.op,ast.Mod):
                    self.domain_restrictions.append(function_domain('mod',[a,b]))
                    return a%b
                if isinstance(node.op,ast.BitAnd):return sp.And(a,b)
                if isinstance(node.op,ast.BitOr):return sp.Or(a,b)
            if isinstance(node,(ast.List,ast.Tuple,ast.Set)):
                values=[visit(v) for v in node.elts]
                if isinstance(node,ast.Set):return sp.FiniteSet(*values)
                return tuple(values) if isinstance(node,ast.Tuple) else values
            if isinstance(node,ast.Dict):return _read_mapping(node,visit)
            if isinstance(node,ast.BoolOp):return (sp.And if isinstance(node.op,ast.And) else sp.Or)(*[visit(v) for v in node.values])
            if isinstance(node,ast.Compare):
                operands=[node.left,*node.comparators];comparators={ast.Eq:sp.Eq,ast.NotEq:sp.Ne,ast.Lt:sp.Lt,ast.LtE:sp.Le,ast.Gt:sp.Gt,ast.GtE:sp.Ge}
                values=[comparators[type(op)](visit(operands[i]),visit(operands[i+1]),evaluate=False) for i,op in enumerate(node.ops) if type(op) in comparators]
                if len(values)!=len(node.ops):raise ValueError('Comparación no admitida.')
                return values[0] if len(values)==1 else sp.And(*values)
            if isinstance(node,ast.Subscript):
                value=visit(node.value)
                if isinstance(value,dict):
                    index=visit(node.slice)
                    try:return value[index]
                    except (KeyError,TypeError) as exc:
                        raise ValueError('Esa clave no está en el resultado. Claves disponibles: '+', '.join(map(str,value))+'.') from exc
                index=visit(node.slice)
                if not isinstance(value,(list,tuple,sp.Tuple,sp.MatrixBase)):raise ValueError('Sólo se indexan listas, matrices y resultados con claves.')
                indices=index if isinstance(index,tuple) else (index,)
                if not all(isinstance(v,sp.Integer) for v in indices):raise ValueError('Los índices deben ser enteros.')
                return value[tuple(map(int,indices)) if len(indices)>1 else int(indices[0])]
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and not node.keywords:
                name=node.func.id;key=name.lower()
                if key=='purge':
                    if not node.args or not all(isinstance(arg,ast.Name) for arg in node.args):raise ValueError('Purge recibe nombres: purge(a) o purge(a,f).')
                    for arg in node.args:
                        self.variables.pop(arg.id,None);self.functions.pop(arg.id,None);self.assumptions.pop(arg.id,None);self.state.setdefault('name_contexts',{}).pop(arg.id,None)
                    return sp.true
                if key=='assume':
                    from .cas_assumptions import constrain,PROPERTIES
                    if not node.args:raise ValueError('Usá assume(x>0) o assume(x,real).')
                    if len(node.args)==2 and isinstance(node.args[0],ast.Name) and isinstance(node.args[1],ast.Name) and node.args[1].id.lower() in PROPERTIES:
                        name=node.args[0].id
                        if name in self.variables or name in self.functions or name in self.locals or not isinstance(collect(node.args[0])[0],sp.Symbol):raise ValueError('Purgá el nombre antes de aplicarle supuestos: purge('+name+').')
                        constrain(name,self.assumptions,property_name=node.args[1].id.lower());self.assumption_changes.add(name)
                    else:
                        for arg in node.args:
                            condition,_=collect(arg)
                            conditions=list(condition.args) if isinstance(condition,sp.And) else [condition]
                            for item in conditions:
                                if not isinstance(item,Relational) or len(item.free_symbols)!=1:raise ValueError('Cada supuesto debe comparar un símbolo libre con una constante real finita.')
                                name=next(iter(item.free_symbols)).name
                                if name in self.variables or name in self.functions or name in self.locals:raise ValueError('Purgá el nombre antes de aplicarle supuestos: purge('+name+').')
                                constrain(name,self.assumptions,condition=item);self.assumption_changes.add(name)
                    return sp.true
                if key=='ans':
                    if node.args:raise ValueError('Usá ans o r1, r2, … para recuperar resultados.')
                    return self.name('ans')
                if key=='where' and len(node.args)==3:
                    test,value,otherwise=node.args
                    piecewise_args=[ast.Tuple(elts=[value,test]),ast.Tuple(elts=[otherwise,ast.Constant(value=True)])]
                elif key=='piecewise' and all(isinstance(arg,(ast.List,ast.Tuple)) and len(arg.elts)==2 for arg in node.args):
                    piecewise_args=node.args
                else:
                    piecewise_args=None
                if piecewise_args is not None:
                    pairs=[];defined=[];remaining=sp.true
                    for arg in piecewise_args:
                        value,value_domain=collect(arg.elts[0]);test,test_domain=collect(arg.elts[1])
                        defined.append(sp.And(remaining,test_domain,bare(test),value_domain))
                        remaining=sp.And(remaining,test_domain,sp.Not(bare(test)))
                        pairs.append((value,test))
                    self.domain_restrictions.append(sp.Or(*defined))
                    return sp.Piecewise(*pairs)
                if key in SCOPED_COMMANDS and name not in self.functions:
                    if key in SERIES_COMMANDS:
                        from .cas_series import calculate,coordinate_scope
                    elif key in SIGNAL_FORMULAS:
                        from .cas_signal_products import formula as calculate, coordinate_scope
                    elif key in LTI_COMMANDS:
                        from .cas_lti import calculate, coordinate_scope
                    elif key in LINEAR_EQUATIONS:
                        from .cas_equations import calculate, coordinate_scope
                    elif key in STATE_COMMANDS:
                        from .cas_states import calculate, coordinate_scope
                    else:
                        from .cas_transforms import calculate,coordinate_scope
                    outer=self.locals
                    context_start=len(self.contexts)
                    scope=coordinate_scope(self,key,node.args) if key in LTI_COMMANDS or key in STATE_COMMANDS else coordinate_scope(self,key)
                    self.locals={**outer, **scope}
                    try:
                        arguments=[collect(arg) for arg in node.args]
                    finally:
                        self.locals=outer
                    return calculate(self,key,[value for value,_ in arguments],[domain for _,domain in arguments],context_start)
                if key in SIGNAL_RECORDS and name not in self.functions:
                    from .cas_signal_products import samples
                    context_start=len(self.contexts)
                    arguments=[]
                    origins=[]
                    for argument in node.args:
                        start=len(self.contexts)
                        arguments.append(collect(argument))
                        origins.append(self.contexts[start:])
                    return samples(self,key,[value for value,_ in arguments],[domain for _,domain in arguments],origins,context_start)
                if key in FINITE_FOURIER_COMMANDS and name not in self.functions:
                    from .cas_dft import calculate
                    context_start=len(self.contexts)
                    arguments=[collect(arg) for arg in node.args]
                    return calculate(self,key,[value for value,_ in arguments],[domain for _,domain in arguments],context_start)
                evaluated=(scoped_arguments(key,node.args) if name not in self.functions else [collect(arg) for arg in node.args])
                args=[value for value,_ in evaluated]
                domains=[domain for _,domain in evaluated]
                if name in self.functions:
                    context=self.state.get('name_contexts',{}).get(name,{})
                    self.contexts.append(context)
                    parameters,body=self.functions[name]
                    if len(args)!=len(parameters):raise ValueError(name+' requiere '+str(len(parameters))+' argumentos.')
                    replacements={sp.Symbol(param):arg for param,arg in zip(parameters,args)}
                    if context.get('domain_condition'):
                        domain=restore(context['domain_condition'])
                        self.domain_restrictions.append(self.resolve_condition(domain,replacements))
                    self.domain_restrictions.extend(domains)
                    return self.resolve(substitute(body,list(replacements.items())))
                if key in SPECIAL or name=='N':
                    return self.special('approx' if name=='N' else key,args,domains,top_level=node is tree.body)
                if key in {'laplace_transform','inverse_laplace_transform'} and len(args)>=3 and isinstance(args[1],sp.Symbol):
                    bound=bare(args[1]);retained=[]
                    for term in sp.And.make_args(domains[0]):
                        if bound in term.free_symbols:
                            if not isinstance(term,sp.Unequality):
                                raise ValueError('Definí el soporte de la transformada en la expresión por tramos antes de calcular.')
                            self.operation_notices.append('Condición en la variable de origen: '+str(term)+'.')
                        else:retained.append(term)
                    domains=[sp.And(*retained),*domains[1:]]
                self.domain_restrictions.extend(scoped_result(key,args,domains))
                if key in {'limit','integrate','int','integral','sum','summation','prod','product'}:
                    bounds=args[1:2] if key=='limit' or (len(args)==4 and isinstance(args[1],sp.Symbol)) else args[1:]
                    for bound in bounds:
                        if isinstance(bound,(list,tuple,sp.Tuple)):bound=bound[0] if bound else None
                        if isinstance(bound,sp.Symbol) and bound.name=='w':self.frequency_axis_removed=True
                fn=FUNCTIONS.get(key)
                if fn is not None:
                    condition=function_domain(key,args)
                    if condition is not sp.true:self.domain_restrictions.append(condition)
                    if key=='factorial' and args and isinstance(args[0],sp.Integer) and args[0]>100:
                        try:digits=int(math.lgamma(float(args[0])+1)/math.log(10))+1
                        except (OverflowError,ValueError):raise ValueError('El tamaño de ese factorial excede los recursos numéricos disponibles.')
                        ensure_working_set(digits,bytes_per_sample=32,live_arrays=6)
                    if key in {'matrix','vector'}:
                        value=args[0] if args else [];rows=len(value) if isinstance(value,(list,tuple)) else 1;columns=len(value[0]) if rows and isinstance(value,(list,tuple)) and isinstance(value[0],(list,tuple)) else 1
                        ensure_working_set(rows*columns,bytes_per_sample=1024,live_arrays=6)
                    if key in {'zeros','ones','eye'}:
                        if not args or not all(isinstance(v,sp.Integer) and v>=0 for v in args):raise ValueError('Las dimensiones deben ser enteros no negativos.')
                        ensure_working_set(int(args[0]*(args[1] if len(args)>1 else args[0])),bytes_per_sample=1024,live_arrays=6)
                    if key in {'limit'} and len(args)==4 and args[3] in (sp.Symbol('left'),sp.Symbol('right')):args[3]='-' if str(args[3])=='left' else '+'
                    if key in {'integrate','int','sum','summation','prod','product'} and len(args)==4 and isinstance(args[1],sp.Symbol):
                        args=[args[0],tuple(args[1:])]
                    if key in {'det','inv','transpose','rank','trace','eigenvalues','nullspace','rref'} and (not args or not isinstance(args[0],sp.MatrixBase)):raise ValueError('Esta operación requiere matrix([[…],[…]]).')
                    if key=='inv' and len(args)==1 and args[0].free_symbols:
                        if args[0].rows!=args[0].cols:raise ValueError('La inversa requiere una matriz cuadrada.')
                        self.domain_restrictions.append(sp.Ne(bare(args[0].det()),0))
                    if key=='nsolve':
                        self.numeric_root=True
                        if len(args) not in (2, 3):
                            raise ValueError('Usá nsolve(ecuación, incógnita, valor_inicial).')
                        from .cas_roots import local_root
                        try:result=local_root(args[:-1],numeric_root_seed(args[-1]),sp.And(*domains))
                        except ZeroDivisionError as exc:raise ValueError('La búsqueda numérica encontró una división por cero. Probá otra aproximación inicial.') from exc
                    elif key=='limit' and len(args) in (3,4) and isinstance(args[0],sp.Expr):
                        from .local_limits import directional_limit
                        result=directional_limit(*args)
                    elif key in ('integrate','int'):
                        from .cas_integrals import integrate
                        result=integrate(*args)
                    elif key in ('sum','summation'):
                        from .cas_integrals import sum_on_indices
                        result=sum_on_indices(*args)
                    elif key=='laplace_transform' and len(args)==3 and isinstance(args[1],sp.Symbol):
                        from .impulse_pairs import unilateral_laplace
                        result=unilateral_laplace(*args)
                    elif key in {'rank','rref','nullspace'} and len(args)==1 and args[0].free_symbols:
                        reduced,pivots=args[0].rref()
                        self.domain_restrictions.append(matrix_rank_condition(args[0],pivots))
                        result=(sp.Integer(len(pivots)) if key=='rank' else (reduced,pivots) if key=='rref' else fn(*args))
                    else:result=fn(*args)
                    if key=='nsolve':
                        from .cas_assumptions import solution_domain
                        unknowns = args[1] if len(args) == 3 else list(args[0].free_symbols)
                        variables = unknowns if isinstance(unknowns, (list, tuple, sp.Tuple, sp.MatrixBase)) else [unknowns]
                        values=list(result) if isinstance(result,sp.MatrixBase) else [result]
                        condition=sp.And(*domains).xreplace({bare(v):bare(a) for v,a in zip(variables,values)})
                        if condition is not sp.true:
                            raise ValueError('La raíz numérica no cumple el dominio de la ecuación o no se pudo verificar.')
                        for variable,value in zip(variables,values):
                            if isinstance(variable,sp.Symbol) and variable.name in self.assumptions and solution_domain(variable,self.assumptions).contains(value) is not sp.true:raise ValueError('La raíz numérica no cumple los supuestos de '+variable.name+' o no se pudo verificar. Elegí otra aproximación inicial.')
                    return result
                if not NAME.fullmatch(name):raise ValueError('Nombre de función no admitido.')
                self.undefined.add(name);return sp.Function(name)(*args)
            raise ValueError('Escribí una expresión matemática. No se admiten atributos, archivos ni instrucciones de Python.')
        return visit(tree.body)

    def special(self,name,args,domains,*,top_level=False):
        if name in {'solve_in','poly_roots'}:
            from .cas_assumptions import solution_domain
            from .cas_roots import in_interval, polynomial_roots

            required = 4 if name == 'solve_in' else 2
            if len(args) != required or not isinstance(args[1], sp.Symbol):
                syntax = 'solve_in(ecuación, incógnita, inicio, fin)' if name == 'solve_in' else 'poly_roots(polinomio, incógnita)'
                raise ValueError('Usá '+syntax+' con una incógnita libre.')
            expression, variable = args[:2]
            domain = solution_domain(variable, self.assumptions)
            condition = sp.And(*domains)
            if name == 'solve_in':
                return in_interval(expression, variable, *args[2:], domain, condition)
            return polynomial_roots(expression, variable, domain, condition)
        if name not in {'subst','solve','solve_real','linsolve'}:self.domain_restrictions.extend(domains)
        if name in POLYNOMIAL_COMMANDS:
            from .cas_algebra import polynomial

            value, condition = polynomial(name,args)
            self.domain_restrictions.append(condition)
            if name=='coeffs':
                self.operation_notices.append('Coeficientes desde la potencia mayor hasta la constante, con un cero en cada potencia ausente.')
            elif name in ('poly_div','div','rem'):
                self.operation_notices.append('Resultado en orden cociente y resto. El divisor y su término principal deben ser distintos de cero.' if name!='rem' else 'Se devuelve el resto de la división polinómica. Se conserva la condición sobre el término principal del divisor.')
            return value
        if name in COMPLEX_COMMANDS:
            from .cas_algebra import complex_form

            value, condition, form = complex_form(name,args)
            self.domain_restrictions.append(condition)
            if top_level:
                self.display_form=form
            if name=='polar':
                self.operation_notices.append('Lista en orden [módulo, fase principal]. La fase se expresa en radianes entre −π y π, con π incluido y −π excluido. Para módulo cero, la fase es indefinida.')
            return value
        if name in {'approx','evalf'}:
            if not 1<=len(args)<=2:raise ValueError('Usá approx(expr) o approx(expr,dígitos).')
            digits=args[1] if len(args)==2 else sp.Integer(15)
            if not isinstance(digits,sp.Integer) or digits<1:raise ValueError('Los dígitos deben ser un entero positivo.')
            ensure_working_set(int(digits),bytes_per_sample=64,live_arrays=4)
            self.approximation_requested=True
            def approximate(value):
                if isinstance(value,dict):
                    result={approximate(key):approximate(item) for key,item in value.items()}
                    if len(result)!=len(value):raise ValueError('Esa precisión hace coincidir claves distintas. Usá más dígitos.')
                    return result
                if isinstance(value,list):return [approximate(item) for item in value]
                if isinstance(value,tuple):return tuple(approximate(item) for item in value)
                if isinstance(value,sp.Tuple):return sp.Tuple(*[approximate(item) for item in value])
                if isinstance(value,sp.FiniteSet):
                    result=sp.FiniteSet(*[approximate(item) for item in value])
                    if len(result)!=len(value):raise ValueError('Esa precisión hace coincidir soluciones distintas. Usá más dígitos.')
                    return result
                if isinstance(value,Relational):return value.func(approximate(value.lhs),approximate(value.rhs),evaluate=False)
                if value is sp.true or value is sp.false:
                    return value
                if hasattr(value,'evalf'):return value.evalf(int(digits))
                raise ValueError('Esta estructura no admite aproximación directa. Elegí una expresión numérica o una lista, conjunto o matriz de valores.')
            return approximate(args[0])
        if name=='exact':return sp.nsimplify(*args)
        if name=='subst':
            if len(args)==2 and isinstance(args[1],dict):pairs=list(args[1].items())
            elif len(args)==2 and isinstance(args[1],sp.Equality):pairs=[(args[1].lhs,args[1].rhs)]
            elif len(args)==3:pairs=[(args[1],args[2])]
            else:raise ValueError('Usá subst(expr,x,valor) o subst(expr,{x:valor,y:valor}).')
            if not all(isinstance(a,sp.Expr) and isinstance(b,sp.Expr) for a,b in pairs):
                raise ValueError('Cada reemplazo debe indicar dos expresiones escalares.')
            mapping=[(bare(old),bare(new)) for old,new in pairs]
            self.domain_restrictions.append(domains[0].subs(mapping,simultaneous=True))
            # The old variable's assumptions apply to the original expression,
            # while any assumptions used by the replacement still apply there.
            replaced={symbol for old,_ in mapping for symbol in old.free_symbols}
            supplied={symbol for _,new in mapping for symbol in new.free_symbols}
            self.removed_coordinates.update(symbol.name for symbol in replaced-supplied)
            if 'w' in self.removed_coordinates:self.frequency_axis_removed=True
            for domain in domains[1:]:
                self.domain_restrictions.extend(term for term in sp.And.make_args(domain)
                                                if not term.free_symbols & (replaced-supplied))
            value=substitute(args[0],pairs)
            if top_level and isinstance(args[0],sp.Piecewise):
                from .cas_z import select_parameter_branch
                select_parameter_branch(self.contexts,args[0],value,mapping)
            return value
        if name in {'solve','solve_real','linsolve'}:
            from .cas_solve import solve
            return solve(name,args,domains,self.assumptions)
        raise ValueError('Comando no disponible.')


def presentation(value):
    if isinstance(value,sp.MatrixBase):
        return {'kind':'matrix','rows':value.rows,'columns':value.cols,'cells':[[presentation(value[i,j]) for j in range(min(value.cols,8))] for i in range(min(value.rows,12))]}
    if isinstance(value,dict):return {'kind':'mapping','total':len(value),'items':[[presentation(k),presentation(v)] for k,v in list(value.items())[:20]]}
    if isinstance(value,(list,tuple,sp.Tuple)):return {'kind':'list','total':len(value),'items':[presentation(v) for v in value[:20]]}
    from .signal_notation import normalize,latex,source
    shown=normalize(value)
    return {'kind':'scalar','latex':latex(shown),'text':source(shown) if isinstance(shown,sp.Expr) else str(shown),'pretty':sp.pretty(shown,use_unicode=True)}


def numeric_set_preview(value, exact_text):
    """Give long finite sets a compact view while preserving their exact value."""
    from sympy.core.evalf import PrecisionExhausted
    from .jobs import checkpoint

    if not isinstance(value,sp.FiniteSet) or (len(exact_text)<=320 and not value.has(sp.CRootOf)):
        return None
    roots=value.args[:20]
    if not all(root.is_number and not root.has(sp.Float) for root in roots):
        return None

    def approximate(digits):
        rows=[]
        for root in roots:
            checkpoint()
            try:
                rounded=root.evalf(digits,maxn=80,strict=True)
            except (PrecisionExhausted,ValueError,ArithmeticError):
                return None
            real,imag=rounded.as_real_imag()
            if real.is_finite is not True or imag.is_finite is not True:
                return None
            text=sp.sstr(real,full_prec=False)
            if imag:
                sign=(' − ' if imag<0 else ' + ') if real else ('−' if imag<0 else '')
                if not real:
                    text=''
                text+=sign+sp.sstr(abs(imag),full_prec=False)+' i'
            rows.append(((real,imag),text.replace('-','−')))
        return [text for _,text in sorted(rows,key=lambda row:row[0])]

    digits=12
    rows=approximate(digits)
    if rows is None:
        return None
    for precision in (20,32,48,64):
        if len(set(rows))==len(rows):
            break
        finer=approximate(precision)
        if finer is None:
            break
        digits,rows=precision,finer
    return {'kind':'numeric-set','total':len(value),'digits':digits,'rows':rows,
            'coincident_at_display_precision':len(set(rows))<len(rows)}


def present_result(value, form=None):
    from .auxiliary import presentation as show
    from .signal_notation import SignalLatexPrinter, SignalPrinter, source as signal_source
    if form is not None:
        # A requested representation can remain factored in the view without
        # storing unevaluated wrappers in the worksheet's exact value.
        def alternate():
            text=SignalPrinter({'order':'none'}).doprint(form)
            return {'kind':'scalar','text':text,'latex':SignalLatexPrinter().doprint(form),'pretty':sp.pretty(form,use_unicode=True)}
        view,notice=show('Vista de la forma exponencial',alternate,lambda:presentation(value))
        return view['text'],view,[notice] if notice else []
    plain,plain_notice=show('Texto matemático',lambda:signal_source(value) if isinstance(value,sp.Expr) else str(value),lambda:str(value))
    data,view_notice=show('Vista matemática',lambda:numeric_set_preview(value,plain) or presentation(value),
                          lambda:{'kind':'scalar','text':plain,'pretty':plain,'latex':''})
    return plain,data,[n for n in (plain_notice,view_notice) if n]


def calculate(request):
    import copy,sys
    # Exact integer output is bounded by available memory, not Python's text-digit guard.
    # This module runs inside the independently cancellable CAS process.
    if hasattr(sys,'set_int_max_str_digits'):sys.set_int_max_str_digits(0)
    state=copy.deepcopy(request.get('state') or empty_state())
    if state.get('version')!=1:raise ValueError('Versión de hoja CAS no compatible.')
    source=str(request['source']).strip();cell=int(request['cell'])
    if not source:raise ValueError('Escribí una expresión antes de calcular.')
    calculator=Calculator(state);assignment=re.fullmatch(r'\s*([A-Za-z][A-Za-z0-9_]*)(?:\(([^()]*)\))?\s*:=\s*(.+)',source,re.S)
    notice=[];defined=None
    if assignment:
        name,parameters,body=assignment.groups()
        if name=='N' or name.lower() in CONSTANTS or name.lower() in FUNCTIONS or name.lower() in SPECIAL or re.fullmatch(r'r\d+',name):raise ValueError('Ese nombre está reservado. Elegí otro nombre para la variable o función.')
        if parameters is not None:
            if name in calculator.assumptions:raise ValueError('El nombre tiene supuestos de variable; usá purge('+name+') antes de definir una función.')
            parameters=[v.strip() for v in parameters.split(',')]
            if not parameters or not all(NAME.fullmatch(v) and v.lower() not in CONSTANTS and v.lower() not in FUNCTIONS and v.lower() not in SPECIAL for v in parameters) or len(set(parameters))!=len(parameters):raise ValueError('Los parámetros deben ser nombres distintos, sin nombres reservados.')
            calculator.locals={v:sp.Symbol(v) for v in parameters};value=calculator.parse(body)
            if not isinstance(value,(sp.Basic,sp.MatrixBase)):raise ValueError('La función debe devolver una expresión o matriz.')
            if any(str(fn.func)==name for fn in value.atoms(AppliedUndef)):raise ValueError('No se admiten funciones recursivas en la hoja CAS.')
            calculator.functions[name]=(parameters,value);calculator.variables.pop(name,None);defined=name+'('+', '.join(parameters)+')'
        else:
            value=calculator.parse(body)
            if isinstance(value,(sp.Basic,sp.MatrixBase)) and any(symbol.name==name for symbol in value.free_symbols):raise ValueError('La asignación se refiere a sí misma. Purgá o usá otro símbolo.')
            if name in calculator.assumptions:
                from .cas_assumptions import solution_domain,symbol
                if not isinstance(value,sp.Expr) or solution_domain(symbol(name,calculator.assumptions),calculator.assumptions).contains(value) is not sp.true:raise ValueError('El valor no cumple los supuestos de '+name+' o no se pudo verificar. Usá purge('+name+') para liberarlos.')
            calculator.variables[name]=value;calculator.functions.pop(name,None);defined=name
    else:value=calculator.parse(source)
    if isinstance(value,sp.Integer):ensure_working_set(max(1,int(value).bit_length()*30103//100000),bytes_per_sample=32,live_arrays=6)
    notice.extend(calculator.operation_notices)
    domain=sp.And(*calculator.domain_restrictions)
    if domain is sp.false:raise ValueError('El valor está fuera del dominio de la expresión o de los supuestos con los que se obtuvo.')
    if assignment and parameters is None and any(s.name==name for s in domain.free_symbols):
        raise ValueError('El dominio de la asignación depende de la propia variable. Usá otro nombre para guardar el resultado.')
    encoded=encode(value);restore(encoded)
    state.update(variables={name:encode(v) for name,v in calculator.variables.items()},functions={name:{'parameters':params,'body':encode(body)} for name,(params,body) in calculator.functions.items()})
    state['results'][str(cell)]=encoded;state['ans']=cell
    unresolved_names=calculator.undefined.copy()
    for equation in value if isinstance(value,(tuple,list)) else (value,):
        dependent=explicit_function(equation)
        if dependent is not None:
            unresolved_names.discard(str(dependent.func))
    if unresolved_names:notice.append('Funciones simbólicas sin definición: '+', '.join(sorted(unresolved_names))+'.')
    if calculator.numeric_root:notice.append('Raíz numérica local: depende de la aproximación inicial y no representa todas las soluciones.')
    if defined:notice.append('Definición guardada: '+defined+'.')
    from .cas_context import combine,remember
    context=combine(calculator,value,body if assignment else source,notice,encoded=encoded)
    inherited=any(origin.get('numeric_origin') is True for origin in calculator.contexts)
    result_status,qualifiers=classify(value,conditioned=domain is not sp.true or bool(context.get('system_context')),
                                      source=body if assignment else source,
                                      approximate=calculator.numeric_root or calculator.approximation_requested or inherited)
    if result_status=='approximate' or 'approximate' in qualifiers:context['numeric_origin']=True
    if result_status=='pending':notice.append('El resultado conserva términos o condiciones simbólicas pendientes.')
    if result_status=='conditioned' and isinstance(value,sp.Set) and value.has(sp.ConditionSet):
        notice.append('Cada conjunto de soluciones vale bajo la condición indicada. Usá subst(ans, parámetro, valor) para evaluar un caso.')
    if result_status=='asymptotic':notice.append('El desarrollo conserva un término de orden. Su validez es local al punto de expansión; el resto todavía forma parte del resultado.')
    if result_status=='undefined':notice.append('Al menos un componente del resultado carece de un valor definido.')
    if inherited and not calculator.approximation_requested and result_status=='approximate':
        notice.append('El cálculo conserva el origen numérico de al menos una referencia.')
    if domain is not sp.true:
        context['domain_condition']=encode(domain)
        context['domain_symbols']=sorted({symbol.name for symbol in domain.free_symbols})
        context['domain_condition_implicit']=intrinsic_system_domain(value,domain)
        if not context['domain_condition_implicit'] and intrinsic_system_domain(value,domain,analysis=True):
            context['domain_condition_analysis']=True
        notice.append('Condición de validez de la expresión: '+str(domain)+'.')
    remember(state,cell,context)
    if defined:state.setdefault('name_contexts',{})[name]=context
    from .cas_assumptions import descriptions
    assumption_rows=descriptions(calculator.assumptions)
    for name,description in assumption_rows:
        if name in calculator.assumption_changes:notice.append('Supuestos de '+name+': '+description+'.')
    plain,view,presentation_notices=present_result(value,calculator.display_form)
    notice.extend(presentation_notices)
    expression=None;symbols=[]
    if isinstance(value,sp.Expr) and not isinstance(value,sp.MatrixExpr):
        symbols=sorted(str(v) for v in value.free_symbols);expression=sp.sstr(value)
    elif isinstance(value,(sp.MatrixBase,sp.Equality)):
        symbols=sorted(str(v) for v in value.free_symbols)
    return {**context,'state':state,'text':plain,'presentation':view,'notices':notice,'expression':expression,'symbols':symbols,
        'result_status':result_status,'result_qualifiers':qualifiers,
        'assumptions':assumption_rows,
        'variables':[(name,str(calculator.resolve(value))) for name,value in calculator.variables.items()],
        'functions':[(name+'('+', '.join(params)+')',str(body)) for name,(params,body) in calculator.functions.items()]}
