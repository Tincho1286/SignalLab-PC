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
            ('Cómo usar el flujo', 'Ejecutá primero De una red RF a BPSK. Acá elegí el informe del experimento, que tiene la forma de onda guardada por separado. En Resultados, abrí la comparación y el espectro desde Recorrido.'),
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
