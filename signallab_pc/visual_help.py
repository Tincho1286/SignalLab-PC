"""Esquemas explicativos y significados de entradas en la ayuda contextual."""
from PySide6.QtCore import QRectF,Qt,QLineF
from PySide6.QtGui import QImage,QPainter,QColor,QPen,QFont
from .theme_tokens import COLORS as C
from .band_edges import bands_image,KINDS,EXPLAIN
from .tool_help_catalog import GUIDES

from .library_fields import PARAMETERS

FLOWS={
'frequency_filter':('H(ω): valor y condición','Y(ω) = H(ω) X(ω)','h, espectro y salida'),
'sampling':('Señal y tasa Fs','T = 1/Fs','Muestras / reconstrucción'),
'rational_resampling':('Secuencia y factores L, M','Filtrado y cambio de tasa','Tasa nueva: Fs · L/M'),
'fourier':('Señal y eje temporal','Transformación de Fourier','Espectro y eje de frecuencia'),
'course_tools':('Datos y parámetros','Cálculo de la herramienta','Gráfico, informe y resultados'),
'correlation':('Dos señales y sus ejes','Desplazar y comparar','Correlación por retardo'),
'random_correlation':('Realización y media','Correlación / covarianza','Estimación por retardo'),
'state_space':('A, B, C, D y entradas','Evolución del estado x','Salidas y = Cx + Du'),
'systems':('Coeficientes o diseño','Sistema H','Respuesta / señal filtrada'),
'symbolic':('Fórmula y condiciones','Transformación algebraica','Expresión y condiciones'),
'convolution_algebra':('x y h con sus soportes','Integrar x(τ)h(t−τ)','Salida en función del tiempo'),
'random':('Modelo o muestras','Generación / estadística','Realización o estimaciones')}

def flow_image(route,purpose):
    title,kind,task,_=route
    return _draw_flow(GUIDES[kind,task]['flow'])


def _draw_flow(texts):
    image=QImage(960,230,QImage.Format.Format_ARGB32);image.fill(QColor(C['report']));p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setFont(QFont('Segoe UI',14))
    for i,text in enumerate(texts):
        x=15+i*320;p.setPen(QPen(QColor(C['muted']),1));p.setBrush(QColor(C['panel']));p.drawRoundedRect(QRectF(x,30,285,170),8,8)
        p.setPen(QColor(C['text']));p.drawText(QRectF(x+15,42,255,145),Qt.AlignmentFlag.AlignCenter|Qt.TextFlag.TextWordWrap,text)
        if i<2:
            p.setPen(QPen(QColor(C['green']),2));p.drawLine(QLineF(x+290,115,x+315,115));p.drawLine(QLineF(x+308,109,x+315,115));p.drawLine(QLineF(x+308,121,x+315,115))
    p.end();return image


def _sdr_receive_chain():
    image = QImage(960, 320, QImage.Format.Format_ARGB32)
    image.fill(QColor(C['report']))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    align = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
    boxes = ((24, 87, 'Entrada RF', 'Puerto, ganancia y filtro', C['amber']),
             (260, 87, 'Receptor', 'Oscilador Fc, ADC y diezmado', C['blue']),
             (500, 87, 'Transporte', 'Pares I/Q por USB o red', C['green']),
             (745, 35, 'Vista', 'Ventana y FFT', C['blue']),
             (745, 160, 'Registro', 'Muestras y reloj en SigMF', C['green']))
    for x, y, title, body, color in boxes:
        painter.setPen(QPen(QColor(color), 2))
        painter.setBrush(QColor(C['panel']))
        painter.drawRoundedRect(QRectF(x, y, 190, 96), 8, 8)
        painter.setFont(QFont('Segoe UI', 16))
        painter.drawText(QRectF(x+10, y+8, 170, 31), align, title)
        painter.setFont(QFont('Segoe UI', 12))
        painter.setPen(QColor(C['text']))
        painter.drawText(QRectF(x+10, y+39, 170, 50), align, body)
    painter.setPen(QPen(QColor(C['muted']), 2))
    for x1, y, x2 in ((214, 135, 260), (450, 135, 500), (690, 135, 715),
                      (715, 83, 745), (715, 208, 745)):
        painter.drawLine(QLineF(x1, y, x2, y))
        if x2 != 715:
            painter.drawLine(QLineF(x2-8, y-5, x2, y))
            painter.drawLine(QLineF(x2-8, y+5, x2, y))
    painter.drawLine(QLineF(715, 83, 715, 208))
    painter.setFont(QFont('Segoe UI', 13))
    painter.setPen(QColor(C['text']))
    painter.drawText(QRectF(30, 255, 900, 52), align,
                     'Cada par I/Q representa una muestra. El reloj Fs fija la separación entre muestras: 1/Fs.')
    painter.end()
    return image

