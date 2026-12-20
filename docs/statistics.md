# Estadística y señales aleatorias

[Manuales](README.md) · [Herramientas](tools.md) · [Descargas](../README.md#descargas)

## Medir la incertidumbre de una media

Una realización es una secuencia concreta de valores aleatorios. Aunque el proceso tenga media cero, el promedio de una realización finita rara vez da cero exacto. Monte Carlo permite observar cuánto cambia una estimación al repetir el experimento.

## Examinar una realización

Buscá **Generar ruido y realizaciones** con **Ctrl+K**. Elegí una gaussiana de media 0 y varianza 1, con una realización de 1024 muestras y semilla 12345. Calculá y abrí **Realizaciones**. Para una señal real, la componente imaginaria vale cero.

![Muestras de una realización gaussiana real](assets/lab-random-figure.png)

Para investigar si hay dependencia entre muestras, examiná la autocorrelación a retardos distintos de cero. Para estudiar dónde se concentra la potencia, usá una [estimación espectral](spectral-measurements.md). En un registro corto de ruido blanco pueden aparecer picos fortuitos.

## Repetir el experimento

1. Abrí **Monte Carlo** y elegí **Media**, distribución **Normal** y **Sin barrido**.
2. Usá media 0, desviación estándar 1 y **128 muestras por réplica**.
3. Pedí **128 réplicas**, confianza del **95 %** y semilla **2026**. Elegí una carpeta vacía donde se pueda guardar la campaña.
4. Pulsá **Simular** y abrí la figura **Convergencia**. La abscisa cuenta réplicas completas.

![Media acumulada a lo largo de 128 réplicas](assets/lab-statistics-figure.png)

Cada punto resume las réplicas disponibles hasta ese momento. Con muestras independientes, el error estándar teórico de la media de toda la campaña es $1/\sqrt{128\cdot128}=0.0078125$. En la ejecución ilustrada, la estimación fue **0,00945**, con intervalo aproximado **[−0,00554, 0,02445]**. El intervalo contiene la media del modelo.

La curva puede alejarse de cero temporalmente. Si cambiás la semilla, esperá otra trayectoria. Para contrastar escenarios, conservá el número de muestras y documentá si reutilizaste la misma semilla.

## Si ya tenés datos medidos

Con **bootstrap** se forman réplicas remuestreando el registro observado con reposición. Si existe dependencia temporal, el remuestreo independiente puede subestimar la incertidumbre. Comprobá esa dependencia antes de interpretar el intervalo.

[Señales aleatorias](tools.md#señales-aleatorias) · [Estimación autorregresiva](ar-estimation.md)
