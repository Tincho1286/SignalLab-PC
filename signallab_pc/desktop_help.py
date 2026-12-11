"""A short, illustrated introduction to the common scientific workspace."""
ARTICLE_ID='reference:Interfaz de trabajo'
FIGURES_ID='reference:Gráficos y cursores'
LIMITS_ID='reference:Valores por continuidad'
LIMITS_HEADING='Indeterminaciones y valores por continuidad'


def sections():
    from .workflow_examples import HELP_ARTICLE, sections as studies
    return [
        dict(title='Interfaz de trabajo',article_id=ARTICLE_ID,route=None,category_label='Primeros pasos',blocks=[
            ('Encontrá la herramienta','Elegí un área en la barra lateral y filtrá su catálogo. Ctrl+K abre Acceso rápido desde cualquier página. Podés buscar una variante, como DTFT inversa algebraica, volver a un documento abierto o ingresar el nombre de un resultado de la sesión.'),
            ('Guardá tus variantes frecuentes','La estrella junto al título agrega la variante actual a Favoritos. En Inicio y en Acceso rápido podés volver a abrirla con un clic. Las entradas se guardan por separado en la sesión.'),
            ('Elegí qué calcular','Los controles debajo del título muestran las decisiones de cada herramienta, como Dominio, Operación, Dirección o Método. Las opciones siguientes se ajustan a esa elección. Alt+V abre el primer control disponible. Cada cálculo conserva sus parámetros. Si una vista ya tiene datos propios, Usar entrada anterior permite traer datos compatibles. Para calcular, presioná Ctrl+Enter.'),
            ('Ajustes automáticos','Podés calcular con las opciones avanzadas plegadas. Si un campo dice Automático, dejalo vacío para usar el valor sugerido. Posá el mouse sobre él para ver cómo se elige. Escribí un valor para usarlo en ese cálculo y borrá el contenido para volver al modo automático.'),
            ('Escribí una fórmula','Funciones muestra plantillas para la variable del campo. Por ejemplo, en una secuencia podés insertar Step(n). Sintaxis y argumentos abre la referencia para completar la fórmula. Para una función por tramos, Vista matemática muestra la definición que se va a usar.'),
            ('Leé el último resultado','El informe reúne las fórmulas o valores obtenidos y las condiciones de ese cálculo. Si editás la entrada, el aviso Datos modificados indica que la salida todavía corresponde a la entrada anterior. Recalculá para actualizarla.'),
            ('Precisión de la lectura','Las tablas y las fórmulas numéricas pueden mostrar menos cifras que las almacenadas. Para continuar un cálculo, reutilizá el resultado o exportá sus datos. En una función por tramos se usa la primera condición que se cumple.'),
            ('Reutilizá o guardá','Junto al resultado están Abrir gráfico, Usar… en, Enviar a CAS y Exportar. En Resultados, Abrir herramienta vuelve a la operación. Recorrido muestra los datos de origen y los resultados que los usaron.'),
            ('Ajustá el espacio de lectura','En una ventana angosta, elegí Datos de entrada o Resultado. Los botones de las vistas se acomodan en varias filas cuando hace falta espacio. Alt+1 abre los datos, Alt+2 lleva al resultado y Ctrl+Mayús+R lo amplía.'),
            ('Consultá la ayuda','F1 abre la guía de la herramienta. En este artículo lleva a sus apartados y Volver al cálculo recupera la herramienta con los datos que ya cargaste.'),
        ],related=[(FIGURES_ID,'Gráficos y cursores'),(HELP_ARTICLE,'Flujos de proyecto')]),
        dict(title='Flujos de proyecto',article_id=HELP_ARTICLE,route=None,reference=True,blocks=[
            ('Cuándo usar un flujo','Combiná fuentes, operaciones y salidas en un diagrama. En un flujo finito, cada entrada se resuelve con un registro y el informe vincula las salidas con sus datos de origen. En un flujo en vivo, los bloques procesan muestras mientras la fuente sigue activa.'),
            ('Cómo empezar','Abrí Flujos en la barra lateral o Constructor de flujos desde Inicio. Agregá los bloques del catálogo y conectá sus puertos con el mouse. También podés abrir una definición JSON o empezar desde Ejemplos.'),
            ('Editar y volver al escritorio','Seleccioná una entrada o etapa en el diagrama. Podés quitarla desde la barra superior o desde Propiedades. Al quitarla, los puertos que dependían de ella quedan sin conectar. Minimizar y Volver al escritorio conservan el borrador durante la sesión. Abrí Flujos de nuevo para retomarlo.'),
            ('Cargar un resultado en un puerto','En el inspector del bloque, abrí el selector de la entrada que quieras alimentar. También podés hacer clic derecho en el puerto. Elegí Cargar resultado del proyecto y buscá por nombre u operación. El selector muestra los tipos admitidos por ese puerto. Al confirmar, el resultado se verifica contra las demás entradas conectadas.'),
            ('Continuar desde una herramienta','Después de calcular, abrí Usar… en → Flujos. El menú muestra bloques y puertos compatibles con el resultado guardado. Por ejemplo, desde una DFT podés crear una DFT inversa y desde una red RF podés agregarla a una cascada. También podés llevar el resultado como entrada para conectarlo manualmente.'),
            ('Fuente en vivo','Agregá un SDR RX o una reproducción y configurá la fuente en Propiedades. Para simular una recepción sin equipo, elegí SDR virtual · ruido I/Q. Para ensayar con una forma de onda elegida, agregá Generar señal en vivo desde Fuentes y visores.\n\nArrastrá desde el puerto de salida hasta la entrada de la primera operación. Fs acompaña a las muestras en el diagrama y cambia si una etapa diezma o interpola.'),
            ('Ver las salidas en vivo','Agregá un Visor temporal, un Visor de espectro o un Visor de constelación I/Q. Conectá cada visor en la etapa que quieras observar. Se pueden conectar varios a distintas ramas. Después pulsá Iniciar flujo en vivo y elegí el visor en la ventana que se abre. Detener flujo termina la recepción.'),
            ('Aplicar un filtro del proyecto','Desde Usar filtro en…, elegí Aplicar en Flujos. El constructor agrega el bloque de filtrado y le asigna el H(z) que diseñaste. Si seleccionaste una salida temporal de la cadena, la conecta al nuevo bloque. También podés preparar un FIR en el diagrama o un RC seguido por Discretizar por bilineal.'),
            ('Partir de H(ω)','En Filtros ideales y por tramos, calculá la respuesta discreta y elegí Diseñar FIR por ventana. Indicá longitud, ventana y retardo. El resultado FIR aproxima el ideal y se puede usar en Flujos. Para usar un registro temporal con Fs como fuente continua, elegí Flujos → Reproducir en vivo.'),
            ('Procesamiento continuo','Filtrado, DDC/DUC, selección de intervalo, punto fijo y trayectorias de un modelo de estados de una entrada conservan su estado entre bloques. Una discontinuidad reinicia ese estado. El ajuste de amplitud, la suma y el producto también se pueden usar en vivo. Las operaciones de dos ramas procesan los índices que reciben de ambas.'),
            ('Análisis por ventanas','DFT, PSD, STFT y las medidas pueden observar la señal durante la recepción. La DFT usa ventanas de N muestras y admite la IDFT inmediatamente después. La normalización, la reconstrucción STFT y wavelets trabajan sobre ventanas completas de 4096 muestras por defecto. Los estudios de un registro entero se ejecutan en modo finito.'),
            ('Ejemplo reproducible','En Ejemplos elegí En vivo · comparar el espectro antes y después de un filtro. La fuente emite un tono I/Q de +6 kHz. El visor de entrada permite ver el pico. El de salida muestra cómo lo atenúa el FIR y el visor temporal deja observar las muestras filtradas.'),
            ('Cómo validar','Marcá las salidas principales y pulsá Validar para revisar conexiones, tipos de datos y estimación de memoria. Ejecutar flujo comprueba los datos usados por cada motor. Guardar JSON conserva la definición para usarla en otro proyecto, en Python o en la terminal.'),
            ('Cómo comparar resultados','Comparar informa la diferencia, el RMS y el error máximo para registros compatibles. Alinear por índice compara posiciones discretas. Alinear por reloj físico usa las coordenadas en segundos cuando están registradas. En sistemas, el intervalo angular y la cantidad de puntos fijan dónde se evalúa H.'),
            ('Dónde queda la salida','Resultados del constructor muestra las salidas principales, los bloques intermedios y las entradas de la última ejecución completa. En el inspector de un bloque podés abrir su última salida calculada. Guardá la sesión completa para conservar los vínculos. Editar flujo reabre el diagrama, sus asignaciones y los resultados de esa ejecución.'),
            ('Si hay un problema','Un borde ámbar indica un bloque con un aviso. Ir al bloque con el aviso lo selecciona. F1 abre la explicación del bloque seleccionado. Si cancelás antes de confirmar el flujo, el catálogo conserva el estado anterior.'),
        ],related=[('workflow-block:stream_generate','Generar una señal en vivo'),('workflow-block:scope_frequency','Ver el espectro en vivo'),
                   ('workflow-block:exp_filter','Filtrar muestras en Flujos'),('workflow-block:dft','DFT en el diagrama'),
                   *( (item['article_id'],item['title']) for item in studies())]),
        dict(title='Gráficos y cursores',article_id=FIGURES_ID,route=None,category_label='Primeros pasos',blocks=[
            ('Elegí la figura','Abrir gráfico muestra la figura en una ventana independiente. La flecha del botón ofrece las figuras disponibles y, cuando el gráfico se obtiene de una fórmula, permite ajustar el intervalo. Solo figura o F11 alterna entre la vista amplia y los controles.'),
            ('Leé el eje antes de comparar','Los tallos representan muestras independientes. En una DFT, k identifica un coeficiente. En una DTFT, ω recorre un eje continuo en rad/muestra. Un panel de fase principal puede presentar saltos de 2π.'),
            ('Medí con dos cursores','Mové el puntero para leer una traza. Un clic fija A y el siguiente fija B. La tabla muestra sus diferencias en los paneles con ejes compatibles. Podés arrastrar un cursor fijo o liberarlos con Esc. En el editor de polos y ceros usá los botones A/B para conservar el clic de diseño.'),
            ('Elegí una curva superpuesta','Curva · Automática usa el punto más cercano al puntero. Si elegís una curva, la guía se ajusta a sus puntos. Por ejemplo, al elegir DFT recorre sus bins. La tabla conserva la coordenada de cada curva cuando sus puntos caen en frecuencias distintas.'),
            ('Inspeccioná una curva','Curvas y medidas permite consultar la definición guardada y buscar extremos entre los puntos calculados. Elegí la vista, toda la curva o el tramo entre A y B. Seleccioná una fila para marcarla. Los extremos entre puntos requerirían un análisis adicional.'),
            ('Ajustá la escala','En Escala vertical, activá Detalle vertical para ver variaciones pequeñas. Su umbral visual es 10⁻¹⁰ de la escala de referencia, con un mínimo de 1 para esa referencia. Ajustar rango permite elegir límites manuales o volver al rango completo de dB para ver los nulos representables.'),
        ]),
        dict(title='Valores por continuidad',article_id=LIMITS_ID,route=None,category_label='Primeros pasos',blocks=[
            ('Cuándo se completa un valor','En sin(n)/n, sustituir n=0 da 0/0. SignalLab usa 1 en ese punto porque los límites por ambos lados coinciden y son finitos. El informe registra el punto y el valor usado.'),
            ('Cómo indicar otro valor','Para una secuencia, esta extensión es una convención al ingresar la fórmula. Si querés otro valor en n=0, definilo en Por tramos. Los valores que ya están definidos se conservan, incluido sinc(0)=1.'),
            ('Cuándo queda indefinido','Un polo, un límite infinito o dos límites laterales distintos impiden completar el punto por continuidad. Consultá las condiciones del resultado antes de reutilizar la expresión.'),
        ]),
    ]


