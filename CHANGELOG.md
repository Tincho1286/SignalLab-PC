# Historial de cambios

## 3.0.1 · Stable

La biblioteca enlaza guías y definiciones. Los 48 bloques de Flujos incluyen ejemplos de conexión. Las etiquetas con errores ocupan el ancho del editor en los formularios apilados. El actualizador admite versiones posteriores firmadas sin exigir pasos intermedios. [Notas e instalación](docs/releases/v3.0.1.md)

## 3.0.0 · Stable

La primera estable de la serie 3.0 reúne las 12 fases del plan de SignalLab Engineering. Integra simulación, análisis, medición y flujos reproducibles en un mismo proyecto. Con esta entrega termina el mantenimiento de 2.0.x. [Notas y actualización](docs/releases/v3.0.0.md)

## 3.0.0-rc.3 · Preview

Los avisos de Flujos identifican el bloque, la conexión y el campo que necesita corrección. El borde ámbar también destaca las entradas inválidas en las herramientas independientes. Las guías de 48 bloques explican entradas, salidas y conexiones. Se corrigieron cálculos de Fourier, Laplace y Zoom FFT, la navegación por el escritorio y el menú de herramientas.

[Guía de prueba y actualización](docs/releases/v3.0.0-rc.3.md)

## 3.0.0-rc.2 · Preview

La segunda candidata de la serie 3.0 mejora la precisión de las transformadas, la visualización de señales y la continuidad del monitoreo SDR. La rotación de la clave de firma requiere una instalación manual desde RC1.

[Novedades y guía de aceptación](docs/releases/v3.0.0-rc.2.md)

## 3.0.0-rc.1 · Preview

El Administrador de canales permite importar matrices y procesar registros sincronizados. El espectrograma conserva el reloj y aporta un perfil DTMF. Las series de Fourier, los estimadores de potencia y la transformada Z mejoran la precisión en registros con desplazamientos grandes.

[Novedades y guía de aceptación](docs/releases/v3.0.0-rc.1.md)

## 2.9.11 · Preview

El actualizador de la serie 2.9 reconoce las versiones candidatas de 3.0. Para llegar a RC1 desde 2.9.10, instalá esta actualización y repetí la búsqueda de preliminares.

[Actualización de transición](docs/releases/v2.9.11.md)

## 2.9.10 · Preview

- **Gráficos.** La figura permite elegir las representaciones y resultados disponibles en la herramienta. El selector del gráfico y el de la herramienta comparten la selección. En una ventana baja se pueden desplegar los controles sin quitar espacio al gráfico por defecto.

[Novedades](docs/releases/v2.9.10.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.10)

## 2.9.9 · Preview

- **Fourier.** Inicio y Final controlan la rejilla de evaluación y el intervalo visible. DFT / FFT muestra el método Numérico como opción fija.
- **Registros numéricos.** Las series de Fourier reúnen todos los coeficientes calculados en una pestaña de la herramienta. Las transformadas con salida numérica enlazan el informe con su registro completo.
- **Álgebra.** Z, Fourier, Laplace, las series y otras herramientas comparten la expansión exacta de productos y potencias trigonométricas e hiperbólicas cuando sus tablas pueden resolverlos. Se preservan el soporte, las regiones de convergencia y los espectros de líneas.

[Novedades](docs/releases/v2.9.9.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.9)

## 2.9.8 · Preview

- **Transformadas.** Método y dirección comparten el encabezado. Laplace y Z ahora permiten evaluar la transformada directa numéricamente.
- **Resultados.** Los informes resumen los coeficientes y las muestras calculadas. La tabla Valores conserva el registro completo.
- **Biblioteca.** Las guías explican Automático, Algebraico y Numérico en las herramientas que los ofrecen.

[Novedades](docs/releases/v2.9.8.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.8)

## 2.9.7 · Preview

- **Escritorio.** Las herramientas se crean al abrirlas y conservan el formulario para las siguientes aperturas. La transición prepara la vista nueva dentro del escritorio y pinta el fondo con el color del tema.
- **Temas.** Se corrigió el error de repintado que afectaba a Monte Carlo y Bootstrap al cambiar de tema.
- **Flujos.** El constructor se puede maximizar y conserva ese estado al recuperarlo después de minimizarlo.

- **Métodos de cálculo.** Las herramientas compatibles ofrecen Automático, Algebraico y Numérico. Automático intenta resolver algebraicamente durante 30 segundos y señala la aproximación si recurre al método numérico.

[Novedades](docs/releases/v2.9.7.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.7)

## 2.9.6 · Preview

- **Biblioteca.** Guías por herramienta y variante, ayuda de los campos mediante F1, ejemplos cargables y referencias del CAS y Flujos.
- **Escritorio.** La pantalla de carga prepara todos los formularios y el escritorio los reutiliza desde la primera apertura.
- **SDR.** Rango vertical automático estable o manual en todas las vistas, historial continuo del waterfall y trazas legibles en espectros densos.

[Novedades](docs/releases/v2.9.6.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.6) · [Guía de revisión](docs/engineering/phase_11/OWNER_ACCEPTANCE_2.9.6.md)

## 2.9.5 · Preview

- **Recepción Pluto.** Un anillo de memoria compartida reduce las copias de bloques CS8 y CS16. El informe distingue desbordamientos, descartes en la aplicación y actualizaciones gráficas omitidas.
- **Espectro SDR.** Mayor resolución automática en banda ancha, escala dBFS para fuentes que declaran su escala completa y trazas instantánea, promediada y de pico reciente. La Biblioteca describe los ajustes de cada campo.
- **Escritorio.** Menor carga al arrancar y al actualizar catálogos, con mejoras de repintado de cursores y manejo de gráficas extensas.

[Novedades](docs/releases/v2.9.5.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.5) · [Guía de revisión](docs/engineering/phase_11/OWNER_ACCEPTANCE_2.9.5.md)

## 2.9.4 · Preview

- **Formularios.** Títulos encima de los editores compuestos, distribución de ancho completo y revisión de campos de entrada.
- **Resultados.** Tiempo de cálculo junto al contador inferior derecho, asociado al documento y omitido en las ejecuciones en vivo.
- **Escritorio.** Preparación de la primera presentación de cada herramienta durante el arranque y transición de documentos con el tema aplicado.

