"""Power-calibrated narrowband handoff from a passive RF network to complex baseband."""

from dataclasses import asdict, dataclass, replace
import math

import numpy as np

from . import __version__
from .communications_data import real
from .communications_experiment import ExperimentSpec
from .execution import ExecutionContext
from .operation_provenance import encoded_digest, settings_digest
from .rf_application import RFRequest, run_rf
from .rf_matching import loaded_two_port
from .rf_network import convert, interpolate
from .rf_storage import load_network, payload_size


RF_FLAT_LINK = 'rf_flat_link'
_CONDITIONS = (
    'Red pasiva en transmisión, con fuente adaptada a la referencia del puerto 1 y carga fija en el puerto 2.',
    'La planitud es una comprobación sobre la rejilla medida y sus bordes interpolados, dentro de la banda declarada.',
    'Se supone propagación plana y estacionaria, ruido blanco referido a la entrada del receptor y sincronismo coherente.',
    'El receptor compensa una fase constante. La simulación I/Q usa amplitudes normalizadas y no aplica la pérdida dos veces.',
    'El ancho del pulso RC/RRC corresponde al modelo ideal. El truncamiento temporal del pulso deja energía fuera de esa banda.',
)


@dataclass(frozen=True, slots=True)
class RFFlatLinkRequest:
    link: RFRequest
    source_ohm: float
    load_ohm: complex
    flat_bandwidth_hz: float
    max_relative_variation: float

    def __post_init__(self):
        if not isinstance(self.link, RFRequest) or self.link.operation != 'link':
            raise ValueError('El presupuesto requiere una solicitud RF de enlace.')
        if type(self.load_ohm) not in (complex, float, int):
            raise ValueError('Ingresá una carga finita con resistencia positiva.')
        resistance = real(self.load_ohm.real, 'La resistencia de carga en Ω', positive=True)
        reactance = real(self.load_ohm.imag, 'La reactancia de carga en Ω')
        object.__setattr__(self, 'load_ohm', complex(resistance, reactance))
        object.__setattr__(self, 'source_ohm', real(self.source_ohm, 'La resistencia de fuente en Ω', positive=True))
        object.__setattr__(self, 'flat_bandwidth_hz',
                           real(self.flat_bandwidth_hz, 'La banda plana en Hz', positive=True))
        object.__setattr__(self, 'max_relative_variation',
                           real(self.max_relative_variation, 'La variación compleja relativa', positive=True, maximum=.1))

    @classmethod
    def from_parameters(cls, parameters):
        expected = {'link', 'source_ohm', 'load_ohm', 'flat_bandwidth_hz', 'max_relative_variation'}
        if not isinstance(parameters, dict) or parameters.keys() != expected:
            raise ValueError('Indicá el presupuesto de enlace, fuente, carga, banda RF y variación máxima admisible.')
        settings = parameters['link']
        if not isinstance(settings, dict):
            raise ValueError('El presupuesto de enlace requiere un objeto de parámetros RF.')
        load = parameters['load_ohm']
        if not isinstance(load, (list, tuple)) or len(load) != 2:
            raise ValueError('La carga en Ω requiere un par [real, imaginaria].')
        resistance = real(load[0], 'La resistencia de carga en Ω', positive=True)
        reactance = real(load[1], 'La reactancia de carga en Ω')
        return cls(RFRequest('link', settings), parameters['source_ohm'], complex(resistance, reactance),
                   parameters['flat_bandwidth_hz'], parameters['max_relative_variation'])

    def parameters(self):
        return {'link': self.link.parameters, 'source_ohm': self.source_ohm,
                'load_ohm': [self.load_ohm.real, self.load_ohm.imag], 'flat_bandwidth_hz': self.flat_bandwidth_hz,
                'max_relative_variation': self.max_relative_variation}


def _adapt(network, request, carrier, ctx):
    lo, hi = carrier - request.flat_bandwidth_hz / 2, carrier + request.flat_bandwidth_hz / 2
    frequencies = network.frequencies_hz
    if not (network.nports == 2 and 0 < lo < carrier < hi and frequencies[0] <= lo and hi <= frequencies[-1]):
        raise ValueError('La rejilla RF de dos puertos debe cubrir ambos lados de la portadora en toda la banda declarada.')
    # Include the native samples bracketing both interpolated endpoints.
    first = frequencies.searchsorted(lo, side='right') - 1
    last = frequencies.searchsorted(hi, side='left') + 1
    native = frequencies[first:last]
    if np.max(np.diff(native)) > np.nextafter(request.flat_bandwidth_hz / 2, np.inf):
        raise ValueError('La rejilla RF es demasiado espaciada para comprobar la banda plana declarada.')
    references = network.reference_ohm[first:last]
    if (not np.allclose(references, references[0], rtol=1e-12, atol=0)
            or not math.isclose(references[0, 0], request.source_ohm, rel_tol=1e-12)):
        raise ValueError('La referencia en Ω de cada puerto debe ser fija y la del puerto 1 debe coincidir con la fuente.')
    with ctx.reserve(288 * len(native)):
        source = convert(network, 'S', context=ctx)
        for index in range(first, last, 256):
            ctx.checkpoint()
            singular = np.linalg.svd(source.values[index:min(index+256, last)], compute_uv=False)
            if np.any(singular[:, 0] > 1 + 1e-9):
                raise ValueError('La red presenta ganancia activa en la banda y no admite este presupuesto pasivo.')
        grid = np.unique(np.r_[native[(native >= lo) & (native <= hi)], lo, carrier, hi])
        band = interpolate(source, grid, context=ctx)
        reflection, wave = loaded_two_port(band, request.load_ohm, context=ctx)
        center_index = grid.searchsorted(carrier)
        center = wave[center_index]
        magnitude = abs(center)
        if not 0 < magnitude <= 1 + 1e-9:
            raise ValueError('La transmisión a la carga debe ser no nula y pasiva en la portadora.')
        with np.errstate(over='ignore', invalid='ignore'):
            variation = float(np.max(np.abs(wave - center)) / magnitude)
        if not variation <= request.max_relative_variation:
            raise ValueError(f'La transmisión compleja varía {variation:.3g} en la banda. Supera la tolerancia de planitud.')
    return {'carrier_hz': carrier, 'band_hz': [lo, hi], 'points_checked': len(grid),
            'power_gain_db': min(0., 20 * math.log10(magnitude)), 'constant_phase_rad': float(np.angle(center)),
            'center_input_reflection': [float(reflection[center_index].real), float(reflection[center_index].imag)],
            'maximum_relative_variation': variation, 'source_ohm': request.source_ohm,
            'port2_reference_ohm': float(references[0, 1]), 'input_port': network.port_names[0],
            'load_port': network.port_names[1], 'load_ohm': [request.load_ohm.real, request.load_ohm.imag]}


