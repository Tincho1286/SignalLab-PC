# Álgebra lineal numérica

El Workbench reúne estas operaciones en **Transformadas y cálculo → Métodos numéricos → Álgebra lineal numérica**. El selector muestra la matriz B sólo para ecuaciones lineales y mínimos cuadrados. La ayuda sigue al método activo. Los ejemplos cargan problemas pequeños con resultados verificables.

| Operación | Diagnóstico o salida |
| --- | --- |
| Rango y condición | Rango numérico, valores singulares reescalados y condición en norma 2 cuando el rango es completo a la tolerancia indicada. |
| Sistemas lineales | Solución compatible en norma mínima y base del espacio nulo cuando hay una familia. Se informa el residuo frente a cada lado derecho. |
| Mínimos cuadrados | Ajuste de norma mínima aunque los datos no sean compatibles. Se indica la compatibilidad estimada por separado. |
| LU, QR, Cholesky y SVD | Factores de la matriz reescalada y residuo de reconstrucción. QR incluye la desviación de la ortonormalidad. |
| Autovalores y autovectores | Pares en el orden calculado y residuo de los pares. Una matriz defectiva puede producir autovectores dependientes. |
| Pseudoinversa y espacio nulo | Pseudoinversa truncada por la tolerancia de rango y base ortonormal de las direcciones descartadas. |

Se evalúa rango en float64 con el criterio `σᵢ/σmáx > rcond`. La tolerancia automática es `max(m,n)·eps`. El CAS se conserva para rangos y resultados exactos. Para AX = B, se exige un residuo relativo no mayor a `32·max(m,n)·eps`. Mínimos cuadrados conserva ese diagnóstico aunque encuentre un ajuste válido. El error hacia atrás se mide como `‖Ax−b‖₂ / (‖A‖₂‖x‖₂+‖b‖₂)` por columna. Un residuo pequeño puede coexistir con un error hacia adelante alto si la matriz está mal condicionada. [NumPy, SVD](https://numpy.org/doc/stable/reference/generated/numpy.linalg.svd.html) · [SciPy, LU](https://docs.scipy.org/doc/scipy/reference/generated/scipy.linalg.lu.html)

## Recorrido reproducible

```python
from signallab_pc.matrix_application import MatrixRequest, run_matrix, store_matrix

request = MatrixRequest('least_squares', [[1, 0], [1, 1], [1, 2]], [0, 0, 3])
execution = run_matrix(request)
print(execution.study.arrays['solution'].ravel())  # [-0.5, 1.5]
result_id = store_matrix(project, execution)
```

La CLI acepta el mismo `request.document()` como JSON. Cada celda se expresa como un par `[real, imaginaria]`. La sesión conserva la solicitud, el informe, los datos y la huella verificada.

```text
python -m signallab_pc matrix --request matriz.json --output resultado.json
```

## Evidencia inicial y perfil

Las pruebas verifican reconstrucciones complejas, ortonormalidad, las cuatro identidades de Moore–Penrose, espacio nulo de una matriz ancha, autovalores independientes, residuos del ajuste, lados derechos con escalas distintas, rechazo por presupuesto y cancelación. La CLI ejecuta sin Qt y se compara con un oráculo complejo independiente. La prueba Qt verifica la operación, su ayuda y el informe almacenado.

En Windows, con OpenBLAS en un hilo, un estudio SVD de tamaño 16, 128 y 512 tardó 0,005, 0,215 y 2,919 s entre cálculo y codificación en una primera corrida. La preparación de un registro de tamaño 512 tardó 2,846 s adicionales y el pico observado del proceso fue 384,7 MiB. El residuo relativo de reconstrucción en los tres casos fue inferior a `3,1e-15`. Preparar la publicación en el worker evita trasladar esa codificación al hilo del Workbench. La ventana incorpora el registro validado sólo al entregar un resultado aceptado. La cancelación es cooperativa entre llamadas nativas. Quedan pendientes los perfiles oficiales y la medición final en Linux.