def _diagrams_for(section):
    from .workflow_examples import HELP_ARTICLE
    if section.get('article_id') == HELP_ARTICLE:
        return [('Fuente, etapas y salida',
                 _draw_flow(('Entrada\nRegistro · SDR USB · SDR por red','Etapas\nFiltrar · mezclar · cambiar Fs','Salida\nResultado guardado o visor en vivo')),
                 'Asigná la fuente en Entradas. El visor del modo en vivo muestra la última etapa que seleccionaste como salida. Una entrada auxiliar puede aportar un filtro guardado.')]
    if stages := section.get('workflow_diagram'):
        return [('Puertos y recorrido de la señal',_draw_flow(stages),
                 'Las flechas indican el sentido de las conexiones. Seleccioná un bloque para editar sus parámetros y observar el tipo de salida.')]
    if section.get('illustration'):
        from .function_reference import reference_diagram
        caption=section.get('illustration_caption')
        if not caption:
            caption='Azul: parte ordinaria de la señal. Verde: posición y peso del impulso ideal. La flecha indica área, no una altura finita ni una muestra de la rejilla.' if section['illustration']=='dirac' else 'Esquema de la función elemental. Los tallos representan muestras independientes.'
        return [('Representación',reference_diagram(section['illustration']),caption)]
    route=section['route']
    if route and route[1:3]==('fourier',7):
        from .spectral_guide_visuals import irregular_diagram, segment_diagram
        return [segment_diagram(), irregular_diagram()]
    if route and route[1:3]==('estimation','adaptive'):
        from .adaptive_guide_visuals import adaptation_diagram
        return [adaptation_diagram()]
    if route and route[1]=='statistical_experiment':
        from .resampling_guide_visuals import bootstrap_diagram, campaign_diagram
        return [(campaign_diagram if route[2]=='campaign' else bootstrap_diagram)()]
    if route and route[1:3]==('rational_resampling',0):
        from .rate_guide_visuals import clock_diagram
        return [clock_diagram()]
    if route and route[1]=='systems' and route[2] in (0,1,2,8):
        from .filter_guide_visuals import fir_diagram, iir_diagram, rc_diagram, second_order_diagram
        return [{0:fir_diagram,1:iir_diagram,2:rc_diagram,8:second_order_diagram}[route[2]]()]
    if route and route[1:3]==('course_tools','gain'):
        from .filter_guide_visuals import gain_diagram
        return [gain_diagram()]
    if route and route[1]=='state_space' and route[2] in ('frequency','discretize','transfer'):
        from .system_guide_visuals import state_diagram
        return [state_diagram()]
    if route and route[1:3]==('interconnection',0):
        from .system_guide_visuals import interconnection_diagram
        return [interconnection_diagram()]
    if route and route[1:3]==('multirate_cascade',0):
        from .system_guide_visuals import cascade_diagram
        return [cascade_diagram()]
    if route and route[1:3]==('symbolic',4):
        from .system_guide_visuals import ode_diagram
        return [ode_diagram()]
    if route and route[1:3]==('basic','generate'):
        from .signal_analysis_help import definition_diagram
        return [definition_diagram()]
    if route and route[1]=='expression_measures':
        from .signal_analysis_help import measure_diagram
        return [measure_diagram()]
    if route and (route[1:3] in (('basic','convolve'),('basic','circular'),('basic','continuous_convolve')) or route[1] in ('convolution_algebra','correlation_algebra')):
        from .signal_analysis_help import convolution_diagram
        task = route[2] if route[1]=='basic' else route[1]
        return [convolution_diagram(task)]
    if route and route[1:3]==('sampling',3):
        from .reconstruction_studies_help import image
        return [('Núcleos, reloj y aportes',image(),'Los marcadores señalan las muestras compartidas. Azul: retención de orden cero. Verde: interpolación lineal. Ámbar: interpolación sinc del registro finito extendido por cero. El inspector compara en una rejilla común. Para verificar la recuperación entre muestras, compará las curvas con la señal de referencia.')]
    if route and route[1:3]==('basic','measures'):
        from .record_measurements_help import image
        return [('Intervalo, distribución y componentes',image(),'Azul: muestras del registro. El fondo indica las incluidas en la medida. Verde: fracción de energía acumulada. Ámbar: referencia y media. El intervalo central reparte la energía restante entre ambas colas; no es necesariamente el más corto. Los cruces discretos no interpolan índices y los continuos utilizan el modelo lineal guardado.')]
    if route and route[1]=='state_space' and route[2] in ('analysis','simulation'):
        from .state_studies_help import image
        return [('Coordenadas, equilibrio y memoria',image(),'Azul: respuesta total del modelo dx/dt=−x+u, y=x, con x₀=2 y escalón unitario. Verde: respuesta desde estado cero. Ámbar: respuesta con entrada cero y memoria inicial. P cambia la descripción del estado, mientras que el equilibrio exige que permanezca constante. El inspector conserva los datos calculados; ZOH no es Euler.')]
    if route and route[1:3]==('systems',9):
        from .temporal_response_help import image
        return [('Entrada, transitorio e historial',image(),'Azul: datos cargados y cruces de nivel. Ámbar: ceros agregados y memoria anterior. Verde: respuesta calculada. La extensión no reevalúa una fórmula fuera del registro; en continuo respeta la interpolación elegida. La banda observada no demuestra que todos los instantes futuros permanezcan dentro de ella.')]
    if route and route[1]=='window_signal':
        from .window_signal_help import window_grid_diagram, window_signal_image
        return [window_grid_diagram(), ('Longitud e índices de una ventana',window_signal_image(),'Azul: rectangular. Verde: Hann. Ámbar: Hamming. Las tres tienen L=17 muestras sobre n=−8…8. Las muestras no se conectan. La ventana generada es simétrica y finita; no se repite automáticamente fuera de ese intervalo.')]
    if route and route[1:3]==('systems',6):
        from .root_entry_help import root_entry_image
        return [('Cargar una raíz exacta',root_entry_image(),'Azul: parte real e imaginaria. Ámbar: el mismo punto por módulo y ángulo en radianes. Verde: conjugado opcional. Agregar incorpora filas; Calcular actualiza el sistema. El selector de ejes del gráfico no cambia el formato del formulario.')]
    if route and route[1]=='difference_equation':
        from .difference_help import difference_image
        return [('Coeficientes, historial y solución',difference_image(),'Azul: ecuación y comienzo n₀. Ámbar: valores anteriores conocidos. Verde: valores calculados. La primera condición es y[n₀−1], no y[n₀]. La longitud del gráfico no limita la solución algebraica.')]
    if route and route[1:3]==('random','statistics'):
        from .random_guide_visuals import distribution_diagram, inference_diagram
        return [distribution_diagram(), inference_diagram()]
    if route and route[1:3]==('random','generate'):
        from .random_guide_visuals import probability_diagram, trajectory_diagram, noise_diagram
        return [probability_diagram(), trajectory_diagram(), noise_diagram()]
    if route and route[1] in ('random_model','random_correlation'):
        if route[1:3]==('random_model','fit'):
            from .ar_estimation_help import image
            return [('Entrenamiento, reserva y futuro',image(),'Azul: datos para ajustar. Ámbar: datos reservados para validar sin modificar los coeficientes. Verde: futuro no observado. La predicción de un paso usa muestras observadas; el pronóstico recursivo usa sus propias salidas. Los intervalos no incluyen incertidumbre de los parámetros.')]
        from .random_model_help import model_image
        cross=route[1]=='random_correlation';fit=route[2]=='fit'
        caption='Azul: x[n]. Verde: y[n]. Se comparan sólo índices observados en ambos registros. El retardo k indica qué muestra de x se multiplica por y; la correlación cruzada no tiene por qué ser par.' if cross else 'Azul: entrada o registro. Ámbar: modelo o ecuaciones de estimación. Verde: proceso y estadísticas obtenidas. El ejemplo AR(1) aclara el signo de a[1]; no reemplaza tus datos.'
        diagrams=[('Correlación de dos registros' if cross else 'Leer el modelo y sus coeficientes',model_image(cross=cross,fit=fit),caption)]
        if cross:
            from .random_guide_visuals import covariance_diagram
            diagrams.append(covariance_diagram())
        return diagrams
    if route and ((route[1]=='basic' and route[2] in ('shift','reverse','scale','parity')) or route[1]=='time_transform'):
        from .transform_help import transform_help_image
        operation=route[2] if route[1]=='basic' else {0:'affine',1:'shift',2:'reverse',3:'scale',4:'parity'}[route[2]]
        return [('Transformación del eje y los valores',transform_help_image(operation,route[1]=='time_transform'),'Azul: registro de entrada. Verde: salida o parte par. Violeta: parte impar. Las figuras mantienen la misma escala de amplitud y tiempo/índice. Los tallos son muestras discretas; las líneas continuas representan el modelo lineal entre puntos. El informe de tu cálculo indica el intervalo y paso reales.')]
    if route and route[1:3]==('basic','sum'):
        from .windowing_help import windowing_help_image
        return [('Sumar en el mismo índice',windowing_help_image(sum_mode=True),'Azul: primera señal x[n]. Ámbar: segunda señal v[n]. Verde: suma de los valores correspondientes. Las tres figuras usan la misma escala de amplitud. La salida cubre ambos registros y cada entrada vale cero fuera de sus datos. En continuo se aplica la misma suma temporal sobre una rejilla interpolada; los impulsos Dirac se mantienen separados de las muestras.') ]
    if route and route[1:3] in (('signal_product',0),('fir_window',0)):
        from .windowing_help import windowing_help_image
        caption = ('Azul: señal de entrada. Ámbar: ventana alineada por índice. Verde: producto de ambas '
                   'amplitudes. La salida usa el intervalo de la señal azul. La ventana aporta cero en las posiciones '
                   'fuera de su registro.' if route[1]=='signal_product' else
                   'Azul: h[n]. Ámbar: ventana de L=5 desde n=−2. Verde: producto. Un retardo de dos muestras '
                   'lo lleva a n=0…4. El largo L de la ventana se elige independientemente de h[n].')
        return [('Enventanado punto a punto', windowing_help_image(), caption)]
    if route and route[1:3] in (('inverse_dtft',0),('dtft_symbolic',1)):
        from .inverse_dtft_help import inverse_dtft_help_image
        return [('Un período y sus muestras',inverse_dtft_help_image(),'Azul: X(ω) durante un período de 2π, en rad/muestra. Verde: la secuencia resultante en índices enteros, también negativos. En el ejemplo, la banda |ω|≤π/3 produce x[0]=1/3 y x[n]=sin(πn/3)/(πn) para n≠0. El intervalo de salida no recorta la secuencia teórica.')]
    if route and route[1]=='cas':
        from .cas_reference import cas_help_image
        return [('Leer la hoja',cas_help_image(),'Entradas azules, salidas verdes y aclaraciones grises. Cada resultado mantiene su referencia rN.') ]
    if route and route[1]=='system_analysis':
        from .frequency_help import bode_help_image
        from .mathematical_help import z_plane_image
        from .realization_diagram import realization_help_image
        from .frequency_measurements_help import image as measurement_image
        return [('Medidas de la definición',measurement_image(),'Azul: respuesta de H(s)=1/(s+1). Ámbar: nivel buscado o límites de módulo. Verde: frecuencia de cruce y banda elegida. Las búsquedas son numéricas dentro del intervalo; una ventana recortada no demuestra un ancho de banda completo.'),('H(s), H(z) y respuesta en frecuencia',z_plane_image(),'Las mallas recorren el plano s o z. La respuesta en frecuencia recorre el eje imaginario o el círculo unitario y requiere una ROC compatible.'),('Módulo, fase y márgenes',bode_help_image(),'Ejemplo ilustrativo L(s)=2/[s(s+1)(s+2)], con realimentación negativa unitaria. Verde: cruce de ganancia y margen de fase. Ámbar: cruce de fase y margen de ganancia. Las frecuencias están en rad/s y la fase en radianes. Los resultados numéricos de tu sistema se consultan en su informe.'),('Leer una realización',realization_help_image(),'Ejemplo discreto: b=[0.25,0.5,0.25], a=[1,−0.4,0.1]. Verde: dos retardos y sus estados q[1],q[2]. Ámbar: multiplicaciones por −a[k], que alimentan el sumador de entrada. Azul: multiplicaciones por b[k], que forman la salida. Las flechas verticales de cada columna suman hacia arriba; no se conectan muestras temporales en este esquema de bloques.')]
    if route and route[1:3]==('course_tools','phase'):
        from .compensation_plot import compensation_help_image
        from .reconstruction_help import reconstruction_help_image
        return [('Qué no determina el módulo',reconstruction_help_image(),'Azul y ámbar tienen el mismo módulo. Los retardos cambian la fase y el retardo de grupo; no pueden recuperarse sólo desde la amplitud. La reconstrucción fija hipótesis y convenciones explícitas.'),('Diseñar un compensador FIR',compensation_help_image(),'El sistema H se conserva. Se agrega C en cascada para aproximar una ganancia y un retardo en una banda. El ajuste es aproximado: la comparación y sus errores muestran el resultado obtenido. La modalidad de fase mínima y paso todo sigue disponible en el selector Estudio.')]
    if route and route[1:3]==('sampling',5):
        from .precision_help import precision_help_image
        from .arithmetic_help import arithmetic_help_image
        return [('Dónde se redondea al filtrar',arithmetic_help_image(),'El producto, la suma y la memoria tienen conversiones distintas. Los bits extra pertenecen al acumulador. La comparación conserva la misma realización para distinguir almacenamiento y ejecución.'),('Leer una palabra flotante',precision_help_image(),'El signo, el exponente y la fracción forman el valor representado. Un formato almacena sólo ciertos números: al convertir aparece un error. El mismo efecto aplicado a coeficientes puede cambiar la respuesta y los polos de un filtro; la segunda modalidad permite compararlos.')]
    if route and route[1]=='course_tools' and route[2] in ('fir','iir','analog'):
        from .mathematical_help import amplitude_image
        return [('Amplitudes y tolerancias',amplitude_image(),'Cada banda de paso tiene su amplitud y sus límites. El esquema ilustra tolerancias absolutas; el selector permite también fracciones relativas y dB.')]+[(title,bands_image(kind,analog=route[2]=="analog"),' · '.join(f'{i+1}: {label}' for i,label in enumerate(labels))) for kind,(title,labels,_) in KINDS.items()]
    if route and route[1:3]==('transform_lab','z'):
        return illustrated_diagrams(section)+[('Cómo elegir la región de convergencia',roc_image(),'La misma X(z) racional puede representar tres secuencias distintas. Las cruces son polos en z=0.5 y z=2; la zona coloreada es la ROC. Un radio como r=1 selecciona el anillo 0.5<|z|<2. El radio no es un polo ni el borde del anillo.')]
    if route and route[1]=='tool_group':return [('Flujo de trabajo',flow_image(route,section['purpose']),'Las opciones conservan sus entradas. Enviar un resultado copia los datos a la opción elegida.') ]
    if route:return illustrated_diagrams(section)
    return []

