"""Spatial endpoints and the two conditions supported during field evolution."""

from math import cos, pi, sin

from .calculation_help_images import Diagram


def boundary_diagram():
    d = Diagram()
    d.text(25, 13, 460, 'Dirichlet · se fija el valor', 'blue', 16)
    d.text(511, 13, 436, 'Neumann · se fija la derivada en cero', 'amber', 16)
    for left in (71, 550):
        d.line(left,226,left+340,226)
        d.line(left,62,left,226)
        d.text(left-6,234,70,'0',size=13)
        d.text(left+325,234,70,'L',size=13)
        d.fill(left-10,64,20,162,'muted',47)
        d.fill(left+330,64,20,162,'muted',47)
    d.line_series([(71+340*i/100,226-149*sin(pi*i/100)) for i in range(101)],'blue')
    d.circle(71,226,5,'blue',True)
    d.circle(411,226,5,'blue',True)
    d.line_series([(550+340*i/100,139-55*cos(pi*i/100)) for i in range(101)],'amber')
    d.line(535,84,598,84,'amber')
    d.line(841,194,905,194,'amber')
    d.text(98,271,334,'u(0,t) y u(L,t) fijos','blue',14)
    d.text(566,271,405,'Pendiente nula en ambos extremos','amber',14)
    return ('Extremos fijos o aislados',d.finish(),
            'Azul: los puntos de borde se mantienen en sus valores prescritos. Ámbar: la pendiente '
            'en el borde es cero. En calor, esto representa flujo nulo a través de los extremos.')
