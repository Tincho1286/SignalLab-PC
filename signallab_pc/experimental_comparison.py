"""Explicit clock, RF and amplitude alignment for model/experiment comparisons."""

from dataclasses import asdict, dataclass
import math

import numpy as np

from .comparison_core import common_clock_samples, errors, physical_clock
from .comparison_trace import capture
from .execution import ExecutionContext
from .experimental_dsp import OscillatorState, oscillator_at
from .experimental_signal import SampleBlock, _finite
from .model import Signal
from .record_measurements import _physical, _scaled


@dataclass(frozen=True, slots=True)
class ExperimentAlignment:
    time_shift_s: float = 0.
    clock_ppm: float = 0.
    frequency_reference: str = 'baseband'
    frequency_shift_hz: float = 0.
    phase_rad: float = 0.
    gain: float = 1.
    amplitude_reference: str = 'native'

    def __post_init__(self):
        for field, label in (('time_shift_s', 'Desplazamiento temporal'), ('clock_ppm', 'Corrección de reloj'),
                             ('frequency_shift_hz', 'Corrección en frecuencia'), ('phase_rad', 'Fase'), ('gain', 'Ganancia')):
            object.__setattr__(self, field, _finite(getattr(self, field), label, positive=field == 'gain'))
        if self.clock_ppm <= -1e6:
            raise ValueError('La corrección del reloj de B debe dejar una tasa positiva.')
        if self.frequency_reference not in ('baseband', 'center'):
            raise ValueError('Elegí comparar en banda base o trasladar B al centro de A.')
        if self.amplitude_reference not in ('native', 'calibrated'):
            raise ValueError('Elegí comparar en unidades de amplitud o con calibración de potencia.')

    @classmethod
    def from_document(cls, document):
        if not isinstance(document, dict) or not document.keys() <= cls.__dataclass_fields__.keys():
            raise ValueError('La alineación experimental requiere un objeto con correcciones conocidas.')
        return cls(**document)


def record_reference(metadata):
    """Small project-description projection. The engine validates the full context."""
    original = metadata.get('experimental')
    raw = original if isinstance(original, dict) else {}
    clock = raw.get('clock')
    clock = clock if isinstance(clock, dict) else {}
    known_origin = {'synthetic': True, 'hardware': False}
    return dict(
        representation=raw.get('representation') or ('iq' if metadata.get('communications_representation') == 'complex_baseband' else None),
        center_hz=raw.get('center_hz', metadata.get('center_frequency_hz')),
        bandwidth_hz=raw.get('bandwidth_hz'), amplitude_units=metadata.get('amplitude_units', raw.get('amplitude_units')),
        calibration_watts_per_unit2=raw.get('calibrated_watts_per_unit2'), gain_db=raw.get('gain_db'),
        clock_source=clock.get('source'), time_uncertainty_s=clock.get('uncertainty_s'),
        device=raw.get('device'), index_basis=raw.get('index_basis'), lost_before=metadata.get('lost_before'),
        simulated=metadata.get('source_simulated', known_origin.get(clock.get('source'))),
    )


def compatible_records(a, b, *, amplitude_reference):
    """Check the scientific record type before making corrections to its coordinates."""
    if not all(row.get('kind') == 'signal' and row.get('domain') == 'discrete' and row.get('data_kind') == 'temporal'
               and {'sample_rate_hz', 'time_start_s'} <= (row.get('physical_clock') or {}).keys() for row in (a, b)):
        return False
    first, second = (row.get('experimental_reference', {}) for row in (a, b))
    representations = {first.get('representation'), second.get('representation')}
    if representations == {'real', 'iq'}:
        return False
    if amplitude_reference == 'calibrated':
        return all(type(row.get('calibration_watts_per_unit2')) in (int, float)
                   and 0 < row['calibration_watts_per_unit2'] <= np.finfo(float).max for row in (first,second))
    unit = first.get('amplitude_units')
    return (isinstance(unit, str) and bool(unit.strip()) and unit == second.get('amplitude_units')
            and a['comparison_traits'][1] == b['comparison_traits'][1])