- **SDR.** Frecuencias con prefijos SI, navegador de banda completa, estabilidad del lienzo y recepción Pluto por memoria compartida.
- **Flujos.** Visores simultáneos accesibles y controles del eje temporal y la amplitud.
- **Resultados.** Renombrado directo, menú contextual y F2 sin alterar la procedencia.

[Novedades](docs/releases/v2.9.4.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.4) · [Guía de revisión](docs/engineering/phase_11/OWNER_ACCEPTANCE_2.9.4.md)

## 2.9.3 · Preview

- **Flujos y SDR.** Generadores continuos, visores de tiempo, espectro e I/Q y SDR virtual de ruido.
- **Escritorio.** Precarga con progreso, resaltado de botones, transparencia de paneles e informe primero.
- **Cálculo y ayuda.** Tiempo de ejecución, nombres e íconos de resultados, guías completas y coeficientes de Fourier por tramos.

[Novedades](docs/releases/v2.9.3.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.3)

## 2.9.2 · Preview

- **Escritorio.** Navegación compacta, selector de documentos abiertos y parámetros de operación agrupados.
- **Herramientas.** Formularios con mayor espacio útil, informe inicial al calcular y figuras independientes con controles más compactos.
- **CAS, Flujos y SDR.** Hoja de cálculo con entradas y salidas diferenciadas, propiedades de bloques y configuración de recepción más claras.
- **Calificación.** 2364 pruebas integrales aprobadas en cada plataforma, con instaladores y portables verificados.

[Novedades](docs/releases/v2.9.2.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.2)

## 2.9.1 · Preview

- **Fourier.** Período e inicio automáticos en las series algebraicas y numéricas.
- **Soporte de las expresiones.** El análisis bilateral es el valor inicial de Z, DTFT, Laplace, Fourier continua, convolución, correlación y energía/potencia. Se conservan las opciones especializadas y las regiones de convergencia.
- **Gráficos.** Corrección de deformaciones del repintado de cursores en escalas fraccionarias, sin recalcular las curvas.
- **Correlación.** Los productos de armónicos con períodos comunes se evalúan exactamente mediante ortogonalidad.
- **Calificación.** 2.357 pruebas aprobadas por plataforma, con distribución y transición desde 2.9.0 verificadas.

[Novedades](docs/releases/v2.9.1.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.1)

## 2.9.0 · Preview

- **Fourier y álgebra.** Coeficientes exactos de Fourier discreta, espectros DTFT de tonos bilaterales por propiedades y correcciones de periodicidad, deltas y valores principales.
- **CAS.** Sintaxis, argumentos, ejemplos y alias documentados; raíces extensas legibles con acceso a la forma exacta.
- **Escritorio.** Inicio, navegación, validación contextual y preparación diferida de gráficos e informes; revisión de las variantes de cada herramienta.
- **SDR y Flujos.** Cursores persistentes, constelación de escala simétrica y filtrado por ventanas mediante FFT, respuesta compleja e IFFT.
- **Calificación.** 2.351 pruebas aprobadas por plataforma; instaladores, portables y actualizador verificados.

[Novedades](docs/releases/v2.9.0.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.0)

## 2.8.8 · Preview

- **Flujos** permite cargar resultados previos directamente en los puertos compatibles, buscar operaciones por concepto y distinguir recursos preparados del procesamiento en vivo. Se agregan siete operaciones sobre señales y ventanas.
- **Escritorio** mejora el ancho de los formularios, la presentación de las especificaciones de filtros y los controles de densidad espectral.
- **Biblioteca** amplía las guías contextualizadas, los ejemplos reproducibles y las referencias científicas.
- **CAS** incorpora un formulario de raíces reales, complejas y numéricas para ecuaciones escritas en la hoja o resultados guardados.

[Novedades](docs/releases/v2.8.8.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.8)

## 2.8.7 · Preview

- Flujos configura el SDR o la reproducción en el bloque de entrada. Los resultados del proyecto se pueden añadir al diagrama desde sus acciones de reutilización.
- La ejecución en vivo incorpora DFT/IDFT, análisis espectral y estadístico, operaciones por ventanas, punto fijo y trayectorias de estados. Usa filtros y modelos previamente calculados o preparados en el diagrama.
- Pluto respeta la Fs del equipo en automático y el monitor intenta recuperar interrupciones como segmentos nuevos. TX permite elegir USB o red, consultar los canales anunciados y transmitir una ráfaga confirmada.
- Los gráficos densos recuperan detalle al hacer zoom y los cursores siguen consultando todas las muestras. El botón **Vista** reserva espacio para el indicador del menú.

[Novedades](docs/releases/v2.8.7.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.7)

## 2.8.6 · Preview

- **Recepción SDR.** Pluto drena el DMA en un hilo dedicado, con colas acotadas y transporte I/Q nativo por USB o IP. La app confirma y muestra la entrada RX seleccionada y permite elegir AGC lento, rápido o híbrido cuando el equipo lo admite.
- **Monitor.** La vista combinada de espectro y waterfall actualiza los datos sobre ejes reutilizados. El visor empieza a 30 actualizaciones por segundo, con análisis espectral independiente de la cadencia de los bloques.
- **Cancelar recepción** descarta la captura en curso. **Detener y guardar** permite terminar antes y conservar lo recibido.

[Novedades](docs/releases/v2.8.6.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.6)

## 2.8.5 · Preview

- **Vista → Escala de la interfaz** guarda el tamaño general de los controles y el texto. La escala se aplica al volver a abrir SignalLab.
- **Flujos** ajusta su ventana al espacio disponible del monitor y permite desplazar el contenido cuando la pantalla es pequeña.
- **SDR** permite seleccionar RX2 en PlutoSky. El adaptador aislado prepara las dependencias numéricas antes de abrir el flujo RTL-SDR y distingue la falta de muestras de un controlador bloqueado.

[Novedades](docs/releases/v2.8.5.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.5)

## 2.8.4 · Preview

- **Flujos** incorpora catálogo, diagrama con puertos y un inspector para editar bloques y asignar fuentes. La ejecución finita muestra resultados por bloque y el monitor SDR permite observar la entrada o una etapa compatible.
- **Recepción SDR** corrige la consulta de escala del RTL-SDR, admite CS12 y CF32 explícito y separa el filtro RF del ancho del espectro. El visor por intervalos reduce el trabajo de FFT en recepciones físicas. El camino IQ8 de Tezuka incorpora lectura anticipada para Ethernet gigabit.
- Los formularios muestran restricciones, unidades y convenciones donde se aplican. Los diagramas explicativos y el contexto extenso están en la ayuda.

