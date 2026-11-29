"""Shared execution and publication for analysis and discretization of states."""

from dataclasses import dataclass
import math
import numpy as np

from .execution import ExecutionContext
from .operation_provenance import content_digest, encoded_digest, settings_digest
from .result_journal import snapshot
from .state_control import LQRDesign, design_lqr
from .state_modes import MAX_PBH_STATES
from .state_space import DISCRETIZATION_METHODS, StateModel


def _weights(value, label):
    matrix = np.asarray(value, dtype=complex)
    if (matrix.ndim != 2 or not 1 <= matrix.shape[0] <= MAX_PBH_STATES
            or matrix.shape[0] != matrix.shape[1] or not np.isfinite(matrix).all()):
        raise ValueError(f'{label} requiere una matriz cuadrada y finita de hasta {MAX_PBH_STATES} filas.')
    return tuple(tuple(row) for row in matrix.tolist())


def _read_weights(value):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_PBH_STATES:
        raise ValueError('El coste requiere una matriz cuadrada de pares [real, imaginaria].')
    for row in value:
        if not isinstance(row, list) or len(row) != len(value):
            raise ValueError('El coste requiere una matriz cuadrada de pares [real, imaginaria].')
        if any(not isinstance(pair, list) or len(pair) != 2
               or any(type(part) not in (int, float) for part in pair) for pair in row):
            raise ValueError('Cada valor del coste requiere un par [real, imaginaria].')
    try:
        return tuple(tuple(complex(*pair) for pair in row) for row in value)
    except OverflowError as error:
        raise ValueError('Los costes deben ser representables con precisión float64.') from error


@dataclass(frozen=True, slots=True)
class StateRequest:
    operation: str
    period_s: float | None = None
    method: str | None = None
    q: tuple[tuple[complex, ...], ...] | None = None
    r: tuple[tuple[complex, ...], ...] | None = None

    def __post_init__(self):
        if self.operation == 'lqr' and self.period_s is None and self.method is None:
            object.__setattr__(self, 'q', _weights(self.q, 'Q'))
            object.__setattr__(self, 'r', _weights(self.r, 'R'))
            return
        if self.q is not None or self.r is not None:
            raise ValueError('Las matrices Q y R corresponden al regulador LQR.')
        if self.operation == 'analysis' and self.period_s is None and self.method is None:
            return
        if (self.operation != 'discretize' or not isinstance(self.method, str)
                or self.method not in DISCRETIZATION_METHODS):
            raise ValueError('Elegí un análisis o un método de discretización válido.')
        try:
            period = float(self.period_s) if type(self.period_s) in (int, float) else math.nan
        except OverflowError:
            period = math.inf
        if not math.isfinite(period) or period <= 0:
            raise ValueError('El período debe ser positivo, finito y expresado en segundos.')
        object.__setattr__(self, 'period_s', period)

    def document(self):
        document = {'schema': 1, 'operation': self.operation}
        if self.operation == 'discretize':
            document.update(period_s=self.period_s, method=self.method)
        if self.operation == 'lqr':
            document.update({name: [[[value.real,value.imag] for value in row] for row in matrix]
                             for name,matrix in (('q',self.q),('r',self.r))})
        return document

    @classmethod
    def from_document(cls, document):
        if (not isinstance(document, dict) or type(document.get('schema')) is not int
                or document['schema'] != 1
                or document.keys() - {'schema', 'operation', 'period_s', 'method', 'q', 'r'}):
            raise ValueError('La solicitud de estados requiere el esquema 1.')
        matrices = {name: _read_weights(document[name]) for name in ('q','r') if name in document}
        request = cls(document.get('operation'), document.get('period_s'), document.get('method'), **matrices)
        if request.document().keys() != document.keys():
            raise ValueError('La solicitud debe incluir los campos de la operación seleccionada.')
        return request


@dataclass(frozen=True, slots=True)
class StateExecution:
    request: StateRequest
    model: StateModel
    model_sha256: str
    result: dict | StateModel | LQRDesign
    result_sha256: str


def _typed_output(result):
    return result.closed_loop if isinstance(result, LQRDesign) else result if isinstance(result, StateModel) else None


