# Verificación y firma de las distribuciones

[← Desarrollo](README.md)

El proceso actual construye instaladores y portables en Windows y Linux, y firma localmente el manifiesto de actualización. Esa firma es independiente de Authenticode; el [estado de las firmas](../code-signing.md) se documenta por separado para no confundir una integración disponible con un servicio habilitado.

## Construcción identificada

El [flujo de distribuciones](../../.github/workflows/portable.yml) se inicia manualmente con el canal y el SHA de construcción. Los candidatos de la serie 3.0 usan los paquetes verificados de la matriz de Fase 12 en `main`. Las Preview de la serie 2.x parten de `develop`. Stable/LTS parte del código de la familia 2.0.x. Se compilan ambas plataformas por defecto con las dependencias fijadas y se comprueban los instaladores nativos. [Guía de publicación](releases.md)

Cada salida conserva versión, hash y procedencia. Los comprobantes de instalador incluyen el commit y una huella del código relevante normalizada para que la misma fuente tenga la misma identidad en ambos sistemas. No se acepta un portable antiguo sin actualizador como base de un nuevo instalador.

## Transición manual a RC2

La clave privada usada hasta RC1 dejó de estar disponible. RC2 incorpora una nueva clave pública Ed25519. Las instalaciones anteriores rechazan el nuevo manifiesto al comprobar su firma.

1. Guardá la sesión y cerrá SignalLab. Cuando esté publicada, buscá la etiqueta exacta `v3.0.0-rc.2` en las [entregas oficiales](https://github.com/Tincho1286/SignalLab-PC/releases).
2. Descargá el instalador de tu sistema y las sumas SHA-256 de esa entrega. Compará el archivo con su entrada mediante `Get-FileHash -Algorithm SHA256` en PowerShell o `sha256sum` en Linux. Si difieren, descartá el archivo.
3. Ejecutá el instalador de Windows o abrí el archivo `.run` con `sh` en Linux. Usá la ubicación de instalación actual. Si usás el portable, abrí la nueva copia en una carpeta aparte.
4. Comprobá que SignalLab indique `3.0.0-rc.2`, abrí tu sesión y verificá que el canal Preview esté activo para las próximas actualizaciones de la edición instalada.

El ensayo de instalación sobre versiones anteriores verifica sus manifiestos con la clave histórica solo en el entorno de pruebas. El actualizador de RC2 usa exclusivamente la nueva clave de la aplicación.

Antes de publicar RC2, Fedora ejecuta `--self-check-rc2-transition`. Primero comprueba la clave incluida en el paquete contra una frase de prueba firmada con la nueva clave privada. Después consulta ambos canales por HTTPS y exige manifiestos vigentes con la firma histórica para Stable 2.0.0 y Preview 3.0.0-rc.1. El informe identifica ambas comprobaciones. El diagnóstico no instala ni descarga ejecutables. La opción normal `--self-check-updates` conserva la misma identidad que el actualizador. Tras la publicación, la comprobación de Preview debe verificar RC2 con la nueva clave.

## Firma local Ed25519

La clave privada debe permanecer fuera del repositorio y de los artefactos de GitHub. Conservá una copia de seguridad protegida: las instalaciones existentes verifican contra la clave pública distribuida y dependen de esa identidad. No generes una clave nueva para cada entrega.

Descargá ambos instaladores y sus comprobantes `installer-windows.json` e `installer-linux.json` desde la misma construcción. Con el checkout limpio del commit correspondiente, ejecutá:

```powershell
.\.venv\Scripts\python.exe -B tools\update_signing.py sign `
  --version VERSION `
  --private-key RUTA_PROTEGIDA\private.pem `
  --installer RUTA_WINDOWS\SignalLab-PC-VERSION-setup.exe `
  --installer RUTA_LINUX\SignalLab-PC-VERSION-linux-x86_64.run `
  --notes NOTAS_DE_ACTUALIZACION.txt `
  --output outputs\SignalLab-updates.json
```

Reemplazá `VERSION` y las rutas por los archivos reales. Las notas del diálogo pueden ser texto breve y legible; las notas completas de la Release desarrollan los cambios. El firmador comprueba versión, origen, tamaños, hashes y correspondencia entre las claves antes de producir el manifiesto, y verifica su propia salida.

La vigencia predeterminada es de 90 días. Para renovarla hay que volver a verificar los instaladores originales y firmar desde el código correspondiente, manteniendo su identidad. El cliente rechaza un manifiesto vencido. La publicación debe conservar consistentes el manifiesto y sus checksums.

## Firmar una preliminar compatible con el actualizador

La versión de la aplicación y la etiqueta conservan tres componentes numéricos. Las entregas Preview usan `2.1.0` o posterior, `--channel preview` y `prerelease=true`. Las entregas de la familia 2.0.x usan `--channel stable` (predeterminado) y `prerelease=false`. El canal forma parte de los datos firmados. Cualquier cambio de canal requiere volver a verificar los instaladores y firmar el manifiesto correspondiente.

El cliente estable no acepta manifiestos del canal preliminar. El cliente que incluye preliminares verifica además que la versión firmada coincida con la etiqueta consultada. Las etiquetas históricas con sufijos como `-preview` siguen disponibles en GitHub, pero no se incorporan a este protocolo de actualización.

## Metadatos Windows y Authenticode opcional

`tools/windows_version.py` genera los recursos de versión para PyInstaller: `ProductName` es `SignalLab PC`, `ProductVersion` coincide con la aplicación y `FileVersion` utiliza cuatro componentes numéricos. El nombre original debe corresponder al archivo construido.

`request_signing=false` es el modo utilizado actualmente. La rama opcional `request_signing=true` requiere una cuenta y política de SignPath aprobadas, credenciales, configuración de artefacto y aprobación humana; sin ellas la construcción solicitada falla. Esa rama espera una respuesta y exige validar Authenticode antes de ofrecerla como firmada. La clave Ed25519 no interviene en ese servicio.

Los artefactos de Actions expiran; no son una publicación definitiva. El orden de subida, las fuentes, los checksums y la activación del canal estable se explican en [Compilar y publicar](releases.md).
