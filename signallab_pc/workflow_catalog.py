"""One public tool per problem; variants describe choices inside that tool."""
# title, summary, dimensions, [(route key, dimension values)]
FAMILIES=[
 ('Crear una señal','Generar una señal por fórmula, muestras o una ventana de longitud elegida.',('Definición',),[
 (('basic','generate'),('Fórmula o muestras',)),(('window_signal',0),('Ventana',))]),
 ('Ecuaciones lineales','Resolver ecuaciones diferenciales o en diferencias con coeficientes constantes y condiciones iniciales.',('Dominio',),[
 (('symbolic',4),('Continuo · diferencial',)),(('difference_equation',0),('Discreto · diferencias',))]),
 ('Transformada de Laplace','Calculá la transformada directa o inversa. Elegí el método de cálculo junto a la dirección.',('Entrada',),[
 (('transform_lab','laplace'),('Fórmula',)),(('transform_numeric','laplace'),('Inversa racional avanzada',))]),
 ('Transformada Z','Calculá la transformada directa o inversa. Elegí el método de cálculo junto a la dirección.',('Entrada',),[
 (('transform_lab','z'),('Fórmula o secuencia',)),(('transform_numeric','z'),('Inversa racional avanzada',))]),
 ('Sumar o multiplicar señales','Combinar dos señales independientes, discretas o continuas.',('Operación',),[(('basic','sum'),('Suma',)),(('signal_product',0),('Producto',))]),
 ('Transformar una señal','Desplazamiento, inversión, amplitud y componentes par/impar.',('Dominio','Operación'),[
 (('basic','shift'),('Discreta','Desplazar')),(('basic','reverse'),('Discreta','Invertir')),(('basic','scale'),('Discreta','Amplitud')),(('basic','parity'),('Discreta','Par e impar')),(('time_transform',1),('Continua','Desplazar')),(('time_transform',2),('Continua','Invertir')),(('time_transform',3),('Continua','Amplitud')),(('time_transform',4),('Continua','Par e impar')),(('time_transform',0),('Continua','Transformación afín'))]),
 ('Energía, potencia y RMS','Medir registros o expresiones; alcance finito, global o periódico.',('Modelo','Alcance'),[
 (('expression_measures','global'),('Expresión analítica','Todo el eje')),(('expression_measures','interval'),('Expresión analítica','Intervalo')),(('expression_measures','periodic'),('Expresión analítica','Periódica')),(('basic','measures'),('Registro finito','Registro finito'))]),
 ('Convolución','Señales discretas o continuas; cálculo directo, por bloques o algebraico.',('Dominio','Entrada'),[
 (('convolution_algebra',0),('Continua','Fórmulas')),(('basic','continuous_convolve'),('Continua','Muestras')),(('basic','convolve'),('Discreta','Lineal')),(('basic','circular'),('Discreta','Circular')),(('dsp_extensions','blocks'),('Discreta','Por bloques FFT'))]),
 ('Correlación y autocorrelación','Comparar señales por retardo, con las opciones de normalización de cada modelo.',('Dominio','Entrada'),[
 (('correlation_algebra',0),('Continua','Fórmulas')),(('correlation',1),('Continua','Muestras')),(('correlation',0),('Discreta','Numérico'))]),
 ('Espacio de estados','Analizar, simular, discretizar y obtener transferencias desde A, B, C y D.',('Estudio',),[
 (('state_space','analysis'),('Estructura y estabilidad',)),(('state_space','simulation'),('Respuesta temporal',)),(('state_space','frequency'),('Respuesta en frecuencia',)),(('state_space','discretize'),('Discretización',)),(('state_space','transfer'),('Función de transferencia',))]),
 ('Diseñar filtro','Bandas, respuesta FIR, polos y ceros, biquad o modelos analógicos en un mismo documento.',('Diseñar por','Dominio','Estructura'),[
 (('course_tools','fir'),('Bandas y tolerancias','Digital','FIR')),(('course_tools','iir'),('Bandas y tolerancias','Digital','IIR')),(('course_tools','analog'),('Bandas y tolerancias','Analógico','IIR')),
 (('systems',0),('Respuesta FIR','Digital','Cortes y longitud')),(('fir_window',0),('Respuesta FIR','Digital','h[n] propia')),
 (('systems',6),('Polos y ceros','Analógico / digital','Raíces')),
 (('systems',1),('Segundo orden','Digital','Frecuencia y Q')),(('systems',8),('Segundo orden','Analógico','Frecuencia y amortiguamiento')),
 (('systems',2),('Circuito RC','Analógico','R y C'))]),
 ('Analizar un sistema','Frecuencia, raíces, realización con retardos/integradores y respuesta temporal.',('Respuesta',),[
 (('system_analysis',0),('Frecuencia y polos / ceros',)),(('systems',9),('Temporal',))]),
 ('Ajustar ganancia y fase','Normalizar ganancia, separar factores, compensar o reconstruir módulo/fase bajo hipótesis de fase mínima.',('Ajuste',),[
 (('course_tools','gain'),('Ganancia',)),(('course_tools','phase'),('Fase y compensación',))]),
 ('Transformada de Fourier','DFT/FFT, DTFT y Fourier continua; elegir transformada, dirección, método y datos de entrada.',('Transformada','Dirección','Entrada'),[
 (('dtft_symbolic',0),('DTFT','Directa','Fórmula')),(('fourier',0),('DTFT','Directa','Muestras')),(('dtft_symbolic',1),('DTFT','Inversa','Fórmula')),(('inverse_dtft',0),('DTFT','Inversa','Muestras')),
 (('basic','dft'),('DFT / FFT','Directa','DFT del registro')),(('course_tools','fft'),('DFT / FFT','Directa','Ventanas y resolución')),(('rf','spectral'),('DFT / FFT','Directa','Zoom FFT y Chirp-Z')),(('basic','idft'),('DFT / FFT','Inversa','Numérico')),
 (('fourier_symbolic',0),('Fourier continua','Directa','Fórmula')),(('fourier',1),('Fourier continua','Directa','Muestras')),(('fourier_symbolic',1),('Fourier continua','Inversa','Fórmula')),(('fourier',3),('Fourier continua','Inversa','Muestras'))]),
 ('Series de Fourier y líneas espectrales','Coeficientes, síntesis periódica y potencia en armónicos.',('Estudio','Dominio'),[
 (('fourier',4),('Serie','Continua')),(('fourier',5),('Serie','Discreta')),(('course_tools','lines'),('Líneas de potencia','Continua'))]),
 ('Medidas espectrales','Densidad de energía y medidas de bandas, picos y distribución de espectros.',('Calcular',),[
 (('fourier',6),('Densidad de energía',)),(('course_tools','band'),('Medir un espectro',))]),
 ('Muestreo y aliasing','Muestrear expresiones y estudiar Nyquist o las tasas pasabanda.',('Estudio',),[
 (('sampling',0),('Muestrear señal',)),(('sampling',1),('Nyquist y aliasing',)),(('course_tools','bandpass_sampling'),('Tasas pasabanda',))]),
 ('Cambiar tasa de muestreo','Conversión racional con antialias y operaciones elementales sobre índices.',('Tratamiento',),[
 (('rational_resampling',0),('Conversión con antialias',)),(('sampling',2),('Diezmar / expandir / interpolar',))]),
 ('Cuantización y representación','Cuantización de amplitud, formatos, coeficientes y ejecución con precisión finita.',('Operación',),[
 (('sampling',4),('Cuantizar y medir SNR',)),(('sampling',5),('Formatos y ejecución',))]),
 ('Realizaciones y estadística','Generar registros, medir sus estadísticas y estimar autocorrelación o autocovarianza.',('Operación',),[
 (('random','generate'),('Generar realización',)),(('random','statistics'),('Estadísticas',)),(('random_correlation',0),('Correlación y covarianza',))]),
 ('Modelos de procesos','Analizar un modelo AR, MA o ARMA, generar realizaciones estacionarias o estimar un AR desde datos.',('Operación',),[
 (('random_model','model'),('Modelo conocido',)),(('random_model','fit'),('Estimar AR desde un registro',))]),
]

