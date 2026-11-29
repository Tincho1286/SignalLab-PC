# Plan de implementación y validación

El ciclo parte de la aritmética reutilizable y avanza sobre los diseñadores, la realización y las mediciones existentes. Los adaptadores del Workbench y CLI deben invocar los mismos servicios Python. Las operaciones que publiquen varios productos conservan atomicidad por proyecto. La selección de una operación controla sus campos y la guía de F1.

| Paquetes | Desarrollo y evidencia exigida |
| --- | --- |
| 01–02 · Aritmética y precisión | Reutilizar `Encoding`. Acreditar códigos exactos, formatos, error, sesgo/potencia, SNR y barridos con formato y políticas registradas. Demostrador A. |
| 03–04 · Filtros | Remez, mínimos cuadrados y formas especializadas en el diseñador. Reutilizar notch y evaluar filtros complementarios. Cuantización por etapa y análisis de estabilidad lineal, overflow y ciclos en realizaciones. Demostradores B y C. |
| 05 · Multirrate | Procesamiento causal con estados y fases de salida. Validar polifásico, half-band, CIC, compensación y multietapa. Medir operaciones, latencia y memoria de estado. Demostrador D. |
| 06–08 · Convertidores | Definir umbrales y códigos, no idealidades temporales y estáticas, reconstrucción y metrología. Incorporar dither y un sigma-delta de referencia con resultados de banda distinguibles. Demostradores E y F. |
| 09–12 y 16 · Interfaz, intercambio y almacenamiento | Integrar resultados entre las herramientas. Conservar códigos, reloj, estructura, semillas, ayudas desplegables, ejemplos y formatos de exportación verificables. Demostrador G. |
| 13–15 y 17–18 · Calificación | Ejecutar A–G, comprobar cobertura, medir recursos en ambos sistemas, conservar evidencia y calificar un único SHA para Preview. Entregar paquetes oficiales y guía de revisión. |

## Oráculos y tolerancias iniciales

- **Punto fijo.** Enumerar palabras de 2 a 6 bits. Para redondear, enumerar distancias a los códigos vecinos con `Fraction` y resolver empates por definición. Contrastar patrones y overflow de saturación y wrap por congruencia. Comparar códigos, estados y eventos por igualdad exacta. Semillas fijas para vectores largos y formatos dispares.
- **Filtros.** Comparar recurrencias con vectores pequeños escritos por separado, respuestas por convolución directa, DFT directa y evaluación de polinomios en problemas bien condicionados. Para diagnósticos flotantes de tamaño moderado, usar `rtol 1e-10` y `atol 1e-12`. Las tolerancias de diseño se aplican a la banda solicitada, incluida la evaluación de sus extremos.
- **Multirrate.** Referencia de inserción explícita de ceros, convolución y selección de fase. La ganancia CIC de un decimador sin normalizar es `(R·M)^N`. Verificar equivalencia exacta con particiones desiguales para palabras enteras y la tolerancia flotante anterior para problemas bien condicionados.
- **Convertidores.** Contrastar transiciones, códigos faltantes, DNL, INL y niveles con construcciones analíticas. Para métricas espectrales usar tonos coherentes conocidos y una DFT directa con potencias en el registro completo y en banda. Exigir coincidencia de bins y potencias dentro de la tolerancia flotante anterior.
- **Estadística.** Declarar semilla y realizaciones antes de medir. Para contrastes de medias de dither en un régimen especificado, las bandas de aceptación se fijan por error estándar o por cota finita derivada de la distribución, con hipótesis y tamaño anexo al ensayo. Medir PSD e integral en banda para noise shaping, junto con saturación y condiciones de entrada.
- **Recursos.** Presupuestos por perfil con admisión previa, cancelación por bloque y reapertura o limpieza después de fallos. Contrastar escalas crecientes de registros, órdenes, bits, razones y réplicas. Distinguir una reserva estimada del RSS y una latencia algorítmica de un tiempo medido. [Gate acumulativo](../VALIDATION_MATRIX.md#criterios-vigentes)

## Referencias de contraste

SciPy es la dependencia existente para algoritmos de diseño y un comparador flotante para realizaciones. Los oráculos de exactitud usan enteros, racionales, recurrencias y sumas directas. [Remez](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.remez.html) · [Mínimos cuadrados](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.firls.html) · [Polifásico](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.upfirdn.html)

CMSIS-DSP sirve para contrastar contratos de interoperabilidad concretos. Sus variantes pueden cambiar el ancho del acumulador y el comportamiento en overflow. Hogenauer es la referencia matemática para la estructura CIC. Las notas de Kester fijan las condiciones de medición de convertidores y la distinción entre especificaciones estáticas y dinámicas. [CMSIS-DSP DF-I](https://arm-software.github.io/CMSIS-DSP/latest/group__BiquadCascadeDF1.html) · [Hogenauer, 1981](https://doi.org/10.1109/TASSP.1981.1163535) · [ADC, especificaciones estáticas](https://www.analog.com/media/en/training-seminars/tutorials/MT-010.pdf) · [ADC, métricas dinámicas](https://www.analog.com/media/en/training-seminars/tutorials/MT-003.pdf)

fxpmath documenta formatos con signo, redondeos y saturación o wrap. Un contraste requiere equiparar el ancho total, los bits fraccionarios, la política de empate y el momento de cada conversión. El oráculo de aceptación usa racionales e índices exactos. liquid-dsp aporta una referencia de estructuras half-band y multietapa. Comparar muestras requiere igualar coeficientes, ganancia, fase, alineación y tratamiento de la cola. La fase conserva las dependencias aprobadas y usa esos proyectos como referencias externas. [fxpmath](https://francof2a.github.io/fxpmath/docs/quick_start.html) · [liquid-dsp half-band](https://liquidsdr.org/doc/resamp2/)
