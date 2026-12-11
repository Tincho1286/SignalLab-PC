"""Reference levels and nonlinear spectral products in the RF link guides."""

from .calculation_help_images import Diagram


def receiver_noise_diagram():
    d = Diagram()
    d.text(27, 13, 896, 'Ruido referido a la entrada · fuente de 290 K y figura total de 6 dB', size=16)
    x, y, width = 58, 93, 843
    d.fill(x,y,width,72,'muted',38)
    source_width = width / 10**.6
    d.fill(x,y,source_width,72,'blue',108)
    d.fill(x+source_width,y,width-source_width,72,'amber',100)
    d.text(74,110,180,'Fuente · 290 K','blue',14)
    d.text(291,110,560,'Ruido equivalente de la cascada · 864,5 K','amber',14)
    d.line(x,y+91,x+width,y+91,'green')
    d.line(x,y+84,x,y+97,'green')
    d.line(x+width,y+84,x+width,y+97,'green')
    d.text(316,198,630,'Temperatura total de entrada · 1154,5 K','green',15)
    d.text(59,257,853,'Potencia de ruido en la banda equivalente B: k · (Tfuente + Teq) · B.',size=14)
    return ('Temperatura de la fuente y del receptor',d.finish(),
            'Azul: temperatura de la fuente en los terminales de entrada. Ámbar: ruido equivalente de la '
            'cascada referido al mismo punto, T₀·(F−1). Primero se suman las temperaturas en kelvin.')


def device_products_diagram():
    d = Diagram()
    d.text(25, 13, 906, 'Dos tonos de −30 dBm por tono · ganancia de 15 dB e IIP3 de 0 dBm',size=16)
    left,right,top,bottom = 83,912,70,236
    d.line(left,top,left,bottom)
    d.line(left,bottom,right,bottom)
    for power in (0,-30,-60,-90):
        y = top-power*1.45
        d.line(left-5,y,left,y)
        d.text(23,y-10,54,str(power).replace('-','−'),size=12)
    for i,(label,power,color) in enumerate((('2f₁−f₂',-75,'amber'),('f₁',-15.026,'blue'),
                                           ('f₂',-15.026,'blue'),('2f₂−f₁',-75,'amber'))):
        x,y=185+i*204,top-power*1.45
        d.line(x,bottom,x,y,color)
        d.circle(x,y,5,color,True)
        d.text(x-36,246,140,label,color,14)
        d.text(x+14,y-19,130,'−75 dBm' if i in (0,3) else '≈ −15 dBm',color,13)
    d.text(349,276,414,'Frecuencias alrededor de los tonos',size=13)
    return ('Productos de un modelo cúbico',d.finish(),
            'Azul: fundamental de cada tono. Ámbar: productos de intermodulación próximos a ellos. '
            'Los terceros armónicos quedan en 3f₁ y 3f₂, fuera de esta vista.')
