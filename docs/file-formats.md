# Importar, exportar y reutilizar datos

[← Documentación](README.md)

## Fuentes de una entrada

Las entradas numéricas compatibles ofrecen **Fórmula**, **Muestras**, **Archivo** y **Resultado**. Cada operando puede usar una fuente diferente: por ejemplo, sumar una señal calculada con un CSV o multiplicar dos registros importados.

La importación está disponible desde el selector de Resultados y los editores algebraicos compatibles. El tipo de dato, el dominio, la variable y las unidades determinan qué puede cargarse.

| Formato | Datos y uso |
| --- | --- |
| JSON de señal | Muestras complejas, origen, paso, dominio, unidades, expresión y metadatos. |
| CSV/TSV | Tabla de eje y valores. Los CSV propios incluyen nombre, dominio, unidades y metadatos. En archivos externos se eligen columnas, separador y unidades. |
| NumPy `.npy` | Un vector numérico de muestras reales o complejas. Al cargarlo en la interfaz se elige el eje. La CLI usa índices a partir de `n=0`. |
| Señal `.slbin` | Muestras complejas, eje, expresión y metadatos, con huella de integridad. |
| MATLAB `.mat` | Variables numéricas compatibles, con selección de variable, canal y eje. Usá archivos propios o de fuentes confiables. |
| MATLAB `.m` | Asignaciones y expresiones numéricas admitidas por el importador de datos. |
| Touchstone `.sNp` / `.ts` | Redes S/Z/Y en el laboratorio de RF. Conserva frecuencias, matrices y referencias representables en la versión elegida. |
| JSON de sistema | Numerador, denominador, dominio, secciones cuando existen, avances, reloj y ROC registrada según versión del formato. |
| JSON de realización | Bloques, conexiones, signos y posiciones. Se abre desde **Diagrama** en Función de transferencia y análisis. |
| JSON de Resultados | Selección exportada con sus datos y dependencias. Permite recuperar objetos compatibles y su procedencia. |
| JSON de sesión completa | Resultados y dependencias de toda la biblioteca, herramientas abiertas y borradores compatibles. |
| Proyecto `.slproj` | Sesión completa con muestras y datos científicos en bloques binarios y huellas de integridad. |
| JSON algebraico | Expresión, variable y condiciones de un cálculo compatible. |

## Ejes y metadatos

Una secuencia discreta requiere índices enteros de paso uno. Un registro continuo o espectral necesita un eje uniforme para las operaciones que trabajan con una señal de paso constante. Las tablas no uniformes de análisis de frecuencia conservan su formato de análisis; no se convierten en señales uniformes.

Los valores complejos conservan sus partes real e imaginaria. Cuando se registran, el reloj físico y las unidades acompañan a los datos. La importación no convierte automáticamente entre tiempo continuo y discreto, ni entre rad/s y rad/muestra.

## Redes Touchstone

En **Redes multipuerto**, elegí **Abrir Touchstone…** y calculá. Al completar el cálculo, la entrada queda vinculada a la red importada en Resultados. Guardá la sesión para conservar esa red en el proyecto. Si cambiás el archivo externo y querés tomar la nueva medición, abrilo de nuevo desde el formulario.

