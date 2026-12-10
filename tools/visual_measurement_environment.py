"""Reproducible virtual desktop for offscreen layout/performance measurement."""
from contextlib import contextmanager
import os
from pathlib import Path
from unittest.mock import patch


@contextmanager
def visual_environment(app, width, height):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QFontDatabase, QScreen

    # Qt's Windows offscreen plugin does not load the system font database.
    # Use the fonts installed on the machine, not bundled/copied assets. On a
    # genuine desktop or a Linux fontconfig-backed run this is unnecessary.
    if os.name == 'nt' and not QFontDatabase.families():
        folder = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
        for name in ('segoeui.ttf', 'segoeuib.ttf', 'segoeuii.ttf', 'segoeuisl.ttf',
                     'consola.ttf', 'consolab.ttf', 'cambria.ttc', 'cambriab.ttf',
                     'times.ttf', 'timesbd.ttf', 'arial.ttf'):
            path = folder / name
            if path.is_file():
                QFontDatabase.addApplicationFont(str(path))
    if not QFontDatabase.families():
        raise RuntimeError('Qt no dispone de fuentes: una captura no sería evidencia visual válida.')
    # Reserve native frame margins. This deliberately models a virtual work
    # area; never represent these captures as physical-screen validation.
    with patch.object(QScreen, 'availableGeometry', return_value=QRect(0,0,width+24,height+24)):
        yield