def parameter_blocks(section):
    if not section['route']:return []
    _,kind,task,_=section['route'];guide=GUIDES[kind,task]
    # Las fichas específicas tienen precedencia; los detalles adicionales se conservan.
    rows=list(guide['parameters'])
    if kind=='course_tools' and task in ('fir','iir'):rows+=PARAMETERS[kind,task]
    return [('Qué significa cada dato','\n'.join(name+': '+meaning for name,meaning in rows)),('Cómo leer el resultado',guide['reading'])]


def illustrated_diagrams(section):
    """Figuras estáticas con leyendas: no modifican los datos de la herramienta."""
    import math
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainterPath
    route=section['route'];kind=route[1];task=route[2]
    if kind=='rf':
        from .rf_guide_images import diagram
        diagrams = [diagram(task),('Recorrido de esta herramienta',flow_image(route,section['purpose']),
                                  GUIDES[kind,task]['reading'])]
        if task=='link':
            from .rf_link_guide_visuals import device_products_diagram, receiver_noise_diagram
            diagrams.extend((receiver_noise_diagram(),device_products_diagram()))
        if task=='line':
            diagrams.insert(0,diagram('line-planes'))
        if task=='spectral':
            from .z_contour_guide_visuals import contour_diagram
            diagrams.append(contour_diagram())
        return diagrams
    if route[1:3]==('course_tools','band'):
        from .spectral_measurements_help import image
        return [('Bandas, distribución y picos',image(),'Azul: peso integrado, que depende del tipo de entrada. Ámbar: banda seleccionada. Verde: fracción acumulada. X mide energía; una PSD mide potencia; H se interpreta como un área de respuesta, sin confundirla con energía de una señal.')]
    if kind=='dsp_extensions' and task in ('stft','blocks'):
        from .dsp_help import image
        return [('Ventanas y reconstrucción' if task=='stft' else 'Historia, colas y descartes',image(task),'Los colores separan etapas del cálculo. La STFT analiza registros finitos y su inversa necesita cobertura suficiente.' if task=='stft' else 'El inspector conserva los índices originales. OLA suma contribuciones; OLS descarta la parte circular contaminada y conserva la salida nueva.')]
    if route[1:3] in (('course_tools','convert'),('course_tools','mapping')):
        from .conversion_help import conversion_help_image
        return [('Mapeo y corte efectivo',conversion_help_image(),'Ω se expresa en rad/s, T en segundos y ω en rad/muestra. El producto ΩT es un ángulo en radianes. La curva azul corresponde a la sustitución bilineal. La verde muestra una frecuencia principal de la invarianza al impulso: al superar π aparece plegado. La frecuencia efectiva de media potencia se mide sobre la transferencia obtenida y puede diferir de esa referencia.')]
    if route[1:3]==('transform_lab','laplace'):
        from .laplace_help import laplace_help_image
        return [('ROC y soporte temporal',laplace_help_image(),'Las cruces marcan polos en s=−1 y s=2. La zona verde es la ROC bilateral: −1<Re(s)<2. La línea σ=0.5 queda dentro de esa zona. El polo azul queda a su izquierda y genera exp(−t)·u(t); el violeta queda a su derecha y genera exp(2t)·u(−t). Esta señal tiene X(s)=1/(s+1)−1/(s−2). Los bordes de la ROC no se incluyen.')]
    if route and ((route[1]=='basic' and route[2] in ('shift','reverse','scale','parity')) or route[1]=='time_transform'):
        from .transform_help import transform_help_image
        operation=route[2] if route[1]=='basic' else {0:'affine',1:'shift',2:'reverse',3:'scale',4:'parity'}[route[2]]
        return [('Transformación del eje y los valores',transform_help_image(operation,route[1]=='time_transform'),'Azul: registro de entrada. Verde: salida o parte par. Violeta: parte impar. Las figuras mantienen la misma escala de amplitud y tiempo/índice. Los tallos son muestras discretas; las líneas continuas representan el modelo lineal entre puntos. El informe de tu cálculo indica el intervalo y paso reales.')]
    if route and route[1:3]==('basic','sum'):
        from .windowing_help import windowing_help_image
        return [('Sumar en el mismo índice',windowing_help_image(sum_mode=True),'Azul: primera señal x[n]. Ámbar: segunda señal v[n]. Verde: suma de los valores correspondientes. Las tres figuras usan la misma escala de amplitud. La salida cubre ambos registros y cada entrada vale cero fuera de sus datos. En continuo se aplica la misma suma temporal sobre una rejilla interpolada; los impulsos Dirac se mantienen separados de las muestras.') ]
    if route and route[1:3] in (('signal_product',0),('fir_window',0)):
        from .windowing_help import windowing_help_image
        return [('Enventanado punto a punto',windowing_help_image(),'Azul: señal o h[n] cargada. Ámbar: ventana alineada sobre los mismos índices. Verde: producto de los valores de cada índice. En este ejemplo n₀=−2 y N=5; retardar dos muestras lleva el registro resultante a n=0…4. En FIR, L se elige independientemente de h[n]; el ejemplo usa L=5 y n_w=−2. La fórmula se evalúa en ese intervalo; un registro finito vale cero fuera de sus datos.')]
    if route and route[1:3] in (('inverse_dtft',0),('dtft_symbolic',1)):
        from .inverse_dtft_help import inverse_dtft_help_image
        return [('Un período y sus muestras',inverse_dtft_help_image(),'Azul: X(ω) durante un período de 2π, en rad/muestra. Verde: la secuencia resultante en índices enteros, también negativos. En el ejemplo, la banda |ω|≤π/3 produce x[0]=1/3 y x[n]=sin(πn/3)/(πn) para n≠0. El intervalo de salida no recorta la secuencia teórica.')]
    teal=C['green'];blue=C['blue'];amber=C['amber'];ink=C['text']
    image=QImage(960,420,QImage.Format.Format_ARGB32);image.fill(QColor(C['report']));p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    def text(x,y,w,h,value,color=ink,size=14):
        p.setFont(QFont('Segoe UI',size));p.setPen(QColor(color));p.drawText(QRectF(x,y,w,h),Qt.TextFlag.TextWordWrap,value)
    def line(x,y,xx,yy,color=ink,width=2):p.setPen(QPen(QColor(color),width));p.drawLine(QLineF(x,y,xx,yy))
    def curve(points,color):
        path=QPainterPath();path.moveTo(*points[0])
        for point in points[1:]:path.lineTo(*point)
        p.setPen(QPen(QColor(color),3));p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(path)
    spectral=kind in ('fourier','fourier_symbolic','dtft_symbolic') or (kind=='basic' and task in ('dft','idft')) or (kind=='course_tools' and task in ('fft','band','lines'))
    systems=kind in ('systems','system_analysis','state_space','interconnection','frequency_filter','filter_lab') or kind=='course_tools'
    if kind=='sdr_capture':
        title='Del espectro de banda base al eje de RF'
        caption='Ambos ejes muestran los mismos bins. Sumá la frecuencia central efectiva para ubicar el pico en RF. El centro también se registra en SigMF.'
        line(65,190,895,190,C['muted'])
        line(65,294,895,294,C['muted'])
        for x,color,relative,absolute in (
                (110,blue,'−Fs/2','Fc − Fs/2'), (480,teal,'0','Fc'), (850,blue,'+Fs/2','Fc + Fs/2')):
            line(x,177,x,199,color)
            line(x,284,x,303,color)
            text(x-37,199,120,38,relative,color,14)
            text(x-37,309,145,38,absolute,color,14)
        curve([(65,186),(230,183),(585,175),(625,168),(657,104),
               (688,168),(735,179),(895,184)],amber)
        line(657,116,657,284,amber,1)
        text(686,102,222,50,'Pico de la FFT',amber,17)
        text(70,36,830,45,'Banda base · desplazamiento respecto de Fc',blue,18)
        text(70,248,520,41,'Eje de RF · frecuencia absoluta',teal,18)
        text(70,365,820,42,'Fs es la tasa efectiva de muestreo. Fc es la frecuencia central efectiva.',ink,15)
    elif kind=='experimental_generate':
        title='Ocho muestras por período'
        caption='Las marcas azules son las muestras reales del tono. La curva verde indica el coseno que se está muestreando en este ejemplo.'
        text(60,30,820,44,'Tono de 1 kHz · Fs = 8 kHz',blue,18)
        line(83,213,900,213,C['muted'])
        curve([(90+97*i/16,213-90*math.cos(math.tau*i/128)) for i in range(129)],teal)
        for k in range(9):
            x=90+97*k
            level=213-90*math.cos(math.tau*k/8)
            line(x,213,x,level,blue,3)
            p.setPen(QColor(blue))
            p.setBrush(QColor(blue))
            p.drawEllipse(QRectF(x-4,level-4,8,8))
            text(x-9,324,56,35,str(k),blue,14)
        text(60,371,820,39,'Índice relativo a n₀ · cada salto representa 125 μs',ink,15)
    elif kind=='signal_editor':
        title='Índices y reloj al concatenar'
        caption='Azul corresponde al primer registro y verde al segundo. Para concatenar en continuidad, los índices y tiempos de ambos deben avanzar con el mismo paso.'
        text(85,45,790,45,'Fs = 4 Hz · separación entre muestras: 0,25 s',blue,18)
        line(125,235,850,235,C['muted'])
        for index,time,x,value,color in ((-2,'1,00 s',200,65,blue),(-1,'1,25 s',390,110,blue),
                                        (0,'1,50 s',580,47,teal),(1,'1,75 s',770,88,teal)):
            line(x,235,x,235-value,color,4)
            p.setPen(QColor(color));p.setBrush(QColor(color))
            p.drawEllipse(QRectF(x-5,230-value,10,10))
            text(x-32,258,110,35,f'n = {index}',color,16)
            text(x-37,302,140,35,time,ink,16)
        line(485,125,485,234,amber,2)
        text(504,141,345,40,'Unión entre los registros',amber,14)
        text(128,363,728,37,'El segundo tramo comienza en el índice y tiempo siguientes.',ink,15)
    elif kind=='experimental_wavelet':
        title='Frecuencia local y efecto de los bordes'
        caption='Verde muestra la frecuencia local de un chirp. En ámbar, la wavelet se extiende fuera del registro y sus coeficientes dependen de la extensión por ceros.'
        line(120,328,850,328,C['muted'])
        line(120,328,120,75,C['muted'])
        for y,left,right in ((113,160,809),(165,190,779),(218,230,739),(271,288,681),(315,352,617)):
            line(123,y,left,y,amber,7)
            line(right,y,847,y,amber,7)
            line(left,y,right,y,C['muted'],1)
        curve([(x,307-210*((x-295)/460)**1.3) for x in range(295,756,4)],teal)
        text(120,25,620,40,'Frecuencia equivalente',blue,17)
        text(391,105,240,42,'Frecuencia instantánea',teal,15)
        text(120,350,630,40,'Ámbar · zonas afectadas por el borde',amber,16)
        text(753,348,130,40,'Tiempo',blue,16)
    elif kind=='instrument_scope':
        title='De códigos binarios a amplitud y tiempo'
        caption='Azul muestra los códigos enteros transferidos. Verde muestra tres muestras de la traza virtual en segundos y voltios.'
        text(50,26,850,40,'Códigos transmitidos',blue,18)
        for k,code in enumerate(('0','100','−100')):
            x=100+260*k
            p.setPen(QPen(QColor(blue),2))
            p.setBrush(QColor(C['panel']))
            p.drawRoundedRect(QRectF(x,81,180,54),7,7)
            text(x+21,92,145,36,code,blue,17)
        text(50,155,860,47,'YMULT = 0,0025 V por código · YZERO = 0,125 V',amber,17)
        line(78,325,878,325,C['muted'])
        for k,(time,level,value) in enumerate((('−1,25 ms',298,'0,125 V'),('−1 ms',252,'0,375 V'),('−0,75 ms',359,'−0,125 V'))):
            x=160+260*k
            line(x,325,x,level,teal,3)
            p.setPen(QColor(teal))
            p.setBrush(QColor(teal))
            p.drawEllipse(QRectF(x-4,level-4,8,8))
            text(x+10,level-24,162,36,value,teal,14)
            text(x-43,372,162,38,time,ink,13)
        text(50,211,830,41,'Traza escalada · XINCR = 250 μs',teal,18)
    elif kind=='transform_lab':
        z=task=='z';title='De una expresión a su transformada, y de vuelta';caption='La expresión y las condiciones forman el resultado. En Z, otra región de convergencia puede dar otra señal; Laplace se interpreta aquí de forma unilateral/causal.'
        for x,label,color in [(40,'x[n] y soporte' if z else 'x(t), t ≥ 0',teal),(535,'X(z) y ROC' if z else 'X(s) y condiciones',blue)]:
            p.setPen(QPen(QColor(color),2));p.setBrush(QColor(C['panel']));p.drawRoundedRect(QRectF(x,65,380,115),8,8);text(x+20,95,340,65,label,color,24)
        line(420,100,535,100,amber);line(535,150,420,150,amber);text(430,65,100,40,'Directa',amber,12);text(430,155,100,40,'Inversa',amber,12)
        text(45,230,860,65,'X(z) = Σ x[n] z^(−n)' if z else 'X(s) = ∫₀∞ x(t) exp(−st) dt',ink,22)
        text(45,310,860,90,'La ROC se expresa mediante |z|, no mediante z real. El intervalo de muestras sólo controla la visualización.' if z else 'La inversa causal usa x(t)=0 para t<0. Una expresión sin resolver se informa, no se sustituye por un resultado supuesto.',ink,16)
    elif kind=='course_tools' and task=='convert':
        title='Dos formas de convertir una respuesta analógica';caption='Verde: respuesta analógica Ha. Azul: respuesta digital Hd. Naranja: dato que controla la conversión. Una respuesta ideal no implica una realización FIR/IIR finita.'
        text(40,15,400,45,'Bilineal: cambia el eje de frecuencia',teal,17)
        text(40,75,390,80,'Ha(jΩ) → Hd(exp(jω))',blue,21)
        text(40,165,390,65,'Ω = (2/T) tan(ω/2)',amber,22)
        text(40,255,390,105,'T: segundos entre muestras. Los cortes se mueven; no se suman réplicas.',ink,16)
        line(475,25,475,385,C['muted'])
        text(505,15,410,45,'Invarianza: suma réplicas',teal,17)
        line(520,160,910,160,C['muted'])
        for center,color in [(575,blue),(715,teal),(855,blue)]:
            curve([(center-50,160),(center-50,90),(center+50,90),(center+50,160)],color)
        text(505,185,410,55,'Separación: 2π/T rad/s',amber,19)
        text(505,255,410,105,'Ωmáx declara el soporte: fuera, Ha=0. Si las réplicas se superponen aparece aliasing.',ink,16)
    elif kind=='course_tools' and task=='bandpass_sampling':
        title='Banda de la señal y frecuencia de muestreo';caption='Esquema de soporte espectral de una señal real. Verde: banda positiva; azul: su reflejo negativo. Ωs separa las réplicas generadas al muestrear; no es el ancho B.'
        line(65,230,900,230,C['muted']);line(480,80,480,250,C['muted'])
        for left,right,color in [(180,320,blue),(640,780,teal)]:
            p.setPen(QPen(QColor(color),2));p.setBrush(QColor(color));p.drawRect(QRectF(left,130,right-left,100))
        text(120,250,270,55,'−ΩH            −ΩL',blue);text(600,250,300,55,'ΩL                ΩH',teal)
        text(465,255,50,40,'0');text(800,250,130,45,'Ω (rad/s)')
        line(640,100,780,100,amber,3);text(590,35,330,55,'B = ΩH − ΩL',amber)
        text(70,325,820,70,'Ωs = 2π Fs. Las tasas admisibles evitan que las bandas repetidas se superpongan.',ink,16)
    elif kind=='systems' and task==6:
        title='Cómo leer el plano de polos y ceros';caption='Ejemplo digital: círculos = ceros, cruces = polos. Para estabilidad causal, todos los polos deben quedar dentro del círculo unidad.'
        line(65,215,510,215,C['muted']);line(285,50,285,370,C['muted']);p.setPen(QPen(QColor(C['muted']),2));p.setBrush(Qt.BrushStyle.NoBrush);p.drawEllipse(QPointF(285,215),140,140)
        for y in (155,275):line(350,y-7,364,y+7,amber,3);line(350,y+7,364,y-7,amber,3)
        p.setPen(QPen(QColor(teal),3));p.drawEllipse(QPointF(145,215),8,8)
        text(560,65,370,60,'○ Cero: anula H(z)',teal);text(560,145,370,70,'× Polo: determina modos de la respuesta',amber);text(560,245,370,90,'Círculo: |z| = 1\nEjes: parte real e imaginaria',blue)
    elif spectral:
        title='Eje de frecuencia y amplitud';caption='Esquema ilustrativo, no resultado calculado. Una curva representa una evaluación sobre frecuencias; los tallos indican muestras discretas del espectro.'
        line(60,305,900,305,C['muted']);line(70,75,70,315,C['muted'])
        pts=[(80+i*3,295-165*math.exp(-((i-80)/25)**2)-100*math.exp(-((i-180)/18)**2)) for i in range(265)];curve(pts,teal)
        for i in range(0,265,12):
            x,y=pts[i];line(x,305,x,y,blue);p.setBrush(QColor(blue));p.drawEllipse(QPointF(x,y),4,4)
        text(110,20,410,45,'Verde: curva del espectro',teal);text(535,20,390,45,'Azul: valores discretos',blue);text(100,330,780,65,'Horizontal: frecuencia angular ω. Vertical: módulo |X|; en densidad de energía se representa |X|².',ink)
    elif systems:
        title='Del sistema a su respuesta';caption='La transferencia describe el sistema. Su respuesta en frecuencia y su respuesta temporal son vistas distintas del mismo modelo.'
        for x,label,color in [(40,'Entrada\nx(t) o x[n]',blue),(350,'Sistema\nH(s) o H(z)',teal),(660,'Salida\ny(t) o y[n]',amber)]:
            p.setPen(QPen(QColor(color),2));p.setBrush(QColor(C['panel']));p.drawRoundedRect(QRectF(x,95,255,130),10,10);text(x+20,118,215,90,label,color,18)
        line(295,160,350,160);line(605,160,660,160)
        text(55,265,850,100,'Coeficientes o parámetros → modelo del sistema → gráfico e informe. Para filtrar o simular una respuesta necesitás además definir la entrada.',ink,16)
    else:
        title='Qué representa cada muestra';caption='Ejemplo de lectura del eje, no resultado calculado. Los tallos no unen muestras vecinas: cada punto representa un valor en su propio índice o instante.'
        line(65,225,900,225,C['muted']);line(75,60,75,340,C['muted'])
        curve([(90+i*3,225-100*math.sin(i/23)) for i in range(265)],C['muted'])
        for i in range(17):
            x=90+48*i;y=225-100*math.sin((x-90)/69);line(x,225,x,y,teal);p.setBrush(QColor(teal));p.setPen(QColor(teal));p.drawEllipse(QPointF(x,y),5,5)
        text(90,15,700,45,'Verde: amplitud de cada muestra',teal);text(130,350,760,55,'Horizontal: índice n o tiempo t. Vertical: valor de la señal.',ink)
        if kind in ('sampling','rational_resampling'):
            line(378,90,426,90,amber,3);text(450,65,430,75,'Separación temporal: T = 1/Fs',amber)
        else:text(90,280,790,55,'Origen + (cantidad − 1) × paso = último punto',amber)
    p.end()
    result=[(title,image,caption)]
    # Cada página conserva su esquema específico de entrada, operación y salida.
    result.append(('Recorrido de esta herramienta',flow_image(route,section['purpose']),GUIDES[kind,task]['reading']))
    return result


