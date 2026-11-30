"""Compile a historical LTI block graph into an internal state model."""

from dataclasses import dataclass
import heapq

import numpy as np

from .execution import ExecutionContext
from .filters import Transfer
from .jobs import checkpoint
from .operation_provenance import content_digest,encoded_digest
from .realization_graph import RealizationGraph,_transfer_expression
from .resources import ResourceLimitError
from .scalar_expression import constant_value,numerical_value
from .state_space import StateModel
from .system_clock import validate_period

MAX_GRAPH_BLOCKS = 128
MAX_GRAPH_STATES = 128
_LOOP_RCOND = 1e-10


@dataclass(frozen=True, slots=True)
class GraphRealization:
    model: StateModel
    state_slices: dict[int, tuple[int, int]]
    direct_order: tuple[int, ...] | None
    instant_condition: float | None
    diagram: dict
    model_digest: str

    def initial(self, by_block):
        if by_block.keys() - self.state_slices.keys():
            raise ValueError('Una condición inicial nombra un bloque desconocido o sin estados.')
        result = np.zeros(self.model.states,dtype=complex)
        for key,values in by_block.items():
            start,stop = self.state_slices[key]
            values = np.asarray(values,dtype=complex)
            if values.shape != (stop-start,) or not np.isfinite(values).all():
                raise ValueError(f'El bloque {key} requiere {stop-start} condiciones iniciales finitas.')
            result[start:stop] = values
        return result


def _transfer_model(block, domain, period):
    import sympy as sp
    from .symbolic import S,Z

    variable = Z if domain=='digital' else S
    source = _transfer_expression(block.formula,domain)
    numerator,denominator = (sp.Poly(expr,variable) for expr in sp.fraction(source))
    if denominator.degree()>MAX_GRAPH_STATES:
        raise ResourceLimitError(f'El bloque {block.id} supera el límite de estados del diagrama.')
    b,a = [[numerical_value(value) for value in poly.all_coeffs()] for poly in (numerator,denominator)]
    if domain=='digital':
        b = [0j]*(len(a)-len(b))+b
    value = Transfer(b,a,domain,f'Bloque {block.id}',sample_period_s=period,roc={'mode':'right'})
    return StateModel.from_transfer(value)


def _order(dependencies):
    count = len(dependencies)
    targets = [list(np.flatnonzero(dependencies[:,column])) for column in range(count)]
    waiting = np.count_nonzero(dependencies,axis=1)
    ready = list(np.flatnonzero(waiting==0))
    heapq.heapify(ready)
    ordered = []
    while ready:
        row = heapq.heappop(ready)
        ordered.append(int(row))
        for target in targets[row]:
            waiting[target] -= 1
            if waiting[target]==0:
                heapq.heappush(ready,int(target))
    return ordered if len(ordered)==count else None


def _instant(p, q, c, d):
    coupling = d[:,None]*p
    sources = np.column_stack((c,d[:,None]*q))
    order = _order(coupling != 0)
    if order is not None:
        solutions = sources.copy()
        for row in order:
            checkpoint()
            solutions[row] = sources[row]+coupling[row]@solutions
        return solutions,order,None
    matrix = np.eye(len(d))-coupling
    singular = np.linalg.svd(matrix,compute_uv=False)
    if singular[-1] <= max(matrix.shape)*np.finfo(float).eps*singular[0]:
        raise ValueError('El lazo algebraico es singular y no determina las salidas de los bloques.')
    condition = float(singular[0]/singular[-1])
    if condition >= 1/_LOOP_RCOND:
        raise ValueError('El lazo algebraico está demasiado mal condicionado para resolverlo con precisión certificada.')
    return np.linalg.solve(matrix,sources),None,condition


