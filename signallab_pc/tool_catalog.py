"""User-facing locations: actions are indexed once, independently of their containers."""
import re
import unicodedata
from .workspaces import ROUTES
AREAS=[
 ('signals','Señales','Crear, editar, transformar y medir señales.','signal'),
 ('systems','Sistemas LTI','Transferencia, respuestas, diagramas, polos y ceros.','blocks'),
 ('filters','Diseño de filtros','Diseñar, ajustar y convertir filtros.','design'),
 ('spectra','Fourier y espectros','Transformadas, series, densidades y espectrogramas.','spectrum'),
 ('sampling','Muestreo y A/D','Muestrear, reconstruir, cambiar tasa y cuantizar.','sampling'),
 ('transforms','Transformadas y ecuaciones','Laplace, Z y ecuaciones con solución algebraica.','zplane'),
 ('numerical','Métodos numéricos','Matrices, derivadas, integrales, raíces, EDO, EDP, interpolación y optimización.','laplace'),
 ('random','Señales aleatorias','Estadística, correlación y modelos AR/MA/ARMA.','random'),
 ('communications','Comunicaciones digitales','Modulación, pulsos, ruido, recepción y métricas.','constellation'),
 ('rf','RF y microondas','Redes multipuerto, adaptación, líneas y enlaces.','rf'),
 ('experimental','Ingeniería experimental','Generar señales de prueba, recibir por SDR y capturar trazas de instrumentos.','sdr'),
]
ENTRIES=[]
def add(area,section,key,title,summary,tags=''):
    ENTRIES.append(dict(area=area,section=section,key=key,route=ROUTES[key],title=title,summary=summary,tags=tags))
add('signals','Crear y editar',('basic','generate'),'Crear una señal','Fórmula, muestras o archivo; gráfico y tabla.','generar graficar impulso escalon seno coseno tramos matlab')
add('signals','Crear y editar',('window_signal',0),'Generar ventanas','Ventanas simétricas para FIR y periódicas para Fourier, con métricas de su espectro.','ventana window longitud L M kaiser beta transformada fourier z fft enventanar tukey flattop nuttall dpss chebyshev')
add('signals','Crear y editar',('signal_editor',0),'Editar muestras','Editar valores y eje; exportar o reutilizar la salida.','tabla datos continuo discreto')
for key,title,summary in [
 ('shift','Desplazar','Trasladar una secuencia en índices enteros.'),('reverse','Invertir','Reflejar una secuencia respecto de n = 0.'),('scale','Ajustar amplitud discreta','Escala y desplazamiento vertical de una secuencia.'),('parity','Partes par e impar','Separar las dos componentes de una secuencia.'),('sum','Sumar señales','Sumar dos señales discretas o continuas sobre su intervalo conjunto.')]:add('signals','Transformar',('basic',key),title,summary)
add('signals','Transformar',('time_transform',0),'Transformar señal continua','Escala y desplazamiento temporal; amplitud.','tiempo invertir')
for index,title,summary in [(1,'Desplazar señal continua','Cambiar el origen temporal con t₀ en segundos.'),(2,'Invertir señal continua','Reflejar x(t) alrededor de t=0.'),(3,'Ajustar amplitud continua','Escala y desplazamiento vertical de una señal.'),(4,'Partes par e impar continuas','Descomponer x(t) en componentes simétrica y antisimétrica.')]:add('signals','Transformar',('time_transform',index),title,summary,'transformacion tiempo amplitud par impar simetria')
for key,title,summary in [
 (('basic','measures'),'Medir un registro','Energía, potencia y RMS de las muestras.'),
 (('expression_measures','global'),'Medir en todo el eje','Energía y potencia globales; condiciones de convergencia.'),
 (('expression_measures','interval'),'Medir en un intervalo','Energía de una expresión en límites definidos.'),
 (('expression_measures','periodic'),'Medir señal periódica','Energía por período y potencia media.')]:add('signals','Energía y potencia',key,title,summary,'energia potencia rms')
