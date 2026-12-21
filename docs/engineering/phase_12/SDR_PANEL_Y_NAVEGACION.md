# Panel SDR y navegación del espectro

Lote sobre `1ced144` en Windows con Qt fuera de pantalla. Se usaron dispositivos simulados, retorno digital y grabaciones SigMF sintéticas temporales. La validación no requiere conectar un equipo ni transmitir por radio.

## Problemas corregidos

- La reconstrucción de la lista USB podía seleccionar otro equipo por posición. Se conserva la identidad y se pide elegir si desaparece. En recepción se descartan respuestas de búsquedas obsoletas. En ráfagas se conserva el canal si sigue anunciado y se bloquea la confirmación si la consulta no ofrece un canal válido.
- Al eliminar una referencia o un segmento del proyecto, un selector podía seguir apuntando al registro anterior. Se informa la ausencia y se deshabilita la exportación del segmento perdido.
- El umbral de cuatro píxeles del navegador dejaba aplicado el último desplazamiento aunque se volviera al punto de partida. Se restauran los límites originales al regresar.

## Evidencia reproducible

Con el entorno del proyecto, `PYTHONPATH` apuntando a tests, tools y la raíz, `QT_QPA_PLATFORM=offscreen` y `COVERAGE_CORE=ctrace`:

```text
python -m coverage run --branch --source=signallab_pc --data-file=../phase12-sdr-1ced -m unittest test_sdr_panel_paths test_sdr_navigation_paths
python -m unittest test_sdr_desktop test_continuous_flow_monitors test_plot_inspection test_sdr_navigation_paths
python tools/check_static.py
```

Pasaron 25 pruebas dirigidas y 64 de contraste, con ocho de navegación en común. El control estático aprobó 703 archivos. Se comprobó, entre otros casos, que un tono a +1 kHz con centro en 102,7 MHz produce un pico en 102,701 MHz y conserva las muestras y su procedencia. También se verificaron el promedio de potencia, los picos del último bloque parcial y la estabilidad de la escala ante caídas breves.

| Archivo | Líneas antes pendientes alcanzadas | Ramas antes pendientes alcanzadas |
|---|---:|---:|
| sdr_panel.py | 107 | 55 |
| sdr_burst_dialog.py | 48 | 13 |
| sdr_spectrum_navigation.py | 17 | 16 |
| sdr_view.py | 8 | 7 |
| Total | 180 | 91 |

Comparación dirigida con las líneas y ramas pendientes del diagnóstico Windows de `4316496`. Se alinearon bloques idénticos mediante SequenceMatcher sin autojunk y se exigió correspondencia de ambos extremos de cada rama. El resultado no mide el cambio neto global, que incluye código nuevo y requiere otra ejecución integral sobre un mismo SHA.
