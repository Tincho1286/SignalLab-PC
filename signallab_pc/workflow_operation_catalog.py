"""Scientific descriptions for each operation offered by the workflow engine."""

from dataclasses import dataclass

from .workflow_capabilities import LIVE_OPERATIONS, LIVE_RESOURCES, REPLAY_SOURCES


@dataclass(frozen=True)
class Operation:
    area: str
    name: str
    sources: tuple[str, ...]
    result: str
    hint: str

    def input_name(self, position):
        if position < len(self.sources):
            return self.sources[position]
        return f'Señal temporal del canal {position}'


FOURIER = 'Fourier'
FILTERS = 'Filtros'
RF = 'RF y microondas'
COMMS = 'Comunicaciones digitales'
DSP = 'DSP embebido'
STATES = 'Espacio de estados y control'
STATS = 'Estadística y estimación'
EXPERIMENTAL = 'Ingeniería experimental'

CATALOG = {
    'stream_generate': Operation('Fuentes y visores', 'Generar señal en vivo', (), 'Muestras con reloj',
                                 'Elegí la forma de onda y Fs. Una fórmula usa t en segundos. El bloque genera muestras hasta detener el flujo.'),
    'scope_time': Operation('Fuentes y visores', 'Visor temporal', ('Secuencia temporal',), 'Gráfico temporal en vivo',
                            'Grafica una curva para una señal real o dos curvas, I y Q, para una señal compleja. Usa la tasa del bloque conectado.'),
    'scope_frequency': Operation('Fuentes y visores', 'Visor de espectro', ('Secuencia temporal',), 'Espectro en vivo',
                                 'Calcula una FFT de las muestras recientes. Al aumentar la longitud, se reduce la separación entre bins.'),
    'scope_iq': Operation('Fuentes y visores', 'Visor de constelación I/Q', ('Secuencia temporal',), 'Constelación en vivo',
                          'Ubica I en el eje horizontal y Q en el vertical. Una señal real tiene Q = 0.'),
    'dft': Operation(FOURIER, 'Transformada discreta de Fourier', ('Secuencia temporal discreta',),
                     'Espectro DFT', 'N puede quedar vacío para usar las L muestras del registro. N menor que L recorta el final y N mayor agrega ceros.'),
    'idft': Operation(FOURIER, 'DFT inversa', ('Espectro DFT con bins registrados',),
                      'Secuencia temporal discreta', 'Restaurar el origen recupera el índice de la primera muestra de la señal analizada.'),
    'compare': Operation('Resultados', 'Comparar dos resultados', ('Primer resultado', 'Segundo resultado'),
                         'Informe de diferencias', 'Elegí dos señales compatibles o dos sistemas del mismo dominio. Los límites angulares solo se usan al comparar sistemas.'),
    'design_fir': Operation(FILTERS, 'Diseñar un filtro FIR', (), 'Filtro FIR causal',
                            'Indicá el largo en coeficientes. Para pasabanda o rechazabanda, cargá dos cortes crecientes entre 0 y π rad/muestra.'),
    'apply_fir': Operation(FILTERS, 'Aplicar un filtro FIR', ('Secuencia temporal discreta', 'Filtro FIR causal'),
                           'Secuencia filtrada', 'El modo de solapamiento completo exige al menos tantas muestras como coeficientes. El período debe ser compatible con la señal.'),
    'measure': Operation('Señales', 'Medir energía, potencia y RMS', ('Señal temporal',), 'Informe de medidas',
                         'La medición usa el registro y su eje guardado. Conservá las unidades y el período de muestreo de la señal.'),
    'signal_gain': Operation('Señales', 'Ajustar amplitud de una secuencia', ('Secuencia de entrada',),
                             'Secuencia escalada', 'Multiplica por un factor y después agrega un desplazamiento. Ambos pueden ser complejos.'),
    'signal_sum': Operation('Señales', 'Sumar dos secuencias', ('Primera secuencia', 'Segunda secuencia'),
                            'Suma de secuencias', 'Alinea por índice. En vivo las dos ramas deben partir de la misma fuente.'),
    'signal_product': Operation('Señales', 'Multiplicar secuencias punto a punto', ('Secuencia principal', 'Ventana o segunda secuencia'),
                                'Producto de secuencias', 'Con registros, alinea por índice y conserva el intervalo de la primera secuencia.'),
    'signal_window': Operation('Señales', 'Generar una ventana', (), 'Registro de coeficientes adimensionales',
                               'Elegí una malla simétrica para FIR o una periódica para análisis espectral. L es la cantidad de coeficientes.'),
    'signal_taper': Operation('Señales', 'Aplicar una ventana', ('Secuencia principal', 'Coeficientes de ventana'),
                              'Secuencia enventanada', 'Conserva el eje de la señal. Podés repetir la ventana cada L muestras, también en vivo.'),
    'spectral_filter': Operation(FOURIER, 'Filtrar en frecuencia por ventanas', ('Secuencia temporal discreta','Respuesta H en rad/muestra'),
                                 'Muestras filtradas', 'FFT por ventanas independientes, multiplicación por H compleja e inversa. El largo FFT determina la resolución y el retardo de entrega.'),
    'signal_convolution': Operation('Señales', 'Convolucionar secuencias', ('Secuencia x', 'Secuencia h'),
                                    'Convolución calculada', 'Elegí la convolución lineal o un período circular con relleno al mayor largo.'),
    'signal_correlation': Operation('Señales', 'Correlacionar secuencias', ('Secuencia observada', 'Secuencia de referencia'),
                                    'Correlación por retardos', 'El retardo positivo indica que un rasgo de la primera secuencia aparece después que en la referencia.'),
    'exp_generate': Operation(EXPERIMENTAL, 'Generar un registro experimental', (), 'Secuencia temporal con reloj',
                              'Fs fija el paso temporal. La frecuencia de un tono I/Q se expresa respecto del centro.'),
    'exp_interval': Operation(EXPERIMENTAL, 'Seleccionar un intervalo de muestras', ('Secuencia con Fs',), 'Intervalo en su reloj original',
                              'Los límites cuentan desplazamientos desde la primera muestra. El valor final queda excluido.'),
    'exp_convert': Operation(EXPERIMENTAL, 'Convertir frecuencia y tasa (DDC/DUC)', ('Secuencia con Fs',),
                             'Secuencia convertida', 'DDC mezcla antes de cambiar la tasa y DUC después. La fase selecciona el primer punto de la rejilla intermedia.'),
    'exp_measure': Operation(EXPERIMENTAL, 'Medir un registro experimental', ('Secuencia temporal discreta',), 'Informe de medidas',
                             'Calcula energía, potencia media, RMS, factor de cresta, PAPR y picos. La potencia física requiere calibración.'),
    'exp_normalize': Operation(EXPERIMENTAL, 'Normalizar un registro', ('Secuencia temporal discreta',), 'Secuencia adimensional',
                               'Elegí un objetivo positivo para pico, energía o potencia. El registro conserva los índices y su reloj.'),
    'exp_wavelet': Operation(EXPERIMENTAL, 'Reconstruir o reducir ruido con wavelets',
                             ('Señal temporal', 'Referencia limpia (opcional)'), 'Señal reconstruida',
                             'Elegí la familia y las bandas. Al reducir ruido, podés comparar el error frente a una referencia en el mismo eje.'),
    'exp_stft': Operation(EXPERIMENTAL, 'Analizar o reconstruir con STFT', ('Señal temporal',),
                          'Registro, espectro o densidad de una ventana',
                          'La inversa usa todos los coeficientes complejos. Las otras salidas corresponden a una sola ventana, numerada desde 1.'),
    'exp_filter': Operation(EXPERIMENTAL, 'Filtrar un registro por bloques', ('Registro con Fs','Sistema digital causal'),
                            'Registro filtrado con estado final',
                            'El estado inicial es cero. Los bloques comparten el estado del filtro, y el período del sistema debe coincidir con Fs.'),
    'rf_match': Operation(RF, 'Diseñar una red de adaptación', (), 'Red RF de dos puertos',
                           'La solución se enumera desde 0. Cuarto de onda requiere una carga resistiva. Cargá la rejilla en Hz, estrictamente creciente.'),
    'rf_cascade': Operation(RF, 'Conectar redes en cascada', ('Red RF de entrada', 'Red RF de salida'),
                             'Red RF de dos puertos', 'Usá redes verificadas de dos puertos sobre la misma rejilla. La renormalización corrige referencias internas diferentes cuando se habilita.'),
    'rf_flat_link': Operation(RF, 'Calcular presupuesto desde una red RF', ('Red RF de dos puertos',),
                               'Presupuesto de enlace plano', 'La red debe cubrir toda la banda en Hz alrededor de la portadora. La variación compleja relativa admite hasta 0,1.'),
    'communications_link': Operation(COMMS, 'Simular enlace digital', ('Registro de bits (opcional)',),
                                      'Experimento digital', 'Sin registro externo se generan bits a partir de la semilla. Revisá el orden de la constelación, la tasa de símbolos y el pulso.'),
    'communications_from_rf': Operation(COMMS, 'Simular enlace con presupuesto RF',
                                         ('Presupuesto de enlace plano', 'Registro de bits (opcional)'),
                                         'Experimento digital calibrado', 'La tasa de bits y el ancho ocupado deben ser compatibles con el presupuesto. La calibración proporciona Eb/N₀.'),
    'communications_compare': Operation(COMMS, 'Comparar BER, SER y EVM', ('Primer experimento', 'Segundo experimento'),
                                         'Informe de error digital', 'Usá dos experimentos verificados que hayan completado las mediciones.'),
    'communications_signal': Operation(COMMS, 'Recuperar señal I/Q del enlace', ('Experimento digital',),
                                        'Secuencia I/Q', 'Usá el informe de Simular enlace digital. Elegí una señal guardada, por ejemplo Transmitida u Observada por el receptor.'),
    'design_rc': Operation(FILTERS, 'Diseñar filtro RC', (), 'Sistema analógico H(s)',
                           'Cargá R en Ω y C en F. Las etapas multiplican el orden del filtro.'),
    'discretize_bilinear': Operation(FILTERS, 'Discretizar por bilineal', ('Sistema analógico H(s)',),
                                     'Sistema digital H(z)', 'Indicá el período de muestreo positivo en segundos.'),
    'fixed_realize': Operation(DSP, 'Realizar filtro en punto fijo', ('Secuencia temporal discreta', 'Sistema digital causal'),
                                'Realización cuantizada', 'Definí bits enteros, bits fraccionarios, redondeo y desborde. Los valores iniciales aceptan fracciones exactas.'),
    'fixed_signal': Operation(DSP, 'Recuperar señal de la realización', ('Realización cuantizada',),
                               'Secuencia temporal discreta', 'Podés recuperar la salida IQ o una referencia para medir el efecto de cuantizar.'),
    'state_from_transfer': Operation(STATES, 'Realizar una función de transferencia', ('Sistema H(s) o H(z) sin avance',),
                                       'Modelo de espacio de estados', 'Para H(z), usá el período físico si no consta en el resultado de origen.'),
    'state_feedback': Operation(STATES, 'Diseñar realimentación de estados', ('Modelo de espacio de estados',),
                                 'Diseño de lazo cerrado', 'Indicá un polo objetivo por estado o matrices Q y R cuadradas para LQR.'),
    'state_feedback_model': Operation(STATES, 'Recuperar modelo de lazo cerrado', ('Diseño de realimentación',),
                                       'Modelo controlado', 'Usá el modelo recuperado para simular el efecto de la realimentación.'),
    'state_simulate': Operation(STATES, 'Simular con entradas registradas',
                                 ('Modelo de espacio de estados', 'Señal temporal del canal 1'),
                                 'Trayectorias temporales', 'Agregá una señal por canal de entrada. Usá ejes compatibles y un estado inicial por variable de estado.'),
    'state_trajectory': Operation(STATES, 'Recuperar una trayectoria', ('Trayectorias de simulación',),
                                   'Señal temporal', 'Elegí familia y canal. Los canales empiezan en 1 y el primer componente de simulación es 0.'),
    'state_actuator_sensitivity': Operation(STATES, 'Medir sensibilidad en el actuador', ('Diseño de realimentación con un actuador',),
                                             'Informe de sensibilidad', 'Las frecuencias deben ser crecientes y distintas. Usá rad/s en continuo y rad/muestra en discreto.'),
    'random_iid': Operation(STATS, 'Generar muestras independientes', (), 'Secuencia aleatoria',
                             'La semilla permite repetir la realización. Cargá una frecuencia de muestreo en Hz si necesitás un reloj físico.'),
    'stat_fit': Operation(STATS, 'Ajustar una distribución', ('Secuencia temporal discreta',),
                           'Ajuste de distribución', 'Para un intervalo, declará observaciones independientes. El número de ensayos corresponde al ajuste binomial.'),
    'psd': Operation(STATS, 'Estimar densidad espectral', ('Secuencia temporal discreta',),
                     'Densidad espectral de potencia', 'Bartlett usa ventana rectangular y cero solape. El periodograma usa un segmento. Beta corresponde a Kaiser.'),
    'monte_carlo_fir': Operation(STATS, 'Simular la marginal del proceso filtrado',
                                  ('Ajuste normal', 'Filtro FIR causal', 'Secuencia filtrada', 'Densidad espectral de esa secuencia'),
                                  'Campaña Monte Carlo', 'El ajuste, el filtro, el registro y su espectro deben provenir del mismo estudio.'),
    'bootstrap_uncertainty': Operation(STATS, 'Estimar incertidumbre por remuestreo', ('Secuencia temporal discreta',),
                                        'Intervalo de incertidumbre', 'Con datos independientes usá un bloque de una muestra. Para dependencia usá bloques más largos.'),
}

