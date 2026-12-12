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

## Reproducción local

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:QT_QPA_PLATFORM='offscreen'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -B -X utf8 -m unittest test_cas_worksheet test_workbench_cas_controls test_workbench_transform_reuse test_workbench_variant_inputs test_workbench_transfer test_project_workflows
```

Las 107 pruebas de este conjunto pasaron en Windows, y la comprobación focalizada incluyó reabrir el archivo `.slproj` en el escritorio. Estos recorridos cubren un caso de procesamiento de señales. Para cerrar WP06, quedan por revisar los recorridos restantes de comunicaciones, RF, estadística e instrumentación y por repetir la validación sobre el candidato final de 3.0.0 en Windows y Linux.
