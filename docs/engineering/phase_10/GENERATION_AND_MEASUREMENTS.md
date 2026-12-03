# Generación y mediciones de registros experimentales

La generación y la edición entregan un `Signal` con los índices, el reloj físico cuando está disponible y el significado de las muestras. `generate_blocks` entrega los mismos valores en bloques contiguos con su índice absoluto y su contexto experimental. La ruta `experiment` utiliza los mismos motores y guarda los resultados en un proyecto SignalLab.

## Generación

`GeneratorPlan` admite tono real o I/Q, exponencial amortiguada o creciente, multitono, los tres chirps, pulso gaussiano, tren rectangular, ráfaga, PRBS y MLS. Cada parámetro de frecuencia se expresa en Hz de banda base. Para una muestra de desplazamiento `k` desde el origen, `t = k/Fs`. La fase inicial es la del primer índice, con independencia de su valor absoluto. En I/Q se genera `A·exp(jφ)` y en real se toma su parte real. La frecuencia central explícita describe la referencia RF del registro.

| Barrido | Frecuencia instantánea | Ciclos acumulados desde el inicio |
| --- | --- | --- |
| Lineal | `f0 + Δf·t/T` | `f0·t + Δf·t²/(2T)` |
| Cuadrático | `f0 + Δf·(t/T)²` | `f0·t + Δf·t³/(3T²)` |
| Exponencial | `f0·exp(a·t/T)`, `a = ln(abs(f1/f0))` | `f0·T·expm1(a·t/T)/a`, con límite `f0·t` cuando `a = 0` |

`T = N/Fs` es el límite derecho del registro. La última muestra se toma en `(N−1)/Fs`. El tren rectangular tiene ancho y separación definidos en muestras. Puede continuar la fase de la portadora durante los intervalos en cero o reiniciar la fase en cada pulso. La gaussiana usa el centro y el desvío estándar en segundos relativos al primer índice.

La PRBS y la MLS son secuencias deterministas. `seed` es un entero no nulo y se convierte en un vector de `order` bits, del menos al más significativo. El LFSR mantiene su estado entre bloques. Las muestras bipolares mapean 0 a `−A` y 1 a `+A`. Con los taps primitivos predeterminados, el período es `2^order − 1`. La PRBS admite taps personalizados y deja su período indeterminado. La MLS requiere los taps primitivos predeterminados. [Documentación de SciPy sobre `max_len_seq`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.max_len_seq.html)

## Edición y medidas

- El anexado y la repetición usan una rejilla sintética con la tasa de entrada. Se registra la procedencia del primer índice y los intervalos originales. El modo de concatenación contigua exige el mismo reloj y comprueba el siguiente índice de cada tramo.
- La envolvente multiplica por una ganancia adimensional por índice y registra su huella. El retardo fraccionario separa un desplazamiento entero exacto y una interpolación sinc con ventana Kaiser de `2H+1` coeficientes. La convolución usa extensión por cero y el tramo interior converge mejor cuanto más lejos esté la señal de Nyquist y del borde. Se guardan los coeficientes efectivos y el retardo aplicado.
- La energía discreta es `Σ|x[n]|²` y la potencia media usa el divisor `N`. Cuando existe `Fs`, se informa además `N/Fs` y la energía ponderada por el tiempo según el modelo de retención de una muestra. Estas cantidades describen la ventana almacenada. La media compleja, la tendencia de mínimos cuadrados, los picos y los cruces por cero se refieren a los índices del registro.
- PAPR es `máx(|x[n]|²)/media(|x[n]|²)` y el factor de cresta es su raíz. En un registro nulo ambos son indefinidos. dBFS requiere una escala completa de amplitud y dBm requiere un factor de calibración explícito de potencia. La normalización devuelve unidades adimensionales y conserva `Fs` y los índices. Valores físicos finitos fuera de float64 se indican en notación científica.

En **Señales → Editar muestras**, abrí una secuencia con Fs y elegí **Operar registro…**. La operación toma los valores de la tabla al abrir el diálogo. Concatenar, repetir, aplicar una envolvente, retardar, ajustar amplitud y fase o normalizar crea una nueva salida con sus entradas registradas. Si cambiás el primer índice en la tabla, los instantes físicos de las muestras permanecen asociados a sus nuevas etiquetas. En **Medir un registro**, los índices elegidos delimitan también el cálculo de picos, factor de cresta, tendencia, PAPR y potencia calibrada.

La suma, el corrimiento entero, el remuestreo, la modulación digital y la PSD conservan sus motores de SignalLab. Los registros nuevos se pueden usar en estas operaciones mediante `Signal`.

## Recorrido reproducible desde consola

Guardá el plan en `plan.json`.

```json
{"kind":"chirp_linear","sample_rate_hz":48000,"samples":4800,"frequency_hz":1000,"end_frequency_hz":6000,"representation":"iq","amplitude":0.75}
```

```text
python -m signallab_pc experiment generate --request plan.json --output chirp.slproj
python -m signallab_pc experiment measure --session chirp.slproj --record ID --output medido.slproj
python -m signallab_pc experiment normalize --session chirp.slproj --record ID --mode power --target 1 --output normalizado.slproj
python -m signallab_pc experiment delay --session chirp.slproj --record ID --delay-samples 2.25 --output retardado.slproj
python -m signallab_pc experiment gain --session chirp.slproj --record ID --amplitude 0.5 --phase-rad 1.5707963267948966 --output rotado.slproj
```

Usá el `result_id` de la generación en lugar de `ID`. También podés usar `repeat --repetitions N`, `concatenate --placement contiguous` o `envelope`. Para concatenar o aplicar una envolvente indicá `--second-record ID` dentro de la misma sesión o `--secondary-signal RUTA`. Las operaciones admiten `--timeout` y `--max-work-bytes`.

## Evidencia dirigida

En Windows con CPython 3.14.10, aprobaron 20 pruebas experimentales, incluidas 13 de generación, composición, medición y CLI. Se contrastaron fases cerradas, autocorrelación circular de una MLS, picos de DFT, retardo de un tono, potencia calibrada, límites, cancelación y lectura de los proyectos escritos por CLI. El tono de 8.388.608 muestras en bloques de 65.536 registró 0,948 s y 5,91 MiB de pico de asignaciones trazadas, frente a una duración de señal de 4,194 s. Esta medición corresponde solo a generación y consumo secuencial de bloques en esa máquina.

La integración de edición y medición pasó 51 pruebas dirigidas en Windows. Se comprobó la unión exacta de dos segmentos, el rechazo de una discontinuidad sin resultados parciales, la alineación de una envolvente por índices, la conservación del archivo anterior ante una entrada inválida y la transferencia de la salida a DFT. La comprobación de medidas tomó `[0, 2, 0]` V de un intervalo de tres muestras con calibración de 2 W/V². Obtuvo una potencia media de `8/3` W y PAPR de `3`.
