# Rendimiento y recursos

[Fase 12](README.md) · [Compatibilidad de proyectos](PERSISTENCE.md)

## Guardado y apertura de sesiones

El escritor JSON de 2.9.10 convertía todas las muestras del proyecto en listas de pares complejos antes de escribir. La indentación agregaba bytes al archivo y trabajo al intérprete. El escritor actual serializa bloques de hasta 8.192 muestras y conserva los campos y las versiones de los formatos de proyecto y sesión. Al terminar el archivo temporal, sincroniza su contenido y sustituye el destino. Una cancelación antes del reemplazo descarta el temporal y conserva el archivo anterior.

El perfil usó dos señales complejas de 262.144 muestras cada una, con una semilla fija para los valores. Cada lectura y cada escritura corrió en un proceso independiente en el mismo equipo con Windows 11 y Python 3.14.10. Se hicieron tres repeticiones por operación. La carga parte de un archivo recién escrito y comprueba todas las muestras, los índices y el reloj. El pico de memoria residente incluye Python, las bibliotecas y los datos del proceso. [Mediciones de 2.9.10](evidence/storage-2.9.10.json) · [Mediciones con escritura por bloques](evidence/storage-phase12.json)

| Operación | Tiempo mediano en 2.9.10 | Tiempo mediano en Fase 12 | Pico residente mediano en 2.9.10 | Pico residente mediano en Fase 12 |
| --- | ---: | ---: | ---: | ---: |
| Guardar JSON | 3,214 s | 0,830 s | 185,9 MiB | 114,7 MiB |
| Abrir JSON | 0,795 s | 0,647 s | 236,4 MiB | 208,1 MiB |
| Guardar `.slproj` | 0,100 s | 0,074 s | 114,7 MiB | 115,2 MiB |
| Abrir `.slproj` | 0,040 s | 0,040 s | 117,6 MiB | 117,1 MiB |

El JSON pasó de 50,63 a 20,63 MiB en ese perfil. El binario conservó 8,00 MiB y sigue siendo el mismo formato, con dos componentes de 64 bits por muestra. La diferencia de tiempo entre corridas del binario sirve como referencia de variación de la medición. El tamaño relativo de los dos archivos depende de los valores. El lector JSON sigue materializando el documento completo.

La lectura de 2.9.10 abrió también un JSON guardado con el escritor de Fase 12 y recuperó la misma ejecución de Flujos y la misma hoja CAS. La suite comprobó una exportación con múltiples bloques, ceros con signo, una componente subnormal y dependencias preservadas. También interrumpió una escritura con muestras ya volcadas al temporal y verificó que el destino anterior se mantuviera legible. Pasaron 58 pruebas focalizadas de sesiones, archivos, CAS y Flujos.

## Repetir la medición

Ejecutá el perfil con el entorno de Python fijado por el proyecto. El argumento `--source` permite usar un directorio con las fuentes de la versión de referencia. El informe conserva las huellas de los módulos de persistencia efectivamente usados.

```text
python -B -X utf8 tools/measure_session_storage.py --output work/session-storage.json
python -B -X utf8 tools/measure_session_storage.py --source RUTA_A_LAS_FUENTES_2_9_10 --output work/session-storage-2.9.10.json
```

Esta medición valora tiempo, memoria y tamaño del archivo para un perfil controlado. Queda pendiente repetirla en Linux y completar el perfil del candidato para navegación, cálculo, figuras, Flujos y SDR.
