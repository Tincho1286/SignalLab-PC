# DSP en punto fijo

[Manuales](README.md) · [Herramientas](tools.md) · [Descargas](../README.md#descargas)

## Elegir los bits de una representación

Un formato con signo **I2Q14** reserva dos bits para la parte entera, incluido el signo, y catorce para la fracción. El punto binario indica cómo interpretar la palabra de 16 bits. Cada paso vale $2^{-14}$. Los valores posibles van desde −2 hasta $2-2^{-14}$.

## Representar 0,7

1. Buscá **Cuantización y representación** o **Precisión numérica** con **Ctrl+K**.
2. Elegí **Representar un número** y **Punto fijo con signo · IQ**. Ingresá 2 bits enteros, 14 fraccionarios y el valor `0.7`.
3. Seleccioná el redondeo con empates alejándose de cero. Calculá y compará las tres representaciones.

![Resultado de representar 0,7 como I2Q14](assets/lab-fixed.png)

| Lectura | Interpretación |
| --- | --- |
| `00.10110011001101` | Los dos bits de la izquierda representan la parte entera y el signo. |
| `0x2CCD` | La misma palabra escrita en hexadecimal. |
| 11469 | Código entero con signo. Para recuperar la magnitud, dividilo por 16384. |

Al multiplicar 0,7 por 16384 obtenés 11468,8. El entero más próximo es 11469. El error, calculado como salida menos entrada, es **1/81920**. Su magnitud queda por debajo de medio paso.

## Elegir un formato para un filtro

Repetí el cálculo con I3Q13. Conservás los 16 bits y duplicás el rango a costa de duplicar también el paso. Para un coeficiente pequeño, perder ese bit fraccionario puede cambiar la respuesta del filtro.

Al estudiar una realización, revisá por separado el formato de los coeficientes, productos y acumulador. Una suma intermedia puede desbordar aunque cada producto quepa por separado. Compará el módulo y la posición de los polos del diseño original con la versión cuantizada antes de usarla en un flujo.

[Diseño y análisis de filtros](tools.md#diseño-y-análisis-de-filtros) · [Mediciones en frecuencia](frequency-measurements.md)