LIVE_ROLES = {
    'stream': 'En vivo', 'resource': 'Preparación', 'replay': 'Reproducción', 'record': 'Estudio de registro',
}
_LIVE_DETAILS = {
    'stream': 'procesa muestras o analiza ventanas',
    'resource': 'entrega un recurso para un bloque en vivo',
    'replay': 'la señal calculada puede usarse como entrada en vivo',
    'record': 'ejecutá el cálculo con entradas finitas',
}


def operation_mode(key):
    if key in LIVE_OPERATIONS:
        return 'stream'
    if key in LIVE_RESOURCES:
        return 'resource'
    if key in REPLAY_SOURCES:
        return 'replay'
    return 'record'


def live_role(key):
    mode = operation_mode(key)
    return f'{LIVE_ROLES[mode]} · {_LIVE_DETAILS[mode]}'


SEARCH_TERMS = {
    'dft': 'fft transformada ventana bins espectro frecuencia',
    'idft': 'ifft inversa reconstruccion tiempo',
    'compare': 'diferencia comparar error alineacion residual',
    'design_fir': 'pasabajo pasabajos pasaaltos pasabanda coeficientes ventana hamming kaiser',
    'apply_fir': 'convolucion respuesta al impulso filtrar',
    'signal_gain': 'ganancia escala multiplicador offset continua rotacion iq',
    'signal_sum': 'sumador combinar mezcla',
    'signal_product': 'multiplicador enventanar ventana producto puntual',
    'signal_window': 'ventana coeficientes hann hamming kaiser apodizacion',
    'signal_taper': 'enventanar ventana repetir periodicamente modulacion amplitud',
    'spectral_filter': 'filtro ideal respuesta frecuencia máscara FFT multiplicar espectro IFFT ventana SDR',
    'signal_convolution': 'convolucion lineal circular impulso',
    'signal_correlation': 'correlacion retardo conjugacion circular normalizada',
    'exp_generate': 'fuente tono chirp iq pulso prbs mls',
    'exp_convert': 'mezclar desplazar frecuencia remuestrear diezmar interpolar',
    'exp_stft': 'espectrograma ventana tiempo frecuencia',
    'exp_wavelet': 'dwt escala descomposicion denoise daubechies haar',
    'exp_filter': 'filtrar iir fir sos respuesta memoria tiempo',
    'rf_match': 'smith impedancia puerto cuarto onda stub',
    'rf_cascade': 'parametros s touchstone multipuerto dos puertos',
    'rf_flat_link': 'friis potencia snr eb n0 enlace',
    'communications_link': 'modulacion psk qam bpsk awgn iq',
    'communications_compare': 'ber ser evm bit simbolo error',
    'fixed_realize': 'quantizar cuantizar cuantizacion formato iq iir fir bits redondeo',
    'state_from_transfer': 'abcd realizacion h z h s',
    'state_feedback': 'lqr polos control regulador realimentacion',
    'random_iid': 'ruido aleatorio semilla realizacion iid',
    'psd': 'welch bartlett periodograma potencia espectral v2 hz',
}


