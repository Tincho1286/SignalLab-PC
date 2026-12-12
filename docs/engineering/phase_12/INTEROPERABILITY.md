# Interoperabilidad de expresiones y registros

La revisión de WP06 parte del commit `e85765c`. Comprueba dos recorridos completos entre herramientas, con condiciones de dominio y con registros que incluyen reloj.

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

## Reproducción local

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:QT_QPA_PLATFORM='offscreen'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -B -X utf8 -m unittest test_cas_worksheet test_workbench_cas_controls test_workbench_transform_reuse test_workbench_variant_inputs test_workbench_transfer test_project_workflows
python -B -X utf8 -m unittest test_rf_network test_rf_application test_touchstone_rf_storage test_project_link_workflow test_rf_workbench
```

En Windows pasaron 107 pruebas del conjunto de CAS y procesamiento de señales y 56 del conjunto de RF. Para cerrar WP06, quedan por revisar otros recorridos de RF, comunicaciones, estadística e instrumentación y por repetir la validación sobre el candidato final de 3.0.0 en Windows y Linux.
