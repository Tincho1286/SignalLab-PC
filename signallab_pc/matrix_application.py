"""Application-level request and storage for dense numerical matrix operations."""

from dataclasses import dataclass

import numpy as np

from .execution import ExecutionContext
from .matrix_document import decode_pairs, encode_pairs, finite_matrix
from .numerical_linear import MAX_DIMENSION, MATRIX_OPERATIONS, RHS_OPERATIONS, MatrixStudy, study_matrix
from .operation_provenance import encoded_digest, settings_digest
from .result_journal import snapshot
from .result_summary import number


@dataclass(frozen=True, slots=True)
class MatrixRequest:
    operation: str
    matrix: np.ndarray
    rhs: np.ndarray | None = None
    rcond: float | None = None

    def __post_init__(self):
        if not isinstance(self.operation,str) or self.operation not in MATRIX_OPERATIONS:
            raise ValueError('Operación de álgebra lineal desconocida.')
        matrix = finite_matrix(self.matrix,'A',MAX_DIMENSION).copy()
        matrix.setflags(write=False)
        object.__setattr__(self,'matrix',matrix)
        if self.operation in RHS_OPERATIONS:
            rhs = np.asarray(self.rhs)
            rhs = finite_matrix(rhs[:,None] if rhs.ndim == 1 else rhs,'B',MAX_DIMENSION).copy()
            if rhs.shape[0] != matrix.shape[0]:
                raise ValueError('A y B deben tener la misma cantidad de filas.')
            rhs.setflags(write=False)
            object.__setattr__(self,'rhs',rhs)
        elif self.rhs is not None:
            raise ValueError('B sólo se usa para resolver sistemas o ajustar por mínimos cuadrados.')
        if self.rcond is not None:
            object.__setattr__(self,'rcond',float(self.rcond))

    def document(self):
        document = {'schema':1,'operation':self.operation,'a':encode_pairs(self.matrix)}
        if self.rhs is not None:
            document['b'] = encode_pairs(self.rhs)
        if self.rcond is not None:
            document['rcond'] = self.rcond
        return document

    @classmethod
    def from_document(cls, document):
        if (not isinstance(document,dict) or type(document.get('schema')) is not int or document['schema'] != 1
                or not {'operation','a'} <= document.keys()
                or document.keys() - {'schema','operation','a','b','rcond'}):
            raise ValueError('La solicitud matricial requiere el esquema 1, la operación y la matriz A.')
        rhs = decode_pairs(document['b'],MAX_DIMENSION) if 'b' in document else None
        if 'rcond' in document and type(document['rcond']) not in (float,int):
            raise ValueError('rcond requiere una tolerancia numérica.')
        return cls(document['operation'],decode_pairs(document['a'],MAX_DIMENSION),rhs,document.get('rcond'))


@dataclass(frozen=True, slots=True)
class MatrixExecution:
    study: MatrixStudy
    document: dict
    digest: str


def study_summary(study):
    title = MATRIX_OPERATIONS[study.operation]
    rows, columns = study.shape
    condition = number(study.condition) if study.condition is not None else 'Rango deficiente a esta tolerancia'
    lines = [title, f'Matriz A · {rows} × {columns}', f'Rango numérico · {study.rank}',
             f'Condición en norma 2 · {condition}', f'Tolerancia relativa de rango · {number(study.rcond)}']
    if study.operation in ('lu','qr','cholesky','svd'):
        lines.append(f'Los factores reconstruyen A dividida por su escala · {number(study.scale or 1.)}.')
    if study.operation in RHS_OPERATIONS:
        labels = {'family':'Familia de soluciones', 'unique':'Solución única para el criterio elegido',
                  'minimum_norm':'Ajuste de norma mínima'}
        lines += [labels[study.metrics['solution_kind']],
                  'Residuo relativo máximo respecto de B · ' + number(max(study.metrics['relative_residual'])),
                  'Error hacia atrás normwise máximo · ' + number(max(study.metrics['normwise_backward_error']))]
    for key,label in (('relative_reconstruction','Residuo relativo de reconstrucción'),
                      ('orthogonality_error','Error de ortogonalidad'),
                      ('relative_eigenpair_residual','Residuo relativo de los autovectores'),
                      ('relative_nullspace_residual','Residuo relativo del espacio nulo')):
        if key in study.metrics:
            lines.append(label+' · '+number(study.metrics[key]))
    return '\n\n'.join(lines)


def run_matrix(request: MatrixRequest, *, context=None):
    ctx = context if context is not None else ExecutionContext()
    study = study_matrix(request.matrix,request.operation,rhs=request.rhs,rcond=request.rcond,context=ctx)
    entries = request.matrix.size + (request.rhs.size if request.rhs is not None else 0)
    entries += sum(value.size for value in study.arrays.values())
    with ctx.reserve(4096+512*entries):
        document = request.document()
        receipt = {'schema':1,'kind':'numerical-matrix','request':document,
                   'request_sha256':settings_digest(document),'study':snapshot(study,None),
                   'report':study_summary(study)}
        return MatrixExecution(study,receipt,encoded_digest('calculation',receipt,ctx.checkpoint))


def store_matrix(project, execution: MatrixExecution, *, context=None, tool=None, source_proofs=()):
    ctx = context if context is not None else ExecutionContext()
    sources=dict(source_proofs)
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        return staged.add(execution.document,title='Álgebra lineal numérica',
                          operation=execution.study.operation,tool=tool,parents=sources,
                          verification=(execution.digest,tuple(sources.values()),ctx.checkpoint))
