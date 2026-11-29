# Probar SignalLab PC 2.5.0 Preview

Descargá el portable o el instalador correspondiente a tu sistema. Para probar la actualización desde una instalación previa, habilitá las preliminares en Ayuda → Buscar actualizaciones. La familia estable sigue disponible por su propio canal. [Ficha de la versión](../../releases/v2.5.0.md) · [Instalación](../../installation.md)

Abrí Biblioteca → Ejemplos guiados. Cargá cada ejemplo y ejecutalo desde su herramienta. F1 abre la ayuda específica de la operación activa.

| Ejemplo | Qué comprobar |
| --- | --- |
| A · Redondeo y desborde | Compará empate al par, saturación y wrap en un formato corto. Revisá que el patrón binario cambie de acuerdo con la política. |
| B · Comparar FIR | Diseñá el filtro y compará el error por banda. Revisá la respuesta y los coeficientes que quedan en el proyecto. |
| C · Realizar un IIR | Ejecutá la configuración con entrada nula y estado inicial. Contrastá los códigos y el período del ciclo que aparece en el informe. |
| D · Cadena multirrate | Calculá con el tamaño de bloque sugerido y repetí con un bloque diferente. Confirmá la misma secuencia y reloj. Revisá el número de operaciones y el retardo informado. |
| E · Comparar ADC y DAC | Reutilizá los cuatro códigos del ADC en el DAC. En escala de 0 a 4 V y dos bits, esperá niveles de 0,5, 1,5, 2,5 y 3,5 V. |
| F · Sobremuestreo | Revisá que sigma-delta produzca niveles −1 y 1, media ¼ y frecuencia final de 1024 Hz. Compará la PSD y la potencia de error en banda. |
| G · Intercambio | Guardá y reabrí el proyecto, exportá un vector y verificá su ancho, signo y cantidad de palabras. |

Para una regresión, guardá una copia de un proyecto anterior y abrila con el candidato. Comprobá una señal, un filtro, un resultado y una hoja CAS si el archivo los incluye. Al informar un problema, incluí el sistema operativo, la herramienta, los datos de entrada y el resultado esperado.