def _diagnostics(result, model_digest):
    if isinstance(result, LQRDesign):
        result = {'gain': result.gain, 'cost_to_go': result.cost_to_go, 'poles': result.poles,
                  'riccati_residual': result.riccati_residual, 'stability_margin': result.stability_margin,
                  'closed_loop_sha256': model_digest}
    return None if isinstance(result, StateModel) else snapshot(result, None)


def _result_proof(result, context):
    typed = _typed_output(result)
    typed_digest = content_digest(typed, context.checkpoint) if typed is not None else None
    diagnostic = _diagnostics(result, typed_digest)
    digest = typed_digest if diagnostic is None else encoded_digest('calculation', diagnostic, context.checkpoint)
    return digest, typed, typed_digest, diagnostic


def run_state(model, request: StateRequest, *, context=None):
    if not isinstance(model, StateModel) or not isinstance(request, StateRequest):
        raise TypeError('Se requiere un StateModel y una solicitud de estados.')
    ctx = context if context is not None else ExecutionContext()
    n, m, p = model.states, model.inputs, model.outputs
    entries = n*n + n*(m+p) + m*p
    if request.operation == 'lqr':
        with ctx.reserve(4096+128*entries):
            source = StateModel(model.A, model.B, model.C, model.D, model.dt, model.name)
            model_digest = content_digest(source, ctx.checkpoint)
        result = design_lqr(source, request.q, request.r, context=ctx)
        result_digest, *_ = _result_proof(result, ctx)
        return StateExecution(request, source, model_digest, result, result_digest)
    if request.operation == 'analysis':
        entries += n*n*(m+p)
    else:
        entries += (n + (2 if request.method == 'foh' else 1)*m)**2

    def calculate():
        source = StateModel(model.A, model.B, model.C, model.D, model.dt, model.name)
        model_digest = content_digest(source, ctx.checkpoint)
        result = (source.analysis(details=True) if request.operation == 'analysis'
                  else source.discretize(request.period_s, request.method))
        result_digest, *_ = _result_proof(result, ctx)
        return StateExecution(request, source, model_digest, result, result_digest)

    return ctx.run(calculate, work_bytes=4096+384*entries)


def store_state(project, execution: StateExecution, *, model_id=None, source_parent=None,
                context=None, tool=None):
    ctx = context if context is not None else ExecutionContext()
    document = execution.request.document()
    request_digest = settings_digest(document)
    result_digest, typed, typed_digest, diagnostic = _result_proof(execution.result, ctx)
    if result_digest != execution.result_sha256:
        raise ValueError('El resultado cambió después del cálculo.')
    operation = {'analysis': 'Análisis de estados', 'discretize': 'Discretización',
                 'lqr': 'Diseño de regulador LQR'}[execution.request.operation]
    if execution.request.method is not None:
        operation += ' ' + execution.request.method
    source_digest = execution.model_sha256
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        if model_id is None:
            parents = () if source_parent is None else (source_parent,)
            digests = () if source_parent is None else (content_digest(staged.get(source_parent), ctx.checkpoint),)
            model_id = staged.add(execution.model, operation='Modelo de entrada', tool=tool,
                                  parents=parents, verification=(source_digest, digests, ctx.checkpoint))
        summary = {'schema': 1, 'kind': 'state-calculation', 'request': document,
                   'request_sha256': request_digest, 'model_sha256': source_digest,
                   'result_sha256': execution.result_sha256}
        parents, digests = [model_id], [source_digest]
        if typed is not None:
            result_id = staged.add(typed, operation=operation, parents=parents, tool=tool,
                                   verification=(typed_digest, digests, ctx.checkpoint))
            summary['result'] = {'result_id': result_id}
            parents.append(result_id)
            digests.append(typed_digest)
        if diagnostic is not None:
            summary['analysis' if document['operation'] == 'analysis' else 'diagnostics'] = diagnostic
        digest = encoded_digest('calculation', summary, ctx.checkpoint)
        report_id = staged.add(summary, title=operation, operation=operation, parents=parents, tool=tool,
                               verification=(digest, digests, ctx.checkpoint))
    return {'model_id': model_id, 'result_id': result_id if typed is not None else report_id,
            'report_id': report_id, 'request_sha256': request_digest}
