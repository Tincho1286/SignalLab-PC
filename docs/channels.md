# Canales de propagación

[Manuales](README.md) · [Herramientas](tools.md) · [Descargas](../README.md#descargas)

## Simular una señal con un eco

En un canal multitrayecto, varias copias de una transmisión alcanzan el receptor con retardos y ganancias diferentes. Para observar el efecto de un solo eco, usá el ejemplo siguiente.

## Definir las trayectorias

1. Buscá **Canal multitrayecto** con **Ctrl+K**. Elegí **Expresión** e ingresá `cos(pi*n/4)`, con índice inicial 0 y 64 muestras.
2. En **Trayectorias** escribí una línea por llegada. A la izquierda del signo igual va el retardo en muestras y a la derecha, la ganancia de amplitud.
3. Dejá desactivada la normalización de energía y pulsá **Aplicar canal**.

```text
0 = 1
4 = 0.35
```

![Trayectorias y perfil de potencia del canal de dos llegadas](assets/lab-channels.png)

## Predecir la salida

La primera copia llega intacta. La segunda llega cuatro muestras después con el 35 % de la amplitud. El canal produce

$$y[n]=x[n]+0.35x[n-4].$$

El coseno completa un período en ocho muestras. Cuatro muestras de retardo equivalen a media vuelta, de modo que el eco se opone al trayecto directo. Entre los índices 4 y 63 deberías ver **0,65 veces la señal original**. Las cuatro primeras muestras solo contienen la llegada directa. Desde 64 hasta 67 queda la cola del eco. Por eso el resultado tiene 68 muestras.

## Interpretar el perfil

La potencia de cada trayecto es el cuadrado del módulo de su ganancia. La suma del perfil es $1+0.35^2=1.1225$ y el retardo medio ponderado es $4(0.35^2)/1.1225\approx0.4365$ muestras. Para expresarlo en segundos, dividí por la frecuencia de muestreo en Hz. Esa suma de potencias por trayecto no predice por sí sola la amplitud del coseno recibido, que también depende de la fase relativa.

Abrí **Respuesta del canal**. Si cambiás el retardo a ocho muestras, las copias coinciden en fase para este tono y la amplitud en la zona de solapamiento sube a 1,35. Con otros tonos, el mismo canal puede reforzar unas frecuencias y atenuar otras.

[Enlace digital](communications.md) · [Fourier y espectros](fourier.md)
