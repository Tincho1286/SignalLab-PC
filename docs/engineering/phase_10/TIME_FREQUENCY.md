# Análisis tiempo–frecuencia y wavelets

## STFT y síntesis

El análisis usa el motor STFT histórico. El coeficiente de la ventana es `FFT(x·w)/Σw`. El espectrograma presenta ese módulo, potencia por bin o densidad. En Hz, la densidad bilateral de cada ventana es `|FFT(x·w)|²/(Fs·Σw²)`. La potencia por bin multiplica por `Fs/NFFT`. En unidades angulares se aplica el jacobiano de `ω=2πf`. La conversión a unilateral exige muestras reales y combina los bins interiores conjugados. Se conservan el bin DC y Nyquist cuando `NFFT` es par. Un registro discreto requiere `Fs` explícita para mostrar Hz.

El intervalo de la ventana controla el soporte temporal. Su forma y longitud determinan la resolución y el ancho de ruido equivalente `Fs·Σw²/(Σw)²`. `NFFT>L` aumenta la densidad de puntos del eje mediante relleno por ceros. El informe distingue ambos efectos y registra la separación de bins y el ancho de la ventana. La escala de densidad en dB representa una densidad cero mediante `−∞`.

La reconstrucción usa los coeficientes complejos bilaterales y la misma ventana. Divide el resultado de solapamiento y suma por `Σ w²` en cada muestra. Se informan COLA y NOLA como propiedades del salto y la ventana. La síntesis verifica además la cobertura finita de los bordes y conserva índices, unidades y reloj original. [Documentación SciPy de `check_NOLA`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.check_NOLA.html)

## CWT, escalograma y análisis multirresolución

- `analyze_cwt` admite Morlet real, sombrero mexicano y Morlet compleja `cmor1.5-1.0`. Recibe un vector de escalas crecientes, produce coeficientes complejos por escala y traslación y entrega frecuencia equivalente `f_c/(s·Δt)`. La frecuencia equivalente debe caer dentro de Nyquist. El ancho de la wavelet y los bordes afectan la interpretación de crestas y transitorios. La banda cerca del borde afectada por la extensión en cero se informa como `ceil(s·radio_del_soporte_numérico)` muestras por lado.
- El escalograma usa `|CWT|²`. Sus unidades y la normalización dependen de la wavelet. La calibración de PSD se obtiene con la opción de densidad de STFT o con los estimadores espectrales de SignalLab.
- `decompose_wavelet` admite Haar, Daubechies de orden 2 y 4, Symlet 4 y Coiflet 1. Las extensiones admitidas son simétrica, periodizada, por ceros y reflejada. El nivel 1 tiene el detalle más fino. `reconstruct_wavelet` recupera todos los coeficientes o suma los niveles elegidos y corta la muestra adicional de la extensión cuando la longitud original era impar.
- `denoise_wavelet` permite elegir niveles y umbral duro o suave. El duro pone en cero los coeficientes por debajo del límite. El suave reduce en el umbral su módulo, conservando la fase. El umbral automático usa los detalles del nivel 1. Para ruido gaussiano real estima `σ = mediana(|d₁|)/0,67449` y aplica `σ√(2 ln N)`. Para ruido circular complejo estima `RMS = mediana(|d₁|)/√ln 2` y aplica `RMS√ln N`. Estas estimaciones pueden confundir transitorios de la señal con ruido. El usuario puede fijar el umbral o preservar niveles de detalle.

[Documentación de CWT](https://pywavelets.readthedocs.io/en/stable/ref/cwt.html) · [Modos de extensión de PyWavelets](https://pywavelets.readthedocs.io/en/stable/ref/signal-extension-modes.html)

## Ruta headless y evidencia

Las tres operaciones guardan la salida con su entrada como padre en el proyecto. Usá el `result_id` de la generación para el argumento `--record`.

```text
python -m signallab_pc experiment stft-reconstruct --session chirp.slproj --record ID --length 64 --overlap 32 --nfft 128 --output stft.slproj
python -m signallab_pc experiment wavelet-reconstruct --session chirp.slproj --record ID --wavelet db4 --level 3 --output dwt.slproj
python -m signallab_pc experiment wavelet-denoise --session chirp.slproj --record ID --mode soft --output filtrado.slproj
```

En Windows se probaron 32 casos experimentales, incluidos los oráculos de Fourier por suma directa, integración de densidades, recuperación I/Q, detalles Haar por pares, transitorios y crestas de CWT, reconstrucción compleja impar y mejora de error cuadrático medio con ruido reproducible. Las coberturas de líneas y ramas alcanzaron 90/94 y 32/36 en tiempo–frecuencia, y 183/189 y 54/60 en wavelets. La cobertura acumulativa y la integración del escritorio permanecen pendientes.

## Dependencia y trazabilidad

PyWavelets complementa SciPy para CWT y DWT. El lock fija por URL y SHA-256 las ruedas CPython 3.14 de Windows x64 y Linux x86-64. Se verificaron ambos hashes y los tres avisos originales de licencia. Los binarios Linux se inspeccionaron desde el archivo y su prueba dinámica queda para la matriz. Las ruedas oficiales de 1.10.0 incluyen un `pywt/version.py` que informa 1.8.0, mientras que `METADATA` identifica 1.10.0. En Windows se observó la misma discrepancia en la rueda de 1.9.0. La calificación identifica el artefacto por versión de distribución, URL, hash e inventario de binarios. [Ruedas PyPI de PyWavelets](https://pypi.org/project/PyWavelets/1.10.0/#files) · [Avisos de dependencias](../../../THIRD_PARTY_NOTICES.md)
