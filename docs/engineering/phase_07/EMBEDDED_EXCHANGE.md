# Intercambio de palabras y coeficientes

En Muestreo → Cuantización y punto fijo, el resultado exacto permite exportar los códigos registrados. Un resultado de realización conserva la entrada, la salida, los coeficientes y los estados. Los coeficientes digitales también pueden exportarse desde la CLI a partir de una transferencia guardada, seleccionando el formato y el tratamiento de desbordes.

Cada vector incluye ancho total, bits fraccionarios, signo y orden. Los coeficientes de cada sección se agrupan como `b0, b1, …` y `a1, a2, …`, en potencias ascendentes de `z⁻¹`. El valor `a0=1` es implícito. Los estados siguen el orden de la realización elegida. Los códigos con signo se representan en complemento a dos. El orden de los bytes se declara para los formatos binario y C.

| Formato | Uso |
| --- | --- |
| `.bin` | Los cuatro primeros bytes son `SLQ1`. Siguen cuatro bytes con la longitud del encabezado ASCII JSON en little endian. Después se concatenan los vectores en el orden declarado. Cada palabra ocupa `ceil(ancho/8)` bytes con relleno superior en cero. |
| `.csv` | Incluye el encabezado de formato y registra código decimal, binario y hexadecimal por fila. Las tres representaciones deben coincidir al importar. |
| `.hex` | Archivo de un solo vector, con un patrón hexadecimal por línea y el formato en el comentario inicial. |
| `.json` | Contiene metadatos y enteros de precisión arbitraria. Un lector externo debe conservar esos enteros como tales. |
| `.h` | Encabezado con arreglos `uint8_t`, macros de ancho, signo, cantidad, bits fraccionarios y orden de bytes. El cliente aplica el orden y el complemento a dos al reconstruir las palabras. |

```bash
python -m signallab_pc embedded --session estudio.slproj --record ID --output palabras.bin
python -m signallab_pc embedded --input palabras.bin --vector output --output salida.hex
```

Para convertir un filtro previamente diseñado, agregá `--word-format formato.json` al primer comando. El documento se comparte con la aritmética de punto fijo y contiene `integer_bits`, `fractional_bits`, `signed` y `rounding`. `integer_bits` incluye el bit de signo cuando corresponde. Un archivo de encabezado C es un producto de exportación. El lector de SignalLab admite `.bin`, `.json`, `.csv` y `.hex`. El contenido exportado reemplaza el destino de forma atómica al completar la escritura.
