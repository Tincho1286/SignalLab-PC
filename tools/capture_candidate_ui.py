"""Prepare audit views at explicit logical sizes and Qt scale factors."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PROFILES = ((640,420,1), (800,600,1), (1366,768,1), (1366,768,1.25),
            (1366,768,1.5), (1920,1080,1), (960,540,2), (1920,1080,2),
            (2560,1440,1), (3440,1440,1))


def capture(output, width, height, hold, examples=False):
    from PySide6.QtCore import QSettings, QStandardPaths
    from PySide6.QtWidgets import QApplication
    from desktop_measurement import close_profile
    from visual_measurement_environment import visual_environment
    from contextlib import nullcontext
    from signallab_pc.cas_reference import CAS_ROUTE
    from signallab_pc.sampling import sample_expression
    from signallab_pc.workbench import WorkbenchWindow
    from signallab_pc.workspaces import ROUTES

    app = QApplication([])
    app.setStyle('Fusion')
    output.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='signallab-ui-review-') as folder:
        profile = Path(folder)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, folder)
        environment = visual_environment(app, width, height) if app.platformName() == 'offscreen' else nullcontext()
        with environment, patch.object(QStandardPaths,'writableLocation', side_effect=lambda loc: str(profile/loc.name)):
            window = WorkbenchWindow(recovery_directory=profile)
            window.resize(width,height)
            window.show()
            app.processEvents()
            if hold:
                return app.exec()
            views = [
                ('inicio', None), ('dft', ('basic', 'dft')), ('idft', ('basic', 'idft')),
                ('fir', ('course_tools', 'fir')), ('iir', ('course_tools', 'iir')),
                ('muestreo', ('sampling', 0)), ('resampling', ('rational_resampling', 0)),
                ('psd', ('fourier', 7)), ('resultados', None), ('cas', None),
            ]
            captures = {}
            def save(name, widget):
                app.processEvents()
                shot = widget.grab()
                if not shot.save(str(output/f'{name}.png')):
                    raise RuntimeError('No se pudo guardar la vista de auditoría.')
                captures[name] = [shot.width(), shot.height()]

            for name, key in views:
                if key is not None:
                    window.open_tool(ROUTES[key])
                elif name == 'resultados':
                    window.show_menu('Proyecto')
                elif name == 'cas':
                    window.open_tool(CAS_ROUTE)
                if name == 'muestreo':
                    panel = window.pages[tuple(ROUTES[key])].panel
                    panel._accept_signal(sample_expression('cos(2*pi*t)',0,32,65))
                save(name, window)
            if examples:
                capture_examples(window, save)
            screen = window.screen()
            (output/'profile.json').write_text(json.dumps(dict(
                qt_platform=app.platformName(), window=[window.width(),window.height()],
                requested_window=[width,height], minimum_window=[window.minimumWidth(),window.minimumHeight()],
                screen=[screen.size().width(),screen.size().height()], scale=screen.devicePixelRatio(),
                dpi=screen.logicalDotsPerInch(), captures_pixels=captures),indent=2)+'\n')
            close_profile(window)
    return 0


def capture_examples(window, save):
    from desktop_measurement import measure_calculation
    from signallab_pc import appearance
    from signallab_pc.workspaces import ROUTES
    from signallab_pc.workflow_desktop import open_workflow_builder

    route = ROUTES['basic', 'dft']
    window.open_tool(route)
    dft_key = window.active_route
    page = window.pages[route]
    page.first.expression.setText('cos(pi*n/4)')
    page.first.origin.setText('0')
    page.first.count.setText('64')
    page.dft_study.observed.setText('64')
    page.dft_study.length.setText('64')
    page.dft_study.length.setFocus()
    window.context_help()
    measure_calculation(window)
    if not page.basic_result.result_ids:
        raise RuntimeError('La DFT de demostración no produjo un resultado.')
    save('dft-inspector', window)
    window.inspector.hide()
    window.open_cas()
    window.split.pin(dft_key)
    save('dft-cas', window)
    window.split.clear()
    builder = open_workflow_builder(window)
    try:
        builder.title.setText('Análisis y reconstrucción')
        builder.insert_operation('exp_generate')
        builder.insert_operation('dft')
        builder.connect_blocks('exp_generate_1', 'dft_1', 0)
        builder.insert_operation('idft')
        builder.connect_blocks('dft_1', 'idft_1', 0)
        builder.canvas.toggle_overview(True)
        builder.organize_diagram()
        save('flujos', builder)
    finally:
        builder.discard()
    appearance.apply(window, 'studio_light', persist=False)
    window.show_home()
    save('inicio-claro', window)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--size', type=int, nargs=2)
    parser.add_argument('--hold', action='store_true')
    parser.add_argument('--examples', action='store_true')
    args = parser.parse_args()
    if args.size:
        return capture(args.output, *args.size, args.hold, args.examples)
    for width, height, scale in PROFILES:
        target = args.output / f'{width}x{height}-{scale}'
        env = os.environ | {'QT_SCALE_FACTOR':str(scale)}
        if sys.platform=='linux' and 'QT_QPA_PLATFORM' not in env:
            env['QT_QPA_PLATFORM'] = 'xcb'
        command = [sys.executable, '-B', __file__, '--output', str(target), '--size', str(width), str(height)]
        if args.examples:
            command.append('--examples')
        subprocess.run(command, env=env, check=True, timeout=75)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
