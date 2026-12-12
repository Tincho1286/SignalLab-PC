"""Constant-coefficient initial-value equations, independently of Qt."""
import sympy as sp


def _input(request, *, cancel=True):
    from .symbolic import T,N,S,Z,W
    from .scalar_expression import exact_constant
    from .expression_definition import prepare
    expression=request["expression"]
    coefficients=[exact_constant(value,parameters=True) for value in request["coefficients"]]
    while coefficients and coefficients[-1] == 0: coefficients.pop()
    if not coefficients:raise ValueError("La ecuación no determina y(t): todos sus coeficientes son cero.")
    initial=[exact_constant(value,parameters=True) for value in request["initial"]]
    order=len(coefficients)-1
    if len(initial)!=order:
        if order==0:raise ValueError('Una ecuación sin derivadas no tiene datos iniciales. Dejá esa lista vacía.')
        raise ValueError(f'La EDO de orden {order} requiere {order} datos iniciales en 0−, desde y(0−) hasta la derivada de orden {order-1}. Se recibieron {len(initial)}.')
    definition=prepare(expression,T,'continuous',(sp.S.Zero,sp.oo),conditions=request.get('input_conditions',()),support_kind='unilateral_0minus')
    # Algebraic equations hold at the assigned points too. Only actual
    # integral/Laplace paths may ignore isolated ordinary point values.
    forcing_expression=definition.expression if order==0 else definition.integral_expression(cancel=cancel)
    if any(axis.name in {N.name,S.name,Z.name,W.name,'tau'} for axis in forcing_expression.free_symbols):
        raise ValueError('La entrada de la EDO debe estar expresada en t.')
    return coefficients,initial,definition,forcing_expression


def numerical(request):
    import numpy as np
    from .numeric_integration import expression_function
    from .ode_numerical import integrate_ode, MAX_ODE_STATES
    from .scalar_expression import integer_value, numerical_value, real_value
    from .symbolic import T

    if request.get('input_conditions'):
        raise ValueError('La integración numérica requiere que sus condiciones estén resueltas.')
    coefficients,initial,_,forcing=_input(request,cancel=False)
    a=np.asarray([numerical_value(value) for value in coefficients])
    initial=np.asarray([numerical_value(value) for value in initial])
    end=real_value(request['final_time'])
    count=integer_value(request['points'])
    if end<=0 or not 2<=count<=1001:
        raise ValueError('Ingresá un tiempo final positivo y entre 2 y 1.001 puntos.')
    order=len(a)-1
    if order>MAX_ODE_STATES:
        raise ValueError(f'La integración numérica admite hasta {MAX_ODE_STATES} estados.')
    evaluate=expression_function(forcing,T)
    if order==0:
        values=np.broadcast_to(evaluate(np.linspace(0,end,count))/a[0],(count,))
    else:
        def derivative(time,state):
            result=np.empty_like(state)
            result[:-1]=state[1:]
            result[-1]=(evaluate(time)-a[:-1]@state)/a[-1]
            return result

        previous=None
        for subdivision in (1,2,4,8,16):
            steps=(count-1)*subdivision
            trajectory=integrate_ode(derivative,(0.,end),initial,method='rk4',steps=steps,
                                     complex_state=True,max_steps=16000)
            current=trajectory.states[::subdivision]
            if previous is not None and np.allclose(previous,current,atol=1e-8,rtol=1e-6):
                values=current[:,0]
                break
            previous=current
        else:
            raise ValueError('El refinamiento no alcanzó la tolerancia. Acortá el intervalo o elegí el método algebraico.')
    if not np.isfinite(values).all():
        raise ValueError('La solución numérica excede el rango finito.')
    return {'samples':np.column_stack((values.real,values.imag)).tolist(),'step':end/(count-1),
            'scope':'Integración en [0, t final] con las condiciones iniciales indicadas.' if order else
                    'Evaluación de f(t)/a₀ en el intervalo solicitado.'}


