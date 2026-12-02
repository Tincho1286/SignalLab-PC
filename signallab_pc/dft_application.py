"""Application boundary for one finite, forward DFT."""

from dataclasses import asdict, dataclass, field

from . import operations
from .execution import ExecutionContext
from .model import Signal
from .operation_provenance import content_digest, scientific_metadata, settings_digest, verify_inputs
from .project import Project


@dataclass(frozen=True, slots=True)
class DFTRequest:
    signal: Signal
    length: int | None = None
    centered: bool = True
    phase_reference: str = 'sample_indices'


DFTExecution = ExecutionContext


@dataclass(frozen=True, slots=True)
class DFTProvenance:
    length: int
    centered: bool
    phase_reference: str
    input_units: str
    input_origin: int
    input_length: int
    sample_rate_hz: float | None
    time_start_s: float | None


@dataclass(frozen=True, slots=True)
class DFTResult:
    spectrum: Signal
    provenance: DFTProvenance
    estimated_work_bytes: int
    _verification: tuple[str, str, str] | None = field(default=None, repr=False, compare=False)


def calculate_dft(request: DFTRequest, execution: DFTExecution | None = None) -> DFTResult:
    execution = execution or DFTExecution()
    execution.checkpoint(0)
    if not isinstance(request.signal, Signal):
        raise TypeError('La DFT requiere una Signal.')
    if type(request.centered) is not bool:
        raise ValueError('El orden centrado debe ser un booleano.')
    length = operations.dft_length(request.signal, request.length)
    estimate = length * operations.DFT_WORK_BYTES_PER_BIN
    source_digest = content_digest(request.signal, execution.checkpoint)
    spectrum = execution.run(lambda: operations.dft(
        request.signal, length, centered=request.centered, phase_reference=request.phase_reference),
        work_bytes=estimate)
    clock = spectrum.metadata['input_clock']
    provenance = DFTProvenance(length, request.centered, request.phase_reference,
                               request.signal.units, spectrum.metadata['input_origin'],
                               spectrum.metadata['input_length'], clock.get('sample_rate_hz'),
                               clock.get('time_start_s'))
    spectrum.metadata['dft_provenance'] = scientific_metadata('dft', provenance)
    spectrum_digest = content_digest(spectrum, execution.checkpoint)
    execution.checkpoint(100)
    verify_inputs((request.signal,), (source_digest,), execution.checkpoint)
    proof = (source_digest, spectrum_digest, settings_digest([asdict(provenance), estimate]))
    return DFTResult(spectrum, provenance, estimate, proof)


def verify_dft_result(result):
    proof = result._verification
    if proof is None or proof[2] != settings_digest([asdict(result.provenance), result.estimated_work_bytes]):
        raise ValueError('El resultado DFT carece de procedencia válida. Volvé a calcular.')
    return proof[:2]


def stage_dft(batch, result, source_id, *, operation, tool, checkpoint):
    source_digest, spectrum_digest = verify_dft_result(result)
    parents = () if source_id is None else (source_id,)
    expected = () if source_id is None else (source_digest,)
    return batch.add(result.spectrum, operation=operation, parents=parents, tool=tool,
                     verification=(spectrum_digest, expected, checkpoint))


def store_dft(project: Project, result: DFTResult, *, source_id=None, source=None,
              source_parents=(), source_operation='Entrada DFT', operation='DFT',
              tool=None, execution: DFTExecution | None = None) -> tuple[str | None, str]:
    """Publish a complete result and, when supplied, its new source together."""
    execution = execution or DFTExecution()
    execution.checkpoint()
    if source is not None and (source_id is not None or not isinstance(source, Signal)):
        raise ValueError('Indicá una señal nueva o el identificador de su registro existente.')
    with project.stage_records(before_commit=execution.checkpoint) as staged:
        if source is not None:
            source_id = staged.add(source, operation=source_operation, parents=source_parents, tool=tool)
        result_id = stage_dft(staged, result, source_id, operation=operation, tool=tool,
                              checkpoint=execution.checkpoint)
    return source_id, result_id
