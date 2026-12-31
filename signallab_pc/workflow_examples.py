"""Built-in study definitions and their reproducible scientific guides."""

from pathlib import Path


ROOT = Path(__file__).parent / 'assets/library/workflows'
HELP_ARTICLE = 'reference:Flujos de proyecto'
RF_STUDY = 'rf-digital-link'


def sections():
    studies = {
        'communications-comparison': (
            'Medir errores en BPSK', 'Comunicaciones digitales', False, (('communications','link'),),
            ('Qué se compara', 'Dos enlaces envían los mismos 32 bits con BPSK. El segundo rota π rad cada símbolo.'),
            ('Referencia matemática', 'Los símbolos de BPSK son ±1. La rotación los cambia de signo. Para |s|=1, |−s − s|=2; la EVM normalizada es 200 %.'),
            ('Cómo usar el flujo', 'Ejecutá el ejemplo. En Resultados, abrí la comparación y consultá las corridas desde Recorrido.'),
            ('Qué debería aparecer', 'Con sincronismo ideal, receptor sin corrección de fase y canal sin ruido, el enlace de referencia mide BER=SER=0. El enlace rotado mide BER=SER=1.'),
            ('Cómo interpretarlo', 'BER y SER son proporciones. En BPSK hay un bit por símbolo. Una detección con compensación de fase daría otras tasas de error.'),
        ),
        RF_STUDY: (
            'De una red RF a BPSK', 'RF y microondas', True, (('rf','network'),('communications','link')),
            ('Qué se calcula', 'Compara el presupuesto de un enlace de 100 MHz con y sin adaptación de una carga real de 100 Ω. Usa la potencia recibida para configurar el ruido en un receptor BPSK.'),
            ('Datos del ejemplo', 'Elegí el atenuador Touchstone de la guía, con |S₂₁| = 0,5, o una red de dos puertos verificada que cubra 99,998 a 100,002 MHz. La fuente es de 50 Ω. El enlace envía 128 bits a 2000 bit/s.'),
            ('Referencia matemática', 'La sección de cuarto de onda usa Zₜ = √(50 × 100) Ω en la portadora. Eb/N₀ = Pᵣ/(RᵦN₀), con potencia recibida Pᵣ en W, tasa Rᵦ en bit/s y densidad N₀ en W/Hz.'),
            ('Cómo usar el flujo', 'Elegí la entrada y ejecutá. En Resultados, seguí el presupuesto y el experimento desde Recorrido. El ejemplo Espectro de un enlace I/Q reutiliza ese experimento.'),
            ('Cómo interpretarlo', 'La calibración aproxima el canal RF como plano en 4 kHz. Requiere una red pasiva con datos suficientes y ganancia dentro de la tolerancia en esa banda. La BER medida sobre 128 bits es una observación finita.'),
        ),
        'link-fourier': (
            'Espectro de un enlace I/Q', 'Series y transformadas de Fourier', True, (('basic','dft'),),
            ('Qué se calcula', 'Selecciona la forma de onda I/Q con ruido del experimento y verifica si la DFT y su inversa reconstruyen el registro con sus coordenadas y su reloj.'),
            ('Cómo usar el flujo', 'Ejecutá primero De una red RF a BPSK. Al abrir este ejemplo, elegí el informe del enlace BPSK en Entradas. Ese informe es el experimento digital y contiene las referencias a las señales guardadas. En Resultados, abrí la comparación y el espectro desde Recorrido.'),
            ('Referencia matemática', 'La fase se refiere a n. X[k] = Σ x[n] exp(−j·2πkn/N). El eje centrado es ω = 2πk/N en rad/muestra.'),
            ('Qué debería aparecer', 'Para el caso de RF hay 1097 muestras a 16 000 muestras/s. La reconstrucción conserva el índice inicial y el reloj. El máximo de la diferencia debe quedar cerca del error de redondeo.'),
            ('Cómo interpretarlo', 'El resultado usa todos los bins de la observación finita. La diferencia mide reconstrucción numérica. Conservá el experimento y su presupuesto al guardar para reproducir el estudio.'),
        ),
        'statistical-filter-study': (
            'Filtrado e incertidumbre', 'Estadística y estimación', False,
            (('random','generate'),('statistical_experiment','bootstrap'),('statistical_experiment','campaign')),
            ('Qué se calcula', 'Filtra 512 observaciones gaussianas IID a 32 muestras/s con un FIR real. Estima el espectro y compara dos formas de estudiar la incertidumbre de la varianza.'),
            ('Referencia matemática', 'Para la entrada independiente, σ²ᵧ = σ²ₓ Σ b[k]² en el tramo válido. La integral de la PSD del ejemplo debe coincidir con Σ(y[n] − ȳ)²/N en V².'),
            ('Cómo usar el flujo', 'Ejecutá el ejemplo y abrí los registros de Monte Carlo y bootstrap desde Recorrido. La señal filtrada conserva 510 muestras. La PSD está expresada en V²/Hz.'),
            ('Cómo interpretar Monte Carlo', 'Los datos simulados siguen la marginal gaussiana obtenida del ajuste y del FIR. El intervalo es condicional a ese ajuste.'),
            ('Cómo interpretar bootstrap', 'Se remuestrean tramos contiguos de las observaciones filtradas para conservar parte de su dependencia temporal. El intervalo depende del registro y de la longitud de bloque.'),
        ),
        'rc-filter-spectrum': (
            'De un circuito RC a un espectro discreto', 'Diseño de filtros FIR e IIR', False,
            (('systems',2),('course_tools','convert'),('basic','dft'),('basic','measures')),
            ('Qué se calcula', 'Discretizá un pasabajos RC, aplicalo a un tono complejo y medí la salida tanto en el tiempo como en frecuencia. El ejemplo no requiere una entrada externa.'),
            ('Datos', 'R = 1000 Ω, C = 0,5 µF y T = 1 ms. El tono tiene 64 muestras, amplitud 0,5 y frecuencia 125 Hz. El filtro trabaja con bloques de 11 muestras.'),
            ('Relación matemática', 'H(s) = 1/(1 + RCs)\nH(z) = (1 + z^(-1))/2\ny[n] = (x[n] + x[n-1])/2'),
            ('Cómo usar el flujo', 'Ejecutá el ejemplo y abrí «y» y «spectrum» en Resultados. En el diagrama, «rc» y «digital» son los resultados intermedios que determinan el filtro.'),
            ('Qué debería aparecer', 'La salida tiene 64 muestras a 1000 Hz. Al comenzar con memoria cero, la primera muestra vale 0,25. El pico cae en k = 8, o π/4 rad/muestra. Pasada la primera muestra, el módulo se mantiene en 0,5·cos(π/8).'),
            ('Condiciones de validez', 'La conversión usa la bilineal sin predeformación y el filtro empieza en reposo. El pequeño aporte de la primera muestra a los otros bins corresponde al transitorio inicial.'),
        ),
        'tone-branch-mixing': (
            'Combinar ramas y medir el espectro', 'Series y transformadas de Fourier', False,
            (('signal_product',0),('basic','sum'),('basic','dft')),
            ('Qué se calcula', 'Generá un tono real. Duplicá su amplitud en una rama y sumala con la original. Multiplicá la suma por el tono original y leé las nuevas componentes espectrales.'),
            ('Datos', 'Tono de 1 kHz y amplitud 1, Fs de 8 kHz, 8 muestras, factor de amplitud 2 y desplazamiento cero.'),
            ('Relación matemática', 'x[n] = cos(πn/4)\nSuma = 3x[n]\nProducto = 3x[n]² = (3/2)(1 + cos(πn/2))'),
            ('Cómo usarlo', 'Ejecutá el ejemplo y abrí «producto» y «espectro». Para observar las ramas en vivo, seleccioná «tono» y elegí Usar generador como fuente en vivo.'),
            ('Qué debería aparecer', 'La DFT sin normalizar da X[0]=12 y X[−2]=X[2]=6. Esos dos bins corresponden a −2 y 2 kHz. Los demás quedan cerca de cero.'),
            ('Condiciones de validez', 'La identidad del coseno se evalúa sobre una ventana de un período del tono. El pico de 2 kHz cae dentro de Nyquist y en un bin exacto.'),
        ),
        'repeated-window-spectrum': (
            'Enventanar por segmentos y medir el espectro', 'Series y transformadas de Fourier', False,
            (('window_signal',0),('signal_product',0),('basic','dft')),
            ('Qué se calcula', 'Generá una Hann de cuatro coeficientes y aplicala sobre una señal de nivel constante. La DFT permite observar las componentes que introduce el enventanado repetido.'),
            ('Relación matemática', 'w[n] = (1 - cos(2*pi*n/4))/2\ny[n]=x[n]*w[n]'),
            ('Datos', 'Ocho muestras de nivel 1 a 8 kHz. La ventana usa malla periódica, comienza en n=0 y se repite cada cuatro muestras.'),
            ('Cómo usarlo', 'Ejecutá el flujo. Abrí «ventana» y «enventanada» para comparar sus índices. En vivo, seleccioná «nivel» como generador y «espectro» como salida de análisis.'),
            ('Qué debería aparecer', 'La señal enventanada contiene [0, 0.5, 1, 0.5] dos veces. La DFT tiene 4 en k=0, −2 en k=±2 y cero en los demás bins, salvo redondeo.'),
            ('Condiciones de validez', 'El período de cuatro muestras corresponde a una componente de 2 kHz. Se refiere al reloj de la señal. La ventana también puede reemplazarse por coeficientes guardados.'),
        ),
    }
    return [dict(title=title, article_id='study:'+key, route=None, category=category, content_kind='example', tools=tools,
                 study=key, study_bindings=bindings, blocks=list(blocks), related=[(HELP_ARTICLE, 'Flujos de proyecto')])
            for key, (title, category, bindings, tools, *blocks) in studies.items()]


def definition(key):
    from .input_files import read_json
    from .workflow_application import MAX_DOCUMENT_BYTES, WorkflowDefinition

    if not any(section['study'] == key for section in sections()):
        raise ValueError('El ejemplo de flujo no está disponible en la biblioteca.')
    return WorkflowDefinition(read_json(ROOT / (key+'.json'), max_bytes=MAX_DOCUMENT_BYTES))
