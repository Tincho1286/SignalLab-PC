"""Typed state models and exact conversions in the CAS worksheet."""
import ast

import sympy as sp

from .cas_domains import bare, intrinsic_system_domain, remaining_domain
from .cas_records import digest, record_signature
from .cas_system_context import combine, imported
from .cas_transforms import _split_domain, bind_axes
from .resources import ensure_working_set
from .scalar_expression import numerical_value
from .state_algebra import channel_coefficients, companion_terms, validate_shapes
from .symbolic import S, Z
from .system_algebra import polynomial
from .system_clock import validate_period


COMMANDS = frozenset(('ss','ss2tf','tf2ss'))


def coordinate_scope(calculator,name,arguments):
    if name!='tf2ss':
        return {}
    axis=arguments[1] if len(arguments)>1 else None
    if not isinstance(axis,ast.Name) or axis.id not in ('s','z'):
        raise ValueError('Indicá s para una transferencia continua o z para una discreta.')
    return bind_axes(calculator,(S if axis.id=='s' else Z,))


def _matrices(values):
    if len(values)!=4:
        raise ValueError('Un modelo de estados requiere las cuatro matrices A, B, C y D.')
    matrices=[]
    for name,value in zip('ABCD',values):
        try:
            matrix=sp.ImmutableMatrix(value)
        except (TypeError,ValueError) as error:
            raise ValueError(f'{name} debe ser una matriz de números o expresiones escalares.') from error
        if any(not isinstance(item,sp.Expr) or item.is_finite is False or
               item.has(sp.nan,sp.oo,-sp.oo,sp.zoo) for item in matrix):
            raise ValueError(f'{name} debe contener valores finitos.')
        if any(symbol.name in {'s','z','t','n','w','tau'} for symbol in matrix.free_symbols):
            raise ValueError(f'{name} debe contener constantes o parámetros independientes del tiempo y la frecuencia.')
        matrices.append(matrix)
    A,B,C,D=matrices
    if A.shape==(0,0) and D.rows and D.cols:
        if B.shape==(0,0):B=sp.ImmutableMatrix(0,D.cols,[])
        if C.shape==(0,0):C=sp.ImmutableMatrix(D.rows,0,[])
    validate_shapes(A,B,C,D)
    return A,B,C,D


def _period(value):
    if not isinstance(value,sp.Expr) or value.free_symbols or value.is_positive is not True or value.is_finite is not True:
        raise ValueError('El período T debe ser una constante real, positiva y finita, en segundos.')
    return validate_period(numerical_value(value).real)


def describe(value,period,name,*,encoded=None):
    period=validate_period(period)
    parameters=sorted({str(symbol) for matrix in value for symbol in matrix.free_symbols})
    record={'version':1,'period':period,'name':str(name),'parameters':parameters}
    return {**record,'digest':record_signature(record,digest(value,encoded))}


def matching_record(value,contexts,*,encoded=None):
    if not isinstance(value,(tuple,list,sp.Tuple)) or len(value)!=4 or not all(isinstance(matrix,sp.MatrixBase) for matrix in value):
        return None
    records=[item.get('state_record') for item in contexts if item.get('state_record')]
    if not records:return None
    signature=digest(value,encoded)
    verified=[record for record in records if isinstance(record,dict) and record.get('version')==1
              and record.get('digest')==record_signature(record,signature)]
    if verified and all(item==verified[0] for item in verified):
        return verified[0]
    return None


def _channel(args,matrices):
    _,B,C,_=matrices
    if len(args)==1 and B.cols==C.rows==1:
        return 0,0
    if len(args)!=3 or not isinstance(args[1],sp.Integer) or not isinstance(args[2],sp.Integer):
        raise ValueError('Indicá ss2tf(modelo,entrada,salida). Los canales se numeran desde 1.')
    i,j=args[1]-1,args[2]-1
    if not 0<=i<B.cols or not 0<=j<C.rows:
        raise ValueError(f'La entrada debe estar entre 1 y {B.cols} y la salida entre 1 y {C.rows}.')
    return int(i),int(j)


def _to_transfer(args, origins):
    record=matching_record(args[0],origins)
    if record is None:
        raise ValueError('Cargá un modelo guardado o usá ss(A,B,C,D[,T]) para asignar su dominio y reloj.')
    matrices=_matrices(args[0])
    i,j=_channel(args,matrices)
    A,B,C,D=(matrix.xreplace({v:sp.Rational(v) for v in matrix.atoms(sp.Float)}) for matrix in matrices)
    coefficients,denominator=channel_coefficients(A,B[:,i:i+1],C[j:j+1,:],D[j:j+1,i:i+1])
    coordinate=Z if record['period'] is not None else S
    value=sp.cancel(polynomial([v[0,0] for v in coefficients],coordinate)/polynomial(denominator,coordinate))
    data={'variable':coordinate.name,'system_roc':{'mode':'right'},'period':record['period']}
    context={'coordinate_variable':coordinate.name,**imported(data,value,[])}
    return value,context,i+1,j+1