def _input_description(record):
    from .signal_semantics import comparison_traits

    information = record_reference(record.metadata)
    if 'experimental' in record.metadata:
        block = SampleBlock.from_signal(record, stop=1)
        amplitude = information['amplitude_units']
        if amplitude != block.context.amplitude_units:
            raise ValueError('La unidad de amplitud no coincide con el contexto experimental del registro.')
        # A shift needs the original clock origin and a homogeneous segment.
        block.context.clock.validate(record.origin, record.values.size)
    details = dict(kind='signal', domain=record.domain, units=record.units, data_kind=record.data_kind,
                   comparison_traits=comparison_traits(record.domain, record.data_kind, record.metadata),
                   experimental_reference=information)
    details['physical_clock'] = {key: record.metadata[key] for key in ('sample_rate_hz', 'time_start_s') if key in record.metadata}
    return details


def comparison_coordinates(a, b, adjustment):
    """Return the explicit mapping and RF correction used by both preflight and execution."""
    if not compatible_records(a, b, amplitude_reference=adjustment.amplitude_reference):
        raise ValueError('La comparación experimental requiere registros discretos con reloj, representación y referencias de amplitud compatibles.')
    first, second = (row.get('experimental_reference', {}) for row in (a, b))
    start_a, rate_a = physical_clock(a['physical_clock'], a['count'])
    start_b, rate_b = physical_clock(b['physical_clock'], b['count'])
    effective_b = _finite(rate_b*(1+adjustment.clock_ppm*1e-6), 'Fs corregida de B', positive=True)
    shifted_b = _finite(start_b+adjustment.time_shift_s, 'Tiempo inicial corregido de B')
    new_b = {'sample_rate_hz': effective_b, 'time_start_s': shifted_b}
    physical_clock(new_b, b['count'])
    frequency = adjustment.frequency_shift_hz
    if adjustment.frequency_reference == 'center':
        center_a, center_b = first.get('center_hz'), second.get('center_hz')
        if center_a is None or center_b is None:
            raise ValueError('Para alinear centros de RF, ambas señales deben declarar su frecuencia central.')
        frequency = _finite(frequency+(center_b-center_a), 'Traslado total de frecuencia')
    oscillator = None
    if frequency or adjustment.phase_rad:
        if first.get('representation') != 'iq' or second.get('representation') != 'iq':
            raise ValueError('La corrección de frecuencia o fase requiere dos registros I/Q.')
        oscillator = OscillatorState.start(effective_b, frequency, adjustment.phase_rad)
    bandwidth = second.get('bandwidth_hz')
    if frequency and bandwidth is not None and abs(frequency)+bandwidth/2 > effective_b/2:
        raise ValueError('La banda trasladada de B excede su Nyquist. Prepará la banda antes de comparar.')
    evidence = {'record_a': first, 'record_b': second, 'first_a_s': start_a, 'first_b_s': start_b,
                'rate_a_hz': rate_a, 'rate_b_hz': rate_b, 'first_b_aligned_s': shifted_b, 'rate_b_aligned_hz': effective_b,
                'total_frequency_shift_hz': frequency, 'unknown_band_after_mixing': bool(frequency and bandwidth is None)}
    return new_b, oscillator, evidence


def _power(values, *, centered=False):
    scale = float(max(np.max(abs(values.real)), np.max(abs(values.imag))))
    stable = _scaled(values, scale)
    if centered:
        stable -= stable.mean()
    return _physical(float(np.mean(stable.real**2+stable.imag**2)), scale)


def compare_records(a, b, adjustment: ExperimentAlignment, *, context=None):
    if not isinstance(a, Signal) or not isinstance(b, Signal) or not isinstance(adjustment, ExperimentAlignment):
        raise TypeError('La comparación experimental requiere dos señales y una alineación explícita.')
    ctx = context or ExecutionContext()
    # The standalone API must reserve the same work as the project facade;
    # the clock intersection builds several arrays for each input sample.
    with ctx.reserve(experimental_comparison_bytes(a.values.size+b.values.size)):
        return _compare_records(a,b,adjustment,ctx)


def experimental_comparison_bytes(samples):
    return 4096+320*int(samples)


