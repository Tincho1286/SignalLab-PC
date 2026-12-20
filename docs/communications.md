# Comunicaciones digitales

[Manuales](README.md) · [Herramientas](tools.md) · [Descargas](../README.md#descargas)

## Interpretar una constelación y medir errores

En 4-PSK cada símbolo transmite dos bits mediante una de cuatro fases. El receptor observa una componente en fase I y otra en cuadratura Q. El ruido dispersa los puntos alrededor de las posiciones ideales y puede llevar una muestra a la región de decisión de otro símbolo.

## Simular un enlace

1. Abrí **Enlace digital** con **Ctrl+K**. Pedí **4096 bits aleatorios** y dejá vacía la entrada manual. Usá semilla **2026**.
2. Elegí **PSK**, orden **4** y mapeo **Gray**. Fijá la tasa en **12000 símbolos/s** y usá **8 muestras por símbolo**.
3. Seleccioná el pulso raíz de coseno alzado (**RRC**) con factor de caída **0,35**. Conservá la extensión predeterminada de 10 símbolos y la sincronización por **Referencia conocida**.
4. Activá **Agregar AWGN al final del canal**, fijá $E_b/N_0$ en **6 dB** y pulsá **Ejecutar enlace**. Abrí **Constelación**.

![Cuatro grupos de símbolos recibidos en el plano I/Q](assets/lab-communications-figure.png)

La tasa de muestreo es $12000\times8=96000$ muestras/s. El informe de esta práctica muestra 2048 símbolos útiles y 81 coeficientes por filtro RRC. Cada filtro simétrico introduce un retardo de 40 muestras. La comparación de símbolos requiere compensar ese retardo.

## Leer las métricas

| Medida | Qué compara | Ejecución ilustrada |
| --- | --- | --- |
| BER | Bits incorrectos sobre bits comparados | 12/4096 ≈ 0,293 % |
| SER | Símbolos incorrectos sobre símbolos comparados | 12/2048 ≈ 0,586 % |
| EVM RMS | Tamaño eficaz del vector de error respecto de la referencia | 34,49 % |

En este registro cada decisión equivocada cambió un bit. Con otras decisiones pueden cambiar varios. El aviso de pocos errores indica que la estimación tiene incertidumbre considerable. Para comparar dos configuraciones, aumentá la cantidad de bits o repetí el experimento con varias semillas.

Probá cambiar solo $E_b/N_0$ de 6 a 12 dB. Deberías observar grupos más concentrados. Si la BER medida cae a cero, eso solo indica que no observaste errores durante la prueba.

[Introducir ecos](channels.md) · [Estimar incertidumbre](statistics.md)
