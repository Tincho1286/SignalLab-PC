"""Worked diagrams for numerical derivatives, integrals and roots."""

from .calculation_help_images import Diagram


def derivative_diagram():
    d = Diagram()
    d.text(27, 12, 899, 'Derivación numérica · comparar pasos alrededor del mismo punto', size=16)
    d.line(65, 214, 538, 214)
    d.line(65, 71, 65, 214)
    d.line_series([(80+4*i,193-.013*i*i) for i in range(101)],'blue')
    for i,label,color in ((25,'x₀−h','amber'),(37.5,'x₀−h/2','green'),(50,'x₀','blue'),
                          (62.5,'x₀+h/2','green'),(75,'x₀+h','amber')):
        x,y=80+4*i,193-.013*i*i
        d.line(x,y,x,214,color,1)
        d.circle(x,y,4,color,True)
        d.text(x-22,222 if i in (25,50,75) else 246,88,label,color,12)
    d.text(573, 80, 350, 'Cociente con paso h', 'amber', 15)
    d.text(573, 127, 350, 'Cociente con paso h/2', 'green', 15)
    d.text(573, 174, 362, 'La pendiente se estima en x₀.', size=14)
    return ('Evaluaciones simétricas y refinamiento',d.finish(),
            'Los dos puntos de cada color forman un cociente central. Reducir el paso acerca los puntos a x₀. '
            'Richardson usa una tercera escala para extrapolar la pendiente y estimar el efecto del refinamiento.')


def quadrature_diagram():
    d = Diagram()
    d.text(25,13,440,'Un intervalo · integrar sobre x','blue',16)
    d.text(506,13,422,'Dos intervalos · integrar en x e y','green',16)
    d.line(64,223,445,223)
    d.line(64,65,64,223)
    f=lambda i: 217-.013*i*i
    for i in (0,25,50,75,100):
        x=68+3.5*i
        d.line(x,f(i),x,223,'amber')
        d.circle(x,f(i),3,'amber',True)
    d.line_series([(68+3.5*i,f(i)) for i in range(101)],'blue')
    d.text(65,236,39,'a',size=13); d.text(412,236,39,'b',size=13)
    d.fill(535,69,354,151,'green',49)
    for x in (535,653,771,889):
        d.line(x,69,x,220,'green')
    for y in (69,119,169,220):
        d.line(535,y,889,y,'green')
    d.text(530,236,78,'aₓ',size=13); d.text(883,236,56,'bₓ',size=13)
    d.text(501,63,66,'bᵧ',size=13); d.text(501,211,66,'aᵧ',size=13)
    d.text(178,271,640,'La cuadratura suma evaluaciones de la función con sus pesos.',size=14)
    return ('Un intervalo o un rectángulo',d.finish(),
            'Izquierda: nodos que sirven para estimar una integral en una variable. Derecha: una cuadratura de producto '
            'combina los nodos de x e y dentro de un rectángulo. Los límites de ambos ejes son constantes.')


def residual_diagram():
    d = Diagram()
    d.text(27,12,896,'Cero de f(x)=x²−2 en el intervalo [0,2]',size=16)
    d.line(72,183,518,183)
    d.line(72,56,72,259)
    d.line_series([(72+207*(i/50),183-36*((i/50)**2-2)) for i in range(101)],'blue')
    d.line(72,255,72,183,'amber',2)
    d.line(486,111,486,183,'amber',2)
    root=72+207*2**.5
    d.circle(root,183,5,'green',True)
    for x,label in ((72,'0'),(root,'√2'),(486,'2')):
        d.text(x-12,198,96,label,size=13)
    d.text(564,73,351,'f(0) < 0 y f(2) > 0', 'amber',15)
    d.text(564,124,345,'El residuo es |f(x)|.', 'green',15)
    d.text(564,173,351,'Aceptá la raíz al cumplir la tolerancia.',size=14)
    return ('Residuo y parada de una búsqueda',d.finish(),
            'Para una función continua, los signos opuestos encierran un cero. El método evalúa el tamaño '
            'del residuo antes de aceptar la estimación. Cerca de una discontinuidad, el cambio de signo por sí solo es insuficiente.')
