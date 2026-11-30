"""Small local SVG controls, tinted for both light and dark backgrounds."""
from pathlib import Path
import re
from PySide6.QtCore import QStandardPaths
from .theme_tokens import COLORS


def paths():
    folder=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericCacheLocation))/'SignalLab'/'theme-icons'
    result=[]
    for name,role in (('chevron_technical','muted'),('close_document','muted'),
                      ('check_indicator','on_primary'),('mixed_indicator','on_primary'),('chevron_up','muted')):
        color=COLORS[role]
        target=folder/(name+'-'+color.lstrip('#')+'.svg')
        if not target.exists():
            source=Path(__file__).parent/'assets'/(name+'.svg')
            text=source.read_text(encoding='utf-8')
            try:
                folder.mkdir(parents=True,exist_ok=True)
                target.write_text(re.sub(r'#[0-9a-fA-F]{6}',color,text),encoding='utf-8')
            except OSError:
                target=source
        result.append(target.as_posix())
    return result
