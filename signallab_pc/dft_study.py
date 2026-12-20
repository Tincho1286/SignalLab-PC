"""Study an observed record and its DFT without changing Fourier conventions."""

from dataclasses import dataclass, replace
from math import pi
from numbers import Integral

from .course_tools import window_record
from .dft_application import DFTRequest, DFTResult, calculate_dft, stage_dft, store_dft
from .execution import ExecutionContext
from .fourier import dtft
from .model import Signal
from .operation_provenance import content_digest
from .operations import dft
from .resources import ensure_working_set
from .result_summary import Section, Summary, number
from .spectral_scaling import energy_description


@dataclass(frozen=True)
class DFTStudy:
    transform: DFTResult
    observed: Signal
    window: Signal | None
    curve: Signal | None
    window_spectrum: Signal | None
    source_digest: str | None

    def summary(self, source, window_name):
        provenance = self.transform.provenance
        length, observed = provenance.length, min(self.observed.values.size, provenance.length)
        rate = provenance.sample_rate_hz
        rows = [
            ('Muestras en la señal', source.values.size),
            ('Muestras observadas L', observed),
            ('Puntos de la DFT N', length),
            ('Ceros agregados', length - observed),
            ('Ventana', window_name),
            ('Separación entre bins', number(2*pi/length) + ' rad/muestra'),
        ]
        if rate:
            rows.extend((('Tasa de muestreo Fs', number(rate) + ' Hz'),
                         ('Separación entre bins', number(rate/length) + ' Hz'),
                         ('Duración observada L/Fs', number(observed/rate) + ' s')))
        if self.window is not None:
            rows.extend((('Ganancia coherente', number(self.window.values.real.mean())),
                         ('Energía del registro observado', energy_description(self.observed.values)),
                         ('Energía a partir de la DFT', energy_description(self.transform.spectrum.values, length))))
        return Summary('DFT del registro observado', [Section('Observación y rejilla', rows=rows, paragraphs=[
            'La duración observada y la ventana afectan la capacidad de separar tonos. '
            'Agregar ceros acerca las evaluaciones en frecuencia.',
        ])])


def observation_dimensions(samples, observed=None, length=None):
    """Resolve the actual observation length and the DFT grid size."""
    if observed is not None and (isinstance(observed,bool) or not isinstance(observed,Integral) or not 1<=observed<=samples):
        raise ValueError('L debe estar entre 1 y la cantidad de muestras del registro.')
    size=length if length is not None else observed if observed is not None else samples
    if isinstance(size,bool) or not isinstance(size,Integral) or size<1:
        raise ValueError('N debe ser un entero positivo.')
    if observed is not None and observed>size:
        raise ValueError('N debe ser mayor o igual que las muestras observadas L.')
    return observed if observed is not None else min(samples,size),size


def analyze(source, observed, length, window, beta, phase, points=None):
    from .system_clock import spectrum_clock
    execution = ExecutionContext()
    count,size = observation_dimensions(source.values.size,observed,length)
    spectrum_clock(source)
    prepare = observed is not None or window != 'boxcar' or points is not None
    if prepare:
        ensure_working_set(count + size + (points or 0), live_arrays=14)
        execution.checkpoint()
        source_digest = content_digest(source, execution.checkpoint)
        samples, weights = window_record(source, count, window, beta)
    else:
        samples, weights, source_digest = source, None, None
    curve = window_spectrum = None
    with execution.aggregate_progress() as progress:
        transform = calculate_dft(DFTRequest(samples, size, phase_reference=phase), execution)
        progress.checkpoint(30)
        if points is not None:
            # Evaluate the same observed samples and phase convention as the bins.
            curve_input = samples if phase == 'sample_indices' else replace(samples, origin=0)
            curve = dtft(curve_input, count=points)
            curve.metadata['dtft_phase_reference'] = phase
            if 'amplitude_units' in samples.metadata:
                curve.metadata['amplitude_units'] = samples.metadata['amplitude_units']
        progress.checkpoint(80)
        if weights is not None:
            window_spectrum = dft(weights, transform.provenance.length, centered=True, phase_reference=phase)
        progress.checkpoint(100)
    return DFTStudy(transform, samples, weights, curve, window_spectrum, source_digest)


def publish(project, study, source, source_id, source_parents, source_operation, operation, tool):
    """Commit the input, its preparation and results as one transaction."""
    if study.window is None:
        original, spectrum_id = store_dft(
            project, study.transform, source_id=source_id, source=source if source_id is None else None,
            source_parents=source_parents, source_operation=source_operation, operation=operation, tool=tool)
        return original, [(spectrum_id, study.transform.spectrum)]
    execution = ExecutionContext()
    with project.stage_records(before_commit=execution.checkpoint) as batch:
        original = source_id or batch.add(source, operation=source_operation, parents=source_parents, tool=tool)
        observed_id = batch.add(
            study.observed, operation='Observar y enventanar', parents=(original,), tool=tool,
            verification=(content_digest(study.observed, execution.checkpoint),
                          (study.source_digest,), execution.checkpoint))
        spectrum_id = stage_dft(batch, study.transform, observed_id, operation=operation, tool=tool,
                                checkpoint=execution.checkpoint)
        window_id = batch.add(study.window, operation='Ventana de análisis', parents=(original,), tool=tool)
        records = [(spectrum_id, study.transform.spectrum), (observed_id, study.observed), (window_id, study.window)]
        for value, parent, label in ((study.curve, observed_id, 'DTFT del registro observado'),
                                     (study.window_spectrum, window_id, 'Espectro de la ventana')):
            if value is not None:
                records.append((batch.add(value, operation=label, parents=(parent,), tool=tool), value))
    return original, records
