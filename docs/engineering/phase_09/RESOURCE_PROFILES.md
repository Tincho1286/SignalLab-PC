# Rendimiento de proyectos integrados

`tools/measure_integrated_platform.py` ejecuta cada perfil en un proceso separado con un hilo de BLAS/OMP. La corrida de calificación registra el SHA al comenzar y lo vuelve a comprobar al terminar. El informe conserva los tiempos por etapa, el máximo de memoria residente del proceso y el máximo de reservas estimadas simultáneas observado en el presupuesto compartido. Las reservas controlan la admisión de cálculos y la memoria residente es una medición del proceso.

| Perfil | Escala | Qué verifica |
| --- | --- | --- |
| RF, BPSK y Fourier | 512 y 4.096 bits, 4.169 y 32.841 muestras I/Q | Calibración y simulación, transferencia de I/Q, DFT e inversa, informe sin figuras, guardado y reapertura de JSON y SLPROJ. La reapertura conserva los vínculos y las huellas. La repetición desde SLPROJ reproduce el espectro. |
| Campaña de Monte Carlo | 32 × 1.024 y 128 × 4.096 observaciones de Bernoulli por perfil | Interrupción a mitad de campaña, reapertura del catálogo y ejecución de las réplicas pendientes. Comprueba los hashes de los dos bloques anteriores y la igualdad con una campaña ejecutada de inicio a fin. |
| Cancelación y recuperación | DFT e IDFT de 32.768 muestras y guardado de proyecto | El observador indica la cancelación mientras el flujo está activo en un punto cooperativo. El catálogo queda intacto, el presupuesto insuficiente se rechaza y el reintento funciona. Una cancelación antes del reemplazo atómico conserva los bytes del archivo anterior. |

El gate conserva la envolvente de los perfiles de Fase 08. Cada perfil tiene un máximo de 30 s y 1 GiB de memoria residente observada. El contexto de trabajo admite hasta 256 MiB de reservas estimadas. La cancelación desde el punto cooperativo debe reconocerse dentro de 1,5 s. Estas magnitudes califican los perfiles de la tabla. La latencia observada depende del punto de cancelación y de la duración del próximo tramo de biblioteca nativa.

## Línea base de Fase 08

El gate coteja el arranque, seis aperturas en frío, la mediana y el máximo de navegación, el renderizado y la memoria residente con las mediciones de escritorio de 2.6.3. Los tiempos corresponden al mismo procedimiento con Qt `offscreen` en cada familia de runner. El informe conserva valores de ambos candidatos y su cociente para revisar regresiones. Los proyectos integrados y la recuperación de campañas incorporados en Fase 09 tienen aquí su primera línea base. [Mediciones originales](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.3/quality-gate-08.json) · [Extracción verificada por SHA-256](desktop-baseline-2.6.3.json)

## Observaciones preliminares en Windows

En el proyecto de 32.841 muestras I/Q, el archivo ocupó 19,97 MB en JSON y 3,35 MB en SLPROJ. El guardado y la reapertura de SLPROJ tomaron aproximadamente 45 ms y 24 ms en la corrida dirigida. Los formatos conservaron la misma huella del espectro y las mismas dependencias. El pico observado fue de 224 MiB de memoria residente y 20,4 MiB de reservas estimadas.

La campaña de 128 réplicas reanudó las 64 pendientes y conservó los dos bloques ya escritos. El ensayo conservó los bytes de un proyecto cuando se canceló su sustitución. En el perfil de escritorio local, la mediana de navegación fue de 25,5 ms. La comparación oficial de escritorio y tiempos de cálculo se hará en los runners del candidato. Las pruebas funcionales de escritorio siguen registrándose por separado.

La medición del informe detectó una importación temprana de Matplotlib. La CLI ahora exporta el informe tabular con `--no-figures` sin cargar Matplotlib. La regresión comprueba la tabla y también verifica que el informe con figuras siga incorporando imágenes.
