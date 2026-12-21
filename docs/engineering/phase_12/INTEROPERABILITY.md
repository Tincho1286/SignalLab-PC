# Interoperabilidad de expresiones y registros

## Integridad al incorporar resultados

Al importar un proyecto, SignalLab valida los identificadores incluidos en `calculated_data` contra los registros del archivo de origen. Antes, una referencia sin destino podía terminar apuntando a una señal ajena si su identificador coincidía con el de un registro abierto. Si falta un registro, el mensaje identifica el informe afectado y la importación se cancela antes de modificar el catálogo.

Los informes históricos pueden aparecer antes que los registros a los que enlazan. En ese caso se comprueba que los vínculos internos y la procedencia explícita formen en conjunto un grafo sin ciclos. Se conservan los identificadores nuevos al importar solo un resultado con sus dependencias. Las tuplas de Python reciben el mismo tratamiento que las listas de JSON.

Las mediciones incompletas conservan su informe sin inferir una variable temporal de un dominio desconocido. En Flujos, un grupo de trayectorias con entradas incompatibles mantiene la numeración de los canales válidos. Un grupo sin canales utilizables deja de ofrecerse como fuente.

En Windows, las siete pruebas anteriores de `CatalogTransactions` en `622b17b` y las quince del conjunto ampliado se ejecutaron sobre el mismo código de proyecto, con el módulo ya importado y dos mediciones independientes de `ctrace`. Pasaron ambos conjuntos. Las líneas recorridas en `project.py` pasaron de 270 a 423 y las ramas de 121 a 220. La diferencia corresponde a esa clase de pruebas y puede incluir rutas que otras pruebas ya cubrían. La comprobación específica de sesiones, canales, almacenamiento y catálogo pasó 86 pruebas, incluidas las de transacciones.

## Importación numérica de MATLAB

El lector de archivos `.m` conserva los índices enteros cuando se escribe un rango con inicio, paso y final enteros. Por ejemplo, `9007199254740993:9007199254740995` produce tres índices consecutivos. La conversión anterior a doble precisión redondeaba ambos extremos y producía cinco valores, algunos repetidos. Los rangos decimales siguen usando el cálculo de extremos con precisión flotante.

Una variable llamada `i` o `j` puede intervenir en una multiplicación explícita. En `i=7; z=2+3i; y=2+3*i;`, el resultado de `z` es complejo y el de `y` vale 23. También se preserva el módulo positivo del menor entero de 64 bits y se rechazan los huecos en matrices como `[1,,3]` para evitar desplazar las muestras siguientes.

### Medición dirigida en Windows

Se ejecutaron las mismas fuentes con el trazador `ctrace` en dos bases independientes. El conjunto de referencia reunió los seis casos anteriores de `MatlabNumericContract`, los módulos `test_matlab_channels` y `test_workbench_signal_import`, la clase `MatlabNumericContracts` de `test_math_study_workflows` y los tres casos de MATLAB de `HealthExchangeContracts`. El segundo añadió los siete casos nuevos de `MatlabNumericContract`, incluidos vínculos y filtros HDF5 no admitidos. Se usaron archivos sintéticos locales.

| Pruebas aprobadas | Líneas de matlab_import.py | Ramas del módulo |
| --- | --- | --- |
| 33 previas | 333 / 342 | 214 / 234 |
| 40 con regresiones | 342 / 342 | 231 / 234 |

Las tres ramas restantes corresponden a operadores o nodos que el analizador de la sintaxis admitida no genera. Se mantienen en el denominador. La cobertura de ramas del módulo es del 98,72 % en esta prueba dirigida. La medición global y la validación cruzada se realizan por separado.

La revisión de WP06 parte del commit `e85765c`. Comprueba dos recorridos completos entre herramientas, con condiciones de dominio y con registros que incluyen reloj.

## Formato de exportación y conflictos de nombres