add('systems','Analizar y simular',('system_analysis',0),'Función de transferencia y análisis','Obtené H(s) o H(z) desde coeficientes, una fórmula o un diagrama. Consultá su respuesta, polos y ceros.','bode logaritmico decibelios margenes frecuencia estabilidad grupo numerador denominador coeficientes formula polos ceros realizacion diagrama integradores retardos estados directa cascada')
add('systems','Analizar y simular',('systems',9),'Respuesta temporal','Impulso, escalón o entrada propia; condiciones iniciales.','filtrar convolucion diferencias simulacion')
add('systems','Analizar y simular',('interconnection',0),'Conectar sistemas','Cascada, paralelo o realimentación de bloques.','retroalimentacion feedback')
add('systems','Espacio de estados',('multirate_cascade',0),'Simular cascada multitasa',
    'Conecta etapas discretas con relojes racionales, unidades y trayectorias por canal.','multitasa reloj simular diagrama muestreo cascada lti estado')
for key,title,summary in [
 (('basic','convolve'),'Convolución lineal','Dos secuencias; salida completa.'),
 (('basic','circular'),'Convolución circular','Secuencias con extensión periódica.'),
 (('dsp_extensions','blocks'),'Convolución por bloques','Overlap-add y overlap-save mediante FFT.'),
 (('basic','continuous_convolve'),'Convolución continua numérica','Señales continuas representadas por registros.'),
 (('convolution_algebra',0),'Convolución continua algebraica','Expresiones y soportes; integral simbólica.')]:add('systems','Convolución',key,title,summary)
for key,title,summary in [
 (('correlation',0),'Correlación discreta','Correlación y autocorrelación de secuencias.'),
 (('correlation',1),'Correlación continua','Registros continuos y casos periódicos.'),
 (('correlation_algebra',0),'Correlación algebraica','Expresiones y soportes continuos.')]:add('systems','Correlación',key,title,summary,'autocorrelacion normalizar retardos')
for task,title,summary in [
 ('analysis','Analizar modelo de estados','Estabilidad, controlabilidad y observabilidad.'),
 ('simulation','Simular estados y salidas','Evolución del modelo con una entrada propia.'),
 ('frequency','Frecuencia de modelo MIMO','Respuesta por canal de entrada y salida.'),
 ('discretize','Discretizar modelo de estados','Convertir las matrices con un período de muestreo.'),
 ('transfer','Estados a transferencia','Obtener H para un par entrada/salida.')]:add('systems','Espacio de estados',('state_space',task),title,summary,'matrices abcd')
for key,title,summary in [
 (('course_tools','fir'),'FIR por especificaciones','Bandas, tolerancias y ventana.'),
 (('course_tools','iir'),'IIR por especificaciones','Butterworth, Chebyshev o elíptico digitales.'),
 (('course_tools','analog'),'Analógico por especificaciones','Familias analógicas con bordes en rad/s.'),
 (('systems',6),'Diseñar por polos y ceros','Ubicar raíces con el mouse o por coordenadas.'),
 (('systems',0),'Diseño FIR','Enventanado, equiripple, mínimos cuadrados, Hilbert y half-band.'),
 (('systems',1),'Sección IIR biquad','Configurar un filtro de segundo orden.'),
 (('systems',2),'Circuito RC','Modelo de primer orden a partir de R y C.'),
 (('systems',8),'Modelo de segundo orden','Frecuencia natural, amortiguamiento y ganancia.')]:add('filters','Diseñar',key,title,summary,'sintesis filtro')
add('filters','Ideales y conversión',('frequency_filter',0),'Filtros ideales y por tramos','Definir H, analizar su respuesta y filtrar.','ideal funcion partes frecuencia')
add('filters','Ideales y conversión',('course_tools','convert'),'Convertir analógico / digital','Bilineal, invarianza y FIR por ventana para ideales.','conversion discretizar')
add('filters','Ajustar un filtro',('course_tools','gain'),'Normalizar ganancia','Fijar el módulo en una frecuencia elegida.','ajuste amplitud')
add('filters','Ajustar un filtro',('course_tools','phase'),'Fase y compensación','Factorizar, compensar o reconstruir módulo y fase con hipótesis explícitas.','lineal reflejar ceros compensador ecualizar igualar modulo retardo reconstruccion cepstrum hilbert fase minima')
for key,title,summary in [
 (('fourier',0),'DTFT y comparación con DFT','Curva DTFT y muestras DFT superpuestas.'),
 (('basic','dft'),'DFT','Transformar una secuencia finita con una longitud N configurable.'),
 (('basic','idft'),'DFT inversa','Recuperar la secuencia desde X[k].'),
 (('course_tools','fft'),'FFT y ventanas','Longitud observada, resolución y comparación espectral.'),
 (('rf','spectral'),'Zoom FFT y Chirp-Z','Evaluá una banda o un contorno en z. Medí picos de tonos complejos.'),
 (('dtft_symbolic',0),'DTFT algebraica','Expresión de la secuencia y soporte de suma.')]:add('spectra','Fourier discreta',key,title,summary,'transformada frecuencia')