[Novedades](docs/releases/v2.8.4.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.4)

## 2.8.3 · Preview

- **Recepción SDR** conserva los argumentos de detección y apertura al pasarlos al enlace nativo de SoapySDR. **Red** incorpora perfiles PlutoSDR y SoapyRemote. **Formato I/Q** ofrece Automático, CS8, CS16 y CS32 según lo que admita el controlador.
- **Flujos** permite asignar un SDR por USB o red a una entrada. El recorrido hasta el monitor muestra la fuente, las etapas y la salida seleccionada.
- Los informes incorporan fórmulas de Fourier numérica, densidades espectrales, convolución por bloques, Hilbert, cambio racional de tasa y aproximaciones de EDO y EDP. La guía de cada herramienta presenta los datos de entrada, el método, la lectura del resultado y sus condiciones.

[Novedades](docs/releases/v2.8.3.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.3)

## 2.8.2 · Preview

- **Instalar y reiniciar** solicita una única confirmación. Luego cancela los cálculos abiertos y cierra la aplicación aunque haya cambios sin guardar.
- **PlutoSDR por red** abre el receptor por dirección IP o nombre. La conexión USB mantiene la búsqueda de equipos y los campos físicos proponen valores de sintonía adecuados. El monitor informa si el equipo abre el flujo pero no entrega muestras.
- **Tezuka CS8** recibe I/Q de ocho bits por componente para el visor y para Flujos. La procedencia conserva el formato usado.

[Novedades](docs/releases/v2.8.2.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.2)

## 2.8.1 · Preview

- **Flujos** puede usar un SDR como entrada y procesar de forma continua la salida de un filtrado causal o de una conversión DDC/DUC. El monitor recibe y procesa por bloques sin crear una grabación ni imponer un plazo de captura.
- Los instaladores incluyen los módulos SDR para PlutoSDR, RTL-SDR y HackRF One. El entorno del constructor y el monitor comparten la misma configuración de dispositivos.
- La tabla de lecturas conserva su espacio al mover el cursor sobre el gráfico. Los informes de correlación, convolución y operaciones entre señales incluyen la expresión del resultado y permiten enviarla al CAS cuando está expandida.

[Novedades](docs/releases/v2.8.1.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.1)

## 2.8.0 · Preview

Ingeniería experimental con generación y mediciones, STFT y wavelets, conversión DDC/DUC, adquisición SDR virtual, grabación SigMF y captura SCPI simulada. Los registros se reutilizan en proyectos y flujos de trabajo.

[Novedades](docs/releases/v2.8.0.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.0)

## 2.7.1 · Preview

- El constructor visual configura 28 operaciones, valida sus dependencias y permite reabrir, editar o repetir los flujos guardados.
- La DFT directa permite controlar la longitud N en el formulario. La búsqueda abre el campo correspondiente y la Biblioteca muestra ejemplos de recorte, relleno y enventanado.
- Las figuras de medición comparten cursores y guías. El lugar de raíces informa K al seleccionar un polo calculado y el anillo hueco deja visibles los extremos.
- Los esquemas de ayuda se adaptan al tema. El lector conserva su posición al cambiar la paleta.

[Novedades](docs/releases/v2.7.1.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.7.1)

## 2.7.0 · Preview

Los proyectos integran flujos reproducibles, resultados con procedencia, comparación de cálculos, informes y recuperación de campañas. El intercambio de señales incluye NPY y SLBIN.

[Novedades](docs/releases/v2.7.0.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.7.0)

## 2.6.3 · Preview

- Reconstrucción muestra la función de cada método, con las muestras, el reloj y el núcleo ZOH, lineal o sinc.
- La DTFT de un registro finito entrega su suma compleja con los índices y muestras de la entrada. La fórmula también está disponible en la superposición con la DFT.
- La síntesis de Fourier continua y discreta muestra la serie con los coeficientes y el período del cálculo. Las fórmulas se pueden copiar, reutilizar o enviar al CAS.

[Novedades](docs/releases/v2.6.3.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.6.3)

## 2.6.2 · Preview

- El lugar de raíces vuelve a mostrar un cursor libre y hueco. Los botones de vistas se acomodan en varias filas y **Abrir gráfico** sigue el estudio seleccionado.
- Interpolación y ajuste usa una tabla de dos columnas fijas e informa `f(x)` para los seis métodos. La expresión se puede copiar y abrir en el CAS con su dominio.
- Sensibilidad del lazo muestra las transferencias de los canales y la relación que se usa para graficar la derivada respecto de la ganancia.

[Novedades](docs/releases/v2.6.2.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.6.2)

## 2.6.1 · Preview

- Formularios adaptados al ancho disponible, selector de ventana STFT legible y edición de Lazo de control sin superposición.
- Gráfico principal según el resultado activo, con lectura libre del puntero en el lugar de raíces.
- Área de Métodos numéricos, inversas numéricas en Laplace y Z, y guías con campos e ilustraciones.
- Sugerencia inmediata de período cuando se puede determinar para un tono elemental.

[Novedades](docs/releases/v2.6.1.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.6.1)

## 2.6.0 · Preview

Simulación de diagramas y cascadas, espacio de estados y control, cálculo numérico, EDO y EDP, transformadas racionales y nuevas operaciones del CAS.

[Novedades](docs/releases/v2.6.0.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.6.0)

## 2.5.1 · Preview

La notación `I2Q14` muestra la posición del punto binario. Se reduce el costo de mover los cursores A/B y los marcadores de polos y ceros.

[Novedades](docs/releases/v2.5.1.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.5.1)

## 2.5.0 · Preview

La aritmética Q y UQ permite comparar redondeos, acumuladores y desbordes en realizaciones de filtros. Se amplía el diseño FIR e IIR, el cambio de tasa incorpora etapas polifásicas y CIC, y el laboratorio de convertidores reúne ADC, DAC, calidad espectral, dither y sigma-delta. Los resultados se pueden guardar, reutilizar y exportar como vectores exactos para sistemas embebidos.

[Novedades](docs/releases/v2.5.0.md) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.5.0)

## 2.4.1 · Preview

La edición de redes RF incorpora matrices por frecuencia. La Biblioteca agrega ayuda contextual y ejemplos que se pueden cargar desde el Workbench. También se corrigen las figuras de reflexión, VSWR, ruido y dispositivos.

[Novedades y descargas](docs/releases/v2.4.1.md)

## 2.4.0 · Preview

