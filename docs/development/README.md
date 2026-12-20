# Desarrollo

[← Documentación](../README.md)

## Preparar el entorno

El proyecto usa el CPython de 64 bits fijado en [`.python-version`](../../.python-version). Desde la raíz, en PowerShell:

```powershell
.\setup_windows.ps1 -NoLaunch
.\.venv\Scripts\python.exe -B main.py
```

El primer comando prepara el entorno y las dependencias fijadas. Si hay un entorno de otra versión, lo guarda en `work/` antes de migrarlo. El segundo abre la aplicación. También se puede crear `.venv` con el CPython fijado e instalar `requirements-lock.txt` manualmente.

## Control matemático

Antes de empaquetar, los constructores oficiales ejecutan `tools/check_math.py`. La [guía de fiabilidad](../mathematical-reliability.md) describe las referencias y el alcance. Un fallo bloquea la construcción; `work/math-checks.json` conserva el informe local.

## Estructura

```text
signallab_pc/    Aplicación, motores, modelos y recursos
tests/          Casos existentes de cálculo y comportamiento
tools/          Herramientas de mantenimiento y publicación
docs/           Guías, alcance, versiones y archivo histórico
references/     Referencias técnicas de la implementación original
.github/        Plantillas para errores y propuestas
```

Los directorios `.venv/`, `work/`, `build/`, `dist/`, `outputs/` y los ejecutables son locales y quedan fuera de Git.

## Guías técnicas

- [Arquitectura](architecture.md).
- [Dependencias](dependencies.md).
- [Compilar y publicar](releases.md).
- [Verificación y firma de las distribuciones](signing.md).
- [Almacenamiento de versiones](storage.md).
- [Contribuciones](../../CONTRIBUTING.md).

La interfaz, el modelo de datos y los motores compartidos evolucionan conservando las convenciones de señales, sistemas y resultados. Las variantes nuevas se integran en el catálogo existente antes de crear herramientas duplicadas.