# Presentation metadata keeps a family's choices meaningful without new routes.
PRESENTATION={
 'Diseñar filtro':{
    'destination_labels':{('systems',6):'Diseñar filtro · Polos y ceros',('fir_window',0):'Diseñar filtro · h[n] propia'},
    'variant_titles':{
        ('course_tools','fir'):'FIR digital', ('course_tools','iir'):'IIR digital', ('course_tools','analog'):'IIR analógico',
        ('systems',0):'Cortes y longitud', ('fir_window',0):'h[n] propia', ('systems',6):'',
        ('systems',1):'Biquad digital', ('systems',8):'Analógico', ('systems',2):'',
    },
    'variant_tags':{
        ('systems',2):'modelos filtros físicos circuito resistencia capacitancia',
        ('systems',8):'modelos filtros físicos frecuencia natural amortiguamiento',
        ('systems',6):'diseño interactivo raíces mouse ratón',
    },
 },

 'Transformada de Laplace':{'legacy_variants':{('transform_numeric','laplace')},
                          'searchable_legacy_variants':{('transform_numeric','laplace')}},
 'Transformada Z':{'legacy_variants':{('transform_numeric','z')},
                  'searchable_legacy_variants':{('transform_numeric','z')}},
 'Transformada de Fourier':{
    'legacy_variants':{('course_tools','fft')},
    'model_tags':{'DTFT':'rad/muestra secuencia espectro periódico continuo','DFT / FFT':'rad/muestra coeficientes bins registro finito','Fourier continua':'rad/s tiempo segundos'},
    'variant_tags':{('basic','dft'):'numérico muestras',('course_tools','fft'):'numérico muestras',('fourier',0):'comparar superponer comparación'},
    'variant_titles':{
        ('fourier',0):'Directa desde muestras', ('dtft_symbolic',0):'Directa desde fórmula',
        ('inverse_dtft',0):'Inversa desde muestras', ('dtft_symbolic',1):'Inversa desde fórmula',
        ('basic','dft'):'Transformada directa', ('course_tools','fft'):'Ventanas y resolución', ('basic','idft'):'Inversa',
        ('fourier',1):'Directa desde muestras', ('fourier_symbolic',0):'Directa desde fórmula',
        ('fourier',3):'Inversa desde muestras', ('fourier_symbolic',1):'Inversa desde fórmula',
    },
 },
}
