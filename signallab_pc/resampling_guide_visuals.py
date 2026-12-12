"""Diagrams for simulated and observed sampling experiments."""

from .calculation_help_images import Diagram


def campaign_diagram():
    d = Diagram()
    d.text(27, 14, 875, 'Monte Carlo · estimar una proporción con cuatro réplicas', size=16)
    d.text(41, 61, 460, 'Observaciones simuladas', 'blue', 15)
    draws = ((1,1,0,0), (0,0,0,1), (1,1,1,0), (0,1,0,1))
    for row, values in enumerate(draws):
        y = 99+39*row
        d.text(44,y,115,f'Réplica {row+1}',size=13)
        for col, value in enumerate(values):
            x = 158+53*col
            d.fill(x,y-4,42,30,'blue' if value else 'muted',110 if value else 42)
            d.text(x+16,y,24,str(value),size=13)
        d.text(381,y,138,f'{sum(values)} de 4','amber',13)
    d.text(481, 61, 431, 'Proporción acumulada', 'green', 15)
    d.line(544, 250, 913, 250)
    d.line(544, 97, 544, 250)
    totals = [2/4,3/8,6/12,8/16]
    d.line_series([(594+89*i,250-244*p) for i,p in enumerate(totals)],'green')
    for i,p in enumerate(totals):
        x,y = 594+89*i,250-244*p
        d.circle(x,y,4,'green',True)
        d.text(x-8,y-25,87,str(p).replace('.',','),'green',12)
        d.text(x-4,256,36,str(i+1),size=12)
    d.text(620, 280, 280, 'Réplicas acumuladas', size=13)
    return ('Acumular réplicas para estimar',d.finish(),
            'Ejemplo con una observación de éxito igual a uno. Después de cuatro réplicas hay ocho éxitos '
            'de dieciséis observaciones. La última altura es 8/16 = 0,5.')


def bootstrap_diagram():
    d = Diagram()
    d.text(27, 14, 904, 'Bootstrap por bloques · elegir tramos contiguos con reemplazo', size=16)
    d.text(34, 73, 340, 'Registro observado', 'blue', 15)
    d.text(34, 174, 340, 'Una réplica de seis muestras', 'green', 15)
    top = (3, 0, 4, 1, 5, 2)
    bottom = (4, 1, 4, 1, 3, 0)
    for y, values, colors in ((104,top,('blue','blue','amber','amber','blue','blue')),
                             (205,bottom,('amber','amber','amber','amber','blue','blue'))):
        for i, (value,color) in enumerate(zip(values,colors,strict=True)):
            x = 34+93*i
            d.fill(x,y,78,36,color,84)
            d.text(x+32,y+4,48,str(value),size=15)
    d.text(609, 107, 323, 'B = 2 muestras por tramo', 'amber', 14)
    d.text(609, 208, 323, 'El tramo [4, 1] se sorteó dos veces', 'amber', 13)
    d.text(34, 269, 881, 'En cada réplica se conserva el orden interno del tramo y se calcula el estadístico elegido.',size=13)
    return ('Remuestrear bloques contiguos',d.finish(),
            'El tramo ámbar aparece dos veces por el reemplazo. Los valores de la réplica salen del registro '
            'observado. Otros sorteos pueden elegir distintos inicios, incluidos los que se solapan.')
