"""Clock, amplitude and frequency diagrams for converter guides."""

from math import pi, sin

from .calculation_help_images import Diagram


def conversion_diagram():
    d = Diagram()
    d.text(28, 12, 440, 'ADC de dos bits · códigos y umbrales', 'blue', 16)
    d.text(510, 12, 420, 'DAC · retención de cada nivel', 'green', 16)
    for x,end in ((67,453),(551,928)):
        d.line(x,231,end,231);d.line(x,58,x,231)
    staircase=[(67,221)]
    for code in range(4):
        x=67+91*code
        y=221-43*code
        d.fill(x,y,91,231-y,'blue',38)
        staircase.extend(((x,y),(x+91,y)))
        d.text(x+36,y-27,50,str(code),'blue',13)
        d.text(x-7,238,48,str(code),size=12)
    d.line_series(staircase,'blue')
    d.text(425,238,50,'4',size=12)
    holds=[]
    for code in range(4):
        x=551+93*code
        y=212-42*code
        holds.append((x,y))
        if code<3:
            holds.append((x+93,y))
        d.circle(x,y,4,'green',True)
        d.text(x+10,y-28,54,f'{.5+code:g}', 'green',13)
        d.text(x-7,238,60,('0', 'T', '2T', '3T')[code],size=12)
    d.line_series(holds,'green')
    d.text(138,270,300,'Tensión de entrada (V)',size=13)
    d.text(636,270,292,'Tiempo desde el primer código',size=13)
    return ('Umbrales, niveles y reconstrucción',d.finish(),
            'Azul: cada intervalo de 1 V corresponde a un código. Verde: códigos 0 a 3 reconstruidos en sus '
            'niveles nominales de 0,5 a 3,5 V. T es el intervalo entre códigos.')


def converter_spectral_diagram():
    d = Diagram()
    d.text(28, 12, 900, 'Un tono de 8 Hz y su segundo armónico · Fs = 64 Hz', size=16)
    d.line(102,219,901,219);d.line(102,66,102,219)
    for hz in range(0,33,8):
        x=102+24*hz
        d.line(x,219,x,224)
        d.text(x-8,230,72,f'{hz} Hz',size=12)
    for x,y,label,color in ((294,80,'Fundamental · 0,5 V²','blue'),(486,155,'Armónico · 0,02 V²','amber')):
        d.fill(x-8,y,16,219-y,color,130)
        d.text(x+20,y-8,300,label,color,14)
    for y, label in ((80,'−3 dB'),(155,'−17 dB')):
        d.line(96,y,102,y)
        d.text(19,y-11,75,label,size=12)
    d.text(104,45,274,'Referencia 1 V²',size=13)
    d.text(29,270,903,'La THD compara la suma de los armónicos con la potencia de la fundamental.',size=14)
    return ('Bins de un tono y un armónico',d.finish(),
            'Azul: 0,5 V² en 8 Hz. Ámbar: 0,02 V² en 16 Hz. La relación armónico/fundamental es 0,04, '
            'equivalente a aproximadamente −14 dB. El ejemplo es coherente con los bins de la FFT.')


def noise_shaping_diagram():
    d = Diagram()
    d.text(27, 13, 900, 'Banda de medida y transferencia de ruido del modelo linealizado', size=16)
    d.line(98,228,622,228);d.line(98,61,98,228)
    d.fill(98,61,65,167,'amber',67)
    d.line(163,61,163,228,'amber')
    points=[(98+512*i/400,228-145*sin(pi*i/800)) for i in range(401)]
    d.line_series(points,'blue')
    for x, label in ((98,'0'),(163,'Fs/8'),(610,'Fs/2')):
        d.text(x-10,237,80,label,size=13)
    d.text(31,73,62,'2',size=15)
    d.text(660,91,267,'Módulo de 1 − z⁻¹','blue',15)
    d.text(660,138,275,'Banda con OSR = 4','amber',15)
    d.text(28,270,905,'El informe integra la densidad de error de 0 a Fs/(2·OSR) y la compara con el total.',size=14)
    return ('Banda de error y sigma-delta',d.finish(),
            'Ámbar: banda de análisis para OSR=4. Azul: módulo de la respuesta al ruido de la aproximación '
            'linealizada sigma-delta. La curva del error de un registro depende de sus muestras.')