Touchstone 2.0 permite una impedancia de referencia por puerto. Al conectar dos redes, elegí **Igualar referencias internas** si las referencias del puerto de salida de la primera y el puerto de entrada de la segunda difieren. Las referencias de los puertos externos se conservan. La exportación Touchstone requiere que la referencia de cada puerto sea constante en frecuencia. [Especificación Touchstone 2.0](https://ibis.org/touchstone_ver2.0/touchstone_ver2_0.pdf)

## Señales y expresiones

Una tabla finita no define por sí sola una fórmula infinita, un período o una ROC. Usá los registros en las herramientas numéricas y las expresiones en los editores algebraicos compatibles. Un impulso Dirac continuo se conserva por posición y peso, separado de las muestras ordinarias.

## Exportación

Desde **Resultados → Exportar resultado** podés guardar una señal como JSON, CSV, SLBIN o NPY. NPY guarda los valores con precisión compleja de 128 bits. Usá JSON o SLBIN para conservar también la fórmula y el reloj físico. El CSV de SignalLab conserva el eje y el encabezado de metadatos de la tabla. Los sistemas usan su JSON de transferencia y, cuando corresponde, tablas de respuesta en frecuencia. **Resultado con dependencias** guarda el objeto seleccionado junto con las entradas y las referencias registradas durante el cálculo.

## NumPy desde Python y la terminal

```python
from signallab_pc.numpy_exchange import load_numpy_signal, save_numpy_signal

signal = load_numpy_signal('muestras.npy', domain='continuous', origin=0, step=1 / 16000)
save_numpy_signal(signal, 'copia.npy')
```

La importación admite NPY 1.0 y 2.0 con un vector numérico homogéneo. Los enteros de 64 bits deben estar entre −2⁵³ y 2⁵³ para conservar exactitud en la representación interna. Las matrices requieren seleccionar un canal en origen y exportarlo como vector. [Especificación de NPY](https://numpy.org/doc/stable/reference/generated/numpy.lib.format.html)

```sh
python -m signallab_pc dft --signal muestras.npy --output estudio.slproj
python -m signallab_pc project export-signal --session estudio.slproj --record ID_DEL_RESULTADO --output espectro.npy
```

`dft` entrega el identificador del resultado como `result_id`. Usalo para exportar el vector o elegí `.slbin` como destino para conservar sus unidades y metadatos espectrales.

## ROC de transferencias

Los formatos 1 a 3 conservan coeficientes, avances y reloj según su versión. El formato 4 añade ROC digital: `right`, `left` o `radius` con radio positivo. El formato 5 añade ROC analógica: `right`, `left` o `line` con una parte real `sigma` interior a la franja. Los bordes se determinan por los polos no cancelados del modelo almacenado.

La ausencia de ROC se conserva explícitamente: una expresión racional no fija por sí sola causalidad ni estabilidad bilateral. El archivo de frecuencia JSON también conserva la transferencia y su interpretación matemática. Los CSV conservan su tabla de datos habitual.

## Conservar resultados entre sesiones

En la edición en desarrollo podés guardar una función por tramos aunque todavía falten valores o condiciones. Al volver a abrirla, la tabla conserva el orden, las celdas vacías y el valor de **En los demás casos**. Si estabas mirando la **Vista matemática**, elegí **Por tramos** para seguir editando. Una condición incompleta sigue necesitando que la termines antes de calcular.

Si escribiste una expresión condicional a mano en **Una expresión**, se vuelve a abrir como texto editable. Para compartir el cálculo con alguien que usa una edición anterior, exportá el resultado por separado. Las versiones anteriores pueden rechazar sesiones completas con estos nuevos borradores.

**Archivo → Sesiones → Guardar sesión completa** conserva la biblioteca, sus vínculos, las herramientas abiertas y sus entradas compatibles. Guarda también las condiciones algebraicas, las matrices y las señales por canal. Si editaste muestras, la sesión guarda cuáles cambiaron y conserva la fórmula como referencia.

**Abrir sesión completa** valida el archivo antes de reemplazar la sesión abierta y admite formatos desde la 1.9.3. Para sumar resultados exportados o proyectos anteriores a la sesión abierta, usá **Incorporar resultados**.

Tras un cierre inesperado, SignalLab ofrece recuperar el último punto local. La sesión incluye los resultados con sus títulos y etiquetas, la hoja CAS con variables y borrador y las entradas compatibles. Los gráficos se pueden regenerar desde sus herramientas. Para migrar una sesión histórica, abrila y guardá una copia con otro nombre en JSON o `.slproj`. [Detalles del formato y la migración](development/README.md#sesiones-de-escritorio) · [Compatibilidad verificada](engineering/phase_12/PERSISTENCE.md)
