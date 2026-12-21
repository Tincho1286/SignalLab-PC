# Flujos · Validación de edición y recepción

El editor ahora comprueba los requisitos locales de la fuente antes de declarar listo el flujo y antes de abrir el visor. Verifica la selección USB, la dirección de red, la selección SigMF y la presencia de una señal discreta con reloj para reproducción. La disponibilidad física, el contenido de una grabación y la conexión al servidor se comprueban al abrir la fuente.

Cuando una nueva búsqueda devuelve un equipo distinto al seleccionado, el editor pide elegir otra vez. El bloque generador permite activar una copia como fuente sin perder el cableado de la otra. Si un menú contextual queda abierto durante la reconstrucción del diagrama, se descarta la acción sobre el puerto anterior.

## Evidencia dirigida

En Windows, sobre el mismo árbol posterior a `5104d6f`, con Qt fuera de pantalla, CPython y `COVERAGE_CORE=ctrace`, se ejecutaron dos grupos separados. Los módulos de prueba se resuelven incorporando `tests`, `tools` y la raíz a `PYTHONPATH`.

```powershell
python -B -m coverage run --branch --source=signallab_pc --data-file=../phase12-flows-prev-5104 -m unittest test_workflow_builder test_live_workflow
python -B -m coverage run --branch --source=signallab_pc --data-file=../phase12-flows-5104 -m unittest test_workflow_editing_paths test_live_compiler_boundaries
python -B tools/check_static.py
```

Pasaron las 61 pruebas anteriores, las 23 nuevas y la comprobación estática de 703 archivos. Las nuevas comprueban arrastre, puertos, ciclos, dependencias, recuperación tras cambios inválidos, selección de receptores simulados y límites de tamaño UTF-8. Para la STFT se comparan coeficientes y densidades con sumas exponenciales explícitas en ventanas solapadas que cruzan bloques. La respuesta al impulso de un sistema de primer orden se contrasta con la progresión geométrica esperada. No se abrió hardware de radio.

| Módulo | Líneas adicionales frente al primer grupo | Ramas adicionales frente al primer grupo |
| --- | ---: | ---: |
| live_workflow | 29 | 27 |
| workflow_builder | 88 | 43 |
| workflow_canvas | 57 | 20 |
| workflow_draft | 12 | 14 |
| workflow_live_source | 33 | 5 |
| workflow_operation_catalog | 1 | 1 |
| workflow_parameter_editor | 25 | 9 |
| Total | 245 | 119 |

Al contrastar el segundo grupo con los faltantes del diagnóstico integral `4316496`, se encontraron 224 líneas y 106 ramas coincidentes en esos siete módulos. Se alinearon bloques de líneas idénticas con `SequenceMatcher(autojunk=False)` y se exigió correspondencia de ambos extremos de cada arco. Es una señal de avance para priorizar la auditoría. El porcentaje global se recalcula únicamente en una ejecución integral sobre un SHA limpio.
