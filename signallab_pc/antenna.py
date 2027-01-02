"""First-cut wire dimensions and centerline geometry, in metres."""
from dataclasses import dataclass
from math import cos, isfinite, radians, sin, sqrt

from .rf_line import LIGHT_SPEED_M_S


TYPES = {
    'dipole': 'Dipolo horizontal',
    'vee': 'Dipolo en V invertida',
    'vertical': 'Vertical de ¼ λ con radiales',
    'square': 'Lazo cuadrado',
    'triangle': 'Lazo triangular',
}


@dataclass(frozen=True)
class Antenna:
    wavelength: float
    factor: float
    cuts: tuple
    segments: tuple
    instructions: str

    @property
    def total(self):
        return sum(length * count for _, count, length in self.cuts)


def design(kind, frequency_hz, *, factor=None, angle=None, radials=4):
    if kind not in TYPES:
        raise ValueError('Elegí una geometría de antena.')
    if not isfinite(frequency_hz) or not 1e3 <= frequency_hz <= 100e9:
        raise ValueError('La frecuencia debe estar entre 1 kHz y 100 GHz.')
    wavelength = LIGHT_SPEED_M_S / frequency_hz
    if factor is None:
        factor = 1.0 if kind in ('square', 'triangle') else .95
    if not isfinite(factor) or not .1 <= factor <= 1.2:
        raise ValueError('El factor de longitud debe estar entre 0,1 y 1,2.')
    arm = wavelength * factor / 4
    if kind in ('dipole', 'vee'):
        opening = 180 if kind == 'dipole' else 120 if angle is None else angle
        if not 90 <= opening <= 180:
            raise ValueError('La abertura entre brazos debe estar entre 90° y 180°.')
        x = arm * sin(radians(opening / 2))
        y = arm * cos(radians(opening / 2))
        return Antenna(wavelength, factor, (('Brazo', 2, arm),), ((-x, -y), (0, 0), (x, -y)),
                       f'Alimentá en el centro. Separá los brazos {opening:g}° y aislá las puntas.')
    if kind == 'vertical':
        drop = 45 if angle is None else angle
        if not 0 <= drop <= 60 or type(radials) is not int or not 2 <= radials <= 8:
            raise ValueError('Usá de 2 a 8 radiales con una caída de 0° a 60° respecto de la horizontal.')
        x, y = arm * cos(radians(drop)), arm * sin(radians(drop))
        return Antenna(wavelength, factor, (('Radiador', 1, arm), ('Radial', radials, arm)),
                       ((-x, -y), (0, 0), (0, arm), (0, 0), (x, -y)),
                       f'Alimentá en la base. Distribuí los radiales cada {360/radials:g}° en planta. '
                       f'Incliná cada uno {drop:g}° hacia abajo. El dibujo muestra dos en perfil.')
    sides = 4 if kind == 'square' else 3
    side = wavelength * factor / sides
    half = side / 2
    top = ((half, side), (-half, side)) if sides == 4 else ((0, half * sqrt(3)),)
    return Antenna(wavelength, factor, (('Lado', sides, side),),
                   ((0, 0), (half, 0), *top, (-half, 0), (0, 0)),
                   'Doblá un solo conductor en lados iguales. Dejá una abertura en el centro del lado inferior para alimentar.')
