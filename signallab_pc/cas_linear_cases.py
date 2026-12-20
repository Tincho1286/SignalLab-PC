"""Exact parameter cases for linear equations in a worksheet."""
import sympy as sp
from sympy.solvers.solveset import NonlinearError

from .cas_domains import bare, with_domain
from .jobs import checkpoint


def scalar_cases(equations, variable, domain, condition):
    """Return None when the ordinary scalar solver should handle these inputs."""
    if not all(isinstance(eq, (sp.Expr, sp.Equality)) and not isinstance(eq, sp.MatrixBase)
               for eq in equations):
        return None
    if not any(eq.free_symbols - {variable} for eq in equations):
        return None
    try:
        a, b = sp.linear_eq_to_matrix(equations, [variable])
    except NonlinearError:
        return None
    return linear_cases(a, b, (variable,), condition, scalar_domain=domain)


def linear_cases(a, b, symbols, condition, *, scalar_domain=None):
    """Branch before dividing by an uncertain pivot, including rank loss.

    Large case trees retain the original equations as a conditional set.
    Each state uses only divisions guarded by a nonzero numerator. Input
    denominators are already part of the worksheet domain.
    """
    scalar = scalar_domain is not None
    variables = symbols[0] if scalar else symbols
    unknown = bare(symbols[0]) if scalar else sp.Tuple(*map(bare, symbols))

    def implicit():
        space = scalar_domain if scalar else sp.ProductSet(*([sp.S.Complexes]*len(symbols)))
        constraints = [sp.Eq(bare(expr), 0) for expr in a*sp.Matrix(symbols)-b]
        return sp.ConditionSet(unknown, sp.And(condition, *constraints), space)

    if a.rows*a.cols > 512 or a.cols > 24:
        return implicit()

    def reduce_entry(expr):
        # Keep large powers and products factored. Expanding them to cancel
        # a pivot can cost far more than solving the original system.
        if expr.count_ops()>24 or any(p.exp.is_Integer and abs(p.exp)>12 for p in expr.atoms(sp.Pow)):
            return expr
        return sp.cancel(expr)
    pending = [(a.row_join(b).tolist(), {}, condition)]
    cases = []
    splits = 0
    while pending:
        rows, solved, guard = pending.pop()
        while rows and guard is not sp.false:
            checkpoint()
            pivot = None
            for i, row in enumerate(rows):
                for j, entry in enumerate(row[:-1]):
                    if not entry:
                        continue
                    numerator = entry.as_numer_denom()[0]
                    if numerator.is_zero is True:
                        continue
                    if pivot is None or numerator.is_zero is False:
                        pivot = i, j, numerator
                    if numerator.is_zero is False:
                        break
                if pivot and pivot[2].is_zero is False:
                    break
            if pivot is None:
                guard = sp.And(guard, *(sp.Eq(row[-1], 0) for row in rows))
                break
            i, j, numerator = pivot
            if numerator.is_zero is None:
                splits += 1
                if splits > 16:
                    return implicit()
                singular = sp.And(guard, sp.Eq(numerator, 0))
                if singular is not sp.false:
                    alternate = [row[:] for row in rows]
                    alternate[i][j] = sp.S.Zero
                    pending.append((alternate, {k:r[:] for k,r in solved.items()}, singular))
                guard = sp.And(guard, sp.Ne(numerator, 0))
                if guard is sp.false:
                    break
            pivot_row = rows.pop(i)
            normalized = [reduce_entry(v/pivot_row[j]) for v in pivot_row]
            for row in [*rows, *solved.values()]:
                checkpoint()
                factor = row[j]
                if factor:
                    row[:] = [reduce_entry(v-factor*w) for v,w in zip(row,normalized)]
            solved[j] = normalized
        if guard is sp.false:
            continue
        if scalar:
            result = scalar_domain if not solved else sp.FiniteSet(solved[0][-1]).intersect(scalar_domain)
        else:
            values = list(symbols)
            for j, row in solved.items():
                values[j] = row[-1]-sum(v*s for k,(v,s) in enumerate(zip(row,symbols)) if k!=j)
            result = sp.FiniteSet(sp.Tuple(*values))
        cases.append(with_domain(result, variables, guard))
    return sp.Union(*cases)
