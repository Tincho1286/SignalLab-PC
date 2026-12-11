"""Explain which FIR coefficients are used to estimate each sample."""

from .calculation_help_images import Diagram


def adaptation_diagram():
    d = Diagram()
    d.text(26, 12, 900, 'Entrenamiento y validación de un FIR · seis muestras para ajustar y dos para medir', size=16)
    d.fill(66, 63, 620, 149, 'blue', 55)
    d.fill(686, 63, 206, 149, 'green', 55)
    d.text(82, 68, 560, 'Los coeficientes se actualizan después de medir el error', 'blue', 14)
    d.text(704, 68, 199, 'FIR fijo', 'green', 14)
    d.line(73, 192, 886, 192)
    d.line(686, 63, 686, 213, 'green')
    heights = [80 * .5**min(i, 6) for i in range(8)]
    for i, height in enumerate(heights):
        x, y = 118 + 103*i, 192-height
        color = 'amber' if i < 6 else 'green'
        d.line(x, 192, x, y, color)
        d.circle(x, y, 4, color, True)
        d.text(x-5, 218, 62, str(i), size=13)
    d.text(26, 266, 910, 'Error para x[n]=1, d[n]=2 y LMS con μ=0,5. Eje horizontal: índice de muestra n.', size=14)
    return ('Adaptar primero y validar después', d.finish(),
            'En ámbar, el error de cada muestra se mide con los coeficientes previos. En verde, las últimas '
            'dos muestras usan la misma ganancia final 1,96875 y el error se mantiene en 0,03125.')