def workspace_image():
    from PySide6.QtCore import Qt,QRectF
    from PySide6.QtGui import QImage,QPainter,QColor,QPen,QFont
    from .theme_tokens import COLORS as C

    image=QImage(960,480,QImage.Format.Format_ARGB32_Premultiplied);image.fill(QColor(C['report']));p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    def text(x,y,w,h,value,role='text',size=12):
        p.setPen(QColor(C[role]));p.setFont(QFont('Segoe UI',size));p.drawText(QRectF(x,y,w,h),Qt.AlignmentFlag.AlignCenter|Qt.TextFlag.TextWordWrap,value)
    def box(x,y,w,h,role='border',fill='panel'):
        p.setPen(QPen(QColor(C[role]),1.5));p.setBrush(QColor(C[fill]));p.drawRoundedRect(QRectF(x,y,w,h),12,12)
    text(20,6,920,42,'Una disposición común para las herramientas',size=17)
    box(24,62,912,55);text(40,69,480,40,'Herramienta activa','muted');box(650,72,158,35,'purple','selected');text(650,72,158,35,'Calcular','purple');text(818,72,103,35,'Ayuda · F1','green')
    box(24,134,98,245,'border','chrome');text(29,149,88,46,'Inicio',size=11);text(29,213,88,92,'Áreas\nde trabajo','muted',10)
    box(136,134,260,245,'green');text(144,145,244,40,'Datos de entrada','green',14);text(144,198,244,150,'Variantes del cálculo\n\nDefinición\n\nEje, unidades y parámetros')
    box(410,134,526,245,'blue');text(420,145,506,40,'Resultado','blue',15)
    for x,width,label,role in [(425,117,'Abrir gráfico','purple'),(551,115,'Usar… en','green'),(675,117,'Enviar a CAS','blue'),(801,120,'Exportar…','amber')]:
        box(x,199,width,44,role,'input');text(x,202,width,38,label,role,10)
    text(425,258,496,100,'Informe · tablas · vistas del resultado\n\nEl aviso de actualización acompaña al informe.','muted')
    text(24,397,258,55,'En ventanas angostas','muted');box(307,405,293,40,'green','selected');text(307,405,293,40,'Datos de entrada · Alt+1','green');box(614,405,293,40,'blue');text(614,405,293,40,'Resultado · Alt+2','blue')
    p.end();return image
