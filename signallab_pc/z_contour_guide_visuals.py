"""Draw a concrete circular and spiral Chirp-Z contour."""

from math import cos, pi, sin

from .calculation_help_images import Diagram


def contour_diagram():
    d = Diagram()
    d.text(25, 12, 900, 'Chirp-Z · posición de las muestras en el plano z', size=16)
    cx,cy,scale=272,173,30
    d.line(57,cy,459,cy)
    d.line(cx,49,cx,269)
    d.line_series([(cx+scale*cos(2*pi*i/80),cy-scale*sin(2*pi*i/80)) for i in range(81)],'blue')
    points=[(cx+scale*2*1.25**i*cos(i*pi/4),cy-scale*2*1.25**i*sin(i*pi/4)) for i in range(5)]
    d.line_series(points,'amber')
    for i,(x,y) in enumerate(points):
        d.circle(x,y,5,'amber',True)
        label_x,label_y=(x-47,y-22) if i==2 else (x+13,y+5)
        d.text(label_x,label_y,75,f'k={i}','amber',12)
    d.text(425,176,95,'Re z',size=12)
    d.text(281,48,95,'Im z',size=12)
    d.text(507, 72, 411, 'Azul · círculo unidad', 'blue', 15)
    d.text(507, 115, 411, 'Ámbar · radios 2·1,25ᵏ', 'amber', 15)
    d.text(507, 160, 420, 'Los ángulos avanzan π/4 por paso.', size=14)
    d.text(507, 209, 411, 'Para cada punto, se evalúa X(zₖ).', size=14)
    return ('Radio, fase y dirección del contorno',d.finish(),
            'El círculo unidad permite comparar con la DTFT de la secuencia. La trayectoria '
            'ámbar evalúa fuera de ese círculo. La razón radial multiplica el radio y el paso angular suma a la fase.')