def roc_image():
    """Three valid annuli for two real poles; boundaries are excluded."""
    from PySide6.QtCore import QPointF
    image=QImage(960,420,QImage.Format.Format_ARGB32);image.fill(QColor(C['report']))
    p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    for i,(title,condition,color) in enumerate([('Exterior','|z| > 2',C['green']),('Interior','|z| < 0.5',C['blue']),('Anillo','0.5 < |z| < 2',C['amber'])]):
        left=i*320;center=QPointF(left+155,165)
        p.setFont(QFont('Segoe UI',15));p.setPen(QColor(color));p.drawText(QRectF(left+15,8,280,35),Qt.AlignmentFlag.AlignCenter,title)
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(color).darker(230))
        if i==0:p.drawRect(QRectF(left+20,45,270,245))
        else:p.drawEllipse(center,23 if i==1 else 92,23 if i==1 else 92)
        if i!=1:
            p.setBrush(QColor(C['report']));p.drawEllipse(center,92 if i==0 else 23,92 if i==0 else 23)
        p.setPen(QPen(QColor(C['muted']),1));p.drawLine(QLineF(left+20,165,left+290,165));p.drawLine(QLineF(left+155,45,left+155,290))
        p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor(C['muted']),1,Qt.PenStyle.DashLine))
        for r in (23,92):p.drawEllipse(center,r,r)
        p.setPen(QPen(QColor(C['text']),2))
        for x in (left+178,left+247):
            p.drawLine(QLineF(x-5,160,x+5,170));p.drawLine(QLineF(x-5,170,x+5,160))
        p.setPen(QColor(C['text']));p.setFont(QFont('Segoe UI',11))
        for x,label in [(left+168,'0.5'),(left+238,'2')]:p.drawText(QRectF(x,178,35,25),label)
        if i==2:
            p.setPen(QPen(QColor(color),2,Qt.PenStyle.DotLine));p.drawEllipse(center,46,46)
            p.setFont(QFont('Segoe UI',11));p.drawText(QRectF(left+205,88,70,30),'r = 1')
        p.setPen(QColor(color));p.setFont(QFont('Segoe UI',17));p.drawText(QRectF(left+15,310,280,42),Qt.AlignmentFlag.AlignCenter,condition)
        p.setPen(QColor(C['text']));p.setFont(QFont('Segoe UI',12));p.drawText(QRectF(left+18,360,275,50),Qt.AlignmentFlag.AlignCenter|Qt.TextFlag.TextWordWrap,['Términos derechos','Términos izquierdos','Combinación bilateral'][i])
    p.end();return image


