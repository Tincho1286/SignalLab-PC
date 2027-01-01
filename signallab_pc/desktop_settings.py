"""Settings shared by the desktop window and its themes."""
import os

from PySide6.QtGui import QActionGroup
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox


_SCALE_KEY = 'interface/scalePercent'
_SCALES = (75, 85, 90, 100, 110, 125, 150)


def desktop_settings():
    return QSettings(QSettings.defaultFormat(), QSettings.Scope.UserScope, 'SignalLab', 'Desktop071')


def interface_scale(settings):
    try:
        percent = settings.value(_SCALE_KEY, 100, type=int)
    except (TypeError, ValueError):
        return 100
    return percent if percent in _SCALES else 100


def apply_interface_scale():
    percent = interface_scale(desktop_settings())
    if percent != 100:
        os.environ['QT_SCALE_FACTOR'] = f'{percent / 100:g}'


def install_density_action(window, menu):
    from .desktop_theme import desktop_style

    app = QApplication.instance()
    action = menu.addAction('Controles compactos')
    action.setCheckable(True)
    action.setChecked(app.property('compactControls'))

    def set_compact(enabled):
        window.settings.setValue('studio/compact', enabled)
        app.setProperty('compactControls', enabled)
        app.setStyleSheet(desktop_style())
        window.navigation.adapt(window.width(), window.height())

    action.toggled.connect(set_compact)
    window.compact_controls = action


def install_scale_menu(window, menu):
    group = QActionGroup(menu)

    def select(percent):
        if interface_scale(window.settings) == percent:
            return
        window.settings.setValue(_SCALE_KEY, percent)
        window.settings.sync()
        QMessageBox.information(window, 'Escala de la interfaz',
                                f'La escala de {percent} % se aplicará la próxima vez que abras SignalLab.')

    for percent in _SCALES:
        action = menu.addAction(f'{percent} %' + (' · Predeterminada' if percent == 100 else ''))
        action.setCheckable(True)
        action.setChecked(percent == interface_scale(window.settings))
        action.triggered.connect(lambda checked, value=percent: select(value) if checked else None)
        group.addAction(action)