def _compare_records(a,b,adjustment,ctx):
    ctx.checkpoint()
    left = dict(_input_description(a), count=a.values.size)
    right = dict(_input_description(b), count=b.values.size)
    mapped_clock, oscillator, basis = comparison_coordinates(left, right, adjustment)
    times, i, j = common_clock_samples(left['physical_clock'], len(a.values), mapped_clock, len(b.values))
    one, two = a.values[i], b.values[j]
    units = basis['record_a']['amplitude_units']
    gain_a, gain_b = 1., adjustment.gain
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        if adjustment.amplitude_reference == 'calibrated':
            gain_a = math.sqrt(basis['record_a']['calibration_watts_per_unit2'])
            gain_b *= math.sqrt(basis['record_b']['calibration_watts_per_unit2'])
            units = '√W'
        if not math.isfinite(gain_b) or gain_b <= 0:
            raise ValueError('La ganancia combinada de B excede la escala representable.')
        # Keep the phase tied to B's first stored sample, even if it is
        # outside the overlap. Process chunks so cancellation remains useful.
        for offset in range(0, len(times), 65536):
            ctx.checkpoint()
            span = slice(offset, offset+65536)
            one[span] *= gain_a
            two[span] *= gain_b
            if oscillator is not None:
                two[span] *= oscillator_at(oscillator, j[span])
        if not np.isfinite(one).all() or not np.isfinite(two).all():
            raise ValueError('El ajuste de amplitud o fase produce muestras fuera del rango numérico.')
    trace = capture(times, one, two, units='s', label='Tiempo físico alineado (s)', discrete=True)
    trace['amplitude_units'] = units
    powers = {'a': None, 'b': None, 'residual_centered': None}
    if times.size:
        powers.update(a=_power(one), b=_power(two))
        if not trace['overflow_count']:
            powers['residual_centered'] = _power(trace['error'], centered=True)
    basis.update(adjustments=asdict(adjustment), amplitude_units=units,
                 power_units='W' if units == '√W' else units+'²', powers=powers)
    ctx.checkpoint()
    return {'trace': trace, 'metrics': errors(one,two), 'alignment': 'experimental', 'experimental_basis': basis,
            'scope': ('Se emparejan instantes comunes tras aplicar las correcciones declaradas a B. '
                      'La fase de la mezcla se referencia a su primera muestra almacenada. '
                      'La potencia se calcula sobre los pares comunes. El residuo puede incluir ruido, '
                      'diferencias de adquisición, errores de alineación y discrepancias del modelo.'),
            'units': 's', 'domain': 'discrete'}


def summary_sections(basis):
    from .result_summary import Section, number

    def value(record, field):
        entry = record.get(field)
        return 'Sin registrar' if entry is None else number(entry) if type(entry) in (float,int) else entry

    adjustment = basis['adjustments']
    sections = [Section('Ajustes aplicados a B', rows=[
        ('Desplazamiento temporal (s)', number(adjustment['time_shift_s'])),
        ('Corrección de tasa (ppm)', number(adjustment['clock_ppm'])),
        ('Frecuencia de referencia', 'Centro de A' if adjustment['frequency_reference']=='center' else 'Banda base'),
        ('Traslado total de frecuencia (Hz)', number(basis['total_frequency_shift_hz'])),
        ('Fase en la primera muestra de B (rad)', number(adjustment['phase_rad'])),
        ('Ganancia de B', number(adjustment['gain'])), ('Unidad alineada', basis['amplitude_units']),
    ], paragraphs=['El ancho de banda de B es desconocido. El traslado puede producir aliasing.']
                 if basis['unknown_band_after_mixing'] else [])]
    for name in ('a', 'b'):
        source = basis['record_'+name]
        origin = 'Simulado' if source['simulated'] is True else 'Adquirido' if source['simulated'] is False else 'Sin registrar'
        rows = [
            ('Origen', origin), ('Dispositivo', value(source, 'device')),
            ('Fs registrada (Hz)', number(basis['rate_'+name+'_hz'])),
            ('Tiempo inicial (s)', number(basis['first_'+name+'_s'])),
            ('Incertidumbre de reloj (s)', value(source, 'time_uncertainty_s')),
            ('Centro (Hz)', value(source, 'center_hz')), ('Ancho de banda (Hz)', value(source, 'bandwidth_hz')),
            ('Ganancia registrada (dB)', value(source, 'gain_db')),
            ('Calibración (W por unidad²)', value(source, 'calibration_watts_per_unit2')),
        ]
        if name == 'b':
            rows.extend([('Fs corregida (Hz)', number(basis['rate_b_aligned_hz'])),
                         ('Tiempo inicial corregido (s)', number(basis['first_b_aligned_s']))])
        sections.append(Section('Registro '+name.upper(), rows=rows))
    units = basis['power_units']
    powers = basis['powers']
    rows = [(f'{label} ({units})', powers[key]['text'] if powers[key] is not None else 'No disponible')
            for key,label in (('a','Potencia media de A'), ('b','Potencia media de B'),
                              ('residual_centered','Potencia del residuo sin su media'))]
    sections.append(Section('Potencias en instantes comunes', rows=rows))
    return sections
