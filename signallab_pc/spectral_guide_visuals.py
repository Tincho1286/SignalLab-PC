"""Illustrations for spectral estimates from uniform and irregular records."""

from math import cos, tau

from .calculation_help_images import Diagram


def segment_diagram():
    d = Diagram()
    d.text(28, 12, 480, 'Welch · segmentos de cuatro muestras', 'blue', 16)
    d.text(522, 12, 408, 'Ejemplo · ocho unos a Fs = 8 Hz', 'green', 16)
    for row, (start, color) in enumerate(((0, 'blue'), (2, 'amber'), (4, 'green'))):
        y = 76 + 54 * row
        d.fill(55+53*start, y-15, 212, 30, color, 70)
        for index in range(8):
            d.circle(81+53*index, y, 4, color if start <= index < start+4 else 'muted', True)
    for index in range(8):
        d.text(77+53*index, 215, 28, str(index), size=13)
    d.text(140, 244, 315, 'Índice n · solape de 2 muestras', size=13)

    d.line(567, 195, 909, 195)
    d.line(567, 62, 567, 195)
    for i, label in enumerate(('−4', '−2', '0', '2')):
        x = 605+88*i
        d.circle(x, 100 if i==2 else 195, 4, 'green', True)
        d.text(x-13, 205, 52, label, size=13)
    d.line(781, 195, 781, 100, 'green')
    d.text(643, 65, 266, 'P(0) = 0,5 amplitud²/Hz', 'green', 14)
    d.text(660, 244, 255, 'Frecuencia en Hz · Δf = 2 Hz', size=13)
    return ('Segmentos y potencia integrada', d.finish(),
            'Cada color marca un segmento. Se promedian los tres periodogramas. En este registro constante, '
            'sólo hay potencia en 0 Hz. La altura 0,5 por el ancho de bin de 2 Hz da una potencia de 1.')


def irregular_diagram():
    d = Diagram()
    d.text(28, 12, 890, 'Lomb–Scargle · ajustar una senoide a sus instantes reales', 'blue', 16)
    left, right, centre = 77, 899, 144
    d.line(left, centre, right, centre)
    d.line(left, 68, left, 222)
    d.line_series([(left+740*t, centre-55*cos(tau*t)) for t in (i/200 for i in range(221))], 'blue')
    for t in (0, .11, .30, .57, .81, 1.06):
        x, y = left+740*t, centre-55*cos(tau*t)
        d.line(x, centre, x, y, 'amber')
        d.circle(x, y, 5, 'amber', True)
        d.text(x-8, 230, 66, f'{t:g}'.replace('.', ','), size=13)
    d.text(360, 269, 394, 'Tiempos de observación en segundos', size=13)
    return ('Observaciones con separación irregular', d.finish(),
            'Ámbar: los seis valores ingresados y sus instantes. Azul: el ajuste a 1 Hz. '
            'La separación irregular se conserva al ajustar; el ejemplo explica toda la variación y alcanza 1.')