def project_rf_flat_link(project, network_id, request, *, context=None):
    """Store a narrowband link budget with evidence for the source and load actually used."""
    if not isinstance(request, RFFlatLinkRequest):
        raise TypeError('El enlace de banda plana requiere una solicitud RF válida.')
    ctx = context or ExecutionContext()
    source = project.snapshot()
    row = source._records.get(network_id)
    if row is None or source.describe(network_id).get('data_kind') != 'rf_network':
        raise ValueError('Elegí la red RF de dos puertos del proyecto.')
    with ctx.reserve(payload_size(row['data'])):
        network = load_network(source, network_id, context=ctx)
        settings = request.link.parameters
        carrier = real(settings.get('carrier_hz'), 'La portadora explícita en Hz', positive=True)
        stages = settings.get('transmit_stages', [])
        if not isinstance(stages, list) or len(stages) >= 128:
            raise ValueError('El presupuesto admite hasta 127 etapas TX más la red adaptada.')
        adaptation = _adapt(network, request, carrier, ctx)
        settings['transmit_stages'] = [*stages, {'name': 'Red RF adaptada', 'gain_db': adaptation['power_gain_db']}]
        budget = run_rf(RFRequest('link', settings), context=ctx)
    specification = request.parameters()
    document = {'schema': 1, 'operation': RF_FLAT_LINK, 'application_version': __version__,
                'settings': specification, 'request_sha256': settings_digest(specification),
                'adaptation': adaptation, 'link_budget': asdict(budget.data), 'conditions': list(_CONDITIONS),
                'report': 'Presupuesto referido a la entrada del receptor con la pérdida de adaptación en transmisión.'}
    checkpoint = ctx.checkpoint
    lineage = source.record_digest(network_id, checkpoint)
    proof = encoded_digest('calculation', document, checkpoint), (lineage,), checkpoint
    return project.add(document, title='Presupuesto de enlace desde red RF', operation='Enlace RF',
                       parents=(network_id,), verification=proof)


def calibrate_experiment(project, link_id, spec: ExperimentSpec, *, context=None):
    """Derive equivalent Eb/N0 without treating normalized samples as watts."""
    ctx = context or ExecutionContext()
    row = project._records.get(link_id)
    if row is None or project.describe(link_id).get('data_kind') != RF_FLAT_LINK:
        raise ValueError('Elegí un presupuesto RF de banda plana que conserve la red y sus referencias.')
    project._verify_record(row, ctx.checkpoint, {})
    data = row['data']
    settings = data['settings']
    if settings_digest(settings) != data['request_sha256']:
        raise ValueError('El presupuesto RF cambió después de calcularse.')
    if spec.eb_n0_db is not None or spec.channel_pipeline is not None:
        raise ValueError('El enlace RF aporta el único canal AWGN. Dejá Eb/N0 sin valor y desactivá el canal adicional.')
    if spec.pulse.family != 'rrc' or spec.synchronization.mode != 'ideal':
        raise ValueError('El equivalente RF requiere pulso RRC y recepción coherente con sincronismo ideal.')
    occupied = spec.symbol_rate_hz * (1 + spec.pulse.rolloff)
    bits_per_symbol = spec.constellation.bits_per_symbol
    bit_rate = spec.symbol_rate_hz * bits_per_symbol
    if not math.isfinite(bit_rate) or not occupied <= settings['flat_bandwidth_hz']:
        raise ValueError('El ancho ocupado por el pulso RRC debe quedar dentro de la banda RF comprobada.')
    # dBm - dBm/Hz - dB(bit/s), using the gross labeled bit rate at the antenna reference plane.
    budget = data['link_budget']
    receive = budget['received_at_antenna_dbm']
    noise = budget['noise']['input_density_dbm_per_hz']
    level = math.fsum((receive, -noise, -10 * math.log10(bit_rate)))
    calibration = {'schema': 1, 'operation': 'rf_baseband_calibration',
                   'carrier_hz': data['adaptation']['carrier_hz'], 'received_at_antenna_dbm': receive,
                   'input_noise_density_dbm_per_hz': noise, 'symbol_rate_hz': spec.symbol_rate_hz,
                   'bits_per_symbol': bits_per_symbol, 'bit_rate_bps': bit_rate, 'occupied_bandwidth_hz': occupied,
                   'eb_n0_db': level, 'formula': 'Eb/N0 (dB) = Pr (dBm) − N0 (dBm/Hz) − 10 log10(Rb)',
                   'conditions': list(_CONDITIONS)}
    return replace(spec, eb_n0_db=level), calibration
