"""Shared local wallpaper behind optional translucent navigation surfaces."""
from pathlib import Path
import os,shutil,tempfile,hashlib,re
from PySide6.QtCore import QFile,QIODevice,Qt,QRectF,QSize,QStandardPaths
from PySide6.QtGui import QImageReader,QPixmap,QPainter,QColor
from PySide6.QtWidgets import QWidget,QApplication

_cache={}


def appearance_folder():
    from PySide6.QtCore import QSettings
    from .desktop_settings import desktop_settings
    if QSettings.defaultFormat() == QSettings.Format.IniFormat:
        return Path(desktop_settings().fileName()).parent / 'appearance'
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)) / 'SignalLab' / 'appearance'


def _raster_format(header):
    for signature, format_ in ((b'\x89PNG\r\n\x1a\n','png'),(b'\xff\xd8\xff','jpeg'),(b'BM','bmp')):
        if header.startswith(signature):
            return format_
    if header[:4]==b'RIFF' and header[8:12]==b'WEBP':
        return 'webp'
    raise ValueError('Elegí una imagen PNG, JPEG, WebP o BMP válida.')


def read_photo(path):
    file=QFile(str(path))
    if not file.open(QIODevice.OpenModeFlag.ReadOnly):
        raise OSError(file.errorString())
    try:
        format_=_raster_format(bytes(file.peek(12)))
        reader=QImageReader(file,format_.encode('ascii'))
        reader.setAutoTransform(True)
        return _decode_photo(reader)
    finally:
        file.close()


def _decode_photo(reader):
    reader.setAutoDetectImageFormat(False)
    if not reader.canRead():raise ValueError('No se pudo leer la foto. Elegí una imagen PNG, JPEG, WebP o BMP válida.')
    size=reader.size()
    if not size.isValid():raise ValueError('La imagen no tiene dimensiones válidas.')
    from .resources import ensure_working_set
    ensure_working_set(size.width()*size.height(),bytes_per_sample=4,live_arrays=3)
    screens=QApplication.screens();width=max((round(s.size().width()*s.devicePixelRatio()) for s in screens),default=1920);height=max((round(s.size().height()*s.devicePixelRatio()) for s in screens),default=1080)
    scaled=size.scaled(QSize(width,height),Qt.AspectRatioMode.KeepAspectRatioByExpanding)
    if scaled.width()<size.width() and scaled.height()<size.height():reader.setScaledSize(scaled)
    image=reader.read()
    if image.isNull():raise ValueError('No se pudo decodificar la imagen: '+reader.errorString())
    return QPixmap.fromImage(image)


def pixmap(path):
    if not path:return QPixmap()
    try:
        p=Path(path);signature=(str(p),p.stat().st_mtime_ns,p.stat().st_size)
        if signature not in _cache:
            value=read_photo(p);_cache.clear();_cache[signature]=value
        return _cache[signature]
    except (OSError,ValueError,MemoryError):return QPixmap()


def save_photo(source,directory=None):
    """Copy only into the app's own data directory; never modify the original."""
    if not source:return ''
    path=Path(source).expanduser().resolve();read_photo(path)
    folder=Path(directory) if directory is not None else appearance_folder()
    folder=folder.resolve();folder.mkdir(parents=True,exist_ok=True)
    suffix=path.suffix.lower()
    if suffix not in ('.png','.jpg','.jpeg','.webp','.bmp'):suffix='.img'
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()[:16]
    target=folder/('background-'+digest+suffix)
    if path==target:return str(target)
    handle,name=tempfile.mkstemp(prefix='background-',suffix='.tmp',dir=folder);os.close(handle)
    temporary=Path(name)
    try:shutil.copyfile(path,temporary);os.replace(temporary,target)
    finally:
        if temporary.exists():temporary.unlink()
    _cache.clear()
    return str(target)


def clean_previous(current):
    path=Path(current).resolve() if current else None;folder=appearance_folder().resolve()
    if path is not None and path.parent!=folder:return
    if not folder.exists():return
    for old in folder.iterdir():
        if re.fullmatch(r'background(?:-[0-9a-f]{16})?\.(png|jpg|jpeg|webp|bmp|img)',old.name) and old!=path and old.is_file() and old.resolve().parent==folder:
            try:old.unlink()
            except OSError:pass


