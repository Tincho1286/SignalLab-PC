"""Public documents and the operations they contain; no implicit data sharing."""
GROUPS={
'signals':('Señales','Señales','signal',[
 ('Crear y editar', [('Generar y graficar',('basic','generate')),('Generar ventana',('window_signal',0)),('Editar muestras',('signal_editor',0))]),
 ('Transformar', [('Desplazar secuencia',('basic','shift')),('Invertir secuencia',('basic','reverse')),('Escalar amplitud',('basic','scale')),('Partes par e impar',('basic','parity')),('Transformar señal continua',('time_transform',0)),('Desplazar señal continua',('time_transform',1)),('Invertir señal continua',('time_transform',2)),('Escalar amplitud continua',('time_transform',3)),('Partes par e impar continuas',('time_transform',4)),('Sumar señales',('basic','sum')),('Multiplicar señales',('signal_product',0))])]),
'measures':('Señales','Energía, potencia y RMS','measure',[
 ('Medidas', [('Expresión en todo el eje',('expression_measures','global')),('Expresión en un intervalo',('expression_measures','interval')),('Expresión periódica',('expression_measures','periodic')),('Registro de muestras',('basic','measures'))])]),
'convolution':('Sistemas','Convolución','convolution',[
 ('Discreta', [('Lineal',('basic','convolve')),('Circular',('basic','circular')),('Por bloques FFT',('dsp_extensions','blocks'))]),
 ('Continua', [('Numérica',('basic','continuous_convolve')),('Desde fórmulas',('convolution_algebra',0))])]),
'correlation':('Sistemas','Correlación y autocorrelación','correlation',[
 ('Correlación', [('Discreta',('correlation',0)),('Continua y periódica',('correlation',1)),('Continua desde fórmulas',('correlation_algebra',0))])]),
'fourier':('Espectros','Fourier y FFT','spectrum',[
 ('Discreta', [('DTFT y comparación con DFT',('fourier',0)),('DFT',('basic','dft')),('DFT inversa',('basic','idft')),('FFT, ventanas y resolución',('course_tools','fft')),('Zoom FFT y Chirp-Z',('rf','spectral')),('DTFT desde fórmula',('dtft_symbolic',0)),('DTFT inversa numérica',('inverse_dtft',0)),('DTFT inversa desde fórmula',('dtft_symbolic',1))]),
 ('Continua', [('Directa desde muestras',('fourier',1)),('Inversa desde muestras',('fourier',3)),('Directa desde fórmula',('fourier_symbolic',0)),('Inversa desde fórmula',('fourier_symbolic',1))])]),
'series':('Espectros','Series de Fourier','harmonics',[
 ('Series', [('Continua',('fourier',4)),('Discreta',('fourier',5)),('Potencia y líneas espectrales',('course_tools','lines'))])]),
'densities':('Espectros','Densidades espectrales','density',[
 ('Densidades', [('Densidad de energía',('fourier',6)),('Medir un espectro',('course_tools','band')),('Densidad de potencia: periodograma y Welch',('fourier',7))])]),
'local_spectra':('Espectros','Hilbert y tiempo-frecuencia','spectrum',[
 ('Análisis', [('Hilbert y señal analítica',('dsp_extensions','hilbert')),('STFT y espectrograma',('dsp_extensions','stft'))])]),
'sampling':('Muestreo','Muestreo y reconstrucción','sampling',[
 ('Muestrear', [('Muestrear expresión',('sampling',0)),('Nyquist y aliasing',('sampling',1)),('Muestreo pasabanda',('course_tools','bandpass_sampling'))]),
 ('Reconstruir', [('Reconstrucción',('sampling',3))]),
 ('Cambiar tasa', [('Conversión racional con antialias',('rational_resampling',0)),('Diezmar, expandir e interpolar',('sampling',2)),('Relacionar frecuencias y período',('course_tools','mapping'))])]),
'quantize':('Muestreo','Cuantización y punto fijo','quantize',[
 ('Representación', [('Cuantización y SNR',('sampling',4)),('Precisión numérica y ejecución',('sampling',5))]),
 ('Convertidores', [('ADC, DAC y sobremuestreo',('converter',0))])]),
'states':('Sistemas','Espacio de estados','states',[
 ('Modelo', [('Analizar estabilidad y estructura',('state_space','analysis')),('Simular estados y salidas',('state_space','simulation')),('Respuesta en frecuencia MIMO',('state_space','frequency')),('Discretizar modelo',('state_space','discretize')),('Obtener función de transferencia',('state_space','transfer'))]),
 ('Interconectar', [('Simular cascada multitasa',('multirate_cascade',0))])]),
'laplace':('Transformadas','Laplace y ecuaciones','laplace',[
 ('Operación', [('Transformada directa e inversa',('transform_lab','laplace')),('Inversa numérica de Laplace',('transform_numeric','laplace')),
                ('Evaluar en puntos complejos',('transform_numeric',0)),('Inversa numérica de Z',('transform_numeric','z')),
                ('Resolver ecuación diferencial',('symbolic',4)),('Resolver ecuación en diferencias',('difference_equation',0))])]),
'numerical':('Métodos numéricos','Métodos numéricos','measure',[
 ('Operación', [('Álgebra lineal',('numerical_matrix',0)),('Derivar e integrar',('numerical_methods','calculus')),
                ('Resolver ecuaciones',('numerical_methods','roots')),('Interpolar y ajustar',('numerical_interpolation',0)),
                ('Buscar un mínimo',('numerical_optimization',0)),
                ('Integrar una EDO',('numerical_ode',0)),
                ('Resolver una EDP',('numerical_field',0))])]),
'random':('Aleatorias','Realizaciones y estadística','random',[
 ('Operación', [('Generar realización',('random','generate')),('Estadísticas e histograma',('random','statistics')),('Correlación y covarianza',('random_correlation',0)),('Modelo AR / MA / ARMA',('random_model','model')),('Estimar modelo temporal',('random_model','fit'))]),
 ('Estimación', [('ML, MAP y MMSE',('estimation','gaussian')),('Filtro de Wiener',('estimation','wiener')),('Filtro de Kalman',('estimation','kalman')),('Filtrado adaptativo',('estimation','adaptive'))]),
 ('Experimentos', [('Monte Carlo',('statistical_experiment','campaign')),('Incertidumbre por bootstrap',('statistical_experiment','bootstrap'))])]),
}
GROUP_ROUTES={key:(title,'tool_group',key,None) for key,(_,title,_,_) in GROUPS.items()}
GROUP_FOR={operation:GROUP_ROUTES[key] for key,(_,_,_,tabs) in GROUPS.items() for _,choices in tabs for _,operation in choices}
def members(group):return [key for _,choices in GROUPS[group][3] for _,key in choices]
