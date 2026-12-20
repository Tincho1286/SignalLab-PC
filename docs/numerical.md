# Métodos numéricos

[Manuales](README.md) · [Herramientas](tools.md) · [Descargas](../README.md#descargas)

## Interpolar tres mediciones

Si conocés una magnitud en tres instantes, podés estimarla entre ellos. La interpolación lineal une cada par de puntos consecutivos con una recta. La pendiente expresa el cambio de la magnitud por unidad de tiempo.

## Cargar la tabla

1. Abrí **Interpolación y ajuste** con **Ctrl+K** y elegí **Lineal por tramos**.
2. Indicá **3** filas y completá las dos columnas como se muestra debajo. Cada fila corresponde a una observación.
3. Dejá los límites automáticos y la extrapolación desactivada. Pulsá **Calcular**.

| x (s) | y (V) |
| ---: | ---: |
| 0 | 0 |
| 1 | 2 |
| 3 | 1 |

![Tabla con tres mediciones y expresión por tramos](assets/lab-numerical.png)

## Leer el resultado

La primera recta sube 2 V por segundo. La segunda baja 0,5 V por segundo. Si escribís la función en las unidades originales, obtenés

$$
f(x)=\begin{cases}
2x & 0\leq x < 1,\\
2-0.5(x-1) & 1\leq x\leq 3.
\end{cases}
$$

El informe usa la coordenada auxiliar $u=(x-1.5)/1.5$ para evaluar la curva. Al reemplazar $x=2$ obtenés $u=1/3$ y **1,5 V**. En el gráfico, comprobá que la curva pasa por las tres mediciones. El residuo máximo en los nodos debe ser cero.

## Cuándo usar un ajuste

Pasar por todos los datos tampoco garantiza que el modelo describa lo que ocurrió entre mediciones. Si los valores tienen ruido y buscás una tendencia, elegí un ajuste y examiná los residuos. Para comprobar si el modelo predice bien, reservá algunas mediciones antes de ajustar.

Si falla la carga, revisá que cada fila tenga dos valores y que las abscisas sean estrictamente crecientes. Dos mediciones con la misma abscisa y ordenadas distintas requieren decidir cómo tratar las repeticiones antes de interpolar.

[Medición con cursores](cursors.md) · [Ecuaciones y matrices en el CAS](cas.md)