def _realization(model,coordinate):
    num,den=(sp.Poly(v,coordinate) for v in sp.fraction(model))
    if num.degree()>den.degree():
        detail='contiene un avance temporal' if coordinate==Z else 'es impropia y requiere derivadores'
        raise ValueError(f'La transferencia {detail}. La realización causal en estados requiere una función propia.')
    order=int(den.degree())
    ensure_working_set(max(1,order**2),bytes_per_sample=2048,live_arrays=12)
    scale=den.LC()
    a=[sp.cancel(value/scale) for value in den.all_coeffs()]
    b=[sp.cancel(value/scale) for value in num.all_coeffs()]
    b=[sp.S.Zero]*(len(a)-len(b))+b
    feedback,output,direct=companion_terms(b,a)
    A=sp.ImmutableMatrix(order,order,lambda row,col:feedback[col] if row==0 else int(col==row-1))
    B=sp.ImmutableMatrix(order,1,lambda row,col:int(row==0))
    C=sp.ImmutableMatrix(1,order,output)
    D=sp.ImmutableMatrix([[direct]])
    return (A,B,C,D),sp.Ne(scale,0)


def _from_transfer(args,domains,origins):
    from .cas_engine import restore
    from .cas_lti import _model, _system_inverse

    if len(args) not in (2,3):
        raise ValueError('Usá tf2ss(H,s) para un modelo continuo o tf2ss(H,z,T) para uno discreto.')
    source,coordinate=args[:2]
    digital=coordinate==Z
    model,_,_=_model(source,coordinate)
    system=combine(origins,model,[]).get('system_context',{})
    if system.get('preserved') and system.get('domain')!=('digital' if digital else 'analog'):
        raise ValueError('La transferencia guardada pertenece al otro dominio. Usá su variable original en tf2ss.')
    recorded=system.get('period') if system.get('preserved') else None
    period=_period(args[2]) if len(args)==3 else recorded
    if digital and period is None:
        raise ValueError('Indicá el período T en segundos o usá una transferencia con reloj guardado.')
    if not digital and period is not None:
        raise ValueError('Un modelo continuo en s no lleva período de muestreo.')
    if recorded is not None and recorded!=period:
        raise ValueError('El período ingresado difiere del reloj de la transferencia. Usá el período registrado.')
    on_axis,parameters=_split_domain(domains[0],coordinate,model)
    region=system.get('roc') if system.get('preserved') else None
    condition=bare(on_axis)
    if region and region['mode']!='right':
        _,validation=_system_inverse(model,coordinate,[],origins,bare(on_axis))
        _,upper=restore(validation['roc_bounds_encoded'])
        if upper!=sp.oo:
            raise ValueError('La transferencia tiene una ROC anticausal o bilateral. El modelo de estados requiere una región causal.')
    else:
        if region and system.get('roc_condition'):
            condition=remaining_domain(condition,bare(restore(system['roc_condition'])))
        if condition is not sp.true and not intrinsic_system_domain(model,condition,coordinate=coordinate,analysis=True):
            raise ValueError('Revisá las restricciones de H antes de convertirla en un modelo de estados causal.')
    value,condition=_realization(model,coordinate)
    return value,period,sp.And(parameters,bare(condition),*domains[2:])


def calculate(calculator,name,args,domains,context_start):
    origins=calculator.contexts[context_start:]
    if name=='ss':
        if len(args) not in (4,5):
            raise ValueError('Usá ss(A,B,C,D) para un modelo continuo o ss(A,B,C,D,T) para uno discreto.')
        value=_matrices(args[:4])
        period=_period(args[4]) if len(args)==5 else None
        context={'state_record':describe(value,period,'Modelo de estados del CAS')}
        conditions=domains
        notice='Modelo continuo en t.' if period is None else f'Modelo discreto con período T={period:g} s.'
    elif name=='ss2tf':
        if len(args) not in (1,3):
            raise ValueError('Usá ss2tf(modelo) en SISO o ss2tf(modelo,entrada,salida) en MIMO.')
        value,context,entry,output=_to_transfer(args,origins)
        conditions=domains
        notice=f'Transferencia causal de la entrada {entry} a la salida {output}, con estado inicial nulo.'
    else:
        value,period,condition=_from_transfer(args,domains,origins)
        context={'state_record':describe(value,period,'Realización de transferencia del CAS')}
        conditions=(condition,)
        notice='Realización causal en forma canónica controlable. El estado nulo reproduce la transferencia.'
    if any(item.get('numeric_origin') for item in origins):
        context['numeric_origin']=True
    calculator.domain_restrictions.extend(conditions)
    calculator.operation_notices.append(notice)
    calculator.contexts[context_start:]=[context]
    return value


def export_model(request):
    from .cas_engine import restore
    from .project import encode
    from .state_space import StateModel

    value=restore(request['encoded_value'])
    record=matching_record(value,[request],encoded=request['encoded_value'])
    if record is None or record.get('parameters') or request.get('domain_condition'):
        raise ValueError('Asigná los parámetros y verificá las condiciones antes de llevar el modelo al escritorio.')
    import numpy as np
    matrices=_matrices(value)
    ensure_working_set(sum(matrix.rows*matrix.cols for matrix in matrices),live_arrays=8)
    numeric=[np.array([numerical_value(part) for part in matrix],dtype=complex).reshape(matrix.shape) for matrix in matrices]
    kind,data=encode(StateModel(*numeric,dt=record['period'],name=record['name']))
    return {'type':kind,'data':data}
