"""Explain the input, intermediate and output clocks of a rate conversion."""

from .calculation_help_images import Diagram


def clock_diagram():
    d = Diagram()
    d.text(24, 13, 912, 'L = 2, M = 3 y fase 1 · 12 → 24 → 8 muestras/s', size=17)
    position = [264+49*i for i in range(13)]
    for y, title, step, first, color in (
        (83, 'Entrada · 12 Hz', 2, 0, 'blue'),
        (150, 'Rejilla rápida · 24 Hz', 1, 0, 'amber'),
        (217, 'Salida · 8 Hz', 3, 1, 'green'),
    ):
        d.text(27,y-10,225,title,color,15)
        d.line(position[0],y,position[-1]+28,y)
        for index in range(first,len(position),step):
            d.circle(position[index],y,5,color,True)
    d.line(position[1],153,position[1],210,'green',2)
    for i in range(13):
        d.text(position[i]-5,232,27,str(i),size=12)
    d.text(264,271,625,'Índice de la rejilla rápida · un paso equivale a 1/24 s',size=14)
    return ('Tres relojes de una conversión',d.finish(),
            'Azul: puntos de entrada. Ámbar: malla de interpolación donde actúa el FIR. Verde: se toman '
            'los puntos 1, 4, 7 y 10, separados por tres pasos de la rejilla rápida. En modo causal, la fase 1 '
            'mueve el primer instante por 1/24 s y el retardo del filtro se informa por separado.')
