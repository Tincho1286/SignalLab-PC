"""Illustrate the mathematical models behind basic filter designs."""

from math import cos, exp, pi, sin, sqrt, tan
from cmath import exp as complex_exp

from .calculation_help_images import Diagram


def fir_diagram():
    d = Diagram()
    d.text(34, 12, 440, 'Respuesta ideal truncada · ωc = π/3', 'blue', 15)
    d.text(520, 12, 410, 'FIR con ventana Hann · L = 7', 'green', 15)
    for x in (34, 520):
        d.line(x, 196, x+408, 196)
    for k in range(7):
        m = k-3
        value = 1/3 if not m else sin(pi*m/3)/(pi*m)
        window = .5-.5*cos(2*pi*k/6)
        for left, height, color in ((34, value, 'blue'), (520, value*window, 'green')):
            x, y = left+35+54*k, 196-380*height
            d.line(x, 196, x, y, color)
            d.circle(x, y, 4, color, True)
            d.text(x-8, 207, 30, str(k), size=12)
    d.text(34, 265, 410, 'hᵢ[n] · retardo de 3 muestras', size=14)
    d.text(520, 265, 410, 'h[n] = hᵢ[n] · w[n]', size=14)
    return 'Enventanar el impulso ideal', d.finish(), 'Ambos gráficos comparten la escala y usan índices enteros de 0 a 6. El ejemplo conserva el centro simétrico n=3. En el método por ventanas, la curva ideal de frecuencia se aproxima con los coeficientes ponderados.'


def iir_diagram():
    d = Diagram()
    d.text(38, 11, 880, 'Notch y resonador con ω₀ = π/2 y Q = 2', size=17)
    d.line(66, 224, 904, 224)
    d.line(66, 56, 66, 224)
    d.line(66, 79, 904, 79, 'border', 1)
    d.text(10, 62, 55, '1', size=14)
    d.text(10, 208, 55, '0', size=14)
    d.line(485, 57, 485, 224, 'border', 1)
    beta = tan(pi/8)
    gain = 1/(1+beta)
    for kind, color in (('notch','blue'), ('peak','green')):
        points = []
        for k in range(401):
            w = pi*k/400
            z = complex_exp(-1j*w)
            den = 1+(2*gain-1)*z*z
            numerator = gain*(1+z*z) if kind=='notch' else (1-gain)*(1-z*z)
            points.append((66+838*k/400, 224-145*abs(numerator/den)))
        d.line_series(points, color)
    d.text(60, 228, 100, '0', size=14)
    d.text(460, 228, 120, 'π/2', size=14)
    d.text(884, 228, 70, 'π', size=14)
    d.text(70, 265, 340, 'Azul · Notch', 'blue', 15)
    d.text(350, 265, 340, 'Verde · Resonador', 'green', 15)
    d.text(735, 265, 220, 'ω (rad/muestra)', size=13)
    return 'Selectividad de un IIR', d.finish(), 'El notch rechaza el centro π/2. El resonador pasa esa frecuencia con módulo uno. La anchura de la zona de transición depende de Q. Biquad general y los peines tienen otras convenciones de ganancia.'


def rc_diagram():
    d = Diagram()
    d.text(40, 12, 880, 'Una etapa RC ideal · módulo frente a Ω/Ωc', size=17)
    d.line(64, 224, 902, 224)
    d.line(64, 55, 64, 224)
    middle = 483
    d.line(middle, 55, middle, 224, 'amber', 2)
    d.line(64, 224-145/sqrt(2), 902, 224-145/sqrt(2), 'amber', 1)
    for high, color in ((False,'blue'), (True,'green')):
        points = []
        for k in range(401):
            ratio = 10**(-2+4*k/400)
            value = (ratio if high else 1)/sqrt(1+ratio*ratio)
            points.append((64+838*k/400, 224-145*value))
        d.line_series(points, color)
    for x, label in ((64,'0,01'), (middle,'1'), (902,'100')):
        d.text(x-20, 230, 80, label, size=13)
    d.text(73, 266, 260, 'Pasabajos', 'blue', 15)
    d.text(343, 266, 280, 'Pasaaltos', 'green', 15)
    d.text(648, 266, 280, 'Ωc = 1/(RC)', 'amber', 15)
    return 'Frecuencia característica del RC', d.finish(), 'En el cruce de ambas curvas, Ω/Ωc=1 y el módulo de una etapa es 1/√2, equivalente a aproximadamente −3,01 dB. En una cascada ideal se multiplican las respuestas de las etapas.'


def second_order_diagram():
    d = Diagram()
    d.text(45, 12, 850, 'Respuesta al escalón · ωₙ = 1 rad/s · K = 1', size=17)
    d.line(64, 228, 911, 228)
    d.line(64, 40, 64, 228)
    d.line(64, 95, 911, 95, 'border', 1)
    for zeta, color in ((.5, 'blue'), (1.,'green'), (2.,'amber')):
        def value(t):
            if zeta < 1:
                wd = sqrt(1-zeta*zeta)
                return 1-exp(-zeta*t)*(cos(wd*t)+zeta/wd*sin(wd*t))
            if zeta == 1:
                return 1-exp(-t)*(1+t)
            a = -zeta+sqrt(zeta*zeta-1)
            b = -zeta-sqrt(zeta*zeta-1)
            return 1+(b*exp(a*t)-a*exp(b*t))/(a-b)
        d.line_series([(64+847*i/400,228-133*value(12*i/400)) for i in range(401)],color)
    d.text(22, 82, 58, '1', size=13)
    d.text(64, 229, 100, '0 s', size=13)
    d.text(860, 229, 100, '12 s', size=13)
    for x,label,color in ((70,'ζ = 0,5','blue'), (350,'ζ = 1','green'), (630,'ζ = 2','amber')):
        d.text(x, 268, 250, label, color, 15)
    return 'Amortiguamiento y transitorio', d.finish(), 'El sistema con ζ=0,5 presenta sobreimpulso. Con ζ=1 se obtiene el caso crítico. Con ζ=2 los dos polos reales producen una respuesta más lenta. Las tres respuestas tienden al mismo valor final.'


def gain_diagram():
    d = Diagram()
    d.text(36, 12, 880, 'H(s) = 1/(s+1) · normalización a |G(j0)| = 2', size=17)
    d.line(70, 236, 910, 236)
    d.line(70, 46, 70, 236)
    for factor, color in ((1, 'blue'), (2, 'green')):
        points = [(70+840*k/400, 236-80*factor/sqrt(1+(5*k/400)**2)) for k in range(401)]
        d.line_series(points, color)
        d.circle(70, 236-80*factor, 5, color, True)
        d.text(18, 224-80*factor, 44, str(factor), color, 14)
    d.text(62, 245, 80, '0', size=13)
    d.text(864, 245, 100, '5 rad/s', size=13)
    d.text(190, 278, 300, 'Original', 'blue', 15)
    d.text(530, 278, 360, 'Normalizado · G = 2H', 'green', 15)
    return 'Escalar el módulo', d.finish(), 'El factor positivo duplica el módulo de H(s) en todas las frecuencias y conserva la fase. Se elige el factor según un punto de referencia del módulo original.'
