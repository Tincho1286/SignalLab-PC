"""An event and its terminal state on the time axis of an ODE."""

from .calculation_help_images import Diagram


def event_diagram():
    d = Diagram()
    d.text(26, 13, 900, 'Evento ascendente · y′ = 1,   y(0) = 0,   g(t,y) = y − 2', size=16)
    d.line(95, 232, 895, 232)
    d.line(95, 61, 95, 232)
    d.line(95, 232, 485, 96, 'blue')
    d.line(95, 96, 485, 96, 'amber')
    d.line(485, 96, 485, 232, 'green')
    d.circle(485, 96, 6, 'green', True)
    d.circle(875, 232, 5, 'muted')
    for x, label in ((95, '0'), (485, '2'), (875, '4')):
        d.text(x-8, 239, 38, label, size=13)
    d.text(66, 86, 34, '2', 'amber', 13)
    d.text(113, 70, 278, 'Umbral del evento', 'amber', 14)
    d.text(496, 70, 330, 'Último estado guardado: y(2) = 2', 'green', 14)
    d.text(665, 198, 258, 'Extremo solicitado', size=13)
    d.text(370, 275, 300, 'Tiempo de integración (s)', size=13)
    return ('Cruce y terminación anticipada', d.finish(),
            'Azul: trayectoria calculada. Ámbar: nivel donde el evento vale cero. Verde: último estado guardado. '
            'La expresión y−2 cambia de negativa a positiva al avanzar, por eso el cruce ascendente termina a los 2 s.')