El laboratorio RF permite analizar redes multipuerto, líneas, adaptación, ruido de recepción y dispositivos con un modelo cúbico. La versión integra Touchstone con proyectos, añade filtros Bessel al diseñador analógico y amplía Fourier con Zoom FFT, Chirp-Z y ventanas parametrizadas.

[Novedades y descargas](docs/releases/v2.4.0.md)

## 2.3.1 · Preview

La cabecera de resultados habilita los gráficos de Monte Carlo, bootstrap y las herramientas de filtrado estadístico cuando hay datos. Medir BER, SER y EVM muestra las tasas acumuladas y los vectores de error I/Q del tramo alineado.

[Novedades y descargas](docs/releases/v2.3.1.md)

## 2.3.0 · Preview

La ampliación del laboratorio incorpora distribuciones multivariadas, inferencia, identificación temporal y nuevos estimadores de potencia. Las campañas Monte Carlo conservan sus bloques completos y pueden retomarse. La navegación reutiliza los borradores y difiere el dibujo de los gráficos cerrados.

[Novedades y descargas](docs/releases/v2.3.0.md)

## 2.2.1 · Preview

La ventana principal y las figuras caben en el área útil de la pantalla con escalado alto. El actualizador de Linux lee los certificados de confianza del sistema, incluido el almacén de Fedora, para consultar GitHub y descargar los instaladores.

[Novedades y descargas](docs/releases/v2.2.1.md)

## 2.2.0 · Preview

El laboratorio de comunicaciones permite combinar multitrayecto, fading Rayleigh y Rician, Doppler, interferencia, pérdidas e imperfecciones de frecuencia, fase, reloj e I/Q. Los experimentos guardan cada etapa del canal y los barridos permiten comparar réplicas, retomar corridas y exportar métricas a CSV.

[Novedades, descargas y limitación de escalado](docs/releases/v2.2.0.md)

## 2.1.1 · Preview

Al cerrar una herramienta después de calcular, el catálogo conserva la disposición de sus tarjetas y los resultados siguen en el proyecto. Los botones de cierre ganaron margen dentro de las pestañas y un área de clic más amplia.

[Novedades y descargas](docs/releases/v2.1.1.md)

## 2.1.0 · Preview

El laboratorio de comunicaciones digitales reúne PSK, QAM, pulsos RC/RRC, canal AWGN, recuperación y mediciones BER, SER y EVM. El enlace completo se puede reproducir en Workbench, Python y CLI. Los barridos guardan semillas y resultados verificados, se pueden retomar y permiten exportar las métricas a CSV.

[Novedades y descargas](docs/releases/v2.1.0.md)

## 2.0.0 · Estable

El escritorio agrupa variantes en un menú fijo y presenta los errores de entrada en el formulario. Los gráficos permiten elegir una curva de referencia, recorrer muestras y vincularlas con la tabla. La Biblioteca abre la ayuda del método activo, el diseño por bandas muestra un esquema ampliado y Resultados conserva el recorrido de cada cálculo.

[Novedades completas](docs/releases/v2.0.0.md)

## 1.9.9 · Preliminar

El escritorio organiza las herramientas por área e incorpora búsqueda de variantes, documentos y resultados. Las figuras reúnen controles de escala, cursores y medidas. La Biblioteca, el CAS y los editores de fórmulas facilitan consultar la sintaxis y reutilizar cálculos. También se revisaron los flujos de diseño por bandas, Laplace, Z y muestreo.

[Novedades completas](docs/releases/v1.9.9.md)

## 1.9.6 · Estable

El motor algebraico conserva el soporte y las condiciones de convergencia al transformar señales desplazadas, por tramos o con impulsos. También se corrigieron medidas de señales continuas y discretas. Esta versión incorpora las sesiones recuperables y las mejoras de precisión y relojes de las preliminares 1.9.3 a 1.9.5.

[Novedades completas](docs/releases/v1.9.6.md)

## 1.9.5 · Preliminar

Las sesiones conservan las muestras editadas y registran cuándo dejan de corresponder a la fórmula original. La reconstrucción y el remuestreo actualizan los campos de reloj al cambiar de señal. También se corrigieron el recorte, la reutilización de relojes y la precisión de las integrales y transformadas numéricas.

[Novedades completas](docs/releases/v1.9.5.md)

## 1.9.4 · Preliminar

Las sesiones conservan las condiciones de las fórmulas y las entradas de cada canal en simulación de estados. Se corrigieron referencias temporales inventadas, un desbordamiento intermedio en el remuestreo sinc y la exportación de resultados con cadenas largas de dependencias.

[Novedades completas](docs/releases/v1.9.4.md)

## 1.9.3 · Preliminar

Las sesiones guardan los resultados y las entradas compatibles del escritorio y pueden recuperarse tras un cierre inesperado. Se corrigieron pérdidas de precisión en energía, RMS y varianza, ejes repetidos y discrepancias en los relojes de señales reutilizadas.

[Novedades completas](docs/releases/v1.9.3.md)

## 1.9.2 · Estable

La 1.9.2 muestra el aviso al iniciar cuando detecta una actualización compatible. También completa el período de las señales cuando puede determinarlo a partir de la fórmula y conserva el período de los coeficientes de una serie importada.

[Novedades completas](docs/releases/v1.9.2.md)

## 1.9.1 · Preliminar

La 1.9.1 explica qué va en cada argumento de las fórmulas. La biblioteca distingue el uso discreto y continuo de Repeat y RepeatSamples y ofrece ejemplos que se pueden copiar.

[Novedades completas](docs/releases/v1.9.1.md)

## 1.9.0 · Hotfix · Estable

La 1.9.0 Hotfix corrige las operaciones con escalones, pulsos e impulsos y amplía las transformadas de trenes de Dirac recortados o amortiguados. El editor permite cambiar cada signo del sumador. Reúne las mejoras de señales periódicas, energía y potencia, DTFT y diagramas de sistemas LTI de las versiones 1.8.19 a 1.8.27.

[Novedades completas](docs/releases/v1.9.0.md)

## 1.8.27 · Preliminar

La 1.8.27 agiliza la DTFT de secuencias con colas recíprocas y conserva sus condiciones al abrir el análisis. También calcula la potencia exacta de productos de señales continuas con dos períodos inconmensurables.

[Novedades completas](docs/releases/v1.8.27.md)

## 1.8.26 · Preliminar

