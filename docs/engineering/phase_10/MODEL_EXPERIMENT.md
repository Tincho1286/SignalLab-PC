# Comparar un modelo con un registro

Guardá dos señales en **Resultados** y abrí **Comparar resultados…**. Elegí **Modelo–experimento** en Alineación de muestras. Usá A como referencia y B como registro a corregir. Ambos necesitan una tasa y un instante inicial. El gráfico y el CSV usan los mismos pares de muestras que el informe. Los registros originales siguen disponibles en el proyecto con su procedencia.

## Ajustes de B

| Ajuste | Cómo se aplica |
| --- | --- |
| Desplazamiento temporal | Se suma al instante de la primera muestra de B. Si B está retrasada 125 ms en su eje, indicá −0,125 s |
| Corrección de reloj | La tasa corregida es Fs de B multiplicada por 1 + ppm·10⁻⁶. Solo se comparan los instantes comunes. Las rejillas que no coinciden requieren un remuestreo previo explícito |
| Referencia de frecuencia | En banda base se conservan las referencias de cada registro. Para trasladar B al centro de A se suma la diferencia Fc de B − Fc de A al traslado adicional ingresado |
| Fase y ganancia | Se gira B desde la primera muestra almacenada y se aplica la ganancia lineal indicada. La rotación y el traslado requieren registros I/Q |
| Escala de amplitud | En unidades registradas, las entradas deben usar la misma unidad y normalización. En potencia calibrada, cada amplitud se multiplica por la raíz de su factor en W por unidad². La comparación de muestras queda en √W y las potencias quedan en W |

El traslado usa una exponencial compleja de frecuencia positiva cuando el ajuste es positivo. Si el ancho de banda de B está registrado y el traslado lo lleva fuera de Nyquist, la herramienta pide preparar la banda. Si el ancho de banda es desconocido, el informe identifica esa incertidumbre.

El informe conserva centro, ganancia, calibración, incertidumbre del reloj y procedencia de cada entrada junto con los ajustes. La potencia del residuo sin su media mide la variación de la diferencia y puede incluir ruido, retrasos, diferencias de adquisición y errores del modelo. Para comparar espectros o respuestas ya calculados, usá la comparación de resultados sobre un eje común. Las métricas BER, SER y EVM se comparan desde los experimentos de comunicaciones.

## Demostrador H

El ensayo parte de un tono de referencia de 128 Hz y una traza SigMF con desajustes conocidos. Corrige −0,125 s en el origen de B y +24.000 ppm en su tasa, que pasa de 2.000 a 2.048 Hz. Traslada B en 80 Hz y aplica 0,4 rad de fase inicial. Los factores de calibración son 4 y 16 W por unidad². El oráculo independiente da 64 pares comunes, potencia media de A de 4 W, error RMS de aproximadamente 0,04472136 √W y potencia del residuo sin su media de 0,0004 W.

```text
python -m unittest discover -s tests -p "test_experimental_comparison*.py" -v
```

Desde Python, `ComparisonRequest` acepta `alignment='experimental'` y un `ExperimentAlignment`. La consola `project compare` usa los mismos campos dentro de `experiment` en la solicitud JSON. En **Flujos → Comparar dos resultados**, el mismo modo admite dos registros del proyecto. El estudio se guarda y se puede repetir con las huellas de sus entradas y ajustes.
