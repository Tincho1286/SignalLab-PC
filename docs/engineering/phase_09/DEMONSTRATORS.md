# Demostradores científicos de Fase 09

Cada recorrido registra la referencia matemática y sus condiciones antes de comparar el resultado. La equivalencia entre interfaces se comprueba por separado del oráculo.

## A · Diseño, filtrado y reconstrucción

Se usa una muestra impulso en un registro de cuatro muestras con índice inicial −2, reloj de 32 muestras/s y amplitud en voltios. El análisis guarda la DFT compleja referida a los índices originales. El diseño produce un FIR pasa bajos de tres coeficientes con ventana rectangular y corte `ωc = π/3` rad/muestra. La respuesta ideal truncada se calcula en `m = −1, 0, 1` como `sin(ωc m)/(π m)`, con el límite `ωc/π` en cero. Tras centrarla causalmente, los coeficientes esperados son `[√3/(2π), 1/3, √3/(2π)]`. El filtro conserva el reloj de entrada y el resultado de la convolución completa contiene seis muestras.

La secuencia esperada es el vector de coeficientes seguido por tres ceros. La energía de referencia es `1/9 + 3/(2π²)`. La DFT inicial de una muestra unitaria en `n = −2` es `exp(j 4π k / 4)`, en los cuatro bins centrados. La inversa del espectro de salida debe reproducir la convolución en el mismo eje físico. Se exige error absoluto ≤2×10⁻¹⁴ en coeficientes y muestras y en la energía de este caso. Las tolerancias corresponden a un problema de escala unitaria en precisión binaria de 64 bits.

El informe de la corrida debe conservar las etapas, los parámetros en rad/muestra y las dependencias entre la señal, el filtro, las métricas y la reconstrucción.

La verificación dirigida comprobó la DFT compleja, los coeficientes del filtro, las seis muestras, la energía, el reloj y la reapertura del proyecto con sus huellas. También rechazó un registro de 64 muestras/s para el filtro especificado a 32 muestras/s. La corrida guarda sus etapas y la especificación del FIR. Desde esa sesión se regenera el informe con valores, fórmulas, gráficos y procedencia. [Definición reutilizable](examples/filter-analysis.json) · [Notebook del recorrido](examples/proyecto-fir.ipynb)

## B · Enlace digital y calidad

La referencia usa BPSK con símbolos +1 y −1, cuatro muestras por símbolo y un pulso rectangular de energía unitaria. Cada símbolo transmitido se representa con cuatro muestras de amplitud ±1/2. El filtro adaptado recupera el símbolo original. Sin ruido ni rotación, la referencia analítica da BER = SER = EVM = 0. Aplicar una fase de π rad cambia el signo de todos los símbolos. Las decisiones invierten cada bit, por lo que BER = SER = 1, y la diferencia compleja por símbolo tiene módulo 2, lo que da EVM = 200 %.

La verificación compara los bits de ambas recepciones, los pulsos, los símbolos observados, el reloj de 8000 muestras/s y el informe del flujo. La tolerancia absoluta para las muestras es 2×10⁻¹⁴ y para la EVM, 5×10⁻¹² puntos porcentuales. El flujo detecta una comparación despareada y conserva el registro de origen cuando se proporcionan los bits. [Definición](../../../signallab_pc/assets/library/workflows/communications-comparison.json)

## C · Adaptación RF y simulación de banda base

El atenuador tiene S₁₁ = S₂₂ = 0 y S₂₁ = S₁₂ = 1/2, con referencias de 50 Ω. La carga de 100 Ω presenta Γₗ = 1/3. Sin adaptador, Γᵢₙ = 1/12 y la fracción de potencia entregada es 2/9. El adaptador de cuarto de onda usa Z₀ = √(50 · 100) Ω. En la portadora transforma la carga a 50 Ω, por lo que Γᵢₙ pasa a cero y se entrega 1/4 de la potencia original.

Con −108 dBm transmitidos y −20 dB de propagación, se espera Pr = −128 + 10 log₁₀(1/4) dBm. El receptor ideal de 290 K da N₀ = k·290 en W/Hz. Con 2000 bit/s en BPSK, el Eb/N₀ se obtiene de Pr/(N₀ · 2000), en unidades lineales. Para el pulso normalizado, el N₀ simulado vale 10^(−Eb/N₀[dB]/10). Se exigen errores absolutos ≤2×10⁻¹² en dB y ≤2×10⁻¹⁴ en la reflexión compleja.