for key,title,summary in [
 (('fourier',1),'Fourier continua numérica','Transformar un registro temporal.'),
 (('fourier',3),'Fourier continua inversa','Recuperar la señal desde un espectro propio.'),
 (('fourier_symbolic',0),'Fourier continua algebraica','Transformar una expresión temporal.'),
 (('fourier_symbolic',1),'Fourier inversa algebraica','Recuperar la expresión temporal.')]:add('spectra','Fourier continua',key,title,summary,'transformada')
for key,title,summary in [
 (('fourier',4),'Serie continua','Coeficientes y aproximación de una señal periódica.'),
 (('fourier',5),'Serie discreta','Coeficientes de una secuencia periódica.'),
 (('course_tools','lines'),'Potencia y líneas espectrales','Pesos espectrales desde coeficientes de serie.')]:add('spectra','Series de Fourier',key,title,summary,'armonicos')
for key,title,summary in [
 (('fourier',6),'Densidad de energía','Desde una señal propia o un espectro.'),
 (('course_tools','band'),'Medir un espectro','Bandas, distribución acumulada y picos de espectros o densidades.'),
 (('fourier',7),'Densidad de potencia','Periodograma o estimación de Welch.')]:add('spectra','Densidades espectrales',key,title,summary,'psd espectral energia')
add('spectra','Otras representaciones',('dsp_extensions','hilbert'),'Hilbert y señal analítica','Componentes en cuadratura y envolvente.')
add('spectra','Otras representaciones',('dsp_extensions','stft'),'STFT y espectrograma','Evolución del espectro por ventanas temporales.','tiempo frecuencia')
for key,title,summary,section in [
 (('sampling',0),'Muestrear una expresión','Señal continua y tasa de muestreo.','Muestrear y reconstruir'),
 (('sampling',1),'Nyquist y aliasing','Explorar la superposición de réplicas.','Muestrear y reconstruir'),
 (('course_tools','bandpass_sampling'),'Muestreo pasabanda','Tasas admisibles para una banda limitada.','Muestrear y reconstruir'),
 (('sampling',3),'Reconstruir una señal','Aproximar la señal continua desde sus muestras.','Muestrear y reconstruir'),
 (('rational_resampling',0),'Cambiar tasa con antialias','Conversión racional por L/M.','Cambiar tasa'),
 (('sampling',2),'Diezmar, expandir o interpolar','Operaciones discretas sobre el índice.','Cambiar tasa'),
 (('course_tools','mapping'),'Relacionar frecuencias y período','Correspondencia entre Ω, ω y T.','Frecuencias y período'),
 (('sampling',4),'Cuantizar y medir SNR','Niveles de amplitud y error de cuantización.','Cuantización'),
 (('sampling',5),'Precisión numérica','Punto fijo, IEEE 754, coeficientes y ejecución: redondeo, saturación, acumuladores, memorias y ciclos límite.','Cuantización')]:add('sampling',section,key,title,summary)
add('sampling','Cuantización',('converter',0),'Convertidores ADC y DAC','Muestreo realista, linealidad, medidas FFT y sobremuestreo.')
add('transforms','Transformadas',('transform_lab','laplace'),'Transformada de Laplace','Directa e inversa, unilateral o bilateral con ROC.','unilateral bilateral causal inversa s roc izquierda derecha')
add('transforms','Evaluación puntual',('transform_numeric',0),'Evaluar X(s) o X(z) en puntos',
    'Evalúa una fórmula racional en los puntos complejos que elijas.','laplace z roc complejo fórmula')
add('transforms','Transformadas',('transform_lab','z'),'Transformada Z','Directa por fórmula o muestras; inversa con ROC e intervalo o soporte finito completo.','region convergencia bilateral secuencia inversa')
add('transforms','Transformadas',('transform_numeric','laplace'),'Inversa numérica de Laplace',
    'Aproxima x(t) en tiempos positivos desde una X(s) racional causal.','laplace método numérico convergencia')
add('transforms','Transformadas',('transform_numeric','z'),'Inversa numérica de Z',
    'Calcula x[n] a partir de X(z), una ROC y un contorno de integración.','z método numérico contorno roc bilateral')
