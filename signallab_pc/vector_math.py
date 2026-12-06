"""Math paths rendered by Qt at the display's native resolution."""
from dataclasses import dataclass
from functools import lru_cache
import math
from matplotlib import rc_context
from matplotlib.colors import to_hex
from matplotlib.font_manager import FontProperties
from matplotlib.mathtext import MathTextParser
from matplotlib.path import Path
from matplotlib.textpath import TextToPath
# Explicit import also packages the SVG writer in the portable executable.
from matplotlib.backends import backend_svg
from PySide6.QtCore import QByteArray,QRectF,QSizeF,QUrl
from PySide6.QtGui import QImage,QPixmap,QPainter,QPyTextObject,QTextDocument,QTextFormat
from PySide6.QtSvg import QSvgRenderer

@dataclass(frozen=True)
class VectorFormula:
    svg:bytes
    width:int
    height:int
    color:str|None=None

_metrics=MathTextParser('path')
_outlines=TextToPath()
_commands={Path.MOVETO:'M',Path.LINETO:'L',Path.CURVE3:'Q',Path.CURVE4:'C'}


def _svg_path(vertices,codes):
    # MathText's glyph outlines include quadratic/cubic curves and fraction
    # rules. Preserve them as paths rather than repainting a temporary Figure.
    return ' '.join('Z' if code==Path.CLOSEPOLY else _commands[code]+' '.join(format(v,'.5f') for v in points)
                    for points,code in Path(vertices,codes).iter_segments(simplify=False,curves=True)
                    if code!=Path.STOP)


@lru_cache(maxsize=256)
def render_latex(latex,size=15,color='#e1e7ee'):
    if len(latex)>12000:raise ValueError('Vista matemática extensa')
    if not math.isfinite(size) or size<=0:raise ValueError('Tamaño de fórmula no válido')
    color=to_hex(color);source='$'+latex+'$'
    with rc_context({'mathtext.fontset':'stix','svg.fonttype':'path','savefig.transparent':True,'savefig.facecolor':'none','figure.facecolor':'none'}):
        properties=FontProperties(family='STIXGeneral',size=size)
        width,height,depth,*_=_metrics.parse(source,dpi=72,prop=properties)
        if not (width>0 and height>0):raise ValueError('Fórmula vacía')
        glyphs,definitions,rules=_outlines.get_glyphs_mathtext(properties,source)
    # Match the existing logical text size (100 px/in), independently of DPR.
    logical_width=max(1,round(width*100/72));logical_height=max(1,round(height*100/72))
    if logical_width*logical_height>16000000:raise ValueError('Vista matemática extensa')
    aliases={name:'g'+str(index) for index,name in enumerate(definitions)}
    shapes=''.join(f'<path id="{aliases[name]}" d="{_svg_path(*path)}"/>' for name,path in definitions.items())
    placed=''.join(f'<use xlink:href="#{aliases[name]}" transform="translate({x} {y}) scale({factor})"/>'
                   for name,x,y,factor in glyphs)
    lines=''.join(f'<path d="{_svg_path(*path)}"/>' for path in rules)
    scale=size/_outlines.FONT_SCALE
    data=(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
          f'width="{width}pt" height="{height}pt" viewBox="0 0 {width} {height}"><defs>{shapes}</defs>'
          f'<g fill="{color}" transform="translate(0 {height-depth}) scale({scale} {-scale})">'
          f'{placed}{lines}</g></svg>').encode('utf-8')
    if not QSvgRenderer(QByteArray(data)).isValid():raise ValueError('No se pudo dibujar la fórmula')
    return VectorFormula(data,logical_width,logical_height,color)

class MathImageHandler(QPyTextObject):
    """Keep normal HTML image tags, painting formula SVG paths without a bitmap."""
    def __init__(self,document,formulas):
        super().__init__(document);self.formulas=formulas;self.renderers={}
        document.documentLayout().registerHandler(QTextFormat.ObjectTypes.ImageObject,self)
    def prune(self,names):
        for name in list(self.formulas):
            if name not in names:self.formulas.pop(name,None);self.renderers.pop(name,None)
    def image(self,document,name):
        value=document.resource(QTextDocument.ResourceType.ImageResource,QUrl(name))
        if isinstance(value,QPixmap):return value.toImage()
        if isinstance(value,(QByteArray,bytes)):return QImage.fromData(value)
        return value if isinstance(value,QImage) else QImage()
    def intrinsicSize(self,document,position,format):
        image_format=format.toImageFormat();name=image_format.name();formula=self.formulas.get(name)
        if formula:w,h=formula.width,formula.height
        else:
            image=self.image(document,name);ratio=image.devicePixelRatio() or 1;w,h=image.width()/ratio,image.height()/ratio
        width,height=image_format.width(),image_format.height()
        if width<=0:width=height*w/h if height>0 and h else w
        if height<=0:height=width*h/w if width>0 and w else h
        return QSizeF(max(0,width),max(0,height))
    def drawObject(self,painter,rect,document,position,format):
        name=format.toImageFormat().name();formula=self.formulas.get(name)
        painter.save()
        try:
            painter.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.TextAntialiasing|QPainter.RenderHint.SmoothPixmapTransform,True)
            if formula:
                cached=self.renderers.get(name)
                if cached is None or cached[0]!=formula.svg:
                    cached=(formula.svg,QSvgRenderer(QByteArray(formula.svg)));self.renderers[name]=cached
                cached[1].render(painter,QRectF(rect))
            else:
                image=self.image(document,name)
                if not image.isNull():painter.drawImage(QRectF(rect),image)
        finally:painter.restore()


def retint_formula(formula,color):
    from dataclasses import replace
    import re
    old=formula.color or '#e1e7ee'
    if old.lower()==color.lower():return formula
    svg=re.sub(re.escape(old),color,formula.svg.decode('utf-8'),flags=re.I)
    return replace(formula,svg=svg.encode('utf-8'),color=color)
