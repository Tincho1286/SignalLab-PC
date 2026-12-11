"""Frequency, gating and sequence diagrams for the clocked generator."""

from .calculation_help_images import Diagram


def chirp_laws():
    d = Diagram()
    d.text(28, 12, 900, 'Frecuencia instantánea de un barrido entre 1 Hz y 2 Hz', size=16)
    d.line(90, 222, 677, 222)
    d.line(90, 53, 90, 222)
    for hz,y in ((1,203),(1.5,136),(2,69)):
        d.line(90,y,645,y,'muted',1)
        d.text(15,y-12,71,f'{hz:g} Hz',size=12)
    for fraction,label in ((0,'0'),(.5,'T/2'),(1,'T')):
        x=90+555*fraction
        d.line(x,222,x,227)
        d.text(x-9,232,80,label,size=12)
    for formula,color,label,y in ((lambda u:1+u, 'blue','Lineal',63),
                                  (lambda u:2**u, 'amber','Exponencial',104),
                                  (lambda u:1+u*u, 'green','Cuadrático',145)):
        d.line_series([(90+555*i/400,203-134*(formula(i/400)-1)) for i in range(401)],color)
        d.line(709,y+13,749,y+13,color,3)
        d.text(761,y,170,label,color,14)
    d.text(30, 267, 900, 'T = N/Fs. La rejilla contiene t = 0, Δt, …, T−Δt.', size=14)
    return ('Leyes del chirp', d.finish(),
            'Azul: frecuencia lineal. Ámbar: exponencial. Verde: cuadrática. Las tres curvas comparten extremos. '
            'La fase se obtiene integrando la frecuencia y multiplicando por 2π. El último punto del registro precede al final nominal.')


def gate_width():
    d = Diagram()
    d.text(30, 13, 905, 'Dos pulsos de ancho 2 sobre una rejilla de ocho muestras', size=16)
    left,baseline,spacing=96,210,105
    for start in (1,5):
        d.fill(left+start*spacing,106,2*spacing,baseline-106,'amber',36)
    d.line(69,baseline,885,baseline)
    high={1,2,5,6}
    for index in range(8):
        x=left+spacing*index
        y=118 if index in high else baseline
        d.line(x,baseline,x,y,'blue',2)
        d.circle(x,y,5,'blue',True)
        d.text(x-9,224,45,str(index),size=13)
    d.line(201,83,621,83,'green',2)
    d.line(201,75,201,92,'green');d.line(621,75,621,92,'green')
    d.text(322,48,260,'Período P = 4 muestras','green',14)
    for x in (201,621):
        d.line(x,147,x+2*spacing-8,147,'amber',2)
        d.text(x+17,152,83,'W = 2','amber',13)
    d.text(28,270,902,'m cuenta desde el inicio. La primera compuerta se abre en m = 1.',size=14)
    return ('Inicio y ancho del pulso', d.finish(),
            'Azul: la compuerta vale uno dentro de cada pulso y cero fuera. Ámbar: el ancho incluye la muestra de inicio '
            'y la siguiente. Verde: separación entre comienzos. En una ráfaga se usa una sola compuerta.')


def mls_states():
    d=Diagram()
    d.text(30, 13, 900, 'Orden 3 · un ciclo visita los siete estados no nulos', size=16)
    states=('100','001','011','111','110','101','010')
    for index,state in enumerate(states):
        x=44+128*index
        d.fill(x,93,92,51,'blue',58)
        d.text(x+20,101,80,state,'blue',18)
        if index<len(states)-1:
            d.line(x+93,118,x+125,118)
            d.line(x+125,118,x+118,114);d.line(x+125,118,x+118,122)
    d.line(858,145,858,190,'green');d.line(858,190,90,190,'green');d.line(90,190,90,145,'green')
    d.line(90,145,86,151,'green');d.line(90,145,94,151,'green')
    d.text(269,216,629,'Después de 7 pasos vuelve al mismo estado.',size=14)
    d.text(25,272,902,'El primer bit de cada estado se convierte en la muestra de salida.',size=14)
    return ('Estados de una MLS de orden tres', d.finish(),
            'La figura usa la MLS de orden 3 con semilla 1 y muestra el ciclo completo. '
            'Se lee el bit de la izquierda. El valor cero se representa como −A y el uno como +A.')
