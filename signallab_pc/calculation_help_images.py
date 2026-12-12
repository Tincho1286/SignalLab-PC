"""Scientific diagrams for numerical input and control studies."""

from math import cos, pi, sin

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPolygonF

from .theme_tokens import COLORS


class Diagram:
    def __init__(self):
        self.image = QImage(960, 310, QImage.Format.Format_ARGB32)
        self.image.fill(QColor(COLORS['report']))
        self.painter = QPainter(self.image)
        self.painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    def text(self, x, y, width, value, color='text', size=17):
        self.painter.setFont(QFont('Segoe UI', size))
        self.painter.setPen(QColor(COLORS[color]))
        self.painter.drawText(QRectF(x, y, width, 95), Qt.TextFlag.TextWordWrap, value)

    def line(self, x, y, end_x, end_y, color='muted', width=2):
        self.painter.setPen(QPen(QColor(COLORS[color]), width))
        self.painter.drawLine(QLineF(x, y, end_x, end_y))

    def line_series(self, points, color='blue'):
        self.painter.setPen(QPen(QColor(COLORS[color]), 3))
        self.painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))

    def circle(self, x, y, radius, color, filled=False):
        self.painter.setPen(QPen(QColor(COLORS[color]), 3))
        self.painter.setBrush(QColor(COLORS[color]) if filled else Qt.BrushStyle.NoBrush)
        self.painter.drawEllipse(QPointF(x, y), radius, radius)

    def fill(self, x, y, width, height, color, alpha=60):
        shade = QColor(COLORS[color]);shade.setAlpha(alpha)
        self.painter.fillRect(QRectF(x, y, width, height), shade)

    def axes(self, x, y):
        self.line(22, y, 462, y)
        self.line(x, 25, x, 270)

    def finish(self):
        self.painter.end()
        return self.image


def transform_diagram(task):
    d = Diagram()
    if task == 'z':
        d.axes(230, 146)
        d.circle(230, 146, 94, 'green')
        d.circle(230, 146, 47, 'amber')
        d.line(271, 140, 283, 152, 'amber', 3);d.line(271, 152, 283, 140, 'amber', 3)
        d.line(230, 146, 230, 52, 'green', 3)
        d.text(240, 72, 120, 'radio r', 'green', 14)
        d.text(400, 150, 75, 'Re(z)', size=13)
        d.text(236, 11, 90, 'Im(z)', size=13)
        d.text(510, 42, 410, 'X(z) = z/(z−0.5)', 'blue')
        d.text(510, 100, 410, 'ROC exterior: |z| > 0.5', 'amber')
        d.text(510, 160, 410, 'Contorno: |z| = 1', 'green')
        d.text(510, 222, 410, 'Salida: x[n] = (0.5)ⁿ u[n]', size=16)
        return 'Contorno dentro de la ROC', d.finish(), 'El contorno verde está dentro de la región exterior al polo. El círculo ámbar marca el borde excluido de la ROC, no una línea de integración.'
    d.fill(142, 28, 320, 238, 'green', 42)
    d.axes(248, 146)
    d.line(142, 28, 142, 266, 'amber')
    d.line(136, 140, 148, 152, 'amber', 3);d.line(136, 152, 148, 140, 'amber', 3)
    for y in (80, 146, 212):
        d.circle(248, y, 6, 'blue', True)
    d.text(401, 150, 75, 'Re(s)', size=13)
    d.text(255, 11, 90, 'Im(s)', size=13)
    d.text(510, 42, 425, 'X(s) = 1/(s+1)', 'blue')
    d.text(510, 100, 425, 'ROC causal: Re(s) > −1', 'green')
    d.text(510, 164, 425, 'Puntos con parte real 0\ne imaginaria −1, 0 y 1', 'blue', 15)
    d.text(510, 244, 425, 'El polo en s = −1 queda excluido.', 'amber', 14)
    return 'Puntos y región de convergencia', d.finish(), 'El área verde es la ROC causal. Los puntos azules se evalúan como valores de X(s). La inversa numérica usa la definición causal para recuperar valores x(t) en tiempos positivos.'