Si el nombre termina en una extensión distinta del formato elegido, se pide corregir el nombre o cambiar de formato antes de escribir. Así se evita que un nombre anterior terminado en `.npy` haga perder el eje y los metadatos al elegir JSON. Sin extensión, se agrega la que corresponda al formato.

`tests/test_result_export_contracts.py` ejercita el diálogo de conflictos de Qt sobre el par de señales par e impar. Comprueba que cancelar conserva los archivos, que renombrar aplica el mismo sufijo a ambas señales y que al reemplazar se recuperan las muestras complejas, los índices negativos y la frecuencia de muestreo.

## Del CAS a métodos numéricos

La conversión de una expresión a una función de una variable real comprueba los puntos excluidos antes de integrar, derivar o buscar raíces. Un producto distinto de cero exige que cada factor sea distinto de cero. El módulo y las potencias racionales de exponente distinto de cero conservan la exclusión de los ceros de su base. Esta comprobación permite reconocer factores repetidos sin expandir el polinomio.

Para un argumento racional real, el coseno hiperbólico nunca se anula. El seno hiperbólico se anula cuando el argumento vale cero. En ambos casos se excluyen los polos del argumento. El adaptador limita esta reducción a numeradores y denominadores de grado hasta ocho y admite hasta ocho intervalos. Si no puede certificar la condición, rechaza la conversión. Por ejemplo, con un argumento imaginario, cosh(ix) equivale a cos(x) y sus ceros se repiten indefinidamente.

La coordenada real admite valores complejos de la función. En la rama principal, la integral de 1/√x vale 2 entre 1 y 4 y −2i entre −4 y −1. El adaptador rechaza el intervalo de −1 a 1 porque atraviesa un punto excluido. Esto limita el método de integración por intervalos y no implica que la integral impropia sea divergente. Las pruebas de `tests/test_cas_numerical_handoff.py` verifican ambos resultados y el rechazo sin guardar resultados parciales.

## De CAS al generador

La hoja representa el supuesto `t>=1` como pertenencia al intervalo cerrado por la izquierda. Antes, el envío no reconocía esa representación cuando CAS había identificado la variable por su nombre. Además, un borrador que ya tenía activada la repetición podía envolver una expresión recién cargada con su período anterior.

El botón de CAS y la Biblioteca de resultados cargan la fórmula mediante el mismo editor. El editor reemplaza el contexto de la expresión, desactiva la repetición anterior y conserva la referencia al resultado de origen. Con `assume(t>=1)` y `t+2`, el generador empieza en 1 s. Se verificaron los cinco valores esperados para un paso de 0,5 s y el rechazo al desplazar el inicio a 0 s. Para un índice entero con cota abierta `n>3/2`, el primer índice válido es 2. El envío automático de una fórmula continua con cota abierta sigue rechazándose para preservar su dominio.

## De una serie discreta a CAS, proyecto y Flujos

La vista parcial `[1, 3]` ocupa los índices −3 y −2 de la definición `Repeat(2*n+1,n,3,-1)`. Tiene una tasa de 8 muestras/s, tiempo inicial de 0,125 s y amplitud en voltios.

1. **Serie discreta** usa la definición para construir el período `[1, 3, -1]` desde el índice −3. El período generado queda como un registro derivado de la vista parcial. El reloj y las unidades acompañan a los coeficientes.
2. **CAS** recibe los coeficientes. `idfs(ans)` recupera las tres muestras con su índice, su reloj y su unidad. Al enviar ese resultado a una herramienta, se conserva la relación con la celda de origen.
3. **Sesión** guarda los datos en `.slproj` y vuelve a abrir la celda seleccionada en CAS y la entrada de la herramienta. **Flujos** usa el registro recuperado y un FIR con coeficientes `[0.5, 0.5]` y período de 0,125 s. La salida causal en el intervalo de entrada es `[0.5, 2, 1]`. Su energía discreta es 5,25 V². La definición del flujo recupera los identificadores de sus dos entradas para repetir la ejecución.

