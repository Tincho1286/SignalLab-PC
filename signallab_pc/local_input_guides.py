"""Shared scientific descriptions of the source editor, specialized by use."""


def source_fields(prefix, domain, name, purpose, *, harmonics=False, period=False, symbol=None):
    symbol = symbol or ('c[k]' if harmonics else {'discrete':'x[n]', 'continuous':'x(t)', 'frequency':'X(ω)'}[domain])
    variable = 'n' if harmonics else {'discrete':'n', 'continuous':'t', 'frequency':'w'}[domain]
    entries = {
        'source_formula': ('Definir una fórmula', f'Evaluá {name} en los puntos de su rejilla. {purpose}'),
        'source_samples': ('Ingresar muestras', f'Cargá los valores de {name} en el orden de su eje.'),
        'source_file': ('Usar archivo', f'Abrí {name} desde un archivo compatible con su dominio (CSV, JSON o MATLAB). Revisá su eje.'),
        'source_results': ('Usar resultado anterior', f'Seleccioná {name} en el proyecto, conservando sus valores y coordenadas.'),
        'formula_mode': ('Fórmula (modo de edición)', f'Escribí una expresión en {variable}.'),
        'pieces_mode': ('Por tramos', f'Asigná expresiones según condiciones de {variable}.'),
        'formula': (symbol, f'Expresión de {name} en {variable}. {purpose}'),
        'pieces': ('Valor y Cuando', f'Una expresión y una condición en {variable} por fila. Se aplica la primera condición verdadera.'),
        'other': ('En los demás casos', 'Valor fuera de todos los tramos. Para un registro de soporte limitado podés usar cero.'),
        'preview': ('Vista previa', 'Muestra la expresión en notación matemática.'),
        'samples': ('Coeficientes c[k₀], c[k₀+1], …' if harmonics else 'Valores separados por coma',
                    f'Lista de valores de {name}. Se admiten constantes, fracciones y números complejos. La lista fija la cantidad de puntos.'),
        'recent': ('Señales recientes compatibles', f'Elegí {name} entre los resultados compatibles del proyecto.'),
    }
    if harmonics:
        entries['origin'] = ('Primer armónico k₀', 'Índice entero del primer coeficiente. Los restantes ocupan armónicos consecutivos. En fórmula usá n como índice k.')
        entries['count'] = ('Coeficientes N', 'Cantidad positiva de coeficientes consecutivos que se evalúan desde k₀.')
    elif domain == 'discrete':
        entries['origin'] = ('Índice inicial n₀', 'Primer índice entero del registro. El último índice es n₀+N−1.')
        entries['count'] = ('Muestras N', 'Cantidad entera positiva de muestras de la fórmula. Una lista determina N por su longitud.')
    elif domain == 'continuous':
        entries['origin'] = ('Tiempo inicial t₀ (s)', 'Primer instante del registro, en segundos.')
        entries['count'] = ('Puntos N', 'Cantidad entera positiva de puntos de la fórmula.')
        entries['step'] = ('Paso Δt (s)', 'Separación positiva entre puntos, en segundos. El último instante es t₀+(N−1)Δt.')
    else:
        entries['origin'] = ('Frecuencia inicial ω₀', 'Primera coordenada angular del espectro.')
        entries['count'] = ('Puntos N', 'Cantidad entera positiva de valores de la fórmula.')
        entries['step'] = ('Paso Δω', 'Separación positiva de frecuencias, en la unidad seleccionada. Última frecuencia: ω₀+(N−1)Δω.')
        entries['frequency_units'] = ('Unidad del eje de frecuencia', 'Rad/s corresponde a tiempo continuo; rad/muestra corresponde a tiempo discreto. Elegí la unidad admitida por esta operación.')
    if period:
        entries['series_length'] = ('Período N (muestras)', 'Cantidad de muestras enteras positivas de un período. Dejá el campo vacío para detectar un período compatible de la expresión. Una lista usa su longitud como período.')
        entries['origin'] = ('Inicio n₀ · opcional', 'Primer índice entero de observación. Con una fórmula se usa cero cuando queda vacío. Los coeficientes se refieren a los índices absolutos.')
    return {
        'fields': {prefix+key: value[1] for key,value in entries.items()},
        'field_labels': {prefix+key: f'{value[0]} · {name}' for key,value in entries.items()},
    }
