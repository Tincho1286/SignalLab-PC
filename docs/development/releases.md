# Compilar y publicar versiones

[← Desarrollo](README.md)

Las entregas ofrecen instaladores y portables para Windows x64 y Linux x86_64. Stable/LTS mantiene la familia 2.0.x. Preview reúne los avances acumulativos de SignalLab Engineering desde 2.1.0. Ambos canales requieren manifiesto firmado y archivos identificados por sus checksums. [Política de publicación y mantenimiento](../engineering/RELEASE_POLICY.md)

## Preparar la entrega

Actualizá la versión en `signallab_pc/__init__.py`, redactá `docs/releases/vVERSION.md` y revisá las descargas del README, el changelog y los índices de versiones. Las notas deben explicar el problema o capacidad que cambia, el comportamiento resultante y sus límites, agrupando las áreas relacionadas en párrafos conectados. Los objetivos pendientes pertenecen a la hoja de ruta, sin prometer una versión futura.

Para la Fase 12, prepará un commit limpio en `main` y verificá el mismo SHA en Windows y Linux. Las fases 03 a 11 usaron `develop`. La aprobación del Quality Gate habilita la publicación Preview con su nueva etiqueta numérica. Usá la familia asignada a la fase y una versión nueva para cada corrección. [Familias por fase](../engineering/ROADMAP.md)

Para mantenimiento LTS, trabajá desde la última etiqueta estable en un checkout desacoplado y obtené autorización específica para publicar, firmar y crear su etiqueta. La versión, los metadatos y la procedencia deben coincidir en todos los archivos de cada canal.

## Construir portables e instaladores

El [flujo de distribuciones](../../.github/workflows/portable.yml) recibe el canal, el SHA completo y las plataformas. Para un RC desde 3.0.0, usá `phase_12` en la matriz de Mathematics y recuperá los paquetes de la misma ejecución. El SHA debe pertenecer a `main`. Todos los candidatos Preview se validan en `main`. Así podés identificar el candidato aunque haya commits posteriores de documentación. Stable/LTS admite el SHA exacto de `main` cuando contiene código de esa familia o de una etiqueta LTS coincidente con el código. Un candidato LTS desacoplado que todavía no tiene etiqueta se compila y valida desde ese mismo commit en cada sistema. Usá `request_signing=false` mientras no haya un servicio Authenticode aprobado.