def compile_realization(graph: RealizationGraph, *, period_s=None, context=None):
    """Keep internal states even when they are hidden from the zero-state transfer."""
    if not isinstance(graph,RealizationGraph):
        raise TypeError('Se requiere un diagrama RealizationGraph.')
    ctx = context if context is not None else ExecutionContext()
    ctx.checkpoint()
    if len(graph.blocks)>MAX_GRAPH_BLOCKS or len(graph.wires)>4*MAX_GRAPH_BLOCKS:
        raise ResourceLimitError('El perfil de simulación admite hasta 128 bloques y 512 conexiones.')
    incoming,input_id,output_id,nodes = graph.connections_for_transfer()
    period = graph.sample_period_s
    if graph.domain=='digital':
        if period_s is not None:
            candidate = validate_period(period_s,graph.domain)
            if period is not None and not np.isclose(period,candidate,rtol=1e-12,atol=0):
                raise ValueError('El período solicitado no coincide con los relojes del diagrama.')
            period = candidate
        if period is None:
            raise ValueError('Indicá un período en segundos para simular el diagrama discreto.')
    elif period_s is not None:
        raise ValueError('El diagrama continuo no usa un período de actualización del modelo.')

    def calculate():
        ranges,states,local = {},0,{}
        indices = {block.id:index for index,block in enumerate(nodes)}
        for row,block in enumerate(nodes):
            checkpoint()
            if block.kind=='memory':
                model = StateModel([[0]],[[1]],[[1]],[[0]],period,f'Memoria {block.id}')
            elif block.kind=='transfer':
                model = _transfer_model(block,graph.domain,period)
            else:
                model = None
            if model is not None:
                local[row] = model
                if model.states:
                    if states+model.states>MAX_GRAPH_STATES:
                        raise ResourceLimitError('El diagrama supera los 128 estados admitidos.')
                    ranges[block.id] = states,states+model.states
                    states += model.states
        n = len(nodes)
        a = np.zeros((states,states),dtype=complex)
        b = np.zeros((states,n),dtype=complex)
        c = np.zeros((n,states),dtype=complex)
        d = np.ones(n,dtype=complex)
        p = np.zeros((n,n),dtype=complex)
        q = np.zeros((n,1),dtype=complex)
        for row,block in enumerate(nodes):
            checkpoint()
            if row in local:
                model = local[row]
                d[row] = model.D[0,0]
                if model.states:
                    start,stop = ranges[block.id]
                    a[start:stop,start:stop] = model.A
                    b[start:stop,row] = model.B[:,0]
                    c[row,start:stop] = model.C[0]
            elif block.kind=='gain':
                d[row] = constant_value(block.gain)
            for wire in incoming[block.id]:
                if wire.source==input_id:
                    q[row,0] += wire.sign_at(block)
                else:
                    p[row,indices[wire.source]] += wire.sign_at(block)
        with np.errstate(over='ignore',invalid='ignore'):
            solution,order,condition = _instant(p,q,c,d)
            f,g = solution[:,:states],solution[:,states:]
            output = indices[output_id]
            model = StateModel(a+b@(p@f),b@(q+p@g),f[output:output+1],g[output:output+1],
                               period,'Diagrama de realización')
        ordered_ids = None if order is None else tuple(nodes[row].id for row in order)
        return GraphRealization(model,ranges,ordered_ids,condition,graph.to_document(),
                                content_digest(model,ctx.checkpoint))

    estimate = 8192+512*(len(nodes)+MAX_GRAPH_STATES)**2
    return ctx.run(calculate,work_bytes=estimate)


def store_realization_model(project, result: GraphRealization, *, parent=None, context=None, tool=None):
    ctx = context if context is not None else ExecutionContext()
    report = {'report':'El modelo conserva los estados internos de todos los bloques del diagrama.',
              'state_slices':{str(key):list(span) for key,span in result.state_slices.items()},
              'direct_order':result.direct_order,'instant_condition':result.instant_condition,
              'step_s':result.model.dt,'diagram':result.diagram}
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        parents,digests = (),()
        if parent is not None:
            parents,digests = (parent,),(encoded_digest('calculation',staged.get(parent),ctx.checkpoint),)
        diagram = {'diagram':result.diagram,'step_s':result.model.dt}
        proof = encoded_digest('calculation',diagram,ctx.checkpoint)
        diagram_id = staged.add(diagram,title='Diagrama compilado',operation='Compilar diagrama',
                                parents=parents,tool=tool,verification=(proof,digests,ctx.checkpoint))
        model_id = staged.add(result.model,operation='Estados internos del diagrama',parents=[diagram_id],
                              tool=tool,verification=(result.model_digest,(proof,),ctx.checkpoint))
        report['calculated_data'] = {'model':{'result_id':model_id}}
        key = staged.add(report,title='Realización interna del diagrama',operation='Compilar diagrama',
                         parents=[diagram_id,model_id],tool=tool,
                         verification=(encoded_digest('calculation',report,ctx.checkpoint),
                                       (proof,result.model_digest),ctx.checkpoint))
    return {'diagram_id':diagram_id,'model_id':model_id,'result_id':key}
