"""Locations and contextual usage for the general CAS worksheet."""
from functools import lru_cache
import re


CAS_ROUTE=('Calculadora CAS','cas',0,None)
ARGUMENTS_ARTICLE = 'reference:cas-arguments'
CAS_SEARCH='calculadora cas xcas algebra simbolica ecuaciones resolver raices raiz solve nsolve solve_in poly_roots multiplicidad intervalo derivadas integrales limites matrices simplificar factorizar desarrollar exacto numeros complejos assume supuestos exp2trig trig2exp fourier_transform inverse_fourier_transform dtft inverse_dtft dft idft fft ifft fourier_coefficient fourier_series dfs idfs coeficientes armonicos laplace inverse_laplace unilateral bilateral z_transform inverse_z_transform roc convolve correlate convolve_samples correlate_samples convolucion correlacion tf poles zeros_of bibo impulse_response step_response sistemas polos ceros impulso escalon estabilidad ode_solve recurrence diferencias datos iniciales historial'
CAS_SEARCH+=' ss ss2tf tf2ss espacio estados realizacion autovectores eigenvectors'
CAS_SEARCH+=' collect coeff coeffs poly_div polinomios coeficientes rectangular polar exponential from_polar modulo fase fasores'


def command_names(syntax):
    calls = re.findall(r'\b([A-Za-z][A-Za-z0-9_]*)\s*\(', syntax)
    bare_names = re.findall(r'\b(ans|and|or|not)\b', syntax)
    return tuple(dict.fromkeys(name if name == 'N' else name.lower() for name in calls+bare_names))


@lru_cache(maxsize=1)
def command_argument_locations():
    from .library_content import read_data

    references = [(ARGUMENTS_ARTICLE, read_data('cas.json', 'forms'))]
    references.extend((row['id'], row.get('forms', ())) for row in read_data('functions.json', 'references'))
    locations = {}
    for article, forms in references:
        for form in forms:
            for name in command_names(form['syntax']):
                locations.setdefault(name, (article, form['syntax']))
    return locations


def cas_sections():
    from .library_cas import BLOCKS
    from .function_reference import function_forms
    from .library_content import read_data

    formula_help = dict(article_id=ARGUMENTS_ARTICLE,title='Argumentos de comandos CAS',
        category='Matemática · Hoja CAS',route=None,reference=True,tools=[['cas',0]],
        blocks=[('Dónde escribirlos','Usá estas fórmulas en una celda de la Calculadora CAS. Cada comando indica qué poner en cada posición.')],
        forms=function_forms(read_data('cas.json','forms')))
    return [dict(title='Calculadora CAS',category='Matemática · Hoja CAS',route=CAS_ROUTE,blocks=BLOCKS),
            formula_help]


def cas_help_image():
    from PySide6.QtCore import QRectF,Qt
    from PySide6.QtGui import QImage,QPainter,QColor,QFont
    from .theme_tokens import COLORS as C
    image=QImage(960,300,QImage.Format.Format_ARGB32);image.fill(QColor(C['report']));p=QPainter(image)
    for index,(source,result,reading) in enumerate([('a := 2','r1 = 2',':= guarda una variable'),('factor(x^2 - a^2)','r2 = (x − 2)(x + 2)','x queda libre; a vale 2'),('subst(r2, x, 3)','r3 = 5','r2 reutiliza la salida anterior')]):
        y=12+index*94;p.setPen(QColor(C['accent']));p.setFont(QFont('Consolas',14));p.drawText(QRectF(18,y,570,30),str(index+1)+'  '+source)
        p.setPen(QColor(C['green']));p.setFont(QFont('Cambria',17));p.drawText(QRectF(60,y+33,530,45),result)
        p.setPen(QColor(C['muted']));p.setFont(QFont('Segoe UI',13));p.drawText(QRectF(625,y+16,310,62),Qt.TextFlag.TextWordWrap,reading)
    p.end();return image