def sampling_diagram(task):
    d = Diagram()
    if task in (0, 1):
        d.line(46, 144, 910, 144)
        d.line(50, 48, 50, 230)
        x0, spacing = 67, 101
        rate = 100 if task == 1 else 4
        tone = 70 if task == 1 else 1
        def curve(frequency):
            return [(x0+spacing*i/60, 144-73*cos(2*pi*frequency*i/(60*rate))) for i in range(481)]

        d.line_series(curve(tone))
        if task == 1:
            d.line_series(curve(-30), 'green')
        for n in range(9):
            x = x0+spacing*n
            y = 144-73*cos(2*pi*tone*n/rate)
            d.line(x, 144, x, y, 'amber')
            d.circle(x, y, 4, 'amber', filled=True)
            d.text(x-17, 231, 84, f'{1000*n/rate:g} ms', size=12)
        d.text(85, 12, 760, f'Fs = {rate:g} muestras/s · Tono de {tone:g} Hz' + (' y alias de −30 Hz' if task == 1 else ' · x(0) = 1'), 'blue')
        d.text(67, 265, 800, 'Eje t en milisegundos. Cada punto marcado se conserva como una muestra.', size=14)
        return (('Dos tonos, las mismas muestras' if task == 1 else 'De un coseno a sus muestras'), d.finish(),
                'Azul: tono original. Verde: alias. Los dos coinciden en los instantes marcados en ámbar.' if task == 1
                else 'Azul: coseno continuo. Ámbar: valores de una muestra cada 250 ms. El índice 0 corresponde a t=0.')
    if task == 2:
        axes = ((84, (1,2,3,4), 'Entrada · Fs', 'blue'),
                (163, (2,4), 'Decimación · M=2, fila inicial 1 · Fs/2', 'amber'),
                (243, (1,0,2,0,3,0,4), 'Expansión por ceros · L=2 · 2Fs', 'green'))
        for y, values, label, color in axes:
            d.text(32, y-66, 550, label, color, 14)
            d.line(35, y, 840, y)
            for index, value in enumerate(values):
                x = 560+42*index
                d.line(x, y, x, y-13*value, color)
                d.circle(x, y-13*value, 4, color, filled=True)
                d.text(x-6, y+6, 32, str(index), size=10)
        return 'Qué cambia al modificar la tasa', d.finish(), 'Cada fila usa su propio índice inicial. La decimación selecciona el segundo y cuarto valores del registro de entrada. La expansión conserva todos los valores e inserta ceros entre ellos.'
    d.fill(105, 38, 35, 203, 'amber', 60)
    d.fill(770, 38, 120, 203, 'amber', 60)
    d.line(70, 241, 889, 241)
    d.line(103, 36, 103, 248)
    for code in range(4):
        y = 217-55*code
        left = 140 if code == 0 else 140+210*(code-.5)
        right = 770 if code == 3 else 140+210*(code+.5)
        d.line(left, y, right, y, 'blue', 4)
        d.text(60, y-15, 43, str(code), size=13)
        if code == 3:
            continue
        d.line(right, 52, right, 241, 'muted', 1)
        d.text(right-15, 246, 48, str(code+.5), size=13)
    d.line(105, 217, 140, 217, 'amber', 4)
    d.line(770, 52, 890, 52, 'amber', 4)
    d.text(112, 10, 740, 'Redondeo con 2 bits y rango de 0 a 3', 'blue')
    d.text(137, 246, 24, '0', size=13)
    d.text(765, 246, 24, '3', size=13)
    d.text(600, 274, 330, 'Amplitud de entrada', size=15)
    return 'Niveles y umbrales del cuantizador', d.finish(), 'Los tramos azules son los cuatro valores representables. Las líneas marcan los puntos de decisión al redondear. En ámbar, las entradas que se saturan al nivel inferior o superior.'