GUIDE_ROUTES = {
    'stream_generate': ('experimental_generate', 0), 'scope_time': ('sdr_capture', 0),
    'scope_frequency': ('sdr_capture', 0), 'scope_iq': ('sdr_capture', 0),
    'dft': ('basic', 'dft'), 'idft': ('basic', 'idft'), 'compare': None,
    'design_fir': ('systems', 0), 'apply_fir': ('systems', 9), 'measure': ('basic', 'measures'),
    'signal_gain': ('basic','scale'), 'signal_sum': ('basic','sum'), 'signal_product': ('signal_product',0),
    'signal_window': ('window_signal',0), 'signal_taper': ('signal_product',0),
    'spectral_filter': ('frequency_filter',0),
    'signal_convolution': ('basic','convolve'), 'signal_correlation': ('correlation',0),
    'rf_match': ('rf', 'line'), 'rf_cascade': ('rf', 'network'), 'rf_flat_link': ('rf', 'link'),
    'communications_link': ('communications', 'link'), 'communications_from_rf': ('communications', 'link'),
    'communications_compare': ('communications', 'measure'), 'communications_signal': ('communications', 'link'),
    'design_rc': ('systems', 2), 'discretize_bilinear': ('course_tools', 'convert'),
    'fixed_realize': ('sampling', 5), 'fixed_signal': ('sampling', 5),
    'state_from_transfer': ('state_space', 'analysis'), 'state_feedback': ('state_space', 'analysis'),
    'state_feedback_model': ('state_space', 'analysis'), 'state_simulate': ('state_space', 'simulation'),
    'state_trajectory': ('state_space', 'simulation'), 'state_actuator_sensitivity': ('system_analysis', 0),
    'random_iid': ('random', 'generate'), 'stat_fit': ('random', 'statistics'), 'psd': ('fourier', 7),
    'monte_carlo_fir': ('statistical_experiment', 'campaign'),
    'bootstrap_uncertainty': ('statistical_experiment', 'bootstrap'),
    'exp_generate': ('experimental_generate', 0), 'exp_interval': ('signal_editor', 0),
    'exp_convert': ('sdr_capture', 0), 'exp_measure': ('basic', 'measures'), 'exp_normalize': ('basic', 'measures'),
    'exp_wavelet': ('experimental_wavelet', 0),
    'exp_stft': ('dsp_extensions', 'stft'),
    'exp_filter': ('systems', 9),
}
