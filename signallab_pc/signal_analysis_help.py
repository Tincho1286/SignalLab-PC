"""Illustrations of signal definitions, quadratic measures and convolution."""

from math import cos, pi

from .calculation_help_images import Diagram


def definition_diagram():
    d = Diagram()
    d.text(45, 12, 400, 'x(t) = cos(πt/2)', 'blue')
    d.text(520, 12, 400, 'x[n] = cos(πn/2)', 'green')
    for left in (45, 520):
        d.line(left, 152, left+390, 152)
        d.line(left, 58, left, 240)
    d.line_series([(45+390*k/240, 152-68*cos(4*pi*k/240)) for k in range(241)])
    for n in range(9):
        x = 520+390*n/8
        y = 152-68*cos(pi*n/2)
        d.line(x, 152, x, y, 'green')
        d.circle(x, y, 4, 'green', True)
        d.text(x-5, 241, 34, str(n), size=12)
    d.text(45, 241, 390, '0                  t (s)                  8', size=14)
    d.text(520, 274, 390, 'Índice n · sólo enteros', size=14)
    return 'Dos dominios temporales', d.finish(), 'La curva azul define amplitudes para todo t real. Los tallos verdes corresponden a índices enteros. En una señal continua guardada, distinguí el modelo entre puntos de la fórmula original.'


def measure_diagram():
    d = Diagram()
    d.text(44, 12, 420, 'Decaimiento: exp(−|t|)', 'blue')
    d.text(520, 12, 410, 'Periódica: cos(t)', 'green')
    for left in (44, 520):
        d.line(left, 203, left+388, 203)
        d.line(left+194, 55, left+194, 234)
    from math import exp
    samples = [(-4+8*k/240, k) for k in range(241)]
    for left, density, color in ((44, lambda t: exp(-2*abs(t)), 'blue'), (520, lambda t: cos(t)**2, 'green')):
        points = [(left+388*k/240, 203-130*density(t)) for t, k in samples]
        for x, y in points:
            d.line(x, y, x, 203, color, 1)
        d.line_series(points, color)
        d.text(left, 239, 380, '−4                        t (s)                       4', size=13)
    d.text(44, 275, 400, 'E = 1 · P = 0', 'blue', 15)
    d.text(520, 275, 400, 'E = ∞ · P = 1/2', 'green', 15)
    return 'Energía y potencia en todo el eje', d.finish(), 'Las áreas representan |x(t)|². En la exponencial el área total es finita. En el coseno cada ciclo añade energía, mientras que su promedio cuadrático permanece en 1/2.'


def convolution_diagram(task):
    d = Diagram()
    continuous = task in ('continuous_convolve', 'convolution_algebra', 'correlation_algebra')
    circular = task == 'circular'
    if continuous:
        titles = ('x(t): pulso unitario', 'y(t): pulso unitario' if task == 'correlation_algebra' else 'h(t): pulso unitario',
                  'R(τ) triangular' if task == 'correlation_algebra' else 'y(t) triangular')
        values = ((1, 1), (1, 1), (0, 1, 0))
        origins = (0, 0, -1 if task == 'correlation_algebra' else 0)
    elif circular:
        titles = ('x: [1, 2, 3]', 'h: [1, 1, 0]', 'y: [4, 3, 5]')
        values = ((1, 2, 3), (1, 1, 0), (4, 3, 5))
        origins = (0, 0, 0)
    else:
        titles = ('x[n]: [1, 2]', 'h[n]: [1, 1]', 'y[n]: [1, 3, 2]')
        values = ((1, 2), (1, 1), (1, 3, 2))
        origins = (-1, 2, 1)
    scale = 105 if continuous else 24
    for column, (title, data, origin, color) in enumerate(zip(titles, values, origins, ('blue','amber','green'))):
        left = 30+column*315
        d.text(left, 15, 302, title, color, 15)
        d.line(left, 210, left+275, 210)
        points = [(left+35+85*i, 210-scale*value) for i, value in enumerate(data)]
        if continuous:
            first_x, last_x = points[0][0], points[-1][0]
            d.line(left, 210, first_x, 210, color)
            d.line_series([(first_x, 210), *points, (last_x, 210), (left+275, 210)], color)
        else:
            for x, y in points:
                d.line(x, 210, x, y, color, 2)
                d.circle(x, y, 4, color, True)
        for i, (x, _) in enumerate(points):
            d.text(x-9, 220, 56, str(origin+i), size=13)
        axis = 'Retardo τ (s)' if column == 2 and task == 'correlation_algebra' else 'Tiempo (s)' if continuous else 'Índice n'
        d.text(left, 255, 275, axis, size=13)
    if circular:
        return 'Plegar en un período', d.finish(), 'Las dos entradas se rellenan a N=3. La convolución circular envuelve el aporte que pasa del índice 2 y lo suma al índice 0. Los valores son los de un período.'
    if continuous:
        return 'Solapamiento de pulsos', d.finish(), ('Los pulsos duran un segundo. Su autocorrelación es triangular y alcanza el máximo en retardo cero.' if task == 'correlation_algebra' else 'El área de solapamiento de los dos pulsos crece hasta t=1 s y cae a cero en t=2 s.')
    return 'Sumar productos desplazados', d.finish(), 'La primera entrada empieza en n=−1 y la segunda en n=2. La salida empieza en la suma de esos índices. Sus tres valores resultan de sumar los productos que se superponen.'
