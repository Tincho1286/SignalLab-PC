"""Run equivalent algebraic and numerical methods under a shared policy."""

from dataclasses import dataclass
from enum import StrEnum
from time import monotonic
from typing import Generic, TypeVar

from .jobs import checkpoint


class CalculationMode(StrEnum):
    AUTOMATIC = 'automatic'
    ALGEBRAIC = 'algebraic'
    NUMERIC = 'numeric'


ALGEBRAIC_SECONDS = 30.0
METHOD_GUIDANCE = (
    ('Automático', 'Intenta resolver algebraicamente durante 30 segundos. Si vence el plazo, cambia al método numérico y avisa en el informe. Si la expresión queda pendiente antes del plazo, podés cambiar a Numérico.'),
    ('Algebraico', 'Busca una expresión matemática y sus condiciones de validez. Mantiene el método simbólico hasta que termina o cancelás.'),
    ('Numérico', 'Calcula los valores de la rejilla indicada. El informe resume la salida y la tabla de resultados reúne todos los valores obtenidos.'),
)

_Value = TypeVar('_Value')


class _AlgebraicBudgetExpired(TimeoutError):
    pass


@dataclass(frozen=True)
class Resolution(Generic[_Value]):
    value: _Value
    method: CalculationMode
    fallback: bool = False

    @property
    def notice(self):
        if self.fallback:
            return ('El cálculo algebraico superó los 30 segundos. '
                    'El resultado se obtuvo por el método numérico y es una aproximación.')
        if self.method is CalculationMode.NUMERIC:
            return 'El resultado se obtuvo por el método numérico y es una aproximación.'
        return ''


def resolve(mode, algebraic, numeric):
    """Pass a cooperative deadline to the isolated algebraic calculation."""
    mode = CalculationMode(mode)
    checkpoint()
    if mode is CalculationMode.NUMERIC:
        value=numeric()
        checkpoint()
        return Resolution(value, mode)
    if mode is CalculationMode.ALGEBRAIC:
        value=algebraic(checkpoint)
        checkpoint()
        return Resolution(value, mode)

    deadline = monotonic() + ALGEBRAIC_SECONDS

    def within_budget():
        checkpoint()
        if monotonic() >= deadline:
            raise _AlgebraicBudgetExpired()

    try:
        value = algebraic(within_budget)
        within_budget()
    except _AlgebraicBudgetExpired:
        checkpoint()
        try:
            value = numeric()
        except (ValueError, MemoryError, FloatingPointError) as error:
            raise ValueError('El cálculo algebraico superó los 30 segundos y la aproximación '
                             'numérica no pudo completarse. '+str(error)) from error
        checkpoint()
        return Resolution(value, CalculationMode.NUMERIC, fallback=True)
    return Resolution(value, CalculationMode.ALGEBRAIC)
