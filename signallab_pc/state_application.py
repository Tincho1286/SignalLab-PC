"""Shared execution and publication for analysis and discretization of states."""

from dataclasses import dataclass
import math

import numpy as np

from .execution import ExecutionContext
from .matrix_document import decode_pairs, encode_pairs, finite_matrix
from .operation_provenance import content_digest, encoded_digest, settings_digest
from .result_journal import snapshot
from .state_control import LQRDesign, MAX_PLACEMENT_STATES, PlacementDesign, design_lqr, design_placement
from .state_modes import MAX_PBH_STATES
from .state_reduction import BalancedReduction,MAX_BALANCED_STATES,balanced_truncation
from .state_space import DISCRETIZATION_METHODS, StateModel


def _weights(value, label):
    matrix = finite_matrix(value, label, MAX_PBH_STATES, square=True)
    return tuple(tuple(row) for row in matrix.tolist())


@dataclass(frozen=True, slots=True)
class StateRequest:
    operation: str
    period_s: float | None = None
    method: str | None = None
    q: tuple[tuple[complex, ...], ...] | None = None
    r: tuple[tuple[complex, ...], ...] | None = None
    poles: tuple[complex, ...] | None = None
    order: int | None = None

    def __post_init__(self):
        if self.operation=='reduce' and all(value is None for value in (self.period_s,self.method,self.q,self.r,self.poles)):
            if type(self.order) is not int or not 1<=self.order<MAX_BALANCED_STATES:
                raise ValueError(f'El orden reducido debe ser entero, entre 1 y {MAX_BALANCED_STATES-1}.')
            return
        if self.order is not None:
            raise ValueError('El orden reducido corresponde a la operación de reducción balanceada.')
        if self.operation in ('place','observer') and all(value is None for value in (self.period_s,self.method,self.q,self.r)):
            if self.poles is None or not 1<=len(self.poles)<=MAX_PLACEMENT_STATES:
                raise ValueError(f'Ingresá hasta {MAX_PLACEMENT_STATES} polos objetivo.')
            values=tuple(complex(value) for value in self.poles)
            if not np.isfinite(values).all():
                raise ValueError('Los polos objetivo deben ser finitos.')
            object.__setattr__(self,'poles',values)
            return
        if self.poles is not None:
            raise ValueError('Los polos objetivo corresponden a la asignación o al observador.')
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
            document.update(q=encode_pairs(self.q), r=encode_pairs(self.r))
        if self.operation in ('place','observer'):
            document['poles']=encode_pairs([self.poles])[0]
        if self.operation=='reduce':document['order']=self.order
        return document

    @classmethod
    def from_document(cls, document):
        if (not isinstance(document, dict) or type(document.get('schema')) is not int
                or document['schema'] != 1
                or document.keys() - {'schema', 'operation', 'period_s', 'method', 'q', 'r', 'poles', 'order'}):
            raise ValueError('La solicitud de estados requiere el esquema 1.')
        matrices = {name: decode_pairs(document[name], MAX_PBH_STATES) for name in ('q','r') if name in document}
        poles=decode_pairs([document['poles']],MAX_PLACEMENT_STATES)[0] if 'poles' in document else None
        request = cls(document.get('operation'), document.get('period_s'), document.get('method'), **matrices,poles=poles,order=document.get('order'))
        if request.document().keys() != document.keys():
            raise ValueError('La solicitud debe incluir los campos de la operación seleccionada.')
        return request


@dataclass(frozen=True, slots=True)
class StateExecution:
    request: StateRequest
    model: StateModel
    model_sha256: str
    result: dict | StateModel | LQRDesign | PlacementDesign | BalancedReduction
    result_sha256: str


def _typed_output(result):
    if isinstance(result,LQRDesign):return result.closed_loop
    if isinstance(result,PlacementDesign):return result.realization
    if isinstance(result,BalancedReduction):return result.reduced
    return result if isinstance(result, StateModel) else None


def _diagnostics(result, model_digest):
    if isinstance(result, LQRDesign):
        result = {'gain': result.gain, 'cost_to_go': result.cost_to_go, 'poles': result.poles,
                  'riccati_residual': result.riccati_residual, 'stability_margin': result.stability_margin,
                  'closed_loop_sha256': model_digest}
    if isinstance(result,PlacementDesign):
        result={'gain':result.gain,'poles':result.poles,'target_poles':result.requested_poles,
                'pole_residual':result.pole_residual,'rank_ratio':result.rank_ratio,'stability_margin':result.stability_margin,
                'method':result.method,'iterations':result.iterations,'observer':result.observer,'realization_sha256':model_digest}
    if isinstance(result,BalancedReduction):
        result={'hankel_values':result.hankel_values,'lift':result.lift,'project':result.project,
                'theoretical_error_bound':result.theoretical_error_bound,'lyapunov_residuals':result.lyapunov_residuals,
                'projection_residual':result.projection_residual,'reduced_sha256':model_digest}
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
    if request.operation in ('lqr','place','observer','reduce'):
        with ctx.reserve(4096+128*entries):
            source = StateModel(model.A, model.B, model.C, model.D, model.dt, model.name)
            model_digest = content_digest(source, ctx.checkpoint)
        if request.operation=='lqr':result=design_lqr(source,request.q,request.r,context=ctx)
        elif request.operation=='reduce':result=balanced_truncation(source,request.order,context=ctx)
        else:result=design_placement(source,request.poles,observer=request.operation=='observer',context=ctx)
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
                 'lqr': 'Diseño de regulador LQR','place':'Asignación de polos',
                 'observer':'Diseño de observador','reduce':'Reducción balanceada'}[execution.request.operation]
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
            summary['calculated_data'] = {'result': {'result_id': result_id}}
            parents.append(result_id)
            digests.append(typed_digest)
        if diagnostic is not None:
            summary['analysis' if document['operation'] == 'analysis' else 'diagnostics'] = diagnostic
        digest = encoded_digest('calculation', summary, ctx.checkpoint)
        report_id = staged.add(summary, title=operation, operation=operation, parents=parents, tool=tool,
                               verification=(digest, digests, ctx.checkpoint))
    return {'model_id': model_id, 'result_id': result_id if typed is not None else report_id,
            'report_id': report_id, 'request_sha256': request_digest}