add('transforms','Ecuaciones',('symbolic',4),'Ecuaciones diferenciales','Solución algebraica y condiciones iniciales.','edo')
add('transforms','Ecuaciones',('difference_equation',0),'Ecuaciones en diferencias','Solución en n, condiciones iniciales y respuesta forzada.','recurrencia discreta edd recursiva ecuacion historial entrada estado cero')
for key,title,summary in [
 (('random','generate'),'Generar realización','Distribuciones, procesos y trayectorias reproducibles.'),
 (('random','statistics'),'Estadísticas e histograma','Explorá un registro, ajustá distribuciones y contrastá hipótesis.'),
 (('random_correlation',0),'Correlación y covarianza','Auto y cruzada: estimaciones a partir de uno o dos registros.')]:add('random','Generación y análisis',key,title,summary)
add('random','Modelos',('random_model','model'),'Analizar modelo AR, MA o ARMA','Calculá la correlación y la PSD teóricas. Simulá una realización con la condición inicial que elijas.','proceso estocastico autorregresivo promedio movil ruido blanco filtrado lyapunov estado inicial calentamiento')
add('random','Modelos',('random_model','fit'),'Estimar modelo temporal','Ajustá AR, MA, ARMA o ARIMA y examiná pronósticos y residuos.','ar ma arma arima yule walker burg verosimilitud identificacion aic aicc bic ljung box prediccion pronostico validacion residuos')
add('random','Estimación y filtrado',('estimation','gaussian'),'Estimación gaussiana','Compará ML, MAP y MMSE con observaciones de ruido correlacionado.','lmmse verosimilitud fisher cramer rao sesgo varianza bayes')
add('random','Estimación y filtrado',('estimation','wiener'),'Filtro de Wiener','Obtené un FIR causal desde dos registros o desde correlaciones conocidas.','wiener hopf lmmse ruido residual entrenamiento')
add('random','Estimación y filtrado',('estimation','kalman'),'Filtro de Kalman','Estimá estados de un modelo discreto con ruido y mediciones incompletas.','prediccion correccion covarianza observacion innovacion estados')
add('random','Estimación y filtrado',('estimation','adaptive'),'Filtrado adaptativo','Compará LMS, NLMS y RLS para identificar un FIR, predecir muestras o separar ruido.','sensibilidad olvido paso adaptacion ruido convergencia referencia semilla')
add('random','Experimentos',('statistical_experiment','campaign'),'Monte Carlo','Simulá réplicas, variá parámetros y medí incertidumbre con campañas reanudables.','simulacion eventos raros sensibilidad barridos')
add('random','Experimentos',('statistical_experiment','bootstrap'),'Incertidumbre por bootstrap','Remuestreá un registro por observaciones o bloques.','bootstrap percentil intervalo confianza varianza')
add('spectra','Fourier discreta',('inverse_dtft',0),'DTFT inversa numérica','Obtener x[n] desde un período de X(ω) en rad/muestra.','inversa idtft periodo bilateral muestras')
add('spectra','Fourier discreta',('dtft_symbolic',1),'DTFT inversa algebraica','Recuperar la expresión de x[n] por propiedades o integración.','inversa idtft expresion propiedades bilateral')
add('signals','Transformar',('signal_product',0),'Multiplicar señales','Producto punto a punto para enventanar señales discretas o continuas.','multiplicacion producto ventana enventanado dos señales')
add('filters','Diseñar',('fir_window',0),'FIR por ventana desde h[n] o H(ω)','Diseñá un FIR causal desde la respuesta al impulso o una respuesta discreta en frecuencia.','enventanar ideal por tramos respuesta impulso propia coeficientes ventana')
for mode, group, title, description in (
    ('link','Experimentos','Enlace digital','Cadena PSK o QAM, pulso, AWGN y recuperación.'),
    ('sweep','Experimentos','Barridos y comparación','Variá parámetros, retomá corridas y compará BER, SER y EVM.'),
    ('modulate','Transmisión','Modulación PSK y QAM','Generá bits y convertí sus etiquetas en símbolos I/Q.'),
    ('pulse','Transmisión','Pulsos y filtro adaptado','Diseñá un pulso rectangular, RC o RRC y aplicá el FIR.'),
    ('awgn','Canal','Canal AWGN','Agregá ruido real o complejo con SNR, Es/N₀ o Eb/N₀.'),
    ('multipath','Canal','Canal multitrayecto','Sumá copias de una señal con retardos y ganancias complejas.'),
    ('fading','Canal','Fading Rayleigh y Rician','Aplicá caminos con ganancias aleatorias y potencia media configurable.'),
    ('carrier','Canal','Doppler y fase','Desplazá la frecuencia de una señal I/Q y ajustá la fase inicial.'),
    ('impairments','Canal','Reloj, fase e I/Q','Simulá desajustes de reloj, ruido de fase y desequilibrio I/Q.'),
    ('interference','Canal','Interferencia','Agregá tonos, una banda desplazada o una señal externa. Medí SIR y SINR.'),
    ('propagation','Canal','Pérdidas de propagación','Aplicá espacio libre, log-distancia, sombra y ganancia fija.'),
    ('channel_pipeline','Canal','Cadena de canal','Ordená los efectos y conservá las señales de cada etapa.'),
    ('receive','Recepción','Recuperar símbolos','Muestreo y fase mediante un retardo conocido, valores propios o un piloto.'),
    ('decide','Recepción','Decisión de constelación','Convertí observaciones alineadas en etiquetas y bits.'),
    ('measure','Recepción','Medir BER, SER y EVM','Compará etiquetas y observaciones I/Q alineadas.'),
):
    add('communications',group,('communications',mode),title,description,'comunicaciones digital qpsk iq bpsk')