El recorrido guarda las redes, los presupuestos, la conversión, la realización con semilla y sus métricas. Se comprueba la cancelación antes de publicar, la incompatibilidad de un pulso más ancho y el rechazo de redes activas, dispersivas o con datos insuficientes. La repetición desde CLI debe conservar el informe y las muestras al reabrir el proyecto. [Definición](../../../signallab_pc/assets/library/workflows/rf-digital-link.json) · [Hipótesis y uso](RF_COMMUNICATIONS.md)

## D · Diseño, discretización, realización y vectores

El RC pasa bajos tiene R = 1000 Ω y C = 10⁻³ F, por lo que H(s) = 1/(s + 1). Para T = 0,5 s, sustituir s por 4(1 − q)/(1 + q) da H(q) = (1 + q)/(5 − 3q), con q = z⁻¹. I3Q3 y redondeo al par almacenan los coeficientes b₀ = b₁ = 1/4 y a₁ = −5/8, junto con el a₀ implícito de valor 1.

La secuencia [1, −1/2, 1/4, 0] comienza en n = −2, con Fs = 2 Hz e instante inicial de 0,25 s. Se agregan dos ceros. La recurrencia calculada con fracciones da la salida exacta [1/4, 1/4, 1/8, 1/8, 1/8, 1/8] y los códigos [2, 2, 1, 1, 1, 1]. La referencia original se obtiene con la recurrencia y[n] = (x[n] + x[n−1])/5 + 3y[n−1]/5. Se exige coincidencia exacta para los códigos y un error absoluto ≤2×10⁻¹⁶ para los coeficientes, la salida de referencia, el máximo de las diferencias y su RMS. Un reloj distinto y una cola que supere la resolución temporal deben rechazarse.

La verificación compara el recorrido de Python con el resultado guardado, comprueba el selector y la exportación CSV del escritorio y reimporta el binario generado por CLI sin Qt. Las referencias pueden reutilizarse después de incorporar el flujo en otro proyecto. [Definición](examples/embedded-filter.json) · [Uso y formatos](EMBEDDED_WORKFLOW.md)

## E · Control, simulación y sensibilidad

Para H(s) = 1/(s + 1), se realiza A = −1, B = C = 1 y D = 0. La asignación a s = −2 da K = 1. Con escalón unitario, estado inicial cero y τ medido desde el primer instante, las salidas independientes son yₐ = 1 − exp(−τ) e y꜀ = (1 − exp(−2τ))/2. El retorno abierto en el actuador es L = 1/(s + 1). Por sustitución, S = (s + 1)/(s + 2) y T = 1/(s + 2).

En discreto se usa H(z) = 1/(z − 1/2) y T = 1/8 s. Con Q = 7/8 y R = 1, P = 1 satisface la ecuación escalar de Riccati. La ganancia resultante es K = 1/4 y el polo de lazo cerrado es 1/4. El escalón da y[n] = (1 − (1/4)ᵐ)/(1 − 1/4), con m medido desde la primera muestra. Para el mismo diseño, S = (z − 1/2)/(z − 1/4).

Las referencias se evalúan con tolerancia absoluta de 2×10⁻¹⁴ en muestras, métricas y sensibilidad sobre la rejilla declarada. Se comprueban el reloj, la referencia a la ganancia, la cancelación durante el flujo y el rechazo de una tasa incompatible en la simulación MIMO. [Definición](examples/state-feedback.json) · [Uso y topología](STATE_FEEDBACK_WORKFLOW.md)

## F · CAS, cálculo numérico y retorno al CAS

Se simplifica `sqrt(x^2)` con el supuesto `x > 0` en el CAS. La expresión resultante se integra numéricamente sobre [1, 2]. La primitiva independiente es `x²/2` y el resultado esperado es 1.5, con error absoluto ≤2×10⁻¹⁴. Una solicitud que incluya valores negativos debe rechazarse antes de calcular. El resultado vuelve al CAS con su origen aproximado y el proyecto conserva los vínculos a la expresión y su condición.

El caso matricial usa `A = [[2, 1], [1, 2]]` y `B = [[5], [4]]`, preparados en CAS. La solución de referencia es `[[2], [1]]`, comprobable por sustitución, con error absoluto ≤2×10⁻¹⁴. Una matriz con parámetros libres queda en CAS hasta que todos sus valores estén definidos.

## G · Proceso aleatorio, filtrado y dos medidas de incertidumbre

