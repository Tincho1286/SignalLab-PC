"""Visual examples of statistical measurements on sampled data."""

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