La 1.8.26 corrige la potencia de cosenos discretos con fase y calcula la energía de trenes amortiguados. Las fórmulas completas se pueden reutilizar después del ajuste de amplitud o la descomposición par e impar.

[Novedades completas](docs/releases/v1.8.26.md)

## 1.8.25 · Preliminar

La 1.8.25 calcula la potencia exacta de sumas de trenes continuos aunque sus períodos no coincidan. Fourier y Laplace conservan el aporte de cada ciclo y distinguen las colas de los recortes finitos.

[Novedades completas](docs/releases/v1.8.25.md)

## 1.8.24 · Preliminar

La 1.8.24 renueva el editor de diagramas LTI. Podés arrastrar cables entre los bloques, usar puertos de suma o resta y leer las fórmulas centradas dentro del diagrama.

[Novedades completas](docs/releases/v1.8.24.md)

## 1.8.23 · Preliminar

La 1.8.23 calcula Fourier y DTFT generalizadas de trenes unilaterales. Las líneas conservan sus áreas y la curva se interrumpe en los polos del valor principal.

[Novedades completas](docs/releases/v1.8.23.md)

## 1.8.22 · Preliminar

La 1.8.22 conserva las fórmulas periódicas escritas a mano y las envía a Fourier o DTFT. El análisis de un tren recortado separa las líneas del tren y la contribución del tramo eliminado.

[Novedades completas](docs/releases/v1.8.22.md)

## 1.8.21 · Preliminar

La 1.8.21 mejora el contraste y el tamaño de las casillas en toda la aplicación. También amplía energía, Z y Laplace para trenes recortados y reconoce espectros periódicos pegados en Fourier inversa.

[Novedades completas](docs/releases/v1.8.21.md)

## 1.8.20 · Preliminar

La 1.8.20 amplía el cálculo exacto de energía y potencia con envolventes oscilatorias. Fourier recupera formas periódicas a partir de su espectro de líneas y Laplace integra un período completo. La biblioteca incorpora guías ilustradas para las funciones periódicas y enlaces desde las herramientas que las usan.

[Novedades completas](docs/releases/v1.8.20.md)

## 1.8.19 · Preliminar

La 1.8.19 preliminar añade extensión periódica a partir de fórmulas o muestras, trenes de pulsos e impulsos, desplazamiento vertical y gráficos de espectros de líneas. También amplía el cálculo de energía y potencia global y actualiza los símbolos de los diagramas LTI.

[Novedades completas](docs/releases/v1.8.19.md)

## 1.8.18 · Estable

La 1.8.18 estable permite armar o cargar un diagrama de bloques y obtener H(s) o H(z) en Sistemas LTI. Incluye el nuevo catálogo por áreas, los ajustes de controles y gráficos y la revisión de informes y guías de las versiones 1.8.15 a 1.8.17.

El editor admite bloques de transferencia para conectar sistemas en cascada, paralelo o realimentación. Cada bloque se puede definir mediante una fórmula o cargar desde un sistema guardado.

[Novedades completas](docs/releases/v1.8.18.md)

## 1.8.17 · Preliminar

La 1.8.17 preliminar amplía la revisión de los informes de Fourier, filtros y sistemas. Las salidas muestran las fórmulas, los valores y las condiciones que se aplican al cálculo. La Biblioteca y el manual explican los métodos.

[Novedades completas](docs/releases/v1.8.17.md)

## 1.8.16 · Preliminar

La 1.8.16 preliminar corrige la superposición de controles al desplazarse y mantiene verticales los rótulos de los gráficos. Los informes revisados priorizan los valores calculados y sus condiciones; la Biblioteca concentra el detalle de los métodos.

[Novedades completas](docs/releases/v1.8.16.md)

## 1.8.15 · Preliminar

La 1.8.15 preliminar agrupa la navegación en un catálogo con búsqueda por nombre o concepto. Los formularios y los informes usan el ancho de la ventana y las acciones de salida se encuentran siempre junto al resultado.

[Novedades completas](docs/releases/v1.8.15.md)

## 1.8.14 · Estable

Las entradas de muestras permiten pegar secuencias o tablas con vista previa, columnas explícitas y validación del eje. El editor incorpora deshacer y rehacer, pegados atómicos y extracción de tramos que conservan índices y reloj. Suma y producto intercambian definiciones completas y presentan una tabla paginada de entradas, resultado y cobertura, con exportación CSV. La ayuda explica los nuevos recorridos y los métodos de carga ocupan dos filas legibles. Esta estable consolida también las mejoras de las preliminares 1.8.9 a 1.8.13 y reemplaza a la 1.8.8 como descarga recomendada.

[Novedades completas](docs/releases/v1.8.14.md) · [Guía de herramientas básicas](docs/basic-usability.md)

## 1.8.13 · Preliminar

Reconstruir una señal compara ZOH, lineal y SINC sobre un reloj común, permite usar una referencia con medidas de error, comprobar los nudos originales y ampliar la ventana para explorar bordes y colas. El inspector evalúa los pesos y aportes en un instante, incluidos puntos fuera de la figura, y conserva el último cálculo al editar las entradas. Curvas, errores, pesos y tablas se registran y reutilizan. La exportación compartida conserva todos los miembros de una comparación y las figuras ZOH mantienen la retención. La ayuda incorpora un esquema en colores. La 1.8.8 continúa estable.

[Novedades completas](docs/releases/v1.8.13.md) · [Guía de reconstrucción](docs/reconstruction-studies.md)

## 1.8.12 · Preliminar

Medir un registro incorpora selección de intervalo, fracción de energía acumulada, centro y dispersión temporal, porcentaje central de energía, separación de media y alterna y tabla de cruces y contactos. Discreto conserva sus índices; continuo integra los segmentos lineales o la retención ZOH registrada. Las salidas quedan en Resultados y pueden reutilizarse, exportarse o enviarse al CAS desde el área común de resultados. La carga se acomoda a paneles estrechos y la ayuda incorpora un esquema en colores. La 1.8.8 continúa estable.

[Novedades completas](docs/releases/v1.8.12.md) · [Guía de medidas de registros](docs/record-measurements.md)

## 1.8.11 · Preliminar

Espacio de estados incorpora matrices y criterio SVD del diagnóstico, cambios x=Pq con q0, equilibrios y familias, separación de respuestas e inspector por paso. Las trayectorias y sus condiciones quedan registradas sin duplicar la entrada original; el inspector se sincroniza con la componente de la figura y conserva la posición y variable al cambiarla. En continuo utiliza Ad y Bd de ZOH. Los controles de matrices se acomodan al ancho disponible y la ayuda incorpora un esquema en colores. La 1.8.8 continúa siendo estable.