Los coeficientes se contrastaron con la suma directa sobre los índices −3 a −1. Los valores del FIR y la energía se comprobaron a partir de la convolución causal y la suma de cuadrados. Otra prueba verifica que una referencia intacta en CAS conserva la fórmula periódica de la tabla. Una tabla modificada pierde esa asociación hasta que se la procese como un registro nuevo.

## De Touchstone a un proyecto y una cascada reutilizable

Al terminar un cálculo que usa un archivo Touchstone, **Redes multipuerto** vincula su entrada a la red verificada que acaba de guardar en Resultados. El borrador conserva la selección más reciente si el archivo se cambia durante el cálculo. Las sesiones guardadas antes de la primera importación mantienen la ruta externa.

El recorrido de prueba importa dos redes no recíprocas a 100 MHz y 200 MHz. Una declara el orden `21_12` y la otra `12_21`. Las referencias de entrada, conexión interna y salida son 50 Ω, 75 Ω y 100 Ω. Se comprueban las dos transmisiones por separado mediante el producto de los coeficientes correspondientes, dado que ambos puertos internos están adaptados. Después de sustituir el contenido de los dos archivos externos, la sesión reabierta vuelve a calcular los mismos resultados. La cascada se ejecuta también en Flujos y se vuelve a importar su exportación Touchstone. Se comparan las matrices complejas, las frecuencias, las referencias y los vínculos de procedencia. [Especificación Touchstone 2.0](https://ibis.org/touchstone_ver2.0/touchstone_ver2_0.pdf)

La validación previa de Flujos comprueba las frecuencias y las referencias internas, incluidas las redes producidas por pasos anteriores. La prueba con tres tramos introduce una diferencia de 1 Ω en el segundo punto de frecuencia de la segunda conexión. Flujos identifica esa etapa antes de publicar registros. Al habilitar la renormalización interna, el resultado coincide con la solución por impedancias en serie bajo las referencias externas originales.

La interpolación cartesiana conserva los extremos y los valores finitos cuando una pendiente intermedia desborda. Las pruebas cubren un punto medio con extremos de signos opuestos y un caso donde el peso redondeado a cero todavía produce un valor representable. Se conserva el cálculo directo habitual en rangos ordinarios. En Windows, la mediana de 11 repeticiones sobre una red de dos puertos con 32.768 frecuencias pasó de 13,16 a 14,40 ms. Con ocho puertos y 4.096 frecuencias pasó de 20,20 a 22,51 ms. En ambos perfiles se obtuvo la misma matriz que en `e1dca5b`.

## De un enlace simulado a comparación I/Q y densidad espectral

Flujos conserva la tasa, el origen temporal y la representación I/Q de las señales producidas por un enlace dentro de la misma ejecución. La validación previa usa esos datos para comparar dos registros y para rechazar una Fs de PSD incompatible con la señal antes de modificar el proyecto. Cuando el receptor debe estimar el arribo, la hora de la primera decisión queda pendiente del cálculo. Un error de reloj que impide decodificar sigue permitiendo estudiar las formas de onda disponibles.

La prueba usa una señal BPSK de 32 símbolos a 2.000 símbolos/s y cuatro muestras por símbolo. Se alinea una copia invertida en fase y se verifica que el residuo sea menor que 2×10⁻¹⁴. La integral de la PSD es 0,25, la potencia que se obtiene directamente de la amplitud de las muestras. Se comprueban la unidad, el reloj de 8.000 muestras/s y el vínculo de origen. El proyecto se guarda, se vuelve a abrir y repite la PSD con los mismos valores. Un segundo recorrido distingue un retardo entero de una muestra de un cambio de reloj del 1 %. El primero desplaza el arribo. El segundo deja disponible la PSD de la señal del filtro adaptado a 8.080 muestras/s aunque el receptor no pueda decidir los símbolos.

Welch y Bartlett acumulan las potencias en una escala binaria por frecuencia y aplican el promedio antes de convertir el resultado al rango de float64. Para dos bloques de dos muestras, `[10^154, 10^154]` y `[0, 0]`, el primer bloque aporta 2×10³⁰⁸ en continua y la PSD promedio es 10³⁰⁸ a Fs = 1 Hz con ventana rectangular. El cálculo informa un desbordamiento si la PSD promedio tampoco es representable.

En Windows, con 11 repeticiones de Welch sobre I/Q sintético a 48 kHz, segmentos de 1.024 muestras y 50 % de solapamiento, la mediana pasó de 15,33 a 20,65 ms para 65.536 muestras y de 61,10 a 82,31 ms para 262.144 muestras. Los valores coincidieron con los de `36b4dcc` dentro de una tolerancia relativa de 10⁻¹³ en ambos perfiles.

## De una traza instrumental a Fourier, CAS y Flujos

La DFT incorpora la representación real o I/Q, la calibración, el reloj, el estado de continuidad y la referencia a la adquisición cuando trabaja con todas las muestras o con un tramo inicial. La IDFT verifica los valores de los bins y su convención antes de recuperar ese contexto. Un espectro editado o una DFT con relleno de ceros conserva el reloj y las unidades ordinarias disponibles. La inversa declara el formato interno de punto flotante y el contexto mantiene los datos del instrumento de origen.

El recorrido con el osciloscopio virtual compara seis tensiones conocidas, con Fs de 4.000 Hz y una primera muestra 1,25 ms antes del disparo. La comparación experimental conserva los seis pares, en voltios, y da un error absoluto máximo menor que 2×10⁻¹⁶ V. Se verifica el SHA-256 del bloque binario, la condición simulada y la procedencia entre registros. El mismo proyecto se vuelve a abrir, se ejecuta el flujo completo y se reutiliza por separado el espectro guardado.

En CAS, los comandos `dft` e `idft` conservan la calibración I/Q, la frecuencia central y un reinicio con pérdida desconocida al guardar y volver a importar la tabla. También se comprueba la inversa de un tramo, el relleno y el cambio de un bin o de la numeración de los bins. Sobre 262.144 muestras I/Q sintéticas a 48 kHz, la mediana de 11 repeticiones de la ida y vuelta DFT/IDFT en Windows pasó de 59,55 a 64,96 ms respecto de `3ee9594`, con una diferencia menor que 10⁻¹⁵ respecto de las muestras de entrada en ambos casos. El resultado califica el recorrido simulado. La aceptación de instrumentación física conserva su expediente independiente.

## Reproducción local

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:QT_QPA_PLATFORM='offscreen'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -B -X utf8 -m unittest test_cas_worksheet test_workbench_cas_controls test_workbench_transform_reuse test_workbench_variant_inputs test_workbench_transfer test_project_workflows
python -B -X utf8 -m unittest test_rf_network test_rf_application test_touchstone_rf_storage test_project_link_workflow test_rf_workbench
python -B -X utf8 -m unittest test_project_link_workflow test_project_statistics_workflow test_communications_experiment test_communications_storage test_communications_channel_link test_communications_pipeline test_communications_impairments test_math_dsp_application test_math_sampling_fourier test_experimental_comparison
python -B -X utf8 -m unittest test_experimental_workflow test_cas_worksheet test_project_workflows test_math_dsp_application test_math_sampling_fourier test_instrument_scope test_instrument_desktop test_sigmf_storage
```

En Windows pasaron 107 pruebas del conjunto de CAS y procesamiento de señales, 56 del conjunto de RF, 88 del conjunto de comunicaciones y estadística y 148 del conjunto instrumental y de Fourier. Los conjuntos comparten algunas pruebas. Para cerrar WP06, quedan por revisar otros cruces entre herramientas y por repetir la validación sobre el candidato final de 3.0.0 en Windows y Linux.
