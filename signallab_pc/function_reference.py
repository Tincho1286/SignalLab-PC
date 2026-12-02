"""Referencia verificada contra engine._FUNCS y symbolic.FUNCTIONS."""

from .theme_tokens import COLORS as C


def function_sections():
    from .library_content import read_data,block_pairs
    pages=[];seen=set()
    for row in read_data('functions.json','references'):
        identifier=row.get('id');title=row.get('title')
        if not isinstance(identifier,str) or not identifier or identifier in seen or not isinstance(title,str) or not title:raise ValueError('Referencia de funciones inválida o duplicada.')
        seen.add(identifier);blocks=block_pairs(row['blocks'])
        pages.append(dict(article_id=identifier,title=title,category='Funciones de las fórmulas',route=None,purpose=blocks[0][1],usage='',blocks=blocks,reference=True,illustration=row.get('illustration'),illustration_caption=row.get('illustration_caption'),tools=row.get('tools',[]),forms=function_forms(row.get('forms',[]))))
    return pages


def function_forms(rows):
    from .library_content import block_pairs

    forms = []
    for row in rows:
        title, syntax = row['title'], row['syntax']
        if not isinstance(title, str) or not title.strip() or not isinstance(syntax, str) or not syntax.strip():
            raise ValueError('Cada forma de uso requiere un título y una sintaxis.')
        forms.append(dict(title=title, syntax=syntax, arguments=block_pairs(row['arguments']),
                          examples=block_pairs(row['examples'])))
    return forms


def reference_diagram(kind):
    if kind in ('repeat_period','repeat_samples_period','pulse_train','impulse_train'):
        from .periodic_help import periodic_function_diagram
        return periodic_function_diagram(kind)
    if kind=='dirac':
        from .dirac_help import dirac_help_image
        return dirac_help_image()
    import numpy as np
    from PySide6.QtCore import Qt,QRectF,QPointF,QLineF
    from PySide6.QtGui import QImage,QPainter,QColor,QPen,QFont,QPainterPath
    image=QImage(900,320,QImage.Format.Format_ARGB32);image.fill(QColor(C['report']));p=QPainter(image);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setFont(QFont('Segoe UI',13));p.setPen(QColor(C['text']))
    title={'impulse':'impulse(n): sólo n = 0 tiene amplitud 1','step':'step(n): el punto n = 0 está incluido','sinc':'sinc(t) = sin(πt)/(πt), con valor 1 en t = 0'}[kind]
    p.drawText(QRectF(35,12,830,40),Qt.AlignmentFlag.AlignLeft,title)
    def xy(x,y):return (450+85*x,225-140*y)
    p.setPen(QPen(QColor(C['muted']),1));p.drawLine(QLineF(60,225,840,225));p.drawLine(QLineF(450,65,450,270))
    p.setPen(QPen(QColor(C['blue']),3));p.setBrush(QColor(C['blue']))
    if kind=='sinc':
        path=QPainterPath()
        for i,x in enumerate(np.linspace(-4,4,401)):
            point=xy(x,np.sinc(x))
            if i==0:path.moveTo(*point)
            else:path.lineTo(*point)
        p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(path)
    else:
        for n in range(-4,5):
            x,y=xy(n,float(n==0) if kind=='impulse' else float(n>=0));p.drawLine(QLineF(x,225,x,y));p.drawEllipse(QPointF(x,y),5,5)
    p.setPen(QColor(C['text']))
    for n in range(-4,5):p.drawText(QRectF(xy(n,0)[0]-15,240,40,30),Qt.AlignmentFlag.AlignLeft,str(n))
    p.drawText(QRectF(420,75,25,25),Qt.AlignmentFlag.AlignLeft,'1');p.drawText(QRectF(780,275,70,25),Qt.AlignmentFlag.AlignLeft,'t' if kind=='sinc' else 'n');p.end();return image
