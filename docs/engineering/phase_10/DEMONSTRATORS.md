# Demostradores científicos A–L

Los demostradores A–I y L ejecutan las rutas de aplicación y los motores de SignalLab con datos conocidos. Generan un expediente JSON y archivos de estudio que pueden reabrirse. No importan Qt, no buscan equipos ni transmiten por aire. Para F se utiliza SigMF-Python como referencia externa, instalada únicamente en el entorno de calificación.

## Ejecución reproducible

```text
python -B -X utf8 tools/experimental_demonstrators.py --output work/phase10-demonstrators
python -B -X utf8 tools/measure_experimental_stream.py --output work/phase10-stream-performance.json --duration 1 --long-duration 10
```

Usar el mismo intérprete y dependencias del candidato científico, con PyWavelets y SigMF-Python 1.14.0 disponibles; el segundo comando también requiere Qt para la caracterización gráfica separada. Para el primer comando elegí una carpeta nueva o vacía. Los artefactos en `work/` son generados localmente, no parte del código fuente. La medición prolongada elimina sus archivos temporales una vez verificados.

| Estudio | Contraste independiente | Resultado dirigido local de Windows |
|---|---|---|
| A · Generador y RX | Exponencial compleja con fase inicial 0,3 rad, Fs = 8.192 Hz y pico a 1.024 Hz | Error máximo 1,61×10⁻¹³ en 4.096 muestras; potencia 0,25 |
| B · DDC | Mezcla analítica, anulación de la interferencia alternante por FIR y convolución directa; particiones de 73 y 1.024 muestras | Error máximo 6,94×10⁻¹⁷; frecuencia residual 0 Hz; Fs final 4.096 Hz |
| C · DUC | Inserción de ceros, convolución, oscilador y ganancia de interpolación deducida del FIR | Tono a 1.152 Hz con amplitud 0,498796; imagen de −52,35 dBc a −2.944 Hz; misma salida con ambas particiones |
| D · Tiempo–frecuencia | Fase integrada de chirp lineal de 64 a 192 Hz, derivada de fase y centro de un pulso gaussiano | Error máximo de cresta STFT 0,0625 Hz, CWT 2,06 Hz; transitorio localizado a 0,50098 s |
| E · Reconstrucción | STFT/inversa contra las muestras originales; sumas y diferencias de Haar calculadas directamente | Error máximo STFT 5,98×10⁻¹⁶; DWT 3,51×10⁻¹⁶ |
| F · SigMF | Interoperabilidad bidireccional con SigMF-Python; verificación directa de bytes CF64 en el archivo y preservación de anotaciones | 4.096 muestras iguales sin error en el lector CF64 de SignalLab. El lector complejo de referencia devuelve CF32; igualdad exacta después de convertir la referencia a esa precisión. |
| G · Comunicaciones | QPSK natural con bits conocidos, atenuación 0,8 y dos símbolos rotados 90° | Tres errores en 256 bits y dos en 128 símbolos; BER = 0,01171875, SER = 0,015625, EVM RMS = 0,254951 |
| H · Comparación | Señal sintética de referencia y fixture de medición con reloj, frecuencia, fase, calibración y ruido distintos | Residuo RMS 0,04472136; error máximo del residuo 2,36×10⁻¹⁵ respecto del oráculo |
| I · Osciloscopio virtual | Códigos enteros conocidos, conversión a voltios y cálculo RMS directo | Seis muestras correctas, RMS 0,3609435 V, Fs = 4 kHz; únicamente consultas, canal cerrado |
| J · Procesamiento prolongado | Transporte, grabación y monitor por separado; duración nominal vs. tiempo real, pérdidas inyectadas y cancelación transaccional | Caracterización separada en [Rendimiento](PERFORMANCE.md) |
| K · Hardware físico | Dispositivo, revisión, driver y ajustes efectivos, ensayo controlado | Pendiente; ver [matriz de compatibilidad](DEVICE_QUALIFICATION.md) |
| L · Proyecto reproducible | Adquisición, reproducción SigMF, DDC, medición y comparación; guardar, reabrir, repetir por Python y CLI | Las tres salidas coinciden entre ejecuciones; validación de escritorio en suite específica, no en este runner headless |

La ejecución local anterior se realizó con CPython 3.14.10, NumPy 2.5.5, distribución PyWavelets 1.10.0 (su módulo informa 1.8.0; ver la discrepancia del paquete documentada en [Tiempo–frecuencia](TIME_FREQUENCY.md)) y SigMF-Python 1.14.0. Estos valores son una referencia dirigida y no sustituyen las pruebas acumulativas del SHA limpio en Windows y Linux. El [informe JSON local](evidence/windows-local-demonstrators.json) registra la plataforma, los oráculos y las huellas de archivos. El estudio L conserva tanto `experiment.slproj` como `repeated.slproj` con referencias y resultados de flujo.

Los resultados de D indican la precisión para ese chirp y la configuración empleada, no una resolución universal: la ventana temporal STFT es de 125 ms y la separación nominal de bins es de 2 Hz. El CWT ofrece una resolución dependiente de la escala. G emplea etiquetas de referencia válidas: los errores no constituyen una estimación estadística de BER de un enlace real. H utiliza un registro sintético, no una medición física.
