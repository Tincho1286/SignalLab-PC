# Guía de aceptación · 2.8.0 Preview

Usá un proyecto de prueba y conservá cualquier proyecto importante por separado. Los primeros 23 controles pueden hacerse con fuentes virtuales sin SDR ni instrumentación. La revisión física, si se realiza, debe registrarse por equipo y plataforma. El canal estable y sus archivos no se modifican.

## Preparación y cálculo

| Nº | Recorrido | Resultado esperado |
| ---: | --- | --- |
| 1 | Iniciá el portable o instalador sin ningún SDR ni driver externo. Abrí una herramienta histórica y calculá la DFT de un impulso. | Las herramientas analíticas funcionan; el dispositivo virtual sigue disponible. |
| 2 | Ingeniería experimental → Generar registro experimental. Elegí tono I/Q, Fs = 8192 Hz, 4096 muestras, frecuencia 1024 Hz, amplitud 0,5. Después probá chirp y MLS. | Para el tono hay 8 muestras por período y módulo 0,5; el chirp tiene frecuencia variable y MLS es reproducible con igual estado. |
| 3 | Usá el tono en STFT y espectrograma. Elegí Hann, longitud 128, salto 64, y reconstruí. | La cresta aparece en 1024 Hz, la reconstrucción coincide con la entrada y conserva su reloj. |
| 4 | Wavelets y escalograma: Haar, nivel 2; elegí reconstruir todas las bandas. Probá también CWT Morlet. | Se recuperan todas las muestras. La CWT localiza contenido por escala; la zona de borde advierte extensión. |
| 5 | Recepción SDR y grabación: fuente tono virtual. Seleccioná Fs = 8192 Hz y centro 433 MHz. | No se inicia acceso físico; el dispositivo indica simulación. |
| 6 | Recibí 4096 muestras; verificá el estado al terminar. | 4096 muestras sin pérdidas en el caso virtual normal; el equipo cierra su flujo y aparece un registro. |
| 7 | Consultá el informe de configuración. | Fs y centro solicitados y efectivos se muestran por separado. |
| 8 | Abrí FFT y PSD, con ventana rectangular y NFFT = 128. | Pico a 1024 Hz relativo o 433001024 Hz absoluto; potencia digital integrada próxima a 0,25. Sin calibración no hay dBm. |
| 9 | Abrí Waterfall y ajustá las ventanas retenidas y su rango. | Las filas representan ventanas sucesivas; el tono permanece en su frecuencia. |
| 10 | Verificá cursor libre, enganche a muestras, guías, marcadores y dos puntos A/B en las vistas temporal, espectral y waterfall. | Los valores se leen con unidades; la selección no altera el cálculo. |
| 11 | Activá conversión digital en el visor, desplazamiento 1024 Hz y diezmado por 2. | Pico en 0 Hz en la vista a Fs = 4096 Hz; el registro original sigue a 8192 Hz. |
| 12 | En Flujos, agregá Convertir frecuencia y tasa; elegí DUC con una señal de Fs conocida, L = 2 y frecuencia de desplazamiento positiva dentro de Nyquist. | La tasa se duplica y el tono se traslada; el informe y los registros conservan las referencias de reloj y centro. |

## Datos y reutilización

| Nº | Recorrido | Resultado esperado |
| ---: | --- | --- |
| 13 | Elegí grabación SigMF y repetí RX virtual. | Archivo completo con recuento, causa de finalización y huella. Cancelar antes de confirmar debe preservar un archivo anterior. |
| 14 | Reabrí esa grabación con fuente Grabación SigMF; probá reproducción acelerada y nominal. | Las muestras y reloj coinciden; reproducir no emite RF. |
| 15 | Cargá intervalo `7:18`, copiá la grabación y probá exportar el intervalo. | 11 muestras, índice inicial 7; la copia conserva metadatos. El archivo de intervalo tiene su propio dataset. |
| 16 | En Usar señal en…, enviá el intervalo a Fourier, STFT, edición, PSD y wavelets. | Los menús aceptan automáticamente registro y reloj compatibles. Los destinos que necesiten etiquetas de símbolos, una referencia RF calibrada u otro tipo de dato requieren esos datos explícitos. |
| 17 | En Flujos → Comparar dos resultados, seleccioná dos copias del mismo registro y alineación experimental. | Error cero con reloj y centro iguales; si se modifica la ganancia, la fase o el reloj, se debe declarar la corrección y las métricas deben reflejarla. |
| 18 | Cargá el [ejemplo de flujo DDC](examples/experimental-ddc.json) y validá/ejecutá. | Se generan, recortan y convierten registros; aparecen mediciones y espectros reutilizables. |
| 19 | Guardá como SLPROJ, cerrá, reabrí y repetí el flujo desde el resultado. | Salidas iguales, procedencia y reloj conservados; abrir un proyecto nunca inicia RX o TX físicos. |
| 20 | Ingeniería experimental → Leer traza de osciloscopio, simulador, canal activo. | Seis muestras en V, Fs = 4000 Hz, origen temporal −1,25 ms, RMS ≈ 0,3609435 V. Enviá la traza a Fourier. |
| 21 | En RX virtual usá un registro mayor, NFFT = 1024, waterfall acotado y frecuencia de dibujo razonable. | El informe diferencia recuentos de muestras, pérdidas y cuadros reemplazados; la interfaz responde durante la recepción. |
| 22 | Detené y guardá a mitad de una reproducción nominal. Si tenés una fuente física disponible, usá el procedimiento documentado de desconexión. | Detención normal conserva solo el tramo confirmado; una falla de driver se informa y no sustituye una grabación anterior. |
| 23 | Ráfaga TX / loopback: elegí una señal I/Q normalizada y modo virtual. Aceptá la confirmación de una única ráfaga. | Recibo y señal de loopback idéntica. Sin confirmación no se ejecuta ningún envío. No usar modo físico en esta prueba. |
| 24 | En una instalación 2.7.4 con canal Preview habilitado, buscá actualizaciones y aplicá 2.8.0 Preview. | El manifiesto autentica los paquetes, se mantiene el proyecto y el ejecutable actualizado informa la versión. En una instalación 2.0.0 Stable/LTS sin Preview habilitada no aparece como actualización estable. |

## Hardware y revisión de escritorio

Para PlutoSDR seguí el [procedimiento de recepción y ficha por equipo](DEVICE_QUALIFICATION.md#procedimiento-de-recepción-con-plutosdr). Los pasos incluyen entorno de drivers y firmware, configuración efectiva, comparación con una referencia, SigMF y desconexión. La transmisión física no forma parte del recorrido virtual; requiere autorización y banco de prueba controlado específicos.

Revisá también cambio de tema, navegación, ayuda F1, gráficos abiertos y alternancia de herramientas en las resoluciones y escalados que utilices. Las pruebas automatizadas fuera de pantalla no certifican un escritorio real. Anotá versión, distribución, ajuste de pantalla, entradas, salida esperada, resultado observado y proyecto reproducible si se detecta un defecto.

**Decisión de cierre.** El 5 de diciembre de 2026, después de publicarse 2.8.8 Preview, el propietario dio por cerrada la Fase 10 y autorizó el merge de `develop` en `main`. Esta guía conserva el procedimiento preparado para 2.8.0. La decisión de cierre no asigna resultados a las pruebas físicas individuales. [Validación final](USABILITY_CONSOLIDATION.md#resultado-de-la-validación)
