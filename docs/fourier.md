# Fourier y análisis espectral

[Documentación](README.md) · [Convenciones matemáticas](conventions.md) · [Medidas espectrales](spectral-measurements.md)

## Cómo interpretar la fase de una DFT

Probá `cos(pi*n/4)` desde n = 0 con 64 muestras, ventana rectangular y DFT de 64 puntos. El registro contiene ocho períodos completos. Los únicos coeficientes distintos de cero en aritmética exacta aparecen en k = ±8, con módulo 32 y fase cero. En los demás índices, el redondeo puede producir números complejos diminutos cuyo ángulo cambia mucho ante variaciones insignificantes.

En la versión en desarrollo, la figura, el cursor y la tabla de resultados omiten la fase en esos niveles. Si ves **N/D**, podés consultar el coeficiente en las columnas real e imaginaria. La DFT y su inversa siguen usando todos los valores almacenados.

El umbral de visualización es $4\varepsilon\max(1,\lceil\log_2 N\rceil)P$, donde $P$ es el máximo absoluto entre las partes reales e imaginarias de toda la DFT y $\varepsilon=2^{-52}$ en doble precisión. Se usa como orientación para el redondeo. Una señal real muy débil también puede quedar debajo de ese umbral.

![Dos líneas de módulo 32 en la DFT centrada y fase nula en ambas](assets/lab-fourier-figure.png)

## Elegir el cálculo

| Herramienta | Entrada y pregunta | Coordenada del resultado |
| --- | --- | --- |
| **Serie de Fourier** | Una señal periódica continua o discreta. ¿Qué coeficientes permiten sintetizar un período? | Armónico entero $k$. |
| **Transformada de Fourier continua** | Una señal en tiempo continuo. ¿Qué espectro corresponde a su definición en el eje temporal? | Frecuencia angular en rad/s. |
| **DTFT** | Una secuencia discreta. ¿Cuál es su espectro entre dos frecuencias elegidas? | Frecuencia angular en rad/muestra. Se repite cada $2\pi$. |
| **DFT** | Un registro finito. ¿Cuáles son los valores del espectro en $N$ frecuencias uniformes? | Bin $k$ o frecuencia angular centrada. |
| **PSD y Welch** | Un registro y su tasa de muestreo, cuando la escala es física. ¿Cómo se distribuye la potencia promedio? | Frecuencia en Hz cuando se usa la tasa de muestreo. |
| **STFT y espectrograma** | Un registro observado por ventanas, con longitud, separación y longitud de FFT. ¿Cuándo aparece cada componente? | Centro de cada ventana y frecuencia, con las unidades que admite el reloj. |

Para un análisis algebraico, revisá los límites y las condiciones presentadas en el informe. Una señal periódica de duración infinita puede tener líneas espectrales con pesos de Dirac. Su área es el peso de cada línea. Una aproximación numérica usa una rejilla o una cuadratura y debe interpretarse dentro de los límites que declara el cálculo.

## Ejemplo reproducible con un impulso desplazado

El registro tiene cuatro muestras y su primer índice es $n=1$. Sus valores son $[1,0,0,0]$, por lo que $x[n]=\delta[n-1]$. En **DFT → Transformada directa**, elegí datos por muestras, ingresá esos cuatro valores y fijá el índice inicial en **1**. Usá **Índices de la señal (n)** como referencia de fase y **N = 4**. Si aparece el selector de ventana, elegí la rectangular.

Para este registro, la definición entrega $X(\omega)=e^{-j\omega}$. En los bins centrados, las frecuencias son $-\pi,-\pi/2,0,\pi/2$ y los resultados son $[-1,j,1,-j]$. El módulo vale 1 en cada bin. Con **Primera muestra del registro** como referencia, los cuatro valores son 1 porque el primer dato se considera $m=0$. El cambio de fase representa exactamente la diferencia entre las dos convenciones.

Abrí el gráfico, elegí **Representación** y cambiá entre módulo y fase y las componentes real e imaginaria. En **Índice k centrado** podés comprobar los bins $-2,-1,0,1$. Si habilitás la superposición DTFT para el mismo registro y con la misma referencia, cada bin debe coincidir con la curva a su frecuencia correspondiente.

![Figura de una secuencia discreta con las componentes real e imaginaria y el selector Representación en el encabezado](assets/engineering-figure.png)

La captura muestra la vista de una secuencia de ejemplo. En una figura discreta, cada tallo representa una muestra guardada. La tabla y los cursores permiten examinar sus coordenadas.

### La misma verificación en Python