[Novedades completas](docs/releases/v1.8.11.md) · [Guía de estudios de estados](docs/state-studies.md)

## 1.8.10 · Preliminar

El análisis de sistemas y filtros incorpora lecturas desde la definición, cruces de nivel, comprobación de límites por bandas y estadísticas de retardo. Los cruces se refinan sin aceptar saltos como cortes; los anchos que tocan la ventana se identifican como recortados. Las bandas muestran extremos y márgenes, con exploración de resonancias en modelos racionales. La tabla se relaciona con una figura de medidas, se exporta completa y conserva su procedencia en Resultados. La ayuda añade un esquema en colores. La 1.8.8 continúa siendo estable.

[Novedades completas](docs/releases/v1.8.10.md) · [Guía de medidas de frecuencia](docs/frequency-measurements.md)

## 1.8.9 · Preliminar

Respuesta temporal incorpora extensión de entradas con ceros, una sugerencia modal de intervalo y comparación de entrada, salida y componentes. El informe del escalón distingue la ganancia DC de la última muestra y mide subida, sobreimpulso y permanencia observada en banda. El inspector por muestra explica los aportes de entrada y memoria de la realización guardada, incluidas secciones SOS. Los resultados se conservan por separado y la ayuda incorpora un esquema ilustrado. La 1.8.8 continúa siendo estable.

[Novedades completas](docs/releases/v1.8.9.md) · [Guía de respuesta temporal](docs/temporal-responses.md)

## 1.8.8 · Estable

Esta estable consolida las mejoras de las preliminares 1.8.4 a 1.8.7. El inspector recupera su acción de búsqueda: la barra principal ya no oculta comandos de ventanas auxiliares. Máximos y mínimos completa la tabla al abrirse, admite el intervalo A/B, conserva repeticiones y mesetas y dibuja marcas sobre la curva. Las fórmulas de sistemas y señales desarrollan sus componentes; la fase utiliza arctangente y cuadrantes, distinguiendo el desenrollado. Reemplaza a la 1.8.3 como descarga y actualización estable.

[Novedades completas](docs/releases/v1.8.8.md)

## 1.8.7 · Preliminar

La lectura de figuras incorpora un inspector con definiciones almacenadas, búsqueda de extremos y colocación precisa de cursores. A/B se pueden arrastrar conservando el otro punto y las herramientas científicas se acomodan en filas visibles. Se corrige la reapertura de la respuesta en frecuencia tras vistas alternativas y el ciclo de reajuste que hacía saltar informes. Las fórmulas se conservan con sus condiciones y se invalidan cuando cambian sus datos. Incluye toda la tanda AR de la 1.8.6; la 1.8.3 continúa estable.

[Novedades completas](docs/releases/v1.8.7.md)

## 1.8.6 · Preliminar

Estimar AR incorpora mínimos cuadrados condicionales y orden cero, comparación de órdenes sobre respuestas comunes, validación con un tramo reservado, pronóstico con intervalos y diagnóstico residual con Ljung–Box. Conserva Yule–Walker y la generación con semilla; los modelos, tablas y curvas se registran y reutilizan con sus condiciones. La ayuda distingue entrenamiento, reserva y futuro mediante un esquema en colores. La 1.8.3 continúa estable.

[Novedades completas](docs/releases/v1.8.6.md)

## 1.8.5 · Preliminar

Medir un espectro reúne varias bandas, fracción acumulada, centro, ancho RMS y detección de picos. Distingue energía, potencia y área de respuesta, conserva las coordenadas medidas y permite seleccionar bandas desde la figura sin recalcular silenciosamente. La STFT genera curvas reutilizables de potencia por banda con reloj y unidades. La ayuda explica esas medidas con un esquema en colores y mantiene la biblioteca organizada de la 1.8.4. La 1.8.3 sigue siendo estable.

[Novedades completas](docs/releases/v1.8.5.md)

## 1.8.4 · Preliminar

Esta entrega conserva los artículos y accesos de la biblioteca en 11 temas con títulos breves. Amplía STFT con escalas cuantitativas, inspección de ventanas, reconstrucción con control de cobertura y ejes y exportaciones que respetan el reloj y la fase. El inspector OLA/OLS permite estudiar historia, contribuciones y descartes conservando la convolución completa. Incluye instaladores actualizables y portables para Windows y Linux; la 1.8.3 continúa siendo estable.

[Novedades completas](docs/releases/v1.8.4.md)

## 1.8.3 · Estable

Esta entrega mejora el acceso a gráficos con un botón visible y un selector separado, permite convertir tasas por frecuencia de salida y consultar el FIR antialias real, y agrega operaciones rápidas del CAS con precisión configurable y conservación del borrador. El actualizador permite elegir estables o incluir preliminares firmadas compatibles. Incluye instaladores y portables para Windows y Linux y conserva las herramientas de la 1.8.2.

[Novedades completas](docs/releases/v1.8.3.md)

## 1.8.2 · Estable

Esta entrega incorpora lecturas A/B de celdas en mapas, una vista de diferencias y exportación CSV en la comparación de resultados, y detalle adaptativo al ampliar el espectro de ventanas. También conserva diferencias pequeñas junto a valores enormes y separa los pesos de Dirac de las muestras ordinarias. Incluye instaladores y portables para Windows y Linux, con el manifiesto firmado del canal estable.

[Novedades completas](docs/releases/v1.8.2.md)

## 1.8.1 · Estable

Esta entrega incorpora comparaciones FIR con igual longitud o tolerancias, selección visual de ROC en Z y Laplace, inspectores de ecuaciones en diferencias y convolución discreta, y medidas espectrales de ventanas. Reúne todas las mejoras posteriores a la 1.8.0 en paquetes independientes para Windows y Linux.

[Novedades completas](docs/releases/v1.8.1.md)

## 1.8.0 · Estable

La versión 1.8.0 incorpora ediciones instalables y actualizables para Windows x64 y Linux x86_64. Los portables continúan disponibles y utilizan los mismos motores de cálculo; la entrega conserva las herramientas y mejoras de estabilidad de la 1.7.0.

[Novedades completas](docs/releases/v1.8.0.md)

## 1.7.0 · Estable

