# Registros experimentales y flujos

En **Ingeniería experimental → Generar registro experimental**, elegí la forma de la señal. El formulario muestra los campos de esa forma. Todos los generadores registran el índice inicial, el tiempo de esa muestra, Fs y la unidad de amplitud. El resultado aparece con el reloj físico en la tabla y el gráfico. Desde **Usar señal en…**, otra herramienta recibe la secuencia discreta con su reloj original.

En **Flujos → Añadir operación → Ingeniería experimental**, elegí cómo preparar un registro. Las etapas usan el esquema de proyecto existente y dejan cada salida bajo sus entradas de origen. Podés combinar estas etapas con DFT, PSD, simulación y otros nodos compatibles.

| Etapa | Parámetros y resultado |
| --- | --- |
| Generar registro experimental | La forma puede ser un tono, varios tonos, un chirp, una envolvente, un pulso, una ráfaga, PRBS o MLS. Fs y la cantidad de muestras definen el registro |
| Seleccionar un intervalo | Los límites son desplazamientos desde la primera muestra. El límite final queda excluido. Se conservan el índice, tiempo, unidades y referencia de RF de cada muestra seleccionada |
| Convertir frecuencia y tasa | DDC mezcla antes del cambio de tasa y DUC mezcla después. La tasa final es Fs·L/M. El informe de procedencia registra el filtro antialias y la fase de la rejilla |
| Filtrar un registro por bloques | Aplica un sistema digital causal guardado en el proyecto. La memoria del filtro se conserva entre bloques. La salida guarda el estado final y el reloj original |
| Medir un registro | Calcula medidas del registro finito. El control de picos limita la lista de máximos locales. Los cruces por cero se calculan en la componente elegida |
| Normalizar un registro | Ajusta pico, energía o potencia media a un objetivo positivo. El resultado es adimensional y conserva el mismo reloj |
| Analizar o reconstruir con STFT | Devuelve la reconstrucción, el espectro complejo o la densidad bilateral de una ventana. La numeración empieza en uno. Dejá longitud, solapamiento y NFFT en automático para adaptarlos al registro |
| Reconstruir o reducir ruido con wavelets | Produce una señal completa o una banda reconstruida. El modo de reducción de ruido admite una referencia limpia para medir el error |
| Estimar densidad espectral | El estimador PSD del área de estadística conserva la calibración de la densidad por Hz y la tasa registrada |

## Ejemplo reproducible

El [flujo de ejemplo](examples/experimental-ddc.json) genera un tono complejo de 1.024 Hz con Fs de 8.192 Hz. Toma un intervalo de 112 muestras y mueve el tono a banda base mediante DDC. El diezmado por dos deja 56 muestras a 4.096 Hz. Después calcula la PSD y verifica la potencia de la señal normalizada.

Abrí la definición desde el Constructor de flujos o ejecutala en la consola.

```text
python -m signallab_pc project workflow --definition docs/engineering/phase_10/examples/experimental-ddc.json --validate-only
python -m signallab_pc project workflow --definition docs/engineering/phase_10/examples/experimental-ddc.json --output experimento.slproj
```

La prueba matemática contrasta la DDC con un oscilador analítico y la convolución directa con un FIR sinc con ventana Kaiser. También comprueba el centro de RF de la salida y el cambio exacto de tasa. Python y CLI produjeron cuatro señales idénticas y el mismo informe de medidas tras reabrir el proyecto. La prueba de escritorio contrastó todas las muestras de un chirp con la integral analítica de su frecuencia instantánea.

La validación previa detecta relojes faltantes, frecuencias fuera de Nyquist, intervalos inválidos y presupuestos insuficientes. Un flujo finito guarda cada resultado para repetir el estudio. El monitor en vivo recibe muestras de un SDR, un generador o una grabación y observa una rama del diagrama. La fuente se configura en su bloque.

## De un diseño de filtro a muestras en vivo

