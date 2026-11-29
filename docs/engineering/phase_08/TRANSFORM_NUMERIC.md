# Transformadas racionales numéricas

**Transformadas racionales numéricas** comparte la solicitud `TransformNumericRequest` entre el escritorio, Python y la CLI. Acepta funciones racionales en `s` o `z`. La entrada se puede escribir como fórmula o reutilizar desde Resultados, con su reloj y su región de convergencia. El visor de transferencias también puede ocultar las partes del plano que quedan fuera de la ROC.

## Alcance

- La evaluación de una transformada usa puntos estrictamente interiores a la ROC, con inclusión de `z=0` cuando el límite es regular. La evaluación algebraica es una opción explícita y marca cuáles puntos quedan fuera de la ROC. Los polos quedan sin valor en ambas vistas. El grado admitido es hasta 256 y la solicitud acepta hasta 4.096 puntos.
- Laplace inversa calcula valores causales reales de funciones estrictamente propias en un máximo de 64 tiempos positivos y con hasta 32 polos después de las cancelaciones verificadas. La regla de de Hoog compara dos órdenes y delimita el intervalo según la mayor frecuencia de polo que deben resolver. Para impulsos, soporte no causal u oscilaciones fuera de esa envolvente se dispone de la inversa algebraica. [Documentación de mpmath](https://mpmath.org/doc/current/calculus/inverselaplace.html)
- Z inversa integra sobre un círculo en la ROC indicada y obtiene los coeficientes con una FFT inversa. Repite el cálculo con una malla más densa hasta satisfacer la tolerancia o alcanzar 65.536 puntos. El indicador combina la diferencia entre mallas y una estimación de redondeo. Acepta hasta 4.096 índices solicitados del intervalo [−4096, 4096]. [Convención de la FFT inversa de NumPy](https://numpy.org/doc/stable/reference/generated/numpy.fft.ifft.html)
- El refinamiento estima error dentro de estos perfiles. El informe conserva la malla, el indicador y el resultado por punto. La herramienta entrega una `Signal` reutilizable sólo si cada muestra satisface la tolerancia y la cuadrícula temporal es regular. La cancelación impide la publicación del lote completo.

## Ejemplo reproducible

```python
from signallab_pc.filters import Transfer
from signallab_pc.transform_numeric_application import TransformNumericRequest, run_transform_numeric

system = Transfer([1], [1, -0.5], sample_period_s=0.01, roc={"mode": "right"})
request = TransformNumericRequest("inverse", (-2, -1, 0, 1, 2), radius=1)
execution = run_transform_numeric(system, request)
print(execution.signal.values)  # Aproximadamente [0, 0, 1, 0.5, 0.25]
```

Guardar `system.to_document()` y `request.document()` como `system.json` y `request.json` permite ejecutar el mismo cálculo sin Qt. La sesión de salida conserva la procedencia y las muestras en índices `n` con frecuencia de muestreo de 100 Hz.

```text
python -m signallab_pc transform-numeric --system system.json --request request.json --output inverse.json
```

## Evidencia dirigida

Los oráculos usan exponenciales geométricas para las tres ROC, una secuencia adelantada, polos continuos repetidos, oscilación y crecimiento. Otras pruebas comprueban el rechazo de un contorno exterior, singularidades, límites por oscilación y grado, la reutilización desde el escritorio, la ausencia de Qt en CLI y la cancelación antes de persistir.