def paint(painter,rect,colors,config):
    painter.fillRect(rect,QColor(colors['window']));photo=pixmap(config.get('photo',''))
    if photo.isNull():return
    factor=(max if config.get('fit')=='cover' else min)(rect.width()/photo.width(),rect.height()/photo.height())
    width,height=photo.width()*factor,photo.height()*factor
    destination=QRectF(rect.x()+(rect.width()-width)/2,rect.y()+(rect.height()-height)/2,width,height)
    painter.save();painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform);painter.setOpacity(config.get('opacity',35)/100)
    painter.drawPixmap(destination,photo,QRectF(photo.rect()));painter.restore()


class BackgroundSurface(QWidget):
    def paintEvent(self,event):
        from .theme_tokens import COLORS
        from . import theme_presets
        painter=QPainter(self)
        config=theme_presets.CUSTOM if theme_presets.CURRENT=='custom' else {}
        if not (config.get('photo') and getattr(self.window(),'_signallab_wallpaper_host',False)):
            paint(painter,QRectF(self.rect()),COLORS,config)
        painter.end()


def paint_window(window):
    from . import theme_presets
    from .theme_tokens import COLORS
    if theme_presets.CURRENT!='custom' or not theme_presets.CUSTOM.get('photo'):return
    painter=QPainter(window);paint(painter,QRectF(window.rect()),COLORS,theme_presets.CUSTOM);painter.end()


def panel_color(color,opacity):
    value=QColor(color);value.setAlpha(round(255*opacity/100));return value


def reading_opacity(config, *, colors=None):
    opacity=config.get('surface_opacity',100)
    if not config.get('photo') or opacity == 100:
        return opacity
    from .custom_appearance import luminance
    from .theme_tokens import COLORS
    colors = COLORS if colors is None else colors

    def rgb(role):
        return QColor(colors[role]).getRgbF()[:3]

    foreground = luminance(colors['muted'])
    photo = config.get('opacity',35)/100
    extreme = 1. if foreground > luminance(colors['panel']) else 0.
    background = tuple(channel*(1-photo)+extreme*photo for channel in rgb('window'))
    panel = rgb('panel')
    # Use the wallpaper's darkest or brightest possible pixel for this theme.
    # A readable translucent surface needs no extra backdrop behind its labels.
    for alpha in range(opacity, 101):
        ratio = alpha/100
        behind = luminance(QColor.fromRgbF(*((1-ratio)*old+ratio*new for old,new in zip(background,panel))))
        high,low = max(foreground,behind),min(foreground,behind)
        if (high+.05)/(low+.05) >= 4.5:
            return alpha
    return 100


def protect_label(label,window,protect=None):
    from PySide6.QtWidgets import QAbstractButton
    from . import theme_presets
    if protect is None:protect=theme_presets.CURRENT=='custom' and bool(theme_presets.CUSTOM.get('photo')) and reading_opacity(theme_presets.CUSTOM)>theme_presets.CUSTOM.get('surface_opacity',100)
    picture=label.pixmap();eligible=protect and label.window() is window and (picture is None or picture.isNull());ancestor=label.parentWidget()
    while eligible and ancestor is not None and ancestor is not window:
        if isinstance(ancestor,QAbstractButton):eligible=False;break
        ancestor=ancestor.parentWidget()
    if bool(label.property('photoReading'))!=bool(eligible):label.setProperty('photoReading',bool(eligible));label.style().unpolish(label);label.style().polish(label);label.update()


