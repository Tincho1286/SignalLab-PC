"""Shared execution and publication for analysis and discretization of states."""

from dataclasses import dataclass
import math

from .execution import ExecutionContext
from .operation_provenance import content_digest, encoded_digest, settings_digest
from .result_journal import snapshot
from .state_space import DISCRETIZATION_METHODS, StateModel


@dataclass(frozen=True, slots=True)
class StateRequest:
    operation: str
    period_s: float | None = None
    method: str | None = None

    def __post_init__(self):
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
        return document

    @classmethod
    def from_document(cls, document):
        if (not isinstance(document, dict) or type(document.get('schema')) is not int
                or document['schema'] != 1 or document.keys() - {'schema', 'operation', 'period_s', 'method'}):
            raise ValueError('La solicitud de estados requiere el esquema 1.')
        request = cls(document.get('operation'), document.get('period_s'), document.get('method'))
        if request.document().keys() != document.keys():
            raise ValueError('El período y el método sólo corresponden a la discretización.')
        return request


@dataclass(frozen=True, slots=True)
class StateExecution:
    request: StateRequest
    model: StateModel
    model_sha256: str
    result: dict | StateModel
    result_sha256: str


def _result_digest(result, context):
    if isinstance(result, StateModel):
        return content_digest(result, context.checkpoint)
    return encoded_digest('calculation', snapshot(result, None), context.checkpoint)


def run_state(model, request: StateRequest, *, context=None):
    if not isinstance(model, StateModel) or not isinstance(request, StateRequest):
        raise TypeError('Se requiere un StateModel y una solicitud de estados.')
    ctx = context if context is not None else ExecutionContext()
    n, m, p = model.states, model.inputs, model.outputs
    entries = n*n + n*(m+p) + m*p
    if request.operation == 'analysis':
        entries += n*n*(m+p)
    else:
        entries += (n + (2 if request.method == 'foh' else 1)*m)**2

    def calculate():
        source = StateModel(model.A, model.B, model.C, model.D, model.dt, model.name)
        model_digest = content_digest(source, ctx.checkpoint)
        result = (source.analysis(details=True) if request.operation == 'analysis'
                  else source.discretize(request.period_s, request.method))
        return StateExecution(request, source, model_digest, result, _result_digest(result, ctx))

    return ctx.run(calculate, work_bytes=4096+384*entries)


def store_state(project, execution: StateExecution, *, model_id=None, source_parent=None,
                context=None, tool=None):
    ctx = context if context is not None else ExecutionContext()
    document = execution.request.document()
    request_digest = settings_digest(document)
    analysis = snapshot(execution.result, None) if document['operation'] == 'analysis' else None
    if analysis is not None and encoded_digest('calculation', analysis, ctx.checkpoint) != execution.result_sha256:
        raise ValueError('El análisis cambió después del cálculo.')
    operation = ('Análisis de estados' if execution.request.operation == 'analysis'
                 else 'Discretización ' + execution.request.method)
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
        if isinstance(execution.result, StateModel):
            result_id = staged.add(execution.result, operation=operation, parents=[model_id], tool=tool,
                                   verification=(execution.result_sha256, (source_digest,), ctx.checkpoint))
            summary['result'] = {'result_id': result_id}
            parents, digests = [model_id, result_id], (source_digest, execution.result_sha256)
        else:
            summary['analysis'] = analysis
            parents, digests = [model_id], (source_digest,)
        digest = encoded_digest('calculation', summary, ctx.checkpoint)
        report_id = staged.add(summary, title=operation, operation=operation, parents=parents, tool=tool,
                               verification=(digest, digests, ctx.checkpoint))
    return {'model_id': model_id, 'result_id': result_id if len(parents) == 2 else report_id,
            'report_id': report_id, 'request_sha256': request_digest}
