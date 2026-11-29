# Contrato de aritmética de punto fijo

`Q(m,n)` tiene `W=m+n` bits. En el formato con signo, `m` incluye el bit de signo y debe ser al menos 1. En `UQ(m,n)`, `m` puede ser cero si `n>0`. Un código entero `k` representa exactamente `k·2⁻ⁿ`. Los códigos admitidos son `−2^(W−1)…2^(W−1)−1` con signo y `0…2^W−1` sin signo. Los patrones negativos se leen en complemento a dos. Por ejemplo, en Q(1,3), `0b1100` representa −4 códigos y el valor −1/2.

Una operación alinea operandos o produce un resultado racional exacto. El formato de destino determina primero el redondeo de `valor·2^n` y, después, su política de overflow. El significado de un desborde es un código redondeado fuera del rango entero. En el estudio histórico de representación, el indicador «saturado» sigue identificando el recorte de la entrada previo al redondeo.

| Política | Regla |
| --- | --- |
| Truncamiento | Hacia cero. |
| Piso y techo | Hacia −∞ y +∞, respectivamente. |
| Más cercano, empates alejados de cero | Conserva la regla denominada `round` del codificador Q histórico. |
| Más cercano, empates al par | Convergente. Entre dos códigos equidistantes se elige el par. |
| Más cercano, empates hacia +∞ | Elige el mayor código cuando ambos están a la misma distancia. |
| Saturación | Limita el código redondeado a los extremos del formato. |
| Wraparound | Retiene el resto módulo 2^W y lo interpreta con el signo del formato. |
| Rechazo | Señala overflow y descarta la conversión. |

En un desplazamiento de `s` bits, el valor se multiplica por `2^s` antes de convertir al destino. Es distinto de mover los límites de una escala sin transformar el número. La división por cero es inválida. Para MAC, el producto puede ser exacto o reducirse en su propio formato. La suma se convierte al formato del acumulador en cada paso y la salida se convierte por separado. Los eventos distinguen esas tres operaciones.

Se admiten hasta 4096 bits y desplazamientos de ±4096 en el motor exacto. Son guardas de admisión. El límite operativo para registros, vectores y filtros se mide por separado. La representación visual o una señal flotante reutilizable puede aproximar el código. El dato reproducible es el código entero con su formato.
