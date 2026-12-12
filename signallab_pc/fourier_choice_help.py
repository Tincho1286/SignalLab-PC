"""Compare Fourier models and their forward/inverse inputs in existing help."""
import cmath
import math
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QImage,QPainter,QColor,QPen,QFont,QPainterPath
from .theme_tokens import COLORS as C


def fourier_choice_image():
    image=QImage(960,420,QImage.Format.Format_ARGB32_Premultiplied);image.fill(QColor(C['report']))
    p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    def text(x,y,w,h,value,color='text',size=11):
        p.setPen(QColor(C[color]));p.setFont(QFont('Segoe UI',size))
        p.drawText(QRectF(x,y,w,h),Qt.AlignmentFlag.AlignCenter|Qt.TextFlag.TextWordWrap,value)
    def line(x1,y1,x2,y2,color='muted',width=1):
        p.setPen(QPen(QColor(C[color]),width));p.drawLine(QPointF(x1,y1),QPointF(x2,y2))
    text(20,10,920,35,'Elegir la transformada depende del modelo de la señal',size=17)
    for index,(title,source,output,unit,discrete,color) in enumerate([
        ('DFT / FFT','Registro x[n]: L muestras','X[k]: N coeficientes','k = 0, …, N−1',True,'blue'),
        ('DTFT','Secuencia x[n]','X(ω): curva periódica','Período 2π rad/muestra',False,'green'),
        ('Fourier continua','Señal x(t)','X(jΩ): curva continua','Ω en rad/s',False,'purple'),
    ]):
        left=20+index*315
        p.setPen(QPen(QColor(C['border']),1));p.setBrush(Qt.BrushStyle.NoBrush);p.drawRoundedRect(QRectF(left,58,300,275),10,10)
        text(left+10,69,280,32,title,color,15);text(left+12,106,276,29,source,size=12)
        line(left+118,145,left+118,190,color,2);line(left+118,190,left+112,182,color,2);line(left+118,190,left+124,182,color,2)
        text(left+15,150,91,28,'Directa',color,10)
        line(left+182,190,left+182,145,'muted',1);line(left+182,145,left+176,153,'muted',1);line(left+182,145,left+188,153,'muted',1)
        text(left+194,150,96,28,'Inversa','muted',10)
        text(left+10,203,280,28,output,color,12)
        line(left+35,287,left+265,287)
        if discrete:
            for n in range(9):
                x=left+45+n*26;y=287-43*(.2+abs(math.cos(n*.7)))
                line(x,287,x,y,color,2);p.setBrush(QColor(C[color]));p.drawEllipse(QPointF(x,y),2.5,2.5)
        else:
            path=QPainterPath()
            for n in range(101):
                u=n/100;x=left+35+230*u
                y=287-47*(.55+.4*math.cos(4*math.pi*u)) if index==1 else 287-52*math.exp(-((u-.5)/.23)**2)
                if n:path.lineTo(x,y)
                else:path.moveTo(x,y)
            p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor(C[color]),2));p.drawPath(path)
        text(left+10,293,280,30,unit,'muted',10)
    text(25,345,910,54,'FFT es un algoritmo para calcular la DFT. Agregar ceros densifica sus puntos; no alarga la observación ni mejora por sí solo la resolución.',size=12)
    p.end();return image


def dft_length_image(*, windows=False):
    image = QImage(960, 406, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(C['report']))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def text(x, y, w, h, label, role='text', size=15):
        p.setFont(QFont('Segoe UI', size))
        p.setPen(QColor(C[role]))
        p.drawText(QRectF(x, y, w, h), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, label)

    def line(x, y, end_x, end_y, role, width=1):
        p.setPen(QPen(QColor(C[role]), width))
        p.drawLine(QPointF(x, y), QPointF(end_x, end_y))

    source = (29, 40, 28, 17, 41, 30)
    rows = (
        ('Entrada', '6 muestras disponibles', source, 'blue'),
        ('Ventana', 'L = 4 muestras observadas', (0, 30, 21, 0), 'green'),
        ('DFT', 'N = 8 puntos, Δω = π/4', (0, 30, 21, 0, 0, 0, 0, 0), 'amber'),
    ) if windows else (
        ('Entrada', 'L = 6 muestras', source, 'blue'),
        ('Recortar', 'N = 4 puntos, Δω = π/2', source[:4], 'green'),
        ('Rellenar', 'N = 8 puntos, Δω = π/4', (*source, 0, 0), 'amber'),
    )
    text(40, 12, 880, 44, 'Muestras observadas y longitud de la DFT' if windows else 'Longitud de entrada L y longitud de la DFT N', size=20)
    for row, (title, caption, samples, role) in enumerate(rows):
        baseline = 110 + 102 * row
        text(40, baseline - 43, 335, 35, title, role, 16)
        text(40, baseline - 12, 335, 35, caption, 'text', 13)
        line(415, baseline, 923, baseline, 'muted')
        for index, magnitude in enumerate(samples):
            x = 438 + index * 65
            top = baseline - magnitude
            line(x, baseline, x, top, role, 2)
            p.setPen(QPen(QColor(C[role]), 2))
            p.setBrush(QColor(C[role]) if magnitude else QColor(C['report']))
            p.drawEllipse(QPointF(x, top), 4, 4)
            text(x - 5, baseline + 8, 21, 24, str(index), 'muted', 11)
    text(40, 358, 872, 37, 'La separación entre bins depende de N. El tiempo observado y la ventana determinan la capacidad de separar tonos.', size=13)
    p.end()
    return image


