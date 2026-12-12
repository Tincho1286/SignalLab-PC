"""Illustrations of the conventions shared by the RF tools."""

import math

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from .theme_tokens import COLORS as C


def diagram(task):
    image=QImage(960,360,QImage.Format.Format_ARGB32)
    image.fill(QColor(C['report']))
    p=QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def text(x,y,w,h,body,color=C['text'],size=15):
        p.setFont(QFont('Segoe UI',size))
        p.setPen(QColor(color))
        p.drawText(QRectF(x,y,w,h),Qt.TextFlag.TextWordWrap,body)

    def line(x,y,u,v,color=C['disabled'],width=2):
        p.setPen(QPen(QColor(color),width))
        p.drawLine(QLineF(x,y,u,v))

    def arrow(x,y,u,v,color):
        line(x,y,u,v,color,3)
        a=math.atan2(v-y,u-x)
        for side in (-.45,.45):
            line(u,v,u-13*math.cos(a+side),v-13*math.sin(a+side),color,3)

    def box(x,y,w,h,body,color):
        p.setPen(QPen(QColor(color),2))
        p.setBrush(QColor(C['panel']))
        p.drawRoundedRect(QRectF(x,y,w,h),10,10)
        text(x+15,y+16,w-25,h-15,body,color)

    def circle(x,y,r,color,width=1):
        p.setPen(QPen(QColor(color),width))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(x,y),r,r)

    if task=='network':
        title='Dirección de las ondas'
        note='La columna identifica el puerto excitado. S₂₁ mide la onda que sale por el puerto 2 al excitar el puerto 1.'
        text(64,20,820,44,'Ejemplo de una red de dos puertos',C['text'],19)
        box(338,91,284,164,'Matriz S\nRelación b = S · a\n\nS₁₁     S₁₂\nS₂₁     S₂₂',C['text'])
        for x,y,u,label,color in (
            (82,132,336,'a₁ · incidente',C['blue']),(336,209,82,'b₁ · saliente',C['green']),
            (878,132,624,'a₂ · incidente',C['blue']),(624,209,878,'b₂ · saliente',C['green']),
        ):
            arrow(x,y,u,y,color)
            text(min(u,x)+7,y-38,236,32,label,color)
        text(70,283,310,45,'Puerto 1 · referencia R₁',C['amber'])
        text(628,283,305,45,'Puerto 2 · referencia R₂',C['amber'])
    elif task=='line-planes':
        title='Planos de medida y longitud de línea'
        note=('El puerto 1 está en la entrada y el puerto 2 en la carga. En Onda estacionaria, '
              'd crece desde la carga hacia la fuente. La reflexión de entrada se mide respecto '
              'de la referencia del puerto 1. La impedancia característica describe la propagación.')
        text(64,21,820,42,title,C['text'],19)
        box(64,105,152,74,'Referencia\nde entrada',C['blue'])
        box(342,105,276,74,'Línea · Zc y longitud ℓ',C['green'])
        box(746,105,150,74,'Carga · ZL',C['amber'])
        arrow(217,142,339,142,C['blue'])
        arrow(619,142,743,142,C['amber'])
        text(226,194,130,32,'Puerto 1',C['blue'],13)
        text(639,194,131,32,'Puerto 2',C['amber'],13)
        arrow(683,257,276,257,C['green'])
        text(261,273,123,36,'d = ℓ',C['green'])
        text(658,273,133,36,'d = 0',C['green'])
        text(387,273,226,58,'Distancia desde la carga',C['text'],13)
    elif task=='line':
        title='Ubicar una impedancia en Smith'
        note='Los puntos usan la referencia de entrada. Al cambiar la frecuencia se forma una trayectoria de Γ.'
        x,y,r=231,184,136
        circle(x,y,r,C['blue'],2)
        line(x-r,y,x+r,y)
        line(x,y-r,x,y+r)
        for resistance in (.2,.5,1,2,5):
            circle(x+r*resistance/(1+resistance),y,r/(1+resistance),C['disabled'])
        for fraction,title_at in ((-1,'Corto'),(0,'Adaptación'),(1/3,'2 R'),(1,'Abierto')):
            point=x+r*fraction
            circle(point,y,5,C['green'],3)
            text(point-29,y-41 if fraction==1/3 else y+17,113,36,title_at,C['green'],11)
        text(423,66,493,57,'Cada punto es un Γ complejo',C['blue'],18)
        text(423,146,493,62,'Centro · Γ = 0 y Z = R',C['green'])
        text(423,217,493,65,'La referencia R se fija en Ω. El valor z de la carta es Z/R.',C['amber'])
    elif task=='link':
        title='Balance de potencias RF'
        note='El margen se compara en un único plano de referencia, la entrada del receptor.'
        text(45,19,870,42,'Del transmisor a la sensibilidad',C['text'],19)
        stages=((45,'TX\nPotencia absoluta\nen dBm',C['blue']),
                (272,'EIRP\nGanancia de antena\ny pérdida de cable',C['amber']),
                (498,'Trayecto\nPérdida en dB',C['amber']),
                (724,'RX\nPotencia recibida\nen dBm',C['green']))
        for x,body,color in stages:
            box(x,94,189,114,body,color)
        for x in (235,462,688):
            arrow(x,149,x+36,149,C['text'])
        text(46,263,842,64,'Ruido integrado + SNR requerida → sensibilidad.\nPotencia recibida − sensibilidad → margen.',C['green'])
    else:
        title='Rejillas para un mismo registro'
        note='Los tallos conservan las posiciones de la DFT. Zoom FFT evalúa más frecuencias dentro del intervalo elegido.'
        text(59,19,840,41,'Mismo lóbulo, más puntos de evaluación',C['text'],19)
        left,right,bottom=82,905,282
        line(left,bottom,right,bottom)
        line(left,71,left,bottom)
        line(345,69,345,bottom,C['amber'],1)
        line(639,69,639,bottom,C['amber'],1)
        def peak(x):
            delta=(x-487)/130
            return (math.sin(math.pi*delta)/(math.pi*delta))**2 if delta else 1
        path=QPainterPath()
        path.moveTo(left,bottom-181*peak(left))
        for x in range(left+1,right):
            path.lineTo(x,bottom-181*peak(x))
        p.setPen(QPen(QColor(C['green']),3))
        p.drawPath(path)
        for x in range(112,900,84):
            level=bottom-181*peak(x)
            line(x,bottom,x,level,C['blue'],2)
            circle(x,level,4,C['blue'])
        text(350,53,280,39,'Banda de Zoom FFT',C['amber'],12)
        text(88,307,720,36,'Azul · bins DFT     Verde · respuesta del registro finito',C['text'],13)
    p.end()
    return title,image,note
