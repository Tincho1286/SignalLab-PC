# Energía, potencia y valor eficaz

## Términos con crecimiento

La potencia global promedia el módulo al cuadrado sobre ventanas simétricas crecientes. Para reconocer señales del tipo p(t) exp(at) exp(iωt), el motor separa los términos por el grado del polinomio y la parte real del exponente. Antes de decidir si un grupo crece, suma los coeficientes complejos de las frecuencias equivalentes. En tiempo discreto, dos frecuencias separadas por 2π representan el mismo tono.

Cuando la señal está definida por tramos, se analiza cada semieje en su dirección de crecimiento. Un término exponencial decreciente tiene potencia media nula y puede aportar energía finita. Por ejemplo, para n·2⁻ⁿ·u[n] la energía es 20/27 y la potencia es cero. En cambio, para 2ⁿ·u[n] ambas medidas divergen. En una secuencia bilateral con valor cosh(n), la cota cosh(n) ≥ exp(|n|)/2 demuestra la divergencia directamente.

Las pruebas de `test_growth_measures` incluyen cancelación entre exponenciales de base negativa y tonos en Nyquist, amplitudes polinómicas, cambios de soporte y la diferencia con el caso continuo. Las fases no lineales y los parámetros sin resolver quedan fuera de esta regla. En Windows pasaron las 86 pruebas del lote de medidas y álgebra. El caso cosh(n) pasó de 44,19 s sin clasificación a 0,02 s con resultado exacto en una comparación local con el intérprete ya iniciado.
