"""Channel polynomials and canonical realization coefficients."""
from .jobs import checkpoint
from .resources import ensure_working_set


def validate_shapes(A,B,C,D):
    n=A.shape[0]
    if A.shape!=(n,n):
        raise ValueError('A debe ser cuadrada.')
    if B.shape[0]!=n or C.shape[1]!=n:
        raise ValueError('B y C deben ser compatibles con la cantidad de estados de A.')
    if B.shape[1]<1 or C.shape[0]<1 or D.shape!=(C.shape[0],B.shape[1]):
        raise ValueError('D debe tener una fila por salida y una columna por entrada.')


def channel_coefficients(A,B,C,D):
    """Return polynomial coefficients of C adj(pI−A)B + D det(pI−A)."""
    validate_shapes(A,B,C,D)
    states=A.rows
    outputs,inputs=D.shape
    ensure_working_set(states**2+(states+1)*outputs*inputs,bytes_per_sample=256,live_arrays=8)
    denominator=A.charpoly().all_coeffs()
    coefficients=[D]
    block=B
    for index in range(states):
        checkpoint()
        coefficients.append(C*block+denominator[index+1]*D)
        if index+1<states:
            block=A*block+denominator[index+1]*B
    return coefficients,denominator


def companion_terms(numerator, denominator):
    """Terms of the controllable form for aligned, monic coefficients."""
    direct=numerator[0]
    feedback=[-coefficient for coefficient in denominator[1:]]
    output=[b-direct*a for b,a in zip(numerator[1:],denominator[1:])]
    return feedback,output,direct