La matriz de Engineering produce los adjuntos del candidato para ambos sistemas. Guardá `candidate-windows.json` y `candidate-linux.json` con sus paquetes y el informe de la misma ejecución. Esto vincula la entrega a lo evaluado. Los artefactos de Actions tienen retención temporal. [Calificar una Preview](#calificar-una-preview)

Para construir localmente un portable Windows con el entorno preparado:

```powershell
.\build_portable.ps1
```

En Linux x86_64:

```sh
bash build_portable_linux.sh
```

Los archivos quedan en `outputs/`. PyInstaller empaqueta para el sistema donde se ejecuta: un ejecutable Windows no se convierte en Linux mediante un cambio de extensión. [Preparar el entorno](README.md) · [Compatibilidad Linux](../linux.md).

Los instaladores se generan desde portables con comprobantes válidos mediante `tools/build_installers.py windows` o `tools/build_installers.py linux`. Windows necesita Inno Setup 6. Los comprobantes impiden utilizar un binario de otra versión, fuente o clave pública como si correspondiera al código actual.

## Verificar y firmar

Descargá los instaladores y portables del mismo commit. Contrastá los hashes y los metadatos de procedencia y conservá los informes de construcción para la revisión técnica. Los detalles de las pruebas no sustituyen la explicación funcional de las notas de versión.

Firmá localmente `SignalLab-updates.json` con los dos instaladores verificados y la clave privada protegida. La [guía de firma](signing.md) describe el comando. La clave privada nunca se incorpora al repositorio, a los artefactos ni a una Release; solo se publican el manifiesto firmado y los archivos identificados por él.

## Archivos de la publicación

| Archivo | Finalidad |
| --- | --- |
| `SignalLab-PC-VERSION-setup.exe` | Instalador Windows por usuario. |
| `SignalLab-PC-VERSION-linux-x86_64.run` | Instalador Linux por usuario. |
| `SignalLab-PC-VERSION.exe` | Portable Windows. |
| `SignalLab-PC-VERSION-linux-x86_64.tar.gz` | Portable Linux con documentación y avisos. |
| Archivo de fuentes y licencias | Código y avisos correspondientes a las construcciones publicadas. |
| Procedencia y comprobantes | Identificación del código, el entorno y los binarios. |
| `SignalLab-updates.json` | Metadatos firmados para el canal de actualización. |
| `SHA256SUMS-VERSION.txt` | Integridad de los adjuntos; no incluye su propio hash. |

Las entregas nuevas requieren un único SHA validado en las dos plataformas. La fuente y los comprobantes deben identificar el mismo SHA.

## Publicar en GitHub

Para una Preview técnicamente calificada de una fase autorizada, usá `tools/github_release.py` con `--candidate SHA_COMPLETO`, `--quality-gate INFORME.json`, el archivo de notas y un `--file` por adjunto. `--allow-public` habilita el repositorio público configurado. Preview comprueba que el SHA pertenezca al historial de `main`. Para Stable/LTS se requiere autorización específica y se usan `--stable --lts-base v2.0.X` desde el checkout desacoplado que contiene el candidato. Si la firma o la publicación necesita intervención del propietario, solicitá esa acción mediante el flujo vigente. [Política de autorización](../engineering/RELEASE_POLICY.md#publicar-preview)

El informe acredita los controles de la entrega y lleva `commit`, `automated_passed` y `platforms`. Los nodos `windows-2022` y `ubuntu-22.04` deben incluir cada uno su objeto `candidate_bundle` emitido en la construcción correspondiente. El publicador coteja esos objetos con los dos comprobantes adjuntos. Para una corrección LTS, usá la evidencia del mantenimiento y de sus regresiones sobre el SHA desacoplado. Los controles científicos de una fase de Engineering corresponden a su propio candidato.

Las entregas con instaladores necesitan un manifiesto firmado entre sus adjuntos. El publicador comprueba el canal, la coincidencia entre versión y etiqueta y los tamaños y hashes de todos los instaladores declarados antes de crear la publicación. Para preliminares compatibles se utilizan etiquetas numéricas y `--channel preview` al firmar, como explica la [guía de firma](signing.md).

El publicador crea un borrador, sube y verifica los archivos y luego activa la publicación. Conserva el commit exacto de construcción y rechaza una etiqueta que apunte a otro commit. También conserva las entregas que ya están públicas.

Después de publicar una estable, comprobá que sea la descarga principal y que `releases/latest/download/SignalLab-updates.json` entregue el manifiesto esperado con una firma válida. Las preliminares no deben reemplazar ese canal. Revisá también que todos los enlaces del README apunten a adjuntos realmente disponibles.

Para Preview, comprobá la nueva etiqueta, los hashes de los adjuntos, el manifiesto de ambos instaladores y la selección desde el actualizador con preliminares habilitadas. Después se realiza la aceptación funcional del propietario. La integración y el inicio de la fase siguiente se autorizan por separado. [Gates A, B y C](../engineering/RELEASE_POLICY.md#de-una-fase-autorizada-a-su-cierre)

## Calificar una Preview

En la matriz de Actions, elegí el selector de la familia que vas a validar. El selector histórico de 2.7.x es `phase_09`. Las ejecuciones actuales usan `main`. La matriz acumula los controles anteriores y comprueba la misma revisión en Windows 2022 y Ubuntu 22.04. Registrá el SHA al lanzar la revisión. [Matriz](../../.github/workflows/mathematics.yml) · [Criterios de Fase 09](../engineering/phase_09/PLAN_AND_VALIDATION.md)

La calificación 2.7.x agrega los recorridos de plataforma integrada, compara el rendimiento de escritorio con 2.6.3 y verifica la procedencia de Qt dentro de cada portable. Para el primer candidato de la familia, comprueba los saltos desde 2.0.0 LTS y 2.6.3 Preview. Las revisiones 2.7.x usan como origen de ensayo la Preview inmediatamente anterior y conservan la comparación con 2.7.0. Conservá los paquetes verificados de esa corrida junto al Quality Gate y los inventarios. [Verificador 2.7.x](../../tools/check_quality_gate_09.py)

## Mantener las notas y el historial

El [índice de versiones](../releases/README.md), `catalog.json` y `index.json` deben reflejar las publicaciones reales, sus canales y sus formatos. Una edición de la documentación puede mejorar la descripción de una entrega sin recompilar, reemplazar sus binarios ni cambiar su etiqueta o estado.

Las notas actuales están en la documentación y en el cuerpo de cada Release. Los archivos Markdown adjuntos a una entrega son la copia incluida al publicarla y pueden conservar una redacción anterior. No se reescriben las fuentes, los manifiestos firmados o los checksums originales para hacer una corrección editorial. Si un documento adjunto necesitara reemplazarse, su integridad y el registro de publicación tendrían que actualizarse de forma explícita y coherente.

Los ejecutables se conservan en Releases, fuera del historial Git. La [guía de almacenamiento](storage.md) explica el tratamiento de salidas locales y versiones históricas.