La versión 1.7.0 reúne mejoras de estabilidad y fiabilidad matemática en transformadas, sistemas, filtros y CAS. El trabajo se concentra en conservar la definición y las condiciones del resultado, distinguir los problemas numéricos de los simbólicos y facilitar la continuación del análisis entre herramientas.

[Novedades completas](docs/releases/v1.7.0.md)

## 1.6.17 · Estable

Esta versión estable reúne las correcciones de las preliminares 1.6.16 y 1.6.17. Amplía el reconocimiento de pares y propiedades fundamentales, corrige casos degenerados válidos y elimina restricciones que impedían resolver tareas elementales.

[Novedades completas](docs/releases/v1.6.17.md)

## 1.6.16-preview · Preliminar

Esta entrega mejora la separación entre el resultado matemático y sus vistas complementarias. Las fórmulas, los sistemas y los modelos calculados se conservan cuando no puede generarse un gráfico, una realización numérica o una vista con formato. El informe indica qué etapa quedó pendiente.

[Novedades completas](docs/releases/v1.6.16-preview.md)

## 1.6.15 · Estable

Esta versión estable integra las correcciones publicadas en las preliminares 1.6.12 a 1.6.15. Reúne las acciones de reutilización junto al resultado y mejora la relación entre la expresión obtenida, sus muestras y las condiciones necesarias para continuar el cálculo.

[Novedades completas](docs/releases/v1.6.15.md)

## 1.6.14-preview · Preliminar

Esta preliminar mejora el intercambio entre filtros, transformadas y CAS, con especial atención a la periodicidad de Fourier, las condiciones de frecuencia y el reloj de los sistemas digitales.

[Novedades completas](docs/releases/v1.6.14-preview.md)

## 1.6.13-preview · Preliminar

Esta preliminar corrige la interpretación de objetos reutilizados y varias operaciones numéricas. Su objetivo es que un resultado mantenga el mismo significado al pasar de una herramienta a otra.

[Novedades completas](docs/releases/v1.6.13-preview.md)

## 1.6.12-preview · Preliminar

Esta preliminar mejora la reutilización de expresiones y la presentación de respuestas temporales. Las acciones de envío y los datos transferidos se organizan alrededor del resultado calculado.

[Novedades completas](docs/releases/v1.6.12-preview.md)

## 1.6.11 · Estable · Hotfix

Este hotfix incorpora expresiones de las respuestas temporales y mejora la reutilización de filtros definidos en frecuencia. Incluye la actualización posterior del intercambio con CAS distribuida dentro de esta misma versión.

[Novedades completas](docs/releases/v1.6.11.md)

## 1.6.10 · Estable · Hotfix

Este hotfix estable corrige la conservación del dominio en el CAS, la lectura de datos importados y la continuidad de los cálculos entre herramientas.

[Novedades completas](docs/releases/v1.6.10.md)

## 1.6.9 · Estable

Esta versión estable integra las mejoras de las preliminares 1.6.6, 1.6.7 y 1.6.8. Refuerza el tratamiento del dominio en el CAS y protege el cálculo de STFT frente a amplitudes extremas.

[Novedades completas](docs/releases/v1.6.9.md)

## 1.6.8-preview · Preliminar

Esta preliminar corrige transformadas numéricas y medidas espectrales, manteniendo el significado de las muestras y de los ejes al reutilizar resultados.

[Novedades completas](docs/releases/v1.6.8-preview.md)

## 1.6.7-preview · Preliminar

Esta preliminar mejora la reutilización de registros finitos y la coherencia entre índices, reconstrucción temporal y métodos espectrales.

[Novedades completas](docs/releases/v1.6.7-preview.md)

## 1.6.6-preview · Preliminar

Esta preliminar corrige el transporte de señales y espectros, la región de convergencia de sistemas conectados y varios problemas de precisión numérica.

[Novedades completas](docs/releases/v1.6.6-preview.md)

## 1.6.5 · Estable

La versión 1.6.5 hace automática la búsqueda de longitud FIR por bandas y tolerancias, incluida Kaiser. También incorpora las correcciones de Fourier distribuidas dentro de esta misma entrega.

[Novedades completas](docs/releases/v1.6.5.md)

## 1.6.3-preview · Preliminar

Esta preliminar agiliza el diseño FIR por bandas y mejora la lectura de sus gráficos. También corrige condiciones y metadatos al trasladar modelos entre herramientas.

[Novedades completas](docs/releases/v1.6.3-preview.md)

## 1.6.2-preview · Preliminar

Esta preliminar corrige la conservación de regiones de convergencia y la evaluación de fase en sistemas y transformadas.

[Novedades completas](docs/releases/v1.6.2-preview.md)

## 1.6.1-preview · Preliminar

Esta preliminar reúne correcciones de respuesta temporal, soporte activo de secuencias y reapertura de gráficos.

[Novedades completas](docs/releases/v1.6.1-preview.md)

## 1.6.0 · Estable

La versión estable 1.6.0 integra las mejoras matemáticas de la serie 1.5 y unifica la ubicación de las acciones para abrir figuras.

[Novedades completas](docs/releases/v1.6.0.md)

## 1.5.10-preview · Preliminar

Esta entrega preliminar mejora la evaluación numérica de sistemas y la interpretación del soporte de las secuencias.

[Novedades completas](docs/releases/v1.5.10-preview.md)

## 1.5.9-preview · Preliminar

Esta preliminar reúne correcciones de funciones elementales, valores en bordes e intercambio de sistemas con CAS.

[Novedades completas](docs/releases/v1.5.9-preview.md)

## 1.5.8-preview · Preliminar

Esta preliminar reúne correcciones de interpretación de impulsos y pares de transformadas.

[Novedades completas](docs/releases/v1.5.8-preview.md)

## 1.5.7-preview · Preliminar

Esta entrega reúne correcciones de cálculo, intercambio de resultados e importación.

[Novedades completas](docs/releases/v1.5.7-preview.md)

## 1.5.6-preview · Preliminar

Esta preliminar corrige el análisis de filtros ideales con escalones y hace visibles los fallos de acciones y presentación que podían parecer botones sin respuesta.

[Novedades completas](docs/releases/v1.5.6-preview.md)

## 1.5.5-preview · Preliminar

Esta entrega corrige el análisis de filtros ideales obtenidos desde Transformada Z y la apertura de gráficos de Fourier algebraica.

[Novedades completas](docs/releases/v1.5.5-preview.md)

## 1.5.4-preview · Preliminar

