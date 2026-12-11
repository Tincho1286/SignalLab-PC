"""Visual examples of statistical measurements on sampled data."""

from math import exp, pi, sqrt

from .calculation_help_images import Diagram


def covariance_diagram():
    d = Diagram()
    d.text(30, 12, 420, 'Canales simultáneos', 'blue', 17)
    d.text(510, 12, 420, 'Trayectorias independientes', 'green', 17)
    d.text(30, 44, 420, 'Cada columna es un canal. Compará filas alineadas.', size=13)
    d.text(510, 44, 420, 'Cada fila es una realización del mismo proceso.', size=13)
    for x in (32, 512):
        d.fill(x, 83, 416, 157, 'muted', 22)
        for row in range(4):
            y = 83+39*row
            d.line(x, y+39, x+416, y+39)
        for column in (1, 2):
            d.line(x+142*column, 83, x+142*column, 240)
    d.fill(32, 161, 416, 39, 'blue', 72)
    d.fill(654, 83, 142, 157, 'green', 62)
    d.fill(796, 83, 132, 157, 'amber', 68)
    tables = (
        (32, (('Índice', 'x[n]', 'y[n]'), ('0', '1', '2'), ('1', '2', '4'), ('2', '3', '6'))),
        (512, (('Realización', 'Posición 0', 'Posición 1'), ('1', '1', '4'), ('2', '2', '4'), ('3', '3', '7'))),
    )
    for x, rows in tables:
        for row, values in enumerate(rows):
            for column, word in enumerate(values):
                d.text(x+12+142*column, 90+39*row, 123, word, size=15)
    d.text(32, 258, 415, 'Covarianza entre x e y en índices comunes.', 'blue', 14)
    d.text(512, 258, 415, 'Incremento por realización: 3, 2 y 4.', 'green', 14)
    return ('Canales y realizaciones', d.finish(),
            'Izquierda: las filas son instantes compartidos por dos canales. Derecha: cada fila es una realización. '
            'El incremento se calcula a lo largo de cada fila y la varianza se estima entre realizaciones.')


def distribution_diagram():
    d = Diagram()
    d.text(30, 12, 420, 'Histograma · área por intervalo', 'blue', 16)
    d.text(500, 12, 430, 'CDF empírica · probabilidad acumulada', 'green', 16)
    d.line(65, 220, 450, 220);d.line(65, 70, 65, 220)
    d.fill(118, 120, 128, 100, 'blue', 90);d.fill(246, 120, 128, 100, 'blue', 62)
    d.line(118, 120, 374, 120, 'blue')
    d.line(246, 120, 246, 220, 'blue')
    d.text(8, 108, 55, '0.25', 'blue', 12)
    for x, label in ((118, '0.5'), (246, '2.5'), (374, '4.5')):
        d.line(x, 220, x, 225)
        d.text(x-12, 227, 50, label, size=12)
    for x in (163, 291):
        d.text(x, 160, 80, '½', 'blue', 16)
    d.line(543, 220, 918, 220);d.line(543, 70, 543, 220)
    points = [(543, 220)]
    for x, y, label in ((603, 185, '1'), (677, 150, '2'), (751, 115, '3'), (825, 80, '4')):
        points.extend(((x, points[-1][1]), (x, y)))
        d.circle(x, y, 3, 'green', True)
        d.text(x-6, 227, 45, label, size=12)
    d.line_series([*points,(918,80)], 'green')
    d.text(506, 68, 32, '1', 'green', 12)
    d.text(29, 269, 901, 'Muestras [1, 2, 3, 4]. El histograma agrupa los valores y la CDF conserva cada salto.', size=14)
    return ('Histograma y distribución acumulada', d.finish(),
            'Azul: dos clases de ancho 2 y área 1/2. Verde: cada muestra agrega 1/4 a la probabilidad acumulada. '
            'La CDF empírica alcanza uno a partir de la última observación.')


def inference_diagram():
    d = Diagram()
    d.text(30, 13, 900, 'Contraste bilateral de media · ejemplo con Z observado igual a 1.5', size=16)
    axis_y = 229
    d.line(86, axis_y, 874, axis_y)
    points = []
    for index in range(401):
        z = -4+index/50
        x = 480+98*z
        y = axis_y-385*exp(-z*z/2)/sqrt(2*pi)
        points.append((x,y))
        if abs(z)>=1.5:
            d.line(x, axis_y, x, y, 'blue', 1)
    d.line_series(points,'green')
    for z, label in ((-1.5, '−1.5'), (0, '0'), (1.5, '1.5')):
        x=480+98*z
        d.line(x, axis_y, x, axis_y+6)
        d.text(x-18, axis_y+11, 60, label, size=13)
    d.text(243, 137, 130, 'Cola inferior', 'blue', 13)
    d.text(637, 138, 140, 'Cola superior', 'blue', 13)
    d.text(597, 66, 275, 'Distribución de Z bajo H₀', 'green', 14)
    d.text(255, 270, 690, 'p = área de ambas colas · α se fija antes del contraste', size=14)
    return ('De la muestra al contraste', d.finish(),
            'Verde: distribución del estadístico bajo H₀ en el caso normal Z. Azul: resultados al menos tan alejados '
            'como el valor observado en este contraste bilateral. La cola y la calibración cambian según la prueba.')
