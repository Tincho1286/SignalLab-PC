"""One exact scalar grammar for coefficients, numerical fields and algebra."""
import math
import re
import sympy as sp


def exact_decimal(text):
    """Recover the source literal even when the AST float rounded to 0 or inf."""
    from .resources import ensure_working_set
    text=text.replace('_','')
    exponent=re.search(r'[eE]([+-]?\d+)',text)
    if exponent:
        ensure_working_set(abs(int(exponent[1]))+len(text),bytes_per_sample=32,live_arrays=6)
    return sp.Rational(text)


def exact_constant(source, *, parameters=False, restrictions=None):
    from .symbolic import parse, T, N, S, Z, W, TAU
    if isinstance(source,sp.Expr):
        value=source
    else:
        if not str(source).strip():raise ValueError('Ingresá un valor; el campo está vacío.')
        try:value=parse(str(source))
        except SyntaxError as exc:raise ValueError('Revisá los paréntesis, operadores y la sintaxis de la expresión.') from exc
    if not isinstance(value,sp.Expr):raise ValueError('Ingresá un número o una expresión escalar, no una condición ni una lista.')
    reserved={str(axis) for axis in (T,N,S,Z,W,TAU)} | {'k'}
    if any(axis.name in reserved for axis in value.free_symbols):raise ValueError('Se requiere una constante, sin variables de tiempo, índice o frecuencia.')
    if value.free_symbols and not parameters:raise ValueError('Asigná un número a cada parámetro: '+', '.join(sorted(map(str,value.free_symbols)))+'.')
    if restrictions is not None and value.free_symbols:
        from .system_algebra import parameter_domain
        restrictions.append(parameter_domain(value))
    value=sp.simplify(value)
    if value.has(sp.nan,sp.zoo,sp.oo,-sp.oo) or value.is_finite is False:raise ValueError('El valor debe ser finito; revisá divisiones por cero y el dominio de las funciones.')
    return value


def numerical_value(value):
    """Convert once, after exact arithmetic; do not silently erase underflow."""
    if value.free_symbols:raise ValueError('Asigná los parámetros antes de obtener valores numéricos.')
    try:number=complex(value.evalf(18))
    except (TypeError,ValueError,OverflowError) as exc:raise ValueError('No se pudo obtener un número finito de la expresión.') from exc
    if not math.isfinite(number.real) or not math.isfinite(number.imag):raise ValueError('El valor excede el rango numérico disponible.')
    for exact,part in ((sp.re(value),number.real),(sp.im(value),number.imag)):
        if part==0 and exact.is_zero is False:raise ValueError('Un componente no nulo es menor que el rango numérico disponible; aumentá su escala.')
    return number


def constant_value(source):return numerical_value(exact_constant(source))


def real_value(source):
    value=exact_constant(source)
    if value.is_real is not True:raise ValueError('Se requiere una constante real finita.')
    return numerical_value(value).real


def integer_value(source):
    value=exact_constant(source)
    if value.is_Integer is not True:raise ValueError('Se requiere un entero exacto, sin parte decimal.')
    return int(value)


def scalar_list(source,reader=constant_value,*,allow_empty=False,label='Coeficiente',maximum=None):
    """Shared finite scalar list grammar for scientific forms and headless APIs."""
    from .math_source import split_coefficients
    text=str(source).strip()
    if not text:
        if allow_empty:return ()
        raise ValueError('Ingresá al menos un valor separado por comas.')
    parts=split_coefficients(text)
    if maximum is not None and len(parts)>maximum:raise ValueError(f'Ingresá hasta {maximum} valores.')
    from .resources import ensure_working_set
    ensure_working_set(len(parts),bytes_per_sample=128,live_arrays=3)
    values=[]
    for index,part in enumerate(parts,1):
        try:values.append(reader(part))
        except ValueError as exc:raise ValueError(f'{label} {index} ({part or "vacío"}): {exc}') from exc
    return tuple(values)