Esta entrega corrige la reutilización de transferencias no racionales entre Transformada Z y Análisis de sistemas.

[Novedades completas](docs/releases/v1.5.4-preview.md)

## 1.5.3-preview · Preliminar

Esta entrega incorpora un control preventivo de variaciones matemáticas y corrige inconsistencias detectadas al revisar convergencia y formas equivalentes de sistemas.

[Novedades completas](docs/releases/v1.5.3-preview.md)

## 1.5.2-preview · Preliminar

Esta entrega corrige el reconocimiento algebraico de pares Z desplazados y amplía las propiedades del par sinc/rectángulo.

[Novedades completas](docs/releases/v1.5.2-preview.md)

## 1.5.1-preview · Preliminar

Esta entrega amplía la revisión matemática a las principales familias de herramientas.

[Novedades completas](docs/releases/v1.5.1-preview.md)

## 1.5.0-preview · Preliminar

Esta entrega refuerza la preparación y el seguimiento de las transformadas y establece un control matemático obligatorio antes de empaquetar los portables.

[Novedades completas](docs/releases/v1.5.0-preview.md)

## 1.4.2 · Estable

La versión 1.4.2 incorpora fondos transparentes y translúcidos al tema personalizado. Reúne también las mejoras de las entregas preliminares anteriores, incluidos los temas de apariencia, los controles y el zoom del plano de polos y ceros y los pares de transformadas Z y DTFT.

[Novedades completas](docs/releases/v1.4.2.md)

## 1.4.1-preview · Preliminar

Esta entrega permite editar y ampliar el plano de polos y ceros desde su propia ventana y corrige transformadas Z que quedaban pendientes después de completar una indeterminación removible.

[Novedades completas](docs/releases/v1.4.1-preview.md)

## 1.4.0-preview · Preliminar

Esta entrega amplía las opciones de apariencia y corrige el banner de inicio, que conservaba un degradado fijo al cambiar de tema. Ahora acompaña a la paleta seleccionada, incluidos los temas claros.

[Novedades completas](docs/releases/v1.4.0-preview.md)

## 1.3.1-preview · Preliminar

Esta entrega corrige la lectura del mouse en los planos de polos y ceros y permite personalizar la apariencia con cuatro temas oscuros.

[Novedades completas](docs/releases/v1.3.1-preview.md)

## 1.3.0-preview · Preliminar

Esta preliminar incorpora cursores para consultar figuras y herramientas para comparar resultados y estudiar su precisión. Las mediciones y los desarrollos explicativos se asocian a los datos realmente calculados.

[Novedades completas](docs/releases/v1.3.0-preview.md)

## 1.2.2-preview · Preliminar

Esta preliminar amplía la información de condiciones matemáticas y la comprobación de filtros, manteniendo la organización de herramientas.

[Novedades completas](docs/releases/v1.2.2-preview.md)

## 1.2.1 · Estable

La versión 1.2.1 hace visible el criterio de continuidad que ya utiliza el motor para completar singularidades removibles. La explicación permite identificar el valor añadido y distinguirlo de una condición explícita de la señal.

[Novedades completas](docs/releases/v1.2.1.md)

## 1.2.0 · Estable

La versión estable 1.2.0 consolida los flujos de Transformada Z, amplía las amplitudes por banda y permite explorar funciones de transferencia tanto en s como en z.

[Novedades completas](docs/releases/v1.2.0.md)

## 1.2.0-preview · Preliminar

Esta preliminar reúne los flujos de Z y amplía el análisis de sistemas, el diseño FIR y la importación. Describe la etapa previa a la versión estable 1.2.0.

[Novedades completas](docs/releases/v1.2.0-preview.md)

## 1.1.3 · Estable

La generación de ventanas se incorpora como operación independiente de Señales para estudiar su forma, su espectro o su Z sin diseñar primero un filtro.

[Novedades completas](docs/releases/v1.1.3.md)

## 1.1.2 · Estable

El diseño por polos y ceros incorpora un formulario de carga exacta junto a la edición gráfica. Esto permite combinar precisión numérica y exploración con el mouse.

[Novedades completas](docs/releases/v1.1.2.md)

## 1.1.1 · Estable

Las ecuaciones lineales incorporan la variante en diferencias junto a las ecuaciones diferenciales, con una carga y un informe adaptados a secuencias discretas.

[Novedades completas](docs/releases/v1.1.1.md)

## 1.1.0 · Estable

Señales Aleatorias incorpora análisis de modelos estacionarios conocidos y estimación AR desde un registro. Las propiedades teóricas y las estadísticas de una realización finita se mantienen diferenciadas.

[Novedades completas](docs/releases/v1.1.0.md)

## 1.0.2 · Estable

Los informes FIR explican cómo se obtiene la respuesta al impulso a partir del ideal y la ventana. La presentación se comparte entre el diseño por cortes y longitud y el diseño por especificaciones.

[Novedades completas](docs/releases/v1.0.2.md)

## 1.0.1 · Estable

Esta entrega aclara la interpretación de las bandas de transición FIR y mejora la representación del retardo en filtros de fase lineal.

[Novedades completas](docs/releases/v1.0.1.md)

## 1.0.0 · Estable

La primera versión estable consolida el laboratorio de señales y sistemas con herramientas independientes, una biblioteca de resultados y una calculadora simbólica.

[Novedades completas](docs/releases/v1.0.0.md)

## 0.99.11 · Preliminar

Esta preliminar histórica reúne las distintas formas de diseñar un filtro en un documento común, conservando parámetros propios para cada definición.

[Novedades completas](docs/releases/v0.99.11.md)

## 0.99.10 · Preliminar

Esta preliminar histórica organiza las transformadas de Fourier mediante una elección común de transformada, dirección y método.

[Novedades completas](docs/releases/v0.99.10.md)

## 0.99.9 · Preliminar

Esta preliminar histórica distingue los impulsos continuos ideales de las muestras ordinarias de una señal.

[Novedades completas](docs/releases/v0.99.9.md)

## 0.99.8 · Preliminar

Esta preliminar histórica amplía el envío de resultados al CAS y el reconocimiento de pares y propiedades en Z inversa.

[Novedades completas](docs/releases/v0.99.8.md)

## archivo-historico-2026-10-28 · Archivo histórico

Este archivo conserva las primeras etapas de SignalLab PC y sus ejecutables originales. Es un respaldo de consulta; para el uso habitual corresponde elegir la última versión estable.

[Novedades completas](docs/releases/archive.md)
