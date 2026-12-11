"""Explain state, interconnected systems and clock changes visually."""

from math import exp

from .calculation_help_images import Diagram


def arrow(d, x, y, end_x, color='muted'):
    d.line(x, y, end_x, y, color)
    sign = 1 if end_x > x else -1
    d.line(end_x, y, end_x-8*sign, y-5, color)
    d.line(end_x, y, end_x-8*sign, y+5, color)


def vertical_arrow(d, x, y, end_y, color='muted'):
    d.line(x, y, x, end_y, color)
    sign = 1 if end_y > y else -1
    d.line(x, end_y, x-5, end_y-8*sign, color)
    d.line(x, end_y, x+5, end_y-8*sign, color)


def block(d, x, y, width, name, color):
    d.fill(x, y, width, 44, color, 45)
    d.text(x+8, y+10, width-12, name, color, 15)


def state_diagram():
    d = Diagram()
    d.text(26, 8, 900, 'El estado almacena memoria. La salida combina estado y entrada.', size=16)
    d.text(16, 122, 105, 'u', 'blue', 16)
    arrow(d, 48, 140, 116, 'blue')
    block(d, 116, 118, 85, 'B · u', 'blue')
    arrow(d, 201, 140, 252, 'blue')
    d.circle(266, 140, 14, 'amber')
    d.text(258, 127, 36, '+', 'amber')
    arrow(d, 280, 140, 332)
    block(d, 332, 118, 178, 'Integrar / avanzar', 'green')
    arrow(d, 510, 140, 584, 'green')
    d.text(534, 111, 74, 'x', 'green', 15)
    block(d, 584, 118, 85, 'C · x', 'green')
    arrow(d, 669, 140, 754, 'green')
    d.circle(768, 140, 14, 'amber')
    d.text(760, 127, 36, '+', 'amber')
    arrow(d, 782, 140, 900)
    d.text(908, 125, 40, 'y', size=16)
    d.line(543, 140, 543, 218, 'green')
    arrow(d, 543, 218, 390, 'green')
    block(d, 300, 196, 90, 'A · x', 'green')
    d.line(300, 218, 266, 218, 'green');vertical_arrow(d, 266, 218, 154, 'green')
    d.line(85, 140, 85, 71, 'blue');arrow(d, 85, 71, 584, 'blue')
    block(d, 584, 49, 85, 'D · u', 'blue');d.line(669, 71, 768, 71, 'blue')
    vertical_arrow(d, 768, 71, 126, 'blue')
    d.text(39, 270, 895, 'Continuo: ẋ = Ax + Bu        Discreto: x[n+1] = Ax[n] + Bu[n]        y = Cx + Du', size=15)
    return 'Matrices y canales de un modelo', d.finish(), 'Las flechas azules representan la entrada u. Verde representa el estado x y su realimentación interna. El sumador de salida combina Cx con el paso directo Du. Las dimensiones de A, B, C y D dependen del número de estados y canales.'


