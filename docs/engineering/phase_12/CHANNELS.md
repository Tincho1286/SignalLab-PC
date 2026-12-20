# Canales de un proyecto

Abrí **Resultados → Administrador de canales**. Cada fila representa un registro. Las dos casillas de la izquierda son independientes.

| Procesar | Ver | Uso |
|---|---|---|
| Sí | Sí | Calcular y dibujar la señal. |
| Sí | No | Procesar el registro sin agregar otra curva. |
| No | Sí | Mantener el original a la vista mientras procesás una copia. |
| No | No | Conservar el registro para usarlo después. |

Al seleccionar una fila podés consultar el historial, cambiar el color, renombrarla o enviarla a otra herramienta. El nombre se guarda en el proyecto. Los datos originales permanecen disponibles. Para un gráfico XY, marcá **Ver** en dos filas. La primera ocupa el eje horizontal. Si necesitás comparar niveles, superponé los canales o activá la misma escala vertical en los paneles vinculados.

## Medir un sistema con una entrada y varias salidas

1. Cargá la entrada y las salidas como registros discretos. Verificá las unidades, el inicio, la longitud y la frecuencia de muestreo. Para medir retardo físico necesitás una captura sincronizada.
2. Marcá **Procesar** en las salidas. Elegí **Comparar con referencia** y seleccioná la entrada X. Si X también está marcada, se usa una sola vez.
3. Pulsá **Procesar**. El informe queda en el proyecto junto con las correlaciones y, si hay suficientes datos, las densidades cruzadas. Cada fila de las matrices usa el mismo orden que las columnas. X aparece primero.

Por ejemplo, si X contiene un impulso en la muestra 4 e Y contiene el mismo impulso en la muestra 9, el máximo aparece en +5. A 1 kHz corresponde a 5 ms. Un máximo aislado describe el desplazamiento de mayor similitud. Para atribuirlo a una propagación real, comprobá que los relojes estén sincronizados y que no haya otras copias de la señal.

### Cómo interpretar el informe

- La correlación se calcula como $R_{yx}[k]=\sum_n y[n+k]x^*[n]/N$ sobre los pares disponibles. La versión normalizada divide por la raíz del producto de las potencias medias. Los extremos tienen menos pares. Un empate o un registro constante deja el retardo indeterminado.
- El informe resta el valor de X al de Y. La amplitud es RMS. La energía discreta es la suma de los módulos al cuadrado. La potencia media es esa suma dividida por N. Si la amplitud está en voltios, la potencia media se expresa en V². Para convertir a vatios hace falta conocer la carga.
- Las matrices usan muestras centradas y covarianza con divisor N−1. La correlación de la matriz mide asociación a retardo cero tras restar las medias. Puede diferir del valor a retardo cero de la curva normalizada.
- Con Fs y al menos ocho muestras, Welch usa una ventana Hann de longitud $L=\min(256,\lfloor N/2\rfloor)$ y comparte $\lfloor L/2\rfloor$ muestras. El informe indica cuántas muestras finales quedaron fuera. Se conserva la componente continua.
- La densidad cruzada usa $S_{yx}=E[YX^*]$ con normalización por Fs y energía de la ventana. La fase es la de Y respecto de X. Para un retardo de d muestras, la fase ideal es $-2\pi f d/F_s$ módulo $2\pi$.
- $H_1=S_{yx}/S_{xx}$ resulta útil cuando el ruido no correlacionado está principalmente en la salida. $H_2=S_{yy}/S_{yx}^*$ supone ruido principalmente en la entrada. Una coherencia $|S_{yx}|^2/(S_{xx}S_{yy})$ baja exige cautela con ambos estimadores. Una coherencia alta por sí sola tampoco demuestra causalidad.
- **N/D** indica que falta una condición para estimar el dato o que se excedió el rango numérico. El umbral relativo de cada denominador es $10^{-12}$ de su máximo espectral. Es una protección numérica. La incertidumbre de una medición real depende también del ruido y del número de segmentos.

## Comparar espectrogramas

Elegí **STFT y espectrogramas** y un perfil. Antes de calcular, revisá la cantidad de ventanas, la memoria estimada y las condiciones de reconstrucción. Con **Personalizado** podés ajustar longitud, solape y puntos FFT. Dejá en blanco los ajustes que quieras calcular automáticamente. Aumentar los puntos FFT con ceros acerca los bins. Para separar tonos próximos suele hacer falta observar más tiempo por ventana.

Todos los canales seleccionados comparten una grilla. Si sus duraciones u orígenes difieren, prepará registros alineados antes del cálculo. Los mapas se generan desde los coeficientes almacenados. Cancelar durante su preparación descarta el lote completo.
