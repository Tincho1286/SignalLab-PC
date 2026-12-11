"""Shared band descriptions for the filter form and its guide."""

KINDS={
'lowpass':('Pasa bajos',['Hasta dónde dejar pasar','Desde dónde rechazar'],['0.3*pi','0.4*pi']),
'highpass':('Pasa altos',['Hasta dónde rechazar','Desde dónde dejar pasar'],['0.3*pi','0.4*pi']),
'bandpass':('Pasa banda',['Hasta dónde rechazar abajo','Desde dónde dejar pasar','Hasta dónde dejar pasar','Desde dónde rechazar arriba'],['0.2*pi','0.3*pi','0.6*pi','0.7*pi']),
'bandstop':('Rechaza banda',['Hasta dónde dejar pasar abajo','Desde dónde rechazar','Hasta dónde rechazar','Desde dónde dejar pasar arriba'],['0.2*pi','0.3*pi','0.6*pi','0.7*pi'])}
EXPLAIN={
'lowpass':['Fin de la banda de paso. Las frecuencias menores deben conservarse dentro de la tolerancia.','Inicio de la banda de rechazo. Las frecuencias mayores deben quedar por debajo del máximo de rechazo.'],
'highpass':['Fin de la banda de rechazo. Las frecuencias menores deben quedar atenuadas.','Inicio de la banda de paso. Las frecuencias mayores deben conservarse.'],
'bandpass':['Fin del rechazo de frecuencias bajas.','Inicio de la banda que querés conservar.','Fin de la banda que querés conservar.','Inicio del rechazo de frecuencias altas.'],
'bandstop':['Fin de la banda de frecuencias bajas que querés conservar.','Inicio de la banda que querés eliminar.','Fin de la banda que querés eliminar.','Inicio de la banda de frecuencias altas que querés conservar.']}
EDGE_NAMES={'lowpass':['Fin del paso','Inicio del rechazo'],'highpass':['Fin del rechazo','Inicio del paso'],'bandpass':['Fin del rechazo inferior','Inicio del paso','Fin del paso','Inicio del rechazo superior'],'bandstop':['Fin del paso inferior','Inicio del rechazo','Fin del rechazo','Inicio del paso superior']}
REGIONS={'lowpass':('pass','transition','stop'),'highpass':('stop','transition','pass'),
         'bandpass':('stop','transition','pass','transition','stop'),'bandstop':('pass','transition','stop','transition','pass')}
PASS_EDGES={'lowpass':(0,), 'highpass':(1,), 'bandpass':(1,2), 'bandstop':(0,3)}


def edge_key(shape, index):
    return f'edge_{shape}_{index+1}'


def guide_fields(domain):
    unit = {'analog':'rad/s', 'digital':'rad/muestra'}[domain]
    descriptions = {'band_kind': 'Elegí qué frecuencias deben pasar y cuáles se atenúan. El gráfico señala en color las zonas y sus bordes numerados.'}
    names = {'band_kind': 'Tipo de filtro'}
    groups = {}
    for shape, labels in EDGE_NAMES.items():
        title = KINDS[shape][0]
        keys = []
        for index, label in enumerate(labels):
            key = edge_key(shape, index)
            keys.append(key)
            descriptions[key] = EXPLAIN[shape][index]
            names[key] = f'{title} · {index+1}. {label} ({unit})'
        groups[title] = keys
    return {'fields': descriptions, 'field_labels': names}, groups