def interconnection_diagram():
    d = Diagram()
    d.text(26, 9, 430, 'Cascada · producto', 'blue', 16)
    d.text(504, 9, 430, 'Paralelo · suma', 'green', 16)
    d.text(27, 67, 42, 'x', size=15);arrow(d, 50, 82, 110)
    block(d, 110, 60, 100, 'H₁', 'blue');arrow(d, 210, 82, 263)
    block(d, 263, 60, 100, 'H₂', 'blue');arrow(d, 363, 82, 432)
    d.text(442, 67, 40, 'y', size=15)
    d.text(503, 67, 42, 'x', size=15);arrow(d, 525, 82, 588)
    d.line(588, 56, 588, 110);arrow(d, 588, 56, 635);arrow(d, 588, 110, 635)
    block(d, 635, 34, 85, 'H₁', 'green');block(d, 635, 88, 85, 'H₂', 'green')
    arrow(d, 720, 56, 781);arrow(d, 720, 110, 781);d.line(781, 56, 781, 110)
    arrow(d, 781, 82, 814);d.circle(828, 82, 14, 'amber');d.text(820, 69, 32, '+', 'amber')
    arrow(d, 842, 82, 907);d.text(917, 67, 40, 'y', size=15)
    d.text(28, 146, 890, 'Realimentación · signo del retorno', 'amber', 16)
    for offset, sign in ((28, '−'), (510, '+')):
        d.text(offset, 196, 42, 'x', size=15);arrow(d, offset+24, 211, offset+84)
        d.circle(offset+98, 211, 14, 'amber');d.text(offset+92, 198, 35, '+', 'amber')
        arrow(d, offset+112, 211, offset+166);block(d, offset+166, 189, 100, 'H₁', 'blue')
        arrow(d, offset+266, 211, offset+388);d.text(offset+398, 197, 40, 'y', size=15)
        d.line(offset+321, 211, offset+321, 274);arrow(d, offset+321, 274, offset+266)
        block(d, offset+166, 252, 100, 'H₂', 'green');d.line(offset+166, 274, offset+98, 274)
        vertical_arrow(d, offset+98, 274, 225);d.text(offset+75, 228, 35, sign, 'amber', 15)
    return 'Cuatro conexiones de sistemas', d.finish(), 'La cascada multiplica transferencias. El paralelo suma salidas sobre la misma entrada. En las realimentaciones, el signo del sumador determina si el denominador equivalente contiene 1+H₁H₂ o 1−H₁H₂.'


def cascade_diagram():
    d = Diagram()
    d.text(28, 10, 900, 'Dos relojes · retardo a 10 Hz y ganancia 2 a 20 Hz', size=17)
    for base, values, separation, label, color in ((116, (0,1,2), 320, 'Etapa 1 · 10 Hz', 'blue'),
                                                     (244, (0,0,2,2,4), 160, 'Etapa 2 · 20 Hz', 'green')):
        d.text(35, base-78, 240, label, color, 14)
        d.line(210, base, 895, base)
        for i,value in enumerate(values):
            x = 225+separation*i; y = base-15*value
            d.line(x, base, x, y, color);d.circle(x, y, 4, color, True)
            d.text(x+8, y-21, 44, str(value), color, 12)
            d.text(x-20, base+7, 90, f'{.1*i if separation==320 else .05*i:.2f} s', size=12)
    d.text(35, 269, 875, 'Puente de retención · L/M = 2/1 · mismo instante inicial', 'amber', 14)
    return 'Rejillas de dos etapas', d.finish(), 'Azul: salida del primer modelo, un retardo de una muestra. Verde: el puente retiene la última muestra en el reloj más rápido y la segunda etapa la multiplica por dos. La salida termina en el último instante disponible.'


def ode_diagram():
    d = Diagram()
    d.text(32, 10, 900, 'Ecuación y′ + y = 0, condición y(0) = 1', size=17)
    d.line(90, 230, 890, 230);d.line(90, 53, 90, 230)
    d.line_series([(90+800*i/400,230-145*exp(-5*i/400)) for i in range(401)])
    d.circle(90, 85, 5, 'amber', True);d.text(22, 72, 62, '1', 'amber', 15)
    d.circle(250, 230-145/exp(1), 4, 'green', True);d.text(258, 134, 180, 'y(1)=e⁻¹', 'green', 15)
    d.text(84, 241, 80, '0 s', size=13);d.text(864, 241, 90, '5 s', size=13)
    d.text(300, 275, 480, 'Solución causal para t ≥ 0: y(t) = e⁻ᵗ', 'blue', 15)
    return 'Condición inicial y solución', d.finish(), 'La condición inicial fija la constante de la exponencial. El signo del coeficiente de y determina si la solución libre decae o crece. La ecuación y la condición definen la solución en t≥0.'