```python
import numpy as np
from signallab_pc.model import Signal
from signallab_pc.operations import dft, idft

x = Signal([1, 0, 0, 0], origin=1)
spectrum = dft(x, length=4, centered=True, phase_reference="sample_indices")
np.testing.assert_allclose(spectrum.values, [-1, 1j, 1, -1j], atol=1e-14)

recovered = idft(spectrum, restore_origin=True)
assert recovered.origin == 1
np.testing.assert_allclose(recovered.values, x.values, atol=1e-14)
```

## Qué armónicos quedan después de filtrar

En la versión en desarrollo, elegí **Transformada de Fourier continua**, dirección **Inversa** y método **Algebraico**. Ingresá este espectro en rad/s.

```text
where(abs(w)<5,1,0)*ImpulseTrain(w,2)
```

El tren tiene una línea de área unitaria cada 2 rad/s. El filtro deja pasar las de −4, −2, 0, 2 y 4 rad/s. La línea de frecuencia cero aporta la media de la señal. Cada par de líneas simétricas aporta un coseno.

$$
x(t)=\frac{1+2\cos(2t)+2\cos(4t)}{2\pi}.
$$

La misma respuesta puede aparecer como suma de exponenciales complejas. Para comprobarla, evaluá en $t=0$, donde las cinco contribuciones se suman y dan $5/(2\pi)$.

Probá reducir el corte a 3 rad/s. Desaparece el coseno de 4 rad/s. Si elegís exactamente 4 rad/s, el salto del filtro cae sobre dos impulsos y el producto requiere una convención adicional. SignalLab avisa de la discontinuidad. Si conocés el área que debe tener cada línea de borde, podés agregarla explícitamente con `Dirac(w-4)` y `Dirac(w+4)` al espectro con corte en 3 rad/s.

## Ventanas, escalas y resolución

La longitud observada determina cuánto tiempo abarca el registro. La longitud $N$ de la DFT fija el paso $2\pi/N$ en el eje angular. Agregar ceros densifica las muestras del espectro. Para separar dos tonos cercanos también importan la duración observada y el lóbulo principal de la ventana. Compará ventanas con el mismo registro y la misma grilla si querés aislar su efecto.

Para una señal real, una representación unilateral de densidad combina la potencia de ambos lados en los bins interiores. Los extremos de continua y Nyquist, cuando Nyquist está presente, se cuentan una sola vez. Para una señal compleja, conservá ambos lados si querés medir la potencia que existe a cada lado de cero.

Una magnitud en dB y una densidad de potencia responden a preguntas distintas. El informe de PSD indica el método, la escala y las unidades. Integrá la densidad sobre la banda para estimar la potencia contenida allí. Si exportás para comparar, guardá también la ventana, el reloj, el soporte y la convención de normalización. [Medidas espectrales](spectral-measurements.md) · [STFT y ventanas](time-frequency.md)

## Revisar y reutilizar un espectro

Para practicar con una fase cuadrática, elegí **DTFT inversa**, método **Algebraico**, y escribí `cos(w^2)`. Usá el período de −π a π y pedí cinco muestras desde −2. La fórmula utiliza las integrales de Fresnel. La secuencia es real y par, con valores aproximados 0,255555, 0,262215, 0,180066, 0,262215 y 0,255555. En el CAS podés comprobar la muestra central con `subst(r1,n,0)` si guardaste la expresión en la primera celda.

En este ejemplo, los bordes del intervalo importan. La fórmula se repite cada 2π a partir del segmento elegido. Si desplazás ese segmento sin modificar la fórmula, obtenés otra extensión periódica.

- Una fase distinta con el mismo módulo puede provenir de un origen temporal diferente. Confirmá la referencia antes de comparar.
- Para invertir una DFT, usá los $N$ bins complejos completos. Un recorte visual, una columna de módulo o una PSD no contienen las mismas muestras complejas.
- La DTFT inversa integra un período completo del espectro. Un polo como $1/\omega$ hace divergir la integral ordinaria incluso si se asigna un valor aislado en $\omega=0$. Un valor principal requiere su propia definición espectral. Una singularidad integrable, como $1/\sqrt{|\omega|}$, sí admite la inversa en $[-\pi,\pi]$ y da $x[0]=2/\sqrt{\pi}$.
- En una CTFT, una aproximación que integra un intervalo finito solo representa el registro y la cuadratura indicados. Revisá el soporte al comparar con la forma algebraica.
- Para preservar el cálculo y las relaciones con su entrada, guardá la sesión. En **Resultados** se puede abrir el registro original y llevarlo a una herramienta compatible. [Sesiones e intercambio](file-formats.md)