def solve(request):
    from .symbolic import T,S
    from .cas_domains import bare
    from .cas_engine import encode
    from .partial_fractions import coefficient_condition
    from .procedure import step
    coefficients,initial,definition,forcing_expression=_input(request)
    order=len(coefficients)-1
    validity=sp.And(T>=0,sp.Ne(coefficients[-1],0))
    if order==0:
        result=sp.cancel(forcing_expression/coefficients[0])
        return {'forcing_used':str(forcing_expression),'input_definition':definition.metadata(),'calculation_notes':list(definition.extensions),
            'operation':'Ecuación algebraica sin derivadas','procedure':[step('Despeje sin derivadas','División por el coeficiente a₀',str(coefficients[0])+'*y(t) = '+str(forcing_expression),'y(t) = '+str(result),conditions='t >= 0; '+str(coefficients[0])+' != 0',source='ode_equations.solve')],'order':0,'result':str(result),'output_variable':'t',
            'condition':str(validity),'cas_encoded':encode(result),'cas_domain_condition':encode(bare(validity)),
            'Y(s)':str(sp.LaplaceTransform(forcing_expression,T,S)/coefficients[0]),
            'forcing_convergence':'No es necesaria una transformada para despejar esta ecuación.',
            'scope':'t >= 0. Sin términos de derivadas: y(t)=f(t)/a₀; no hay condiciones iniciales independientes.',
            'evaluated':not result.has(sp.Integral,sp.Limit,sp.nan,sp.zoo,sp.oo)}
    from .impulse_pairs import unilateral_laplace
    forcing, plane, condition=unilateral_laplace(forcing_expression,T,S)
    if condition is sp.false:
        raise ValueError('La transformada unilateral de la entrada no converge. Revisá si f(t) tiene un polo dentro del intervalo que empieza en t=0.')
    polynomial=sum(value*S**j for j,value in enumerate(coefficients))
    correction=sum(coefficients[j]*sum(S**(j-1-k)*initial[k] for k in range(j)) for j in range(1,order+1))
    transformed=sp.cancel((forcing+correction)/polynomial)
    initial_transform=sp.cancel(correction/polynomial)
    pending=(sp.LaplaceTransform,sp.InverseLaplaceTransform,sp.Integral)
    result = (sp.InverseLaplaceTransform(transformed,S,T,None) if forcing.has(*pending) else
              sp.inverse_laplace_transform(transformed,S,T))
    local = _finite_response(forcing_expression,initial_transform,polynomial,T,S) if result.has(*pending) else None
    if local is not None:
        result=local
    parameter_conditions=[term for term in sp.And.make_args(condition) if not term.has(S)]
    modal_conditions=sp.And(*(term for term in sp.And.make_args(coefficient_condition((result,),coordinate=T))
                              if term.free_symbols <= result.free_symbols-{T,S}))
    validity=sp.And(validity,*parameter_conditions,modal_conditions)
    input_transform=sp.cancel(forcing/polynomial)
    steps=[step('Transformada de la entrada','Laplace unilateral desde 0−',forcing_expression,forcing,conditions='Re(s) > '+str(plane)+'; '+str(condition),source='impulse_pairs.unilateral_laplace'),
           step('Incorporar las condiciones iniciales','Identidad de las derivadas unilaterales',str(polynomial)+'*Y(s) - ('+str(correction)+') = '+str(forcing),str(polynomial)+'*Y(s) = '+str(forcing+correction),conditions='Valores iniciales en 0−; '+str(coefficients[-1])+' != 0',source='ode_equations.solve'),
           step('Despejar Y(s)','División por el polinomio del operador',str(polynomial)+'*Y(s) = '+str(forcing+correction),'Y(s) = '+str(transformed),conditions=sp.Ne(polynomial,0),source='ode_equations.solve'),
           step('Volver al tiempo','Laplace inversa causal',transformed,result,conditions='t >= 0',interpretation='Se almacena la salida de la inversa. El motor no registra sus manipulaciones internas.',source='sympy.inverse_laplace_transform')]
    scope="t >= 0; datos iniciales en 0−. Un impulso en el origen puede cambiar los límites en 0+. La historia anterior no se reconstruye; a0*y+a1*y'+...=f(t)"
    if local is not None:
        steps = [steps[0],
                 step('Calcular la respuesta a la entrada','Convolución sobre el intervalo finito desde 0 hasta t',
                      forcing_expression,result,conditions=validity,
                      interpretation='La solución suma la respuesta a la entrada y la de las condiciones iniciales.',
                      source='continuous_algebra.convolution')]
        scope += ' Se integró en el tiempo desde 0 hasta t. El cálculo sólo requiere la entrada en ese intervalo.'

    return {"forcing_used":str(forcing_expression),"input_definition":definition.metadata(),"calculation_notes":list(definition.extensions),"operation":"EDO lineal de coeficientes constantes", "procedure":steps,"initial_convention":"0-","initial_transform":str(initial_transform),"input_transform":str(input_transform) if local is None else None,"operator_polynomial":str(polynomial),"initial_correction":str(correction),"forcing_transform":str(forcing),"order":order, "result":str(result), "Y(s)":str(transformed) if local is None else None,
            "forcing_convergence":f"Re(s) > {plane}; {condition}" if local is None else 'La solución usa integración temporal sobre un intervalo finito.',
            "scope":scope,
            "output_variable":"t", "condition":str(validity),"cas_encoded":encode(result),"cas_domain_condition":encode(bare(validity)),
            "evaluated":not result.has(sp.InverseLaplaceTransform,sp.LaplaceTransform,sp.Integral,sp.Limit,sp.nan,sp.zoo,sp.oo,-sp.oo)}


def _finite_response(forcing_expression, initial_transform, polynomial, time, parameter):
    """Invert the operator alone when the complete Laplace route is open."""
    from .periodic_signals import ImpulseTrain
    if forcing_expression.has(sp.DiracDelta,ImpulseTrain):
        return None
    kernel = sp.inverse_laplace_transform(1/polynomial,parameter,time)
    if kernel.has(sp.InverseLaplaceTransform,sp.Integral):
        return None
    from .continuous_algebra import convolution
    initial = sp.inverse_laplace_transform(initial_transform,parameter,time)
    response = convolution(kernel,forcing_expression,time,causal=True)
    def imaginary_argument(term):
        if term.func!=sp.erf:
            return False
        factor=term.args[0].as_coefficient(sp.I)
        return factor is not None and factor.is_real is True
    response = response.replace(imaginary_argument,lambda term:sp.I*sp.erfi(term.args[0]/sp.I))
    return initial+response if not response.has(sp.oo,-sp.oo,sp.nan,sp.zoo) else None
