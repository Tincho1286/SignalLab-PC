"""Compile bounded scalar mathematical formulas into calls to numeric operators."""

import ast
from tokenize import TokenError

import numpy as np

from .engine import _BIN, _FUNCS, _UNARY, _numeric_indicator, _real_argument
from .math_source import normalize

_CONSTANTS = {'pi': np.pi, 'e': np.e, 'i': 1j, 'j': 1j}
_DISTRIBUTIONS = {'impulse','dirac','diracdelta'}
_COMPARISONS = {ast.Lt:np.less,ast.LtE:np.less_equal,ast.Gt:np.greater,
                ast.GtE:np.greater_equal,ast.Eq:np.equal,ast.NotEq:np.not_equal}
MAX_FORMULA_LENGTH = 2048
MAX_FORMULA_NODES = 256


def compile_numeric_formula(source, arguments):
    """Build a scalar evaluator. Conditions evaluate only their selected branch."""
    if not isinstance(source,str) or not source.strip() or len(source) > MAX_FORMULA_LENGTH:
        raise ValueError(f'Ingresá una fórmula no vacía de hasta {MAX_FORMULA_LENGTH} caracteres.')
    try:
        tree = ast.parse(normalize(source),mode='eval')
    except (SyntaxError,ValueError,TokenError) as error:
        raise ValueError('La fórmula contiene sintaxis incompleta o no admitida.') from error
    if sum(1 for _ in ast.walk(tree)) > MAX_FORMULA_NODES:
        raise ValueError('La fórmula supera la complejidad admitida.')
    positions = {name:i for i,name in enumerate(arguments)}
    if len(positions) != len(arguments) or positions.keys() & _CONSTANTS.keys():
        raise ValueError('Los argumentos de la fórmula deben tener nombres distintos y no reservados.')

    def assemble(node):
        if isinstance(node,ast.Constant) and isinstance(node.value,(int,float,complex)):
            try:
                value = complex(node.value)
            except OverflowError as error:
                raise ValueError('La fórmula contiene una constante fuera de rango.') from error
            if not np.isfinite(value):
                raise ValueError('La fórmula contiene una constante no finita.')
            numeric = node.value if type(node.value) is bool else value.real if value.imag == 0 else value
            return lambda args: numeric
        if isinstance(node,ast.Name):
            name = node.id.lower()
            if name in _CONSTANTS:
                value = _CONSTANTS[name]
                return lambda args: value
            if name in positions:
                index = positions[name]
                return lambda args: args[index]
            raise ValueError(f'Variable desconocida en la fórmula · {node.id}.')
        if isinstance(node,ast.BinOp) and type(node.op) in _BIN:
            left,right,operator = assemble(node.left),assemble(node.right),_BIN[type(node.op)]
            return lambda args: operator(_numeric_indicator(left(args)),_numeric_indicator(right(args)))
        if isinstance(node,ast.UnaryOp) and type(node.op) in _UNARY:
            operand,operator = assemble(node.operand),_UNARY[type(node.op)]
            return lambda args: operator(_numeric_indicator(operand(args)))
        if isinstance(node,ast.Compare):
            items = [assemble(value) for value in (node.left,*node.comparators)]
            operators = []
            for op in node.ops:
                if type(op) not in _COMPARISONS:
                    raise ValueError('La fórmula contiene una comparación no admitida.')
                operators.append((_COMPARISONS[type(op)],type(op) not in (ast.Eq,ast.NotEq)))

            def compare(args):
                left = items[0](args)
                for (operator,real_only),evaluate in zip(operators,items[1:],strict=True):
                    right = evaluate(args)
                    if real_only:
                        test = operator(_real_argument(left),_real_argument(right))
                    else:
                        test = operator(left,right)
                    if not test:
                        return False
                    left = right
                return True

            return compare
        if isinstance(node,ast.BoolOp):
            items = [assemble(value) for value in node.values]
            operator = all if isinstance(node.op,ast.And) else any
            return lambda args: operator(item(args) for item in items)
        if isinstance(node,ast.IfExp):
            test,left,right = assemble(node.test),assemble(node.body),assemble(node.orelse)
            return lambda args: left(args) if test(args) else right(args)
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and not node.keywords:
            name = node.func.id.lower()
            if name == 'piecewise':
                if not node.args or any(not isinstance(pair,ast.Tuple) or len(pair.elts)!=2 for pair in node.args):
                    raise ValueError('Cada tramo necesita un valor y su condición.')
                pieces=[tuple(assemble(item) for item in pair.elts) for pair in node.args]

                def piecewise(args):
                    for value,condition in pieces:
                        if condition(args):return value(args)
                    return np.nan

                return piecewise
            items = [assemble(value) for value in node.args]
            if name == 'where' and len(items) == 3:
                test,left,right = items
                return lambda args: left(args) if test(args) else right(args)
            if name in _FUNCS and name not in _DISTRIBUTIONS:
                operator = _FUNCS[name]
                return lambda args: operator(*(item(args) for item in items))
        raise ValueError('Usá expresiones matemáticas escalares. La sintaxis ingresada no está admitida.')

    evaluate = assemble(tree.body)

    def compiled(*values):
        if len(values) != len(positions):
            raise ValueError('Faltan valores para las variables de la fórmula.')
        with np.errstate(all='ignore'):
            value = np.asarray(evaluate(values))
        if value.ndim or not np.isfinite(value):
            raise FloatingPointError('La fórmula no tiene un valor escalar finito en este punto.')
        return value.item()

    return compiled
