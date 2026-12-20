# RF y microondas

[Manuales](README.md) · [Herramientas](tools.md) · [Descargas](../README.md#descargas)

## Medir una línea de transmisión

Un puerto es un plano de referencia donde se describen las ondas que entran y salen de una red. Una línea tiene dos extremos. En esta práctica el puerto 1 es la entrada y el puerto 2 se conecta a la carga. La reflexión en la carga y la reflexión que observa el generador pueden tener distinta fase.

## Caracterizar la línea

Buscá **Líneas y adaptación** con **Ctrl+K**. Elegí **Línea uniforme** y cargá los datos de la tabla. Primero dejá vacía la carga para usar la terminación adaptada predeterminada (`matched`).

| Campo | Valor | Significado |
| --- | --- | --- |
| Frecuencia inicial y final | `5e8` y `1.5e9` Hz | Barrido de 500 MHz a 1,5 GHz. |
| Puntos de la rejilla | 401 | Incluye 1 GHz en el centro del barrido. |
| Referencia de entrada | 50 Ω | Impedancia respecto de la que se mide la reflexión de entrada. |
| Longitud | 0,1 m | Distancia física entre los puertos. |
| Impedancia característica | 50 Ω | Relación tensión/corriente de una onda viajera. |
| Factor de velocidad | 0,8 | Velocidad de fase como fracción de la velocidad de la luz en el vacío. |
| Atenuación | 0 dB/m | Modelo sin pérdidas. |

![Red de dos puertos y frecuencia de lectura de 1 GHz](assets/lab-rf.png)

El informe debe indicar una velocidad de fase de **239 833 966,4 m/s**. A 1 GHz, la constante de fase es $\beta=2\pi f/v_p\approx26.1981$ rad/m. Multiplicá por la longitud para obtener el ángulo eléctrico en un sentido, unos 2,62 rad.

## Agregar una carga

Ingresá **100** en el campo de carga y volvé a calcular. Como la carga es resistiva, su coeficiente de reflexión vale $\Gamma_L=(100-50)/(100+50)=1/3$. Tomando la distancia $d$ desde la carga hacia el generador, la reflexión a la entrada de esta línea sin pérdidas es

$$\Gamma_{in}=\Gamma_L e^{-j2\beta d},\qquad d=0.1\,\mathrm{m}.$$

El factor dos aparece por el viaje de ida y vuelta. En **Carta de Smith Z** el punto gira alrededor del centro con el barrido de frecuencia. El radio se mantiene en 1/3. En **Reflexión de entrada** esperá aproximadamente −9,54 dB y en **VSWR**, 2. El valor en dB corresponde a $20\log_{10}|\Gamma|$. La pérdida de retorno se expresa con el signo contrario.

Probá una carga de 50 Ω. Ahora el punto coincide con el centro de la carta y la relación de onda estacionaria vale uno. Para estudiar la variación con la frecuencia, usá un barrido con varios puntos.

## Leer una red multipuerto

En **Redes multipuerto**, cada fila de la matriz S corresponde al puerto de salida y cada columna al puerto excitado. Para una red de dos puertos, $S_{21}$ describe la transmisión desde el primero al segundo y $S_{11}$ la reflexión en el primero, con los otros puertos adaptados. Al conectar una carga distinta de la referencia, calculá de nuevo la reflexión de entrada.

[Mediciones en frecuencia](frequency-measurements.md) · [Lectura con cursores](cursors.md)