def dft_grid_image():
    """Sample the DTFT of four ones on the two centered bin grids."""
    image = QImage(960, 380, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(C['report']))
    left, right, top, bottom = 75, 917, 77, 293

    def modulus(omega):
        return abs(sum(cmath.exp(-1j*omega*r) for r in range(4)))

    def point(omega, amplitude):
        return QPointF(left + (right-left)*(omega+math.pi)/math.tau, bottom - amplitude*(bottom-top)/4)

    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        def label(text, x, y, width, role='text', size=13):
            painter.setFont(QFont('Segoe UI', size))
            painter.setPen(QColor(C[role]))
            painter.drawText(QRectF(x, y, width, 30), Qt.AlignmentFlag.AlignCenter, text)

        label('Cuatro muestras de valor 1 · ventana rectangular', 65, 15, 850, size=17)
        label('|X(ω)|', 13, 44, 61)
        for amplitude in (0, 1, 2, 3, 4):
            y = point(0, amplitude).y()
            painter.setPen(QPen(QColor(C['grid']), 1))
            painter.drawLine(QPointF(left, y), QPointF(right, y))
            label(str(amplitude), 24, y-15, 44, 'muted')
        for k, text in enumerate(('−π', '−π/2', '0', 'π/2', 'π'), start=-2):
            x = point(k*math.pi/2, 0).x()
            painter.setPen(QPen(QColor(C['grid']), 1))
            painter.drawLine(QPointF(x, top), QPointF(x, bottom))
            label(text, x-28, bottom+3, 56, 'muted')
        curve = QPainterPath(point(-math.pi, 0))
        for index in range(1, 401):
            omega = -math.pi+math.tau*index/400
            curve.lineTo(point(omega, modulus(omega)))
        painter.setPen(QPen(QColor(C['green']), 3))
        painter.drawPath(curve)
        for k in range(-8, 8):
            omega = math.tau*k/16
            original = k % 4 == 0
            color = QColor(C['blue' if original else 'amber'])
            painter.setPen(QPen(color, 2))
            painter.setBrush(QColor(C['report']) if original else color)
            radius = 6 if original else 4
            painter.drawEllipse(point(omega, modulus(omega)), radius, radius)
        label('ω (rad/muestra)', 742, 330, 180, 'muted')
        label('DTFT', 65, 330, 120, 'green')
        label('N=4 · círculos', 206, 330, 170, 'blue')
        label('N=16 · puntos adicionales', 397, 330, 277, 'amber')
    return image


