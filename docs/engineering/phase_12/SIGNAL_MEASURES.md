# Energía, potencia y valor eficaz

## Términos con crecimiento

La potencia global promedia el módulo al cuadrado sobre ventanas simétricas crecientes. Para reconocer señales del tipo p(t) exp(at) exp(iωt), el motor separa los términos por el grado del polinomio y la parte real del exponente. Antes de decidir si un grupo crece, suma los coeficientes complejos de las frecuencias equivalentes. En tiempo discreto, dos frecuencias separadas por 2π representan el mismo tono.

Cuando la señal está definida por tramos, se analiza cada semieje en su dirección de crecimiento. Un término exponencial decreciente tiene potencia media nula y puede aportar energía finita. Por ejemplo, para n·2⁻ⁿ·u[n] la energía es 20/27 y la potencia es cero. En cambio, para 2ⁿ·u[n] ambas medidas divergen. En una secuencia bilateral con valor cosh(n), la cota cosh(n) ≥ exp(|n|)/2 demuestra la divergencia directamente.

Las pruebas de `test_growth_measures` incluyen cancelación entre exponenciales de base negativa y tonos en Nyquist, amplitudes polinómicas, cambios de soporte y la diferencia con el caso continuo. Las fases no lineales y los parámetros sin resolver quedan fuera de esta regla. En Windows pasaron las 86 pruebas del lote de medidas y álgebra. El caso cosh(n) pasó de 44,19 s sin clasificación a 0,02 s con resultado exacto en una comparación local con el intérprete ya iniciado.

## Escala numérica y duración

En la ventana muestreada, las componentes real e imaginaria se escalan juntas con una potencia de dos antes de elevarlas al cuadrado. Para tiempo discreto se suman todas las muestras, incluidos ambos extremos. Para tiempo continuo se integran los trapecios de la densidad. El valor eficaz se obtiene antes de redondear la potencia media. Así, una amplitud constante de 2 × 10⁻¹⁶² conserva su valor eficaz aunque su cuadrado quede en el rango subnormal.

En la cuadratura adaptativa, cada tramo usa un intervalo local de longitud uno. Si una nueva muestra supera la escala inicial en más de 128 exponentes binarios, la integración del tramo se reinicia con esa nueva escala. Cada reinicio aumenta el exponente, acotado por el rango de los datos finitos. La conversión final rechaza desbordamientos y resultados positivos que se redondearían a cero.

Si los extremos tienen una precisión peor que una milmillonésima de la duración, el cálculo intenta trasladar la expresión a un origen local antes de convertirla a números de máquina. Por ejemplo, t − 10¹⁶ entre 10¹⁶ y 10¹⁶ + 3 equivale a integrar la rampa de 0 a 3. La energía es 9 y la potencia media del intervalo es 3. Al exportar muestras deben conservarse los tiempos originales. Si la conversión de los extremos altera la duración en más de esa tolerancia, se solicita un origen local.

## Decaimientos rápidos

La cuadratura de energía y la de Fourier comparten los puntos de corte. Para una envolvente exponencial de tasa real a se agregan puntos a una, ocho y cuarenta constantes de tiempo desde el máximo, cuando quedan dentro del tramo. Para una exponencial bilateral se incluye el centro. También se separan los tramos activos de los escalones al integrar sobre todo el eje.

Una referencia es exp(−10⁶t)·u(t). En [0, 1] la energía vale (1 − exp(−2 × 10⁶))/(2 × 10⁶). La transformada angular en todo el eje es 1/(10⁶ + iω). Ambas cantidades podían aparecer como cero cuando todos los nodos iniciales caían lejos del máximo.

Estos puntos de corte cubren formas reconocibles. Una expresión arbitraria puede tener picos fuera de los nodos de cuadratura. La ventana muestreada depende además de la resolución elegida. Las pruebas `test_numeric_signal_measures` contrastan las dos rutas con integrales conocidas y comprueban singularidades, períodos, valores complejos y límites de precisión.

En Windows pasaron 169 pruebas de medidas, Fourier, soportes discretos, contratos y prevención. Un barrido adicional de 45 señales moduladas, con tasas de 1 a 10⁷ y amplitudes entre 10⁻¹⁴⁰ y 10¹⁴⁰, dio un error relativo máximo de 1,085 × 10⁻⁹ frente a la integral cerrada. El barrido quedó incorporado a las pruebas de regresión.