La planificación de Engineering combina laboratorios nuevos con la modernización de las herramientas de cada dominio. Los criterios de validación y la separación entre publicación Preview, aceptación e integración se aplican a todas las fases autorizadas. [Roadmap](../engineering/ROADMAP.md) · [Arquitectura objetivo](../engineering/ARCHITECTURE_TO_BE.md) · [Validación](../engineering/VALIDATION_MATRIX.md#criterios-vigentes) · [Política de entregas](../engineering/RELEASE_POLICY.md)

Al abrir una fase, consultá primero el inventario de capacidades y críticos. Vinculá cada cambio con su contrato, referencia independiente, perfil operativo y prueba de recuperación cuando corresponda. [Herramientas y variantes](../engineering/TOOL_INVENTORY.md) · [Motores y críticos](../engineering/SCIENTIFIC_ENGINE_INVENTORY.md)

La [auditoría incremental de noviembre de 2026](audit-2026-11.md) documenta las correcciones, el mapa de módulos, los ejemplos educativos y la comprobación integral con `python tools/check_integral.py`.

## Cambios de documentación

Las correcciones editoriales revisan enlaces, versiones y coherencia entre guías y Releases. No requieren recompilar una distribución si no cambian su código ni sus recursos. Las notas publicadas deben conservar los límites históricos y no atribuir funciones nuevas a un ejecutable anterior.

## Herramientas interactivas en desarrollo

La 1.8.1 incorpora comparación FIR por ventanas, selección visual de ROC, inspectores de recurrencias y convolución y medidas espectrales de ventanas. La [guía de análisis interactivo](../interactive-analysis.md) explica sus controles y límites; estas funciones se distribuyen en los paquetes propios de la 1.8.1.

## Sesiones de escritorio

El esquema 5 de JSON identifica los borradores estructurados de expresiones de la Fase 12. El campo lleva la marca `editor: expression-v1`. Una tabla guarda `rows` como pares de textos en orden de evaluación, `otherwise` como texto y `editing` como booleano. Una condición ingresada directamente como texto guarda `formula` en lugar de los tres campos de la tabla. Los editores simples conservan el formato de cadena. Las sesiones sin borradores estructurados se siguen escribiendo con el esquema 3 o 4.

Los archivos `signallab-project` de esquema 1 o 2 siguen siendo archivos de
resultados. Se pueden incorporar a la biblioteca actual o abrir en una sesión
vacía. La incorporación reasigna identificadores para evitar colisiones.

Una sesión completa usa `signallab-session`. El esquema 2 incorporó la
procedencia y las condiciones activas de las expresiones reutilizadas, las
matrices y las entradas por canal. El esquema 3 guarda las filas editadas y
sus valores originales para saber si la fórmula sigue representando la señal.
El esquema 4 incorpora la hoja CAS, sus condiciones, variables, resultados y borrador.
SLPROJ conserva el mismo escritorio y guarda las muestras en bloques binarios.
Al abrir un borrador pendiente de los esquemas 1 o 2 se conservan las muestras.
Si ese borrador carece del registro de ediciones, la fórmula queda disponible
como referencia de origen. Para compartir resultados con una versión anterior
se puede exportar un archivo `signallab-project` por separado.

La sesión incluye el documento
de proyecto, las herramientas visitadas, los documentos abiertos, las entradas
editables compatibles y los identificadores de los objetos utilizados. Conserva
los identificadores de la sesión y valida referencias y esquemas antes de
reemplazar el trabajo activo. Las entradas todavía sin calcular se guardan como
texto y se interpretan recién cuando el usuario calcula. Un lector que solo
entiende proyectos necesitará una exportación de resultados por separado.

La recuperación automática es local. Revisa los cambios cada 30 segundos y
guarda cuando la sesión cambió y está inactiva. El archivo SLPROJ se escribe en
segundo plano y reemplaza el punto anterior después de sincronizarlo por completo.
Al inicio, SignalLab ofrece recuperarlo y admite puntos de recuperación JSON
anteriores. Cerrar normalmente después de guardar o descartar elimina ese punto.
El esquema conserva los resultados, la hoja CAS y su borrador, los formularios,
las señales de entrada, las transferencias, las tablas de muestras y los diagramas
aplicados. Los gráficos pueden regenerarse desde sus herramientas. Aplicá los
cambios de un editor de diagramas antes de guardar para incluirlos en la sesión.

## Distribución y cálculos reproducibles

El CPython fijado en `.python-version` y `requirements-lock.txt` definen el entorno de prueba. Al validar
una distribución, compará la lista de recursos del wheel o el portable con
`signallab_pc/assets`, incluidos los artículos anidados en `assets/library`.
Los constructores PyInstaller de Windows y Linux incluyen el directorio de
recursos de forma recursiva.

El actualizador comprueba la firma del manifiesto con la clave pública
distribuida. El hash SHA-256 comprueba que el archivo recibido coincide con
el descrito en ese manifiesto. Authenticode es una firma distinta que Windows
valida sobre el ejecutable o instalador mediante un certificado de firma de
código. Su comprobación depende del binario real. Los portables nativos y la
instalación de cada plataforma se verifican sobre sus propios artefactos.

Una exportación de resultados incluye el objeto y sus dependencias. Algunas
operaciones también conservan solicitudes y condiciones. Para ofrecer una
reproducción verificable hace falta un contrato adicional por herramienta con
todas las entradas, condiciones, unidades, método y versiones de ejecución.
La exportación existente conserva los datos disponibles y no genera scripts
que aparenten reconstruir parámetros faltantes.

En Resultados, **Resultado con dependencias** guarda la selección y toda su
procedencia registrada, también cuando elegís una señal o una transferencia.
El JSON individual de estos objetos sigue disponible para importarlos
directamente en una herramienta.