add('rf','Redes',('rf','network'),'Redes multipuerto','Definí una red con una matriz por frecuencia o importá Touchstone. Analizá su transmisión o conectala a otra red.','S Z Y ABCD referencia impedancia cascada aislamiento definir red matriz frecuencia s11 s21 touchstone s2p vna')
add('rf','Líneas',('rf','line'),'Líneas y adaptación','Líneas uniformes y RLGC, VSWR, adaptadores y carta de Smith.','transmision smith stub impedancia cuarto de onda')
add('rf','Enlace',('rf','link'),'Enlace, ruido y dispositivos','Potencia, sensibilidad, ruido en cascada y distorsión de tercer orden.','friis EIRP IIP3 OIP3 IM3 p1db sfdr')
add('experimental','Adquirir y grabar',('sdr_capture',0),'Recepción SDR y grabación',
    'Usá un SDR virtual, reproducí un archivo SigMF o recibí desde un equipo compatible.',
    'radio sdr captura grabacion sigmf waterfall espectro fft psd constelacion iq')
add('experimental','Generar',('experimental_generate',0),'Generar registro experimental',
    'Creá tonos, chirps, pulsos y secuencias PRBS o MLS con un reloj definido.',
    'generador iq chirp multitone prbs mls ráfaga pulso gaussiano barrido senal prueba')
add('experimental','Analizar',('experimental_wavelet',0),'Wavelets y escalograma',
    'Localizá eventos por escala, reconstruí bandas y reducí ruido.',
    'cwt dwt morlet haar daubechies umbral tiempo frecuencia')
add('experimental','Instrumentación',('instrument_scope',0),'Leer traza de osciloscopio',
    'Recuperá una traza analógica desde el simulador o un equipo VISA compatible.',
    'SCPI VISA USB serie TCP instrumentacion osciloscopio tektronix traza disparo voltios')
add('numerical','Matrices',('numerical_matrix',0),'Álgebra lineal numérica',
    'Resolvé sistemas, factorizá matrices y medí el rango, la condición y los residuos.',
    'matrices matriz compleja lu qr cholesky svd autovalores pseudoinversa mínimos cuadrados')
add('numerical','Ecuaciones',('numerical_ode',0),'Integración numérica de EDO',
    'Simulá un problema de valor inicial y compará métodos de paso fijo, adaptativos y para ecuaciones rígidas.',
    'edó edo ecuaciones diferenciales ode rk4 rk45 euler heun bdf radau oscilador problema valor inicial')
add('numerical','Cálculo e interpolación',('numerical_methods','calculus'),'Derivación e integración',
    'Estimá derivadas, gradientes, Jacobianos, Hessianos e integrales con diagnósticos de error.',
    'derivar integrar integral múltiple simpson gauss trapecio richardson cuadratura gradiente')
add('numerical','Ecuaciones',('numerical_methods','roots'),'Ecuaciones no lineales',
    'Buscá raíces y soluciones de sistemas. Inspeccioná residuos, iteraciones y condiciones de parada.',
    'raices ecuacion no lineal newton raphson brent biseccion secante punto fijo jacobiano')