def stylesheet():
    from . import theme_presets
    from .theme_tokens import COLORS
    if theme_presets.CURRENT!='custom' or not theme_presets.CUSTOM.get('photo'):return ''
    opacity=theme_presets.CUSTOM.get('surface_opacity',100);reading=reading_opacity(theme_presets.CUSTOM)
    def shade(role,alpha=None):
        value=panel_color(COLORS[role],opacity if alpha is None else alpha)
        return 'rgba('+','.join(str(v) for v in value.getRgb())+')'
    # Containers reveal the image painted once by the main window. Inputs,
    # reports, figures and popup lists retain their own reading surfaces.
    rules=[
        'QWidget#desktop,QWidget#workspaceWallpaper,QWidget#documentStack,QScrollArea[desktopDocument="true"] > QWidget#qt_scrollarea_viewport {background:transparent;}',
        'QWidget#desktop > QLabel,QWidget#workspaceWallpaper > QLabel {background:'+shade('window',reading)+';padding:4px;border-radius:5px;}',
        'QWidget#documentHeading {background:'+shade('chrome')+';}',
        'QWidget#explorerPanel {background:'+shade('chrome')+';}',
        'QWidget#resultActionDock,QToolBar#studioToolbar,QWidget#documentStrip,QWidget#workflowTray,QWidget#workflowCatalog,QWidget#workflowInspector {background:'+shade('chrome')+';}',
        'QWidget#explorerPanel QTreeWidget {background:transparent;}',
        'QToolBar,QMenuBar,QStatusBar,QDockWidget::title {background:'+shade('chrome')+';}',
        'QGroupBox,QFrame#inputSurface,QFrame#resultSurface,QFrame#browserSection,QWidget#libraryIndex,QWidget#libraryArticle {background:'+shade('panel')+';}',
        'QScrollArea#catalogScroll,QWidget#catalogCanvas {background:transparent;}',
        'QScrollArea#desktopNavigation,QWidget#desktopNavigationBody {background:'+shade('chrome')+';}',
        'QPushButton#catalogArea,QPushButton#toolLink,QPushButton#catalogShortcut,QPushButton#favoriteShortcut {background:'+shade('panel')+';}',
        'QPushButton#catalogArea:hover,QPushButton#toolLink:hover,QPushButton#catalogShortcut:hover,QPushButton#favoriteShortcut:hover {background:'+shade('hover')+';border-color:'+COLORS['accent']+';}',
        'QFrame#welcomeCard {background:transparent;}',
        'QScrollArea > QWidget > QWidget,QTabWidget::pane,QTabBar#documents {background:transparent;}',
        'QTabBar::tab {background:'+shade('chrome')+';}',
        'QTabBar::tab:selected,QTabBar#documents::tab:selected {background:'+shade('panel')+';}',
        'QSplitter::handle {background:transparent;}',
    ]
    if reading>opacity:
        rules.extend([
            'QLabel[photoReading="true"] {background:'+shade('panel',reading)+';border-radius:5px;}',
            'QCheckBox {background:'+shade('panel',reading)+';}',
            'QToolButton#chromeAction {background:'+shade('chrome',reading)+';}',
            'QToolButton#chromeAction:hover {background:'+shade('hover',reading)+';border-color:'+COLORS['accent']+';}',
            'QGroupBox::title {background:'+shade('panel',reading)+';border-radius:4px;}',
        ])
    return '\n'.join(rules)


def refresh(window, *, content=None):
    from PySide6.QtWidgets import QScrollArea,QLabel
    # Some QScrollArea viewports fill their palette before their contents.
    # Restore that flag when leaving the photo theme.
    from . import theme_presets
    active=theme_presets.CURRENT=='custom' and bool(theme_presets.CUSTOM.get('photo'))
    protect=active and reading_opacity(theme_presets.CUSTOM)>theme_presets.CUSTOM.get('surface_opacity',100)
    scope = window if content is None else content
    if content is None or protect:
        for label in scope.findChildren(QLabel):protect_label(label,window,protect)
    scrolls = scope.findChildren(QScrollArea)
    if isinstance(scope,QScrollArea):
        scrolls.insert(0,scope)
    for scroll in scrolls:
        viewport=scroll.viewport()
        if active:
            if not hasattr(viewport,'_signallab_original_fill'):viewport._signallab_original_fill=viewport.autoFillBackground()
            viewport.setAutoFillBackground(False)
        elif hasattr(viewport,'_signallab_original_fill'):
            viewport.setAutoFillBackground(viewport._signallab_original_fill);del viewport._signallab_original_fill
    if content is None:
        window.update()
