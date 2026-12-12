"""Colored finite-window illustration with inclusive integer support."""
from PySide6.QtGui import QImage,QPainter,QColor,QPen,QFont
from PySide6.QtCore import QRectF,QLineF,Qt
from .theme_tokens import COLORS as C
from scipy.signal import get_window


def window_signal_image():
    image=QImage(1000,520,QImage.Format.Format_ARGB32);image.fill(QColor(C['report']))
    p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    ink=C['text'];muted=C['muted'];blue=C['blue'];green=C['green'];amber=C['amber']
    def text(x,y,w,h,s,color=ink,size=14):
        p.setPen(QColor(color));p.setFont(QFont('Segoe UI',size));p.drawText(QRectF(x,y,w,h),Qt.TextFlag.TextWordWrap,s)
    def line(x,y,xx,yy,color=muted,width=1):p.setPen(QPen(QColor(color),width));p.drawLine(QLineF(x,y,xx,yy))
    text(28,18,940,40,'Longitud L = cantidad total de muestras',ink,20)
    text(35,76,280,35,'Rectangular',blue);text(350,76,280,35,'Hann',green);text(665,76,280,35,'Hamming',amber)
    x0,step,baseline=85,51,310
    line(65,baseline,945,baseline);line(65,130,65,baseline)
    text(22,121,35,30,'1',muted,12);text(22,294,35,30,'0',muted,12)
    for window,color in [('boxcar',blue),('hamming',amber),('hann',green)]:
        values=get_window(window,17,fftbins=False)
        for k,value in enumerate(values):
            x=x0+step*k;y=baseline-160*value;line(x,baseline,x,y,color)
            p.setBrush(QColor(color));p.setPen(QPen(QColor(color),1));p.drawEllipse(QRectF(x-3,y-3,6,6))
    for k in range(17):
        x=x0+step*k;line(x,baseline,x,baseline+5);text(x-13,baseline+10,42,25,str(k-8),muted,11)
    line(x0,365,x0+step*16,365,green,3)
    text(210,376,680,40,'17 muestras: n = −8, −7, …, 7, 8',green,17)
    text(35,435,930,66,'Índice inicial n₀=−8; último índice n₀+L−1=8. Fuera de ese intervalo la ventana vale cero.\nCambiar n₀ desplaza la ventana; no cambia su forma ni el módulo de su DTFT.',ink,13)
    p.end();return image


def window_grid_diagram():
    from math import cos, pi
    from .calculation_help_images import Diagram

    drawing = Diagram()
    for left, denominator, color, title, note in (
            (36, 7, 'blue', 'Simétrica · L = 8', 'Los extremos n = 0 y n = 7 son cero.'),
            (493, 8, 'green', 'Periódica · L = 8', 'La muestra n = 8 completa el ciclo y se omite.')):
        drawing.text(left, 23, 419, title, color, 16)
        drawing.line(left, 224, left+408, 224)
        for index in range(8):
            x = left+26+45*index
            amplitude = .5-.5*cos(2*pi*index/denominator)
            y = 224-140*amplitude
            drawing.line(x,224,x,y,color)
            drawing.circle(x,y,4,color,True)
            drawing.text(x-5,230,24,str(index),size=11)
        if denominator == 8:
            drawing.circle(left+386,224,5,'amber')
            drawing.text(left+381,230,25,'8','amber',11)
        drawing.text(left,265,423,note,size=12)
    caption = ('Las dos ventanas Hann publican ocho muestras. La simétrica usa el denominador L−1 '
               'y conserva la simetría de un FIR. La periódica usa L y toma un solo período sin '
               'repetir el extremo. El resultado exportable conserva un soporte finito en ambos casos.')
    return 'Dos mallas para la misma longitud', drawing.finish(), caption