add('numerical','Ecuaciones',('numerical_field',0),'Ecuaciones en derivadas parciales',
    'Resuelve calor, onda, Laplace y Poisson en mallas regulares.',
    'edp pde calor onda laplace poisson cfl dirichlet neumann malla difusividad')
add('numerical','Cálculo e interpolación',('numerical_interpolation',0),'Interpolación y ajuste',
    'Reconstruí una curva a partir de pares de datos y verificá su residuo en los nodos.',
    'interpolar interpolacion lagrange newton spline pchip ajuste chebyshev regularizacion')
add('numerical','Optimización',('numerical_optimization',0),'Optimización numérica',
    'Minimizá un objetivo o un conjunto de residuos. Revisá límites, factibilidad y terminación.',
    'optimizar minimo minimo local gradiente newton bfgs slsqp restricciones ajuste')
# Operations have one canonical home, regardless of their historical routes.
for entry in ENTRIES:
    if entry['key'] in (('basic','sum'),('signal_product',0)):entry['section']='Combinar y comparar'
    if entry['section'] in ('Convolución','Correlación'):
        entry['area']='signals';entry['section']='Combinar y comparar'
    if entry['key']==('frequency_filter',0):
        entry['area']='filters';entry['section']='Ideales y conversión'
        entry['title']='Filtro ideal o definido en frecuencia'
        entry['summary']='Definir H por fórmula o tramos, ver su respuesta y filtrar una entrada.'
# Keep the detailed operation index for contextual help and precise searches.
DETAIL_ENTRIES=ENTRIES
DETAILS_BY_KEY={entry['key']:entry for entry in DETAIL_ENTRIES}
from .workflow_catalog import FAMILIES,PRESENTATION
_members={key for _,_,_,variants in FAMILIES for key,_ in variants}
if sum(len(variants) for _,_,_,variants in FAMILIES)!=len(_members):raise RuntimeError('Una variante pertenece a más de una herramienta.')
ENTRIES=[];_family_for={}
for title,summary,dimensions,variants in FAMILIES:
    first=DETAILS_BY_KEY[variants[0][0]]
    entry=dict(first,title=title,summary=summary,dimensions=dimensions,variants=variants)
    entry.update(PRESENTATION.get(title,{}))
    if title=='Transformada de Fourier':entry['section']='Transformadas'
    entry['tags']=' '.join(' '.join((DETAILS_BY_KEY[key]['title'],DETAILS_BY_KEY[key]['summary'],DETAILS_BY_KEY[key]['tags'],*values)) for key,values in variants)
    for key,_ in variants:_family_for[key]=entry
for detail in DETAIL_ENTRIES:
    entry=_family_for.get(detail['key'],dict(detail,dimensions=(),variants=[(detail['key'],())]))
    if entry not in ENTRIES:ENTRIES.append(entry)
_section_order={'signals':['Crear y editar','Transformar','Combinar y comparar','Energía y potencia'],'systems':['Analizar y simular','Espacio de estados'],'filters':['Diseñar','Ajustar un filtro','Ideales y conversión']}
_area_order={area[0]:i for i,area in enumerate(AREAS)}
def _order(entry):
    sections=_section_order.get(entry['area'],[])
    return (_area_order[entry['area']],sections.index(entry['section']) if entry['section'] in sections else len(sections))
ENTRIES.sort(key=_order)
BY_KEY={key:entry for entry in ENTRIES for key,_ in entry['variants']}
AREA_BY_ID={area[0]:area for area in AREAS}

_NON_ASCII = re.compile(r'[^\x00-\x7f]+')


def _remove_combining(match):
    return ''.join(char for char in match[0] if not unicodedata.combining(char))


def normalize(text):
    normalized = unicodedata.normalize('NFKD', text.casefold())
    return normalized if normalized.isascii() else _NON_ASCII.sub(_remove_combining, normalized)


def normalized_key(item):
    key=tuple(item[1:3])
    from .navigation import FILTER_ALIASES,TRANSFORM_ALIASES
    key=FILTER_ALIASES.get(key,key)
    if key in TRANSFORM_ALIASES:key=TRANSFORM_ALIASES[key][1:3]
    if key==('systems',10):key=('interconnection',0)
    return key
def locate(item):return BY_KEY.get(normalized_key(item))
def detail_for(item):return DETAILS_BY_KEY.get(normalized_key(item))