def diagrams_for(section):
    from .desktop_help import ARTICLE_ID,workspace_image
    if section.get('article_id')==ARTICLE_ID:return [('Ubicación de los controles',workspace_image(),'Verde: definición de entrada. Azul: resultado. La barra mantiene el mismo orden de acciones; su disponibilidad depende del resultado calculado.')]
    diagrams=_diagrams_for(section);route=section.get('route')
    if route:
        from .calculation_help_images import transform_diagram,loop_diagram,methods_diagram,sampling_diagram
        kind,task=route[1:3]
        if kind=='experimental_generate':
            from .generator_guide_visuals import chirp_laws, gate_width, mls_states
            diagrams.extend((chirp_laws(), gate_width(), mls_states()))
        elif kind=='converter':
            from .converter_guide_visuals import conversion_diagram, converter_spectral_diagram, noise_shaping_diagram
            diagrams = [conversion_diagram(), converter_spectral_diagram(), noise_shaping_diagram()]
        elif kind=='transform_numeric':
            diagrams=[transform_diagram(task)]
        elif (kind,task)==('fourier',6):
            from .calculation_help_images import energy_band_diagram
            diagrams=[energy_band_diagram()]
        elif kind=='correlation':
            from .calculation_help_images import correlation_lag_diagram
            diagrams=[correlation_lag_diagram(continuous=task==1)]
        elif kind == 'sampling' and task in (0, 1, 2, 4):
            diagrams.append(sampling_diagram(task))
        elif (kind,task)==('system_analysis',0):
            from .calculation_help_images import system_boundaries_diagram
            diagrams.extend((system_boundaries_diagram(),loop_diagram()))
        elif kind=='numerical_ode':
            from .ode_guide_visuals import event_diagram
            diagrams=[methods_diagram(kind,task), event_diagram()]
        elif kind=='numerical_field':
            from .field_guide_visuals import boundary_diagram
            diagrams=[methods_diagram(kind,task), boundary_diagram()]
        elif kind=='numerical_methods':
            from .calculus_guide_visuals import derivative_diagram, quadrature_diagram, residual_diagram
            diagrams=[residual_diagram()] if task=='roots' else [derivative_diagram(),quadrature_diagram()]
        elif kind=='numerical_optimization':
            from .calculation_help_images import optimization_diagram
            diagrams=[optimization_diagram()]
        elif kind.startswith('numerical_'):
            diagrams=[methods_diagram(kind,task)]
        from .tool_catalog import locate
        entry=locate(route)
        if entry and entry['title']=='Diseñar filtro' and route[1:3]!=('systems',6):
            from .filter_design_help import filter_design_image
            diagrams.append(('Elegir cómo diseñar',filter_design_image(),'Para partir de límites de una especificación, elegí Bandas y tolerancias. Para aplicar una ventana a h[n], elegí Respuesta FIR. Analizar un sistema permite estudiar un filtro que ya tenés.'))
        if entry and entry['title']=='Transformada de Fourier':
            from .fourier_choice_help import fourier_choice_image
            diagrams.append(('Elegir transformada y dirección',fourier_choice_image(),'La directa transforma una señal en un espectro. La inversa parte del espectro. FFT calcula los N coeficientes de la DFT. La DTFT recorre un período de 2π rad/muestra y Fourier continua usa rad/s.'))
        if route[1:3] in (('basic','dft'),('course_tools','fft')):
            from .fourier_choice_help import dft_length_image
            windows = route[1:3] == ('course_tools','fft')
            caption = ('El ejemplo toma cuatro muestras de un registro de seis y les aplica una Hann simétrica. '
                       'La DFT de ocho puntos usa cuatro ceros adicionales. Con reloj Fs, cada bin está a Fs/N del siguiente.'
                       if windows else
                       'El ejemplo empieza en n=0 con seis muestras. Con N=4 se usan las primeras cuatro. '
                       'Con N=8 se conservan las seis y se agregan dos ceros. La separación es 2π/N rad/muestra.')
            diagrams.insert(0, ('Muestras de entrada y puntos de la DFT', dft_length_image(windows=windows), caption))
        if route[1:3] == ('basic', 'dft'):
            from .fourier_choice_help import dft_grid_image
            diagrams.append(('La misma DTFT sobre dos rejillas', dft_grid_image(),
                             'Verde: módulo de la DTFT de [1, 1, 1, 1] desde n=0. Azul: los cuatro bins de N=4. '
                             'Ámbar: los doce bins adicionales de N=16. El máximo permanece en 4 y los primeros ceros '
                             'del lóbulo permanecen en ±π/2 rad/muestra.'))
        if route[1:3] == ('basic', 'idft'):
            from .fourier_choice_help import idft_cancellation_image
            diagrams.append(('Sumar los fasores de la inversa', idft_cancellation_image(),
                             'Cada trazo azul es un término X[k]·exp(j·2πkm/N) antes de dividir por N=4. '
                             'En m=0 los cuatro términos coinciden en +1. En m=1 sus extremos están en '
                             '+1, +j, −1 y −j. El promedio es cero. Los ejes representan las partes real e imaginaria.'))
        if route[1:3] == ('dtft_symbolic', 0):
            from .fourier_choice_help import dtft_lines_image
            diagrams.append(('Tono bilateral y sus líneas', dtft_lines_image(),
                             'Verde: las líneas de peso π en ±π/4 rad/muestra. Azul: las mismas líneas desplazadas '
                             '±2π. Las flechas representan pesos de Dirac. Un tono de duración finita usaría una curva '
                             'espectral en lugar de estas líneas.'))
        if kind == 'sdr_capture':
            diagrams.append(('Del puerto RF a la FFT y al archivo', _sdr_receive_chain(),
                             'El oscilador Fc determina el centro de sintonía. La tasa Fs del par I/Q determina '
                             'el ancho de la vista de banda base. La FFT consume ventanas de muestras para el gráfico. '
                             'La ruta de grabación conserva las muestras originales y sus metadatos de reloj.'))
        if kind == 'fourier_symbolic':
            from .fourier_choice_help import gaussian_fourier_image
            diagrams.append(('El par gaussiano en tiempo y frecuencia', gaussian_fourier_image(),
                             'Azul: exp(−t²), con máximo 1 en t=0. Verde: √π·exp(−ω²/4), con máximo √π en ω=0. '
                             'Cada panel usa sus propias unidades y su propia escala vertical. Las curvas muestran '
                             'el par exacto de la convención angular.'))
    return diagrams
