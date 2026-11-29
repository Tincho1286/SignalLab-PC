# Realizaciones digitales en punto fijo

La opción **Formatos y ejecución → Filtrar con precisión finita → Realización con formatos por etapa** utiliza entrada real y H(z) digital causal. Conserva el filtro de entrada y las secciones disponibles. El formato base sirve de valor inicial para todos los puntos de cuantización.

| Estructura | Estado de la sección, en orden |
|---|---|
| Directa I | Entradas anteriores y después salidas anteriores, de la más reciente a la más antigua |
| Directa II | Valores anteriores del nodo intermedio. El valor actual pasa por el formato del estado antes de calcular la salida |
| Directa II transpuesta | Memorias de avance de la realización, comenzando por la que se suma a la salida |

El coeficiente normalizado a₀ es 1 implícito. En una cascada, la salida cuantizada de una sección es la entrada de la próxima. Productos y sumas pueden conservar precisión exacta o usar formatos separados. Con un acumulador activo cada actualización se convierte antes de la siguiente. El producto se convierte antes de sumar o restar y la salida antes de realimentarla. Los estados se actualizan en el orden de la sección y todos los coeficientes se congelan antes de procesar la primera muestra.

El resultado compara la ejecución con dos referencias en binary64. La primera usa los datos originales. La segunda usa la entrada, coeficientes y estados iniciales ya cuantizados, y permite medir la diferencia atribuible a las conversiones durante la ejecución. En ambos casos se conserva la misma estructura. Los errores de ejecución son medidas del registro. El reporte registra por separado los polos del modelo lineal y las repeticiones exactas de estado en tramos de entrada nula. Guarda los códigos completos incluso cuando la figura aproxima su valor en coma flotante.

## Ejemplo C. Ciclo con un polo dentro del círculo unitario

```python
from fractions import Fraction
from signallab_pc.filters import Transfer
from signallab_pc.fixed_filter import FilterFormats, FixedFilterRequest, execute_filter
from signallab_pc.model import Signal
from signallab_pc.precision import Encoding

q = Encoding('fixed', 2, 2)
spec = FixedFilterRequest(FilterFormats(q, q, q, q), 'direct_ii',
                          initial=(Fraction(1, 4),), tail=10, trace_states=True)
result = execute_filter(Transfer([1], [1, .75]), Signal([0]), spec)
assert result.document()['cycle']['period'] == 2
assert result.document()['output_codes'][:4] == [-1, 1, -1, 1]
```

Para CLI guardá un documento con `schema: 1`, `operation: "realize"` y `request` igual a `spec.document()`. Podés cargar un H(z) con `--system` y una señal con `--signal`, o seleccionar `--system-record` y `--record` dentro de `--session`.

```shell
python -m signallab_pc fixed --request realizar.json --system filtro.json --signal entrada.slbin --output ejecucion.slproj
```

La envolvente admite 65.536 muestras, orden directo 64 o 32 secciones, hasta 524.288 términos de producto por registro y hasta 262.144 códigos de estado si se pide traza. Los formatos admiten hasta 256 bits. El motor compara el estado entero completo con memoria acotada usando el detector de Brent. Cuando desaparece la entrada nula comienza un tramo distinto de análisis. El cálculo sondea la cancelación antes de preparar secciones y entre bloques de 64 muestras.