def idft_cancellation_image():
    """Show the inverse sum of four unit coefficients at m=0 and m=1."""
    image = QImage(960, 326, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(C['report']))
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        def text(label, x, y, width, role='text', size=13):
            painter.setFont(QFont('Segoe UI', size))
            painter.setPen(QColor(C[role]))
            painter.drawText(QRectF(x, y, width, 32), Qt.AlignmentFlag.AlignCenter, label)

        text('Cuatro coeficientes unitarios', 120, 8, 720, size=17)
        for x, m, angles, caption in (
            (255, 0, (0,), 'Cuatro aportes iguales a 1 · x[0] = 1'),
            (705, 1, (0, math.pi/2, math.pi, -math.pi/2), 'Cuatro aportes que se cancelan · x[1] = 0'),
        ):
            y, radius = 174, 70
            text(f'm = {m}', x-120, 46, 240, 'blue', 15)
            painter.setPen(QPen(QColor(C['grid']), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(x, y), radius, radius)
            painter.drawLine(QPointF(x-103, y), QPointF(x+103, y))
            painter.drawLine(QPointF(x, y-90), QPointF(x, y+90))
            text('Re', x+86, y+4, 37, 'muted', 11)
            text('Im', x+3, y-95, 37, 'muted', 11)
            for angle in angles:
                end = QPointF(x+radius*math.cos(angle), y-radius*math.sin(angle))
                painter.setPen(QPen(QColor(C['blue']), 3))
                painter.drawLine(QPointF(x, y), end)
                painter.setBrush(QColor(C['blue']))
                painter.drawEllipse(end, 5, 5)
            text(caption, x-205, 281, 410, 'green')
    return image


def dtft_lines_image():
    """Place the spectral weights of cos(πn/4) in three periods."""
    image = QImage(960, 282, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(C['report']))
    baseline = 185

    def coordinate(omega_over_pi):
        return 480 + 137*omega_over_pi

    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        def text(label, x, y, width, role='text', size=13):
            painter.setFont(QFont('Segoe UI', size))
            painter.setPen(QColor(C[role]))
            painter.drawText(QRectF(x, y, width, 30), Qt.AlignmentFlag.AlignCenter, label)

        text('DTFT de cos(πn/4) sobre el eje completo de n', 50, 10, 860, size=17)
        painter.fillRect(QRectF(coordinate(-1), 60, 274, baseline-60), QColor(C['panel']))
        painter.setPen(QPen(QColor(C['muted']), 1))
        painter.drawLine(QPointF(60, baseline), QPointF(900, baseline))
        for position, label in ((-3,'−3π'), (-2,'−2π'), (-1,'−π'), (0,'0'), (1,'π'), (2,'2π'), (3,'3π')):
            x = coordinate(position)
            painter.setPen(QPen(QColor(C['muted']), 1))
            painter.drawLine(QPointF(x, baseline-4), QPointF(x, baseline+4))
            text(label, x-22, baseline+6, 44, 'muted')
        for period in (-1, 0, 1):
            role = 'green' if period == 0 else 'blue'
            for offset in (-.25, .25):
                x = coordinate(2*period+offset)
                painter.setPen(QPen(QColor(C[role]), 2))
                painter.drawLine(QPointF(x, baseline), QPointF(x, 91))
                painter.drawLine(QPointF(x, 91), QPointF(x-6, 101))
                painter.drawLine(QPointF(x, 91), QPointF(x+6, 101))
                text('π', x-22, 59, 44, role)
                if period == 0:
                    text('−π/4' if offset < 0 else 'π/4', x-28, 149, 56, role, 11)
        text('Período principal', 370, 222, 220, 'green')
        text('ω (rad/muestra)', 700, 222, 210, 'muted')
    return image


def gaussian_fourier_image():
    """Compare the analytic Gaussian pair, with independent axis scales."""
    image = QImage(960, 285, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(C['report']))
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        def text(label, x, y, width, role='text', size=13):
            painter.setFont(QFont('Segoe UI', size))
            painter.setPen(QColor(C[role]))
            painter.drawText(QRectF(x, y, width, 30), Qt.AlignmentFlag.AlignCenter, label)

        for offset, extent, height, function, title, peak, axis, role in (
            (20, 3, 1., lambda t: math.exp(-t*t), 'x(t) = exp(−t²)', '1', 't (s)', 'blue'),
            (510, 6, math.sqrt(math.pi), lambda w: math.sqrt(math.pi)*math.exp(-w*w/4),
             'X(ω) = √π exp(−ω²/4)', '√π', 'ω (rad/s)', 'green'),
        ):
            text(title, offset, 15, 420, role, 17)
            left, center, right, bottom = offset+60, offset+230, offset+400, 203
            painter.setPen(QPen(QColor(C['grid']), 1))
            painter.drawLine(QPointF(left, bottom-116), QPointF(right, bottom-116))
            painter.setPen(QPen(QColor(C['muted']), 1))
            painter.drawLine(QPointF(left, bottom), QPointF(right, bottom))
            painter.drawLine(QPointF(center, bottom-132), QPointF(center, bottom))
            text(peak, offset+14, bottom-131, 40, 'muted')
            text(str(-extent), left-20, bottom+5, 40, 'muted')
            text('0', center-20, bottom+5, 40, 'muted')
            text(str(extent), right-20, bottom+5, 40, 'muted')
            text(axis, center-60, bottom+41, 120, 'muted')
            path = QPainterPath()
            for i in range(161):
                x = left + (right-left)*i/160
                value = function(-extent + extent*i/80)
                y = bottom - 116*value/height
                (path.moveTo if i == 0 else path.lineTo)(x, y)
            painter.setPen(QPen(QColor(C[role]), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
    return image