def energy_band_diagram():
    d = Diagram()
    d.text(43, 18, 422, 'Densidad de energía |X(ω)|²', size=16)
    d.text(500, 18, 420, 'Área y eje de frecuencia', size=16)
    left, center, right, base = 58, 246, 434, 233
    curve = [(x, base-40*(2+2*sin(pi*(x-center)/(right-center)))) for x in range(left,right+1)]
    band = [(x,y) for x,y in curve if center <= x <= center+(right-center)//2]
    shade = QColor(COLORS['green'])
    shade.setAlpha(65)
    d.painter.setPen(Qt.PenStyle.NoPen)
    d.painter.setBrush(shade)
    d.painter.drawPolygon(QPolygonF([QPointF(band[0][0],base),*(QPointF(x,y) for x,y in band),QPointF(band[-1][0],base)]))
    d.line(left,base,right,base)
    d.line_series(curve)
    for x,label in ((left,'−π'),(center,'0'),(band[-1][0],'π/2'),(right,'π')):
        d.line(x,base,x,base+7)
        d.text(x-10,base+12,44,label,size=12)
    d.text(500, 75, 424, 'Verde · integral parcial de 0 a π/2', 'green', 15)
    d.text(500, 133, 424, 'Azul · período completo de −π a π', 'blue', 15)
    d.text(500, 195, 424, 'Dividí el área por 2π para obtener energía.', size=14)
    caption = ('La secuencia x[−1]=1, x[0]=j tiene D(ω)=2+2 sen(ω). En un período, su energía es 2. '
               'La banda sombreada aporta 1/2+1/π. Una malla más densa evalúa la misma banda con más puntos.')
    return 'Energía en una banda y en un período', d.finish(), caption


def correlation_lag_diagram(continuous=False):
    d = Diagram()
    if continuous:
        d.text(37, 18, 428, 'Entrada recibida y referencia', size=16)
        d.text(510, 18, 417, 'Resultado r(τ)', size=16)
        for baseline,start,color,label in (
                (123,1,'blue','Entrada x(t)'),
                (222,0,'green','Referencia y(t)')):
            d.text(43,baseline-58,198,label,color,14)
            d.line(45,baseline,448,baseline)
            d.line_series([(260+51*start,baseline),(260+51*start,baseline-48),
                           (260+51*(start+1),baseline-48),(260+51*(start+1),baseline)],color)
            for k in range(3):
                x=260+51*k
                d.line(x,baseline,x,baseline+6)
                d.text(x-4,baseline+11,28,str(k),size=11)
        d.line(517,222,926,222)
        d.line_series([(605,222),(727,122),(849,222)],'amber')
        for x,k in ((605,0),(727,1),(849,2)):
            d.line(x,222,x,228)
            d.text(x-8,235,36,str(k),size=11)
        d.circle(727,122,6,'amber',True)
        d.text(691,79,176,'τ = +1 s','amber',14)
        caption = ('Dos pulsos de duración 1 s ocupan [1,2] y [0,1]. La integral del producto '
                   'tras desplazar la referencia mide la longitud del solapamiento. La envolvente '
                   'triangular tiene su máximo de valor uno en τ=1 s. La figura usa señales ideales.')
        return 'Cómo leer el signo del retardo',d.finish(),caption
    d.text(37, 18, 428, 'Entrada recibida y referencia', size=16)
    d.text(510, 18, 417, 'Resultado r[k]', size=16)
    for baseline,index,color,label in ((123,2,'blue','Entrada x[n]'),(222,0,'green','Referencia y[n]')):
        d.text(43,baseline-58,198,label,color,14)
        d.line(45,baseline,448,baseline)
        for k in range(4):
            x = 260+51*k
            d.line(x,baseline,x,baseline+6)
            d.text(x-4,baseline+11,28,str(k),size=11)
        stem = 260+51*index
        d.line(stem,baseline,stem,baseline-48,color,3)
        d.circle(stem,baseline-48,5,color,True)
    d.line(517,222,926,222)
    for k in range(-2,4):
        x = 699+49*k
        d.line(x,222,x,228)
        d.text(x-8,235,36,str(k),size=11)
        if k==2:
            d.line(x,222,x,122,'amber',3)
            d.circle(x,122,6,'amber',True)
            d.text(x-20,78,116,'k = +2','amber',14)
        else:
            d.circle(x,222,3,'blue',True)
    caption = ('La entrada tiene un impulso en n=2 y la referencia en n=0. Al desplazar la referencia '
               'dos muestras hacia la derecha se alinean los impulsos. El pico positivo de r[k] '
               'indica que la entrada llega dos muestras después de la referencia.')
    return 'Cómo leer el signo del retardo', d.finish(), caption


def system_boundaries_diagram():
    d = Diagram()
    d.text(36, 17, 423, 'Tiempo continuo', size=16)
    d.text(494, 17, 420, 'Tiempo discreto', size=16)
    d.fill(80, 57, 355, 162, 'green', 44)
    d.line(35, 137, 445, 137)
    d.line(226, 56, 226, 219, 'blue', 4)
    d.line(80, 57, 80, 219, 'amber')
    d.line(74, 131, 86, 143, 'amber', 3)
    d.line(74, 143, 86, 131, 'amber', 3)
    d.text(48, 151, 120, 's = −1', 'amber', 13)
    d.text(240, 67, 169, 's = jΩ', 'blue', 14)
    d.text(255, 168, 173, 'ROC Re(s) > −1', 'green', 13)
    d.text(36, 238, 411, 'H(jΩ), con Ω en rad/s', size=15)
    d.fill(497, 57, 414, 162, 'green', 44)
    d.circle(665, 137, 42, 'report', True)
    d.line(503, 137, 908, 137)
    d.line(665, 57, 665, 219)
    d.circle(665, 137, 71, 'blue')
    d.circle(665, 137, 42, 'amber')
    d.line(699, 131, 711, 143, 'amber', 3)
    d.line(699, 143, 711, 131, 'amber', 3)
    d.text(509, 64, 128, '|z| = 1', 'blue', 13)
    d.text(757, 113, 149, 'z = 0,6', 'amber', 13)
    d.text(757, 162, 149, 'ROC |z| > 0,6', 'green', 13)
    d.text(494, 238, 413, 'H(eʲω), con ω en rad/muestra', size=15)
    caption = ('Azul indica dónde evaluar la respuesta en frecuencia. Verde indica la ROC para '
               'las realizaciones causales de 1/(s+1) y 1/(1−0,6/z). Si se elige la región del otro '
               'lado del polo, la frontera azul queda afuera y no hay respuesta de Fourier.')
    return 'De la transferencia a la respuesta en frecuencia', d.finish(), caption


def loop_diagram():
    d = Diagram()
    d.text(32, 17, 435, 'Realimentación negativa unitaria', size=16)
    d.circle(122, 136, 17, 'amber')
    d.text(113, 121, 38, 'Σ', 'amber', 14)
    d.line(32, 136, 105, 136);d.line(139, 136, 195, 136)
    d.fill(195, 108, 109, 56, 'blue')
    d.text(226, 118, 105, 'KP', 'blue', 17)
    d.line(304, 136, 426, 136);d.line(370, 136, 370, 204);d.line(370, 204, 122, 204);d.line(122, 204, 122, 153)
    for x in (105,195,426):
        d.line(x-9,130,x,136);d.line(x-9,142,x,136)
    d.line(116,161,122,153);d.line(128,161,122,153)
    d.text(24, 98, 90, 'Entrada', size=12);d.text(369, 98, 95, 'Salida', size=12)
    d.text(137, 157, 42, '−', 'amber', 14)
    d.text(38, 239, 440, 'El denominador del lazo contiene 1 + KP.', size=14)
    d.text(497, 17, 435, 'Ejemplo: P(s) = 1/(s+1)', size=16)
    d.line(500, 145, 917, 145);d.line(870, 73, 870, 205)
    d.text(879, 151, 72, 'Re(s)', size=12)
    d.line(787, 145, 547, 145, 'green', 4);d.line(547, 145, 560, 152, 'green');d.line(547, 145, 560, 138, 'green')
    d.line(781, 139, 793, 151, 'blue', 3);d.line(781, 151, 793, 139, 'blue', 3)
    d.circle(547, 145, 9, 'amber')
    d.text(752, 173, 116, 'K = 0\ns = −1', 'blue', 13);d.text(501, 173, 116, 'K = 3\ns = −4', 'amber', 13)
    return 'Realimentación y lugar de raíces', d.finish(), 'P es la transferencia que analizaste. La cruz azul marca el polo con K inicial, el círculo ámbar la posición con K final. En este ejemplo s = −1−K y la flecha indica cómo se mueve al aumentar la ganancia.'


def optimization_diagram():
    d = Diagram()
    d.text(29, 20, 420, 'Mínimo acotado', size=16)
    d.fill(153, 72, 189, 156, 'green', 42)
    d.line(43, 229, 452, 229)
    d.line(153, 72, 153, 229, 'green')
    d.line(342, 72, 342, 229, 'green')
    d.line_series([(x, 211 - (x - 101)**2 / 800) for x in range(42, 432)])
    d.circle(101, 211, 5, 'blue', True)
    d.circle(153, 211 - (153 - 101)**2 / 800, 6, 'amber', True)
    d.text(42, 248, 394, 'La solución factible queda en el borde.', size=13)

    d.text(500, 20, 420, 'Igualdad y desigualdad', size=16)
    d.line(515, 229, 910, 229)
    d.line(535, 60, 535, 229)
    d.line(535, 75, 865, 228, 'blue', 3)
    d.fill(782.5, 66, 114, 162, 'green', 42)
    d.line(782.5, 66, 782.5, 229, 'green', 2)
    d.line(782.5, 189.75, 865, 228, 'green', 4)
    d.circle(782.5, 189.75, 6, 'amber', True)
    d.text(545, 130, 147, 'x + y = 2', 'blue', 13)
    d.text(793, 82, 121, 'x ≥ 1,5', 'green', 13)
    d.text(500, 248, 410, 'Comprobá primero qué candidatos son factibles.', size=13)
    caption = ('A la izquierda, la parábola aumenta en todo el intervalo verde. El mínimo permitido '
               'está en el extremo izquierdo. A la derecha, verde marca el tramo que satisface '
               'las dos condiciones. Para minimizar x² + y², el punto ámbar es (1,5; 0,5).')
    return 'Factibilidad y mínimos en el borde', d.finish(), caption


def methods_diagram(kind, task):
    d = Diagram()
    if kind=='numerical_matrix':
        for i,row in enumerate((('2','1','5'),('1','3','5'))):
            for j,value in enumerate(row):
                x=60+140*j;y=78+83*i;color='blue' if j<2 else 'amber'
                d.fill(x,y,116,62,color);d.text(x+47,y+12,64,value,color,22)
        d.text(60,20,260,'Matriz A','blue');d.text(340,20,130,'Vector b','amber')
        info=('Sistema A·x = b','La fila 1 representa 2x₁ + x₂ = 5.','Solución: x₁ = 2, x₂ = 1.','Para verificar, calculá el residuo A·x−b.')
    elif kind=='numerical_field':
        for i in range(6):
            for j in range(6):
                boundary = i in (0, 5) or j in (0, 5)
                d.fill(130+37*i,35+37*j,31,31,'amber' if boundary else 'blue',130 if boundary else 72)
        d.circle(256,161,8,'green',True)
        info=('Dominio y malla','Azul: nodos interiores de la EDP.','Ámbar: bordes donde fijás valor o derivada.','Verde: nodo que podés inspeccionar.')
    else:
        d.axes(58, 218)
        if kind=='numerical_ode':
            d.line_series([(58+i*4, 206-145*(1-.965**i)) for i in range(100)])
            for i in (0,7,18,33,54,83,99):d.circle(58+i*4,206-145*(1-.965**i),5,'amber',True)
            info=('Valor inicial y evolución','Indicá y′, t inicial y el estado y(t inicial).','La curva azul representa la trayectoria.','Los puntos marcan posibles pasos del método.')
        elif kind=='numerical_interpolation':
            f=lambda i:175-65*sin(i*pi/60)
            d.line_series([(58+i*4,f(i)) for i in range(100)])
            for i in (0,20,40,60,80,99):d.circle(58+i*4,f(i),6,'amber',True)
            info=('Nodos y curva','Cargá pares de datos (x, y) en orden.','Ámbar: nodos. Azul: curva reconstruida.','Consultá los residuos y el dominio evaluado.')
        elif kind=='numerical_optimization':
            f=lambda i:194-(i-62)**2/37
            d.line_series([(58+i*4,f(i)) for i in range(100)])
            for i in (10,34,48,62):d.circle(58+i*4,f(i),6,'amber' if i<62 else 'green',True)
            info=('Objetivo y mínimo','Ingresá f(x) y el punto de partida.','Ámbar: pasos. Verde: mínimo encontrado.','Revisá terminación, restricciones y residuos.')
        elif task=='roots':
            d.line_series([(58+i*4,288-i*1.54) for i in range(100)])
            for i in (26,67):d.line(58+i*4,120,58+i*4,249,'amber')
            d.circle(240,218,6,'green',True)
            info=('Raíz dentro del intervalo','Azul: f(x). Verde: el cruce donde f(x)=0.','En bisección, elegí extremos de signos opuestos.','Newton y otros métodos tienen sus propios datos iniciales.')
        else:
            shade=QColor(COLORS['green']);shade.setAlpha(65)
            d.painter.setPen(Qt.PenStyle.NoPen);d.painter.setBrush(shade)
            d.painter.drawPolygon(QPolygonF([QPointF(x,y) for x,y in ((146,218),(146,170),(362,103),(362,218))]))
            d.line_series([(58+i*4,198-i*1.25) for i in range(100)])
            d.line(146,170,146,218,'amber');d.line(362,103,362,218,'amber')
            info=('Curva, punto e intervalo','Para derivar, indicá el punto y el paso.','Para integrar, indicá los extremos de la región.','El informe separa valor y diagnóstico numérico.')
    title, *items=info
    d.text(507, 22, 435, title)
    for i,(value,color) in enumerate(zip(items,('blue','amber','green'))):
        d.text(507, 85+64*i, 423, value, color, 15)
    return title, d.finish(), 'Esquema de los datos que se cargan y del resultado que se consulta.'