1. Diseñá el FIR o IIR en su herramienta y elegí **Usar filtro en… → Aplicar en Flujos…**. El constructor inserta **Filtrar por bloques** y conecta el filtro guardado. Si hay una fuente temporal seleccionada, la conecta a la entrada de muestras.
2. Para partir de una **H(ω) discreta por tramos**, elegí **Diseñar FIR por ventana…** desde el resultado. La herramienta invierte un período de H(ω) en los índices elegidos. Indicá L, la ventana y el retardo para obtener H(z). El período, si se declaró en el origen, debe coincidir con la Fs de la entrada que llegue al filtro.
3. Seleccioná la fuente en el diagrama y elegí SDR o reproducción con Fs. Marcá el bloque de filtrado como salida del monitor para ver muestras o conectá una DFT para consultar el espectro.

El estado del filtro se conserva entre bloques contiguos. El enventanado limita la duración de la respuesta y cambia la transición del ideal. La Biblioteca incluye las convenciones de cada parámetro desde **Ayuda de la etapa (F1)**. Podés repetir el recorrido con el tono virtual antes de conectar un equipo. [Prueba de referencia con RTL-SDR](USABILITY_CONSOLIDATION.md#prueba-de-recepción-en-windows)

La admisión de un flujo experimental estima también el espacio transitorio de sus motores (ventanas STFT, coeficientes wavelet, memoria del filtro, NCO y remuestreador), además de las señales retenidas y entradas decodificadas. El campo histórico `estimated_retained_and_decoded_bytes` del recibo conserva su nombre por compatibilidad e incluye esta estimación adicional en los nodos experimentales. Las reservas exteriores contabilizan solamente sus propias asignaciones; el motor controla su espacio de trabajo sin descontarlo dos veces. La comparación independiente utiliza el mismo estimador que la comparación dentro del proyecto. No se trata de una cuota de memoria del proceso.

La validación previa de wavelets comprueba la profundidad admisible para la longitud y familia seleccionadas. Si se incorpora una referencia limpia, además de la rejilla y las unidades se comprueban su representación, calibración y centro de frecuencia. Una señal con otro contexto no puede presentarse como referencia directamente equivalente.

Para registrar una fuente externa I/Q, importá el binario a SigMF con su metadata explícita o abrí un SigMF existente. Luego **Cargar intervalo** (escritorio) o `experiment sigmf-import` (CLI) guarda el intervalo como señal de proyecto con una referencia verificada como padre. Usá esa señal como entrada del Constructor de flujos. El flujo se reproduce con las muestras persistidas aunque se mueva el archivo original. Introducir una ruta arbitraria en la definición del flujo no está permitido: la recuperación de otro intervalo o de otra grabación requiere una selección expresa y verificación previa de las huellas. Esto delimita la importación de archivos y el flujo finito sin ejecutar accesos externos por abrir un proyecto ni repetir un estudio.

Para usar sólo el NCO y mezclador, seleccioná DDC o DUC con L=M=1. El filtro polifásico se convierte en la identidad y el oscilador conserva su fase entre bloques. DDC mueve un tono de frecuencia positiva hacia cero; DUC usa el signo opuesto. El filtrado causal por bloques admite realizaciones BA y SOS de un sistema digital del proyecto.

```text
python -m signallab_pc experiment filter-record --session experimento.slproj --record ID --system-record ID_H --block-size 8192 --output filtrado.slproj
```

La integración de STFT y filtrado pasó 48 comprobaciones dirigidas de flujo, tiempo–frecuencia, DSP incremental y CLI en Windows. Se verificaron dos ventanas rectangulares de cuatro muestras contra sumas directas usando tiempos físicos, la integral de la densidad y la PSD, y la reconstrucción completa. Para un IIR de primer orden se contrastaron tres bloques de tamaños 3, 3 y 2 contra la recurrencia causal y se comprobó el estado final. El NCO con cambio unitario de tasa se contrastó mediante una exponencial analítica. Los resultados CLI se reabrieron desde proyectos y conservaron los valores y metadatos del flujo.
