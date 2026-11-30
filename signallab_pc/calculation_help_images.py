"""Scientific diagrams for numerical input and control studies."""

from math import pi, sin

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
