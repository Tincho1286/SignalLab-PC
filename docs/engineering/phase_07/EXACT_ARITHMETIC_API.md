# Aritmética exacta de punto fijo

En el escritorio, abrí **Formatos y ejecución** y elegí **Aritmética de punto fijo**. El informe muestra el valor, el código entero, los patrones binario y hexadecimal y cada desborde. Un patrón hexadecimal conserva los ceros iniciales de la palabra. En palabras de más de 96 caracteres el informe abrevia la vista y el exportador JSON conserva todos los dígitos.

## Ejemplo A. Convertir un empate

El ingreso 3/16 en `I2Q3` con redondeo al par produce 1/4, código 2 y patrón binario `00.010`. La palabra tiene cinco bits porque el signo está incluido en los dos bits enteros. Con 5/16, el redondeo al par sigue dando 1/4 y el redondeo de empates lejos de cero produce 3/8.

```python
from fractions import Fraction
from signallab_pc.fixed_application import FixedRequest, run_fixed, store_fixed
from signallab_pc.precision import Encoding
from signallab_pc.project import Project

output = Encoding('fixed', 2, 3, 'nearest_even')
request = FixedRequest('convert', output, value=Fraction(3, 16))
result = run_fixed(request)
assert result.output.word.value == Fraction(1, 4)
project = Project()
identifier = store_fixed(project, result)
assert project.get(identifier)['output']['pattern'] == '0x02'
```

Guardá el siguiente documento como `conversion.json`.

```json
{
  "schema": 1,
  "operation": "convert",
  "output": {"integer_bits": 2, "fractional_bits": 3, "rounding": "nearest_even", "signed": true},
  "overflow": "saturate",
  "operands": [],
  "value": "3/16"
}
```

```shell
python -m signallab_pc fixed --request conversion.json --output conversion.slproj
```

El comando devuelve el identificador del registro y la huella SHA-256 de la solicitud. El archivo se puede abrir en el escritorio. Usá un nombre con extensión `.json` si necesitás una sesión sin contenedor SLPROJ.

## Operaciones y validación

| Operación | Entradas |
|---|---|
| `convert` | Un racional `value` o una palabra de origen |
| `add`, `subtract`, `multiply`, `divide` | Dos palabras en orden A, B |
| `shift` | Una palabra y un entero `bits`. Un valor negativo divide por una potencia de dos |
| `mac` | Tres palabras en orden A, B y acumulador inicial. El formato opcional `product` convierte el producto antes de sumar |

Cada palabra de la solicitud se expresa como `{"format": {...}, "pattern": "0b00.010"}`, con el mismo objeto de formato usado en `output`. En binario se admite el patrón con punto o todos los bits juntos. Con `0x` se usan dígitos hexadecimales. El resultado JSON conserva el patrón compacto en `binary` y lo presenta con punto en `binary_display`. Para conservar precisión, `value` es una cadena que contiene un entero, un decimal o una fracción exacta. Una entrada decimal del escritorio para A o B tiene que poder guardarse exactamente en el formato de ese operando.

El informe de MAC distingue el desborde del producto, el del acumulador y el de la conversión final. La política `error` interrumpe la operación en el primer desborde. La política `wrap` usa congruencia módulo 2 elevado a la longitud de la palabra. `saturate` usa el extremo representable correspondiente.

Cada formato admite hasta 4096 bits y el desplazamiento queda entre −4096 y 4096. El plazo y el presupuesto de trabajo del CLI usan `ExecutionContext`. El presupuesto es una estimación de memoria temporal y se comparte con las demás operaciones del proceso. Si se cancela antes de confirmar la escritura, se conserva la sesión de destino anterior.
