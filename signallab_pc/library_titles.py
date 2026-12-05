"""Short editorial titles and subject groups; identifiers and search aliases stay stable."""
TOPICS=('Primeros pasos','Señales','Convolución y correlación','Sistemas','Filtros','Fourier y espectros','Laplace y Z','Muestreo','Señales aleatorias','Métodos numéricos y CAS','Comunicaciones','Estadística y estimación','RF y microondas','Ingeniería experimental','Flujos')
CONCEPT_CATEGORIES={
 'Interfaz de trabajo':0,
 'Gráficos y cursores':0,
 'Valores por continuidad':0,
 'Glosario: siglas y palabras frecuentes':0,
 'Señal, eje y dominio':0,
 'Energía, potencia y valor eficaz':1,
 'Sistemas LTI y convolución':3,
 'Fourier: serie, DTFT, DFT y FFT':5,
 'Laplace, Z, polos y región de convergencia':6,
 'Muestreo, reconstrucción y aliasing':7,
 'Fase y retardo de grupo':8,
 'Espacio de estados: qué representan las matrices':8,
 'FIR, IIR y especificaciones de diseño':9,
 'Filtros ideales y funciones por tramos':9,
 'Detección y estimación: dos preguntas distintas':12,
 'Realizaciones, estacionariedad y ergodicidad':12,
 'Correlación, covarianza y densidad de potencia':12,
 'Modelos aleatorios y alcance del programa':12,
}
SHORT={
 'tool:course_tools:band':'Medir un espectro',
 'tool:basic:shift':'Desplazar x[n]',
 'tool:basic:reverse':'Invertir el índice n',
 'tool:basic:scale':'Escalar x[n]',
 'tool:basic:parity':'Partes par e impar de x[n]',
 'tool:time_transform:1':'Desplazar x(t)',
 'tool:time_transform:2':'Invertir el tiempo t',
 'tool:time_transform:3':'Escalar x(t)',
 'tool:time_transform:4':'Partes par e impar de x(t)',
 'tool:time_transform:0':'Transformar x(t)',
 'reference:Glosario: siglas y palabras frecuentes':'Glosario',
 'reference:Detección y estimación: dos preguntas distintas':'Detección y estimación',
 'reference:Realizaciones, estacionariedad y ergodicidad':'Estacionariedad y ergodicidad',
 'reference:Correlación, covarianza y densidad de potencia':'Correlación y espectro',
 'reference:Laplace, Z, polos y región de convergencia':'Polos y convergencia',
 'reference:Espacio de estados: qué representan las matrices':'Matrices de estado',
 'reference:Modelos aleatorios y alcance del programa':'Modelos aleatorios',
 'reference:Coeficientes · constantes, pi y notación científica':'Coeficientes y constantes',
 'reference:DiracDelta · impulso continuo por posición y peso':'DiracDelta: posición y peso',
 'reference:Where y condiciones · funciones por tramos':'Funciones por tramos',
 'tool:system_analysis:0':'Analizar H(s) y H(z)',
 'tool:state_space:analysis':'Analizar estados',
 'tool:state_space:discretize':'Discretizar estados',
 'tool:state_space:simulation':'Simular estados',
 'tool:state_space:frequency':'Respuesta MIMO',
 'tool:frequency_filter:0':'Filtros definidos en frecuencia',
 'tool:fir_window:0':'Enventanar h[n]',
 'tool:rational_resampling:0':'Cambiar tasa de muestreo',
 'tool:fourier:0':'DTFT y DFT superpuestas',
 'tool:course_tools:convert':'Conversión analógico-digital',
 'tool:course_tools:mapping':'Relación entre Ω, ω y T',
 'tool:random_model:model':'Modelos AR, MA y ARMA',
 'example:fourier-envolvente-hiperbolica':'Envolvente hiperbólica',
 'example:laplace-anticausal':'Laplace anticausal',
 'example:z-impulso-desplazado':'Z de un impulso desplazado',
 'example:z-anticausal':'Z de una secuencia izquierda',
 'example:sistema-estable-anticausal':'Sistema estable anticausal',
 'example:ventana-rectangular-dtft':'DTFT de una ventana rectangular',
 'example:recurrencia-prehistoria':'Recurrencia con memoria inicial',
 'example:edo-impulso-origen':'Salto por un impulso',
 'study:rc-filter-spectrum':'Del circuito RC al espectro',
 'study:repeated-window-spectrum':'Enventanar y medir el espectro',
 'workflow-block:signal_taper':'Aplicar una ventana',
 'workflow-block:random_iid':'Generar muestras independientes',
 'workflow-block:exp_measure':'Medir picos y potencia I/Q',
 'workflow-block:exp_normalize':'Normalizar un registro',
 'workflow-block:exp_wavelet':'Wavelets: reconstrucción y ruido',
 'workflow-block:fixed_signal':'Recuperar señal en punto fijo',
 'workflow-block:monte_carlo_fir':'Monte Carlo de un proceso filtrado',
 'workflow-block:rf_flat_link':'Presupuesto de enlace desde una red',
}


def topic(category):
    from .library_catalog import CATEGORIES
    return TOPICS[(0,1,1,3,2,5,6,7,3,4,3,5,8,9,12,10,11,13,14)[CATEGORIES.index(category)]]


def apply(sections):
    aliases = {
        'tool:basic:dft': ['Cantidad de muestras DFT', 'Longitud DFT', 'Longitud FFT', 'Puntos FFT', 'Relleno con ceros DFT'],
        'tool:course_tools:fft': ['Ventanas DFT', 'Zero-padding', 'Relleno con ceros', 'Resolución frecuencial', 'Separación entre bins'],
        'tool:course_tools:band': ['Energía en una banda', 'Energía espectral por banda'],
        'tool:transform_lab:laplace': ['Laplace directa', 'Laplace inversa', 'Transformada inversa de Laplace'],
        'tool:transform_lab:z': ['Z directa', 'Z inversa', 'Transformada Z inversa', 'Antitransformada Z'],
    }
    for section in sections:
        section['original_title']=section['title']
        section['title']=SHORT.get(section['article_id'],section['title'].removeprefix('Ejemplo: '))
        section['topic']=topic(section['category'])
        if section['article_id'] in aliases:section['search_aliases']=aliases[section['article_id']]
    by_id={s['article_id']:s for s in sections}
    for section in sections:
        if section.get('examples'):section['examples']=[(identifier,by_id['example:'+identifier]['title']) for identifier,_ in section['examples']]