La entrada gaussiana IID tiene μ = 2 V, σ = 0,5 V, 512 observaciones a 32 Hz y una semilla declarada. El ajuste por máxima verosimilitud debe coincidir con la media muestral y la desviación con divisor N. El filtro de tres coeficientes es el del recorrido A. Se usa el tramo de convolución válido, con 510 muestras desde n = −1 y t = 2/32 s. Su periodograma rectangular, con remoción de media, debe integrar a Σ(y[n] − ȳ)²/N en V².

Para la marginal de salida, se calculan de forma independiente μₓ·Σb[k] y σₓ²·Σb[k]² usando el ajuste de entrada. La campaña estima la varianza con 64 réplicas de 64 muestras de esa marginal. Se acepta una diferencia estadística de hasta seis desvíos del estimador medio, con desvío σ²ᵧ√(2/(64·63)). La incertidumbre sobre la trayectoria se verifica con un oráculo por bloques móviles de 12 muestras que calcula varianzas con divisor N−1 y sus percentiles. El error numérico permitido en el ajuste, la convolución, la integral de PSD, la referencia de la marginal y los percentiles es ≤2×10⁻¹⁴.

El flujo comprueba que ajuste, filtro, salida y PSD pertenezcan al mismo recorrido y descarta los resultados si falla la referencia o se cancela una etapa. La ejecución en memoria reproduce las mismas réplicas e informe que la campaña nativa. [Definición](../../../signallab_pc/assets/library/workflows/statistical-filter-study.json) · [Hipótesis y reproducción](STATISTICAL_WORKFLOW.md)

## H · Reapertura de un proyecto multidisciplinario

El estudio toma el experimento calibrado del recorrido C y selecciona su salida AWGN. Hay 128 símbolos BPSK, ocho muestras por símbolo y un pulso RRC de 81 coeficientes. Tras insertar ceros y aplicar el pulso completo deben quedar (128 − 1)·8 + 81 = 1097 muestras a 16 000 muestras/s. La selección conserva el mismo registro I/Q y sus dependencias.

Los bins centrados se contrastan con la suma directa Σ x[n] exp(−j·2πkn/N) en cuatro frecuencias. Se exige error absoluto ≤4×10⁻¹² en esos bins y ≤2×10⁻¹⁴ en las muestras reconstruidas. La comparación física debe cubrir las 1097 muestras. El informe incluye la red, el presupuesto, el espectro y la tasa de símbolos. El archivo SLPROJ conserva las dependencias, las asignaciones, los grupos de catálogo y el reloj I/Q. Al reabrir y repetir el flujo, se exige la misma huella del espectro y las mismas muestras reconstruidas en la plataforma probada. [Definición](../../../signallab_pc/assets/library/workflows/link-fourier.json) · [Recorrido reproducible](MULTIDISCIPLINARY_PROJECT.md)

## I · Equivalencia entre escritorio, Python y CLI

Las tres interfaces ejecutan la definición del recorrido E a partir del mismo proyecto con una planta y un comando identificados. Se comparan las huellas de los modelos y sus salidas, el espectro de sensibilidad, la topología y las métricas de comparación. Las huellas de las señales incluyen el reloj, la unidad del eje y el instante inicial. El flujo guarda las asignaciones de entrada y conserva el mismo criterio de medición en las tres rutas. La CLI se ejecuta en un proceso que comprueba que Qt quedó fuera de las importaciones. El oráculo analítico de E se evalúa por separado.

## J · Recuperar una campaña y continuar

Se ejecuta una campaña Bernoulli con probabilidad nula y se interrumpe después de confirmar el primer bloque de cuatro réplicas de 20 observaciones. La carpeta inicial debe conservar exactamente cuatro réplicas. La reanudación completa las cuatro restantes con la misma semilla y deja intacto el primer bloque. El oráculo es cero eventos sobre 160 observaciones y una cota binomial superior bilateral de confianza del 95 % igual a `1 − 0.025^(1/160)`, con tolerancia absoluta de 2×10⁻¹⁴. Se comparan también las réplicas completas con una ejecución desde cero. Una carpeta con un prefijo más corto o distinto debe rechazarse antes de ejecutar otra réplica.

Para comunicaciones se rescata un archivo de corrida ya cerrado justo antes de su inclusión en el catálogo. El barrido sin ruido, con reloj y sincronismo conocidos, debe medir BER y SER nulas. Tras adoptar la corrida ya escrita, el motor ejecuta únicamente los puntos faltantes. Se comparan parámetros, semillas, métricas y sincronización con una corrida completa y se conserva el SHA-256 de cada archivo previo.
