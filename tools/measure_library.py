"""Measure desktop startup, navigation and library reading on the same build."""

import argparse
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')


def trial(*, focus=False, source=ROOT):
    started = perf_counter()
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QMessageBox
    from check_resource_limits import peak_rss
    from desktop_measurement import close_profile
    sys.path.insert(0, str(source))
    from signallab_pc import __file__ as package_file
    if Path(package_file).resolve().parent.parent != source:
        raise RuntimeError('El perfil importó un paquete distinto de la fuente elegida.')
    from signallab_pc.desktop_startup import build_desktop
    from signallab_pc.workbench import WorkbenchWindow
    from signallab_pc.tool_catalog import DETAIL_ENTRIES
    from signallab_pc.workspaces import ROUTES

    app = QApplication([])
    app.setStyle('Fusion')
    with TemporaryDirectory(prefix='sl-library-profile-') as directory:
        settings = QSettings(str(Path(directory)/'settings.ini'), QSettings.Format.IniFormat)
        settings.setValue('appearance/theme', 'navy')
        settings.setValue('studio/recent-tools', '[ ["basic", "dft"], ["system_analysis", 0] ]')
        with (patch('signallab_pc.workbench.desktop_settings', return_value=settings),
              patch('signallab_pc.update_ui.installed', return_value=None),
              patch('signallab_pc.desktop_settings.desktop_settings', return_value=settings),
              patch.object(WorkbenchWindow, '_fit_to_screen', lambda window: window.resize(1280, 850)),
              patch('signallab_pc.workbench.WorkbenchWindow',
                    side_effect=lambda **options: WorkbenchWindow(recovery_directory=directory, **options)),
              patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Discard)):
            timings = {}

            def measure(key, action):
                started = perf_counter()
                result = action()
                app.processEvents()
                timings[key] = (perf_counter()-started)*1000
                return result

            window = measure('startup_ms', build_desktop)
            timings['cold_startup_ms'] = (perf_counter()-started)*1000
            route = ROUTES['basic','dft']
            shell_only_at_startup = set(window.pages) == {('browser',)} and not hasattr(window, '_workflow_builder')
            startup_rss = peak_rss()
            created_on_open = route not in window.pages
            measure('recent_tool_open_ms', lambda: window.open_tool(route))
            recent_page = window.pages[route]
            measure('library_open_ms', lambda: window.show_menu('Biblioteca', browse=False))
            library = window.pages['menu','Biblioteca']
            target = 'tool:system_analysis:0'
            measure('lti_guide_ms', lambda: library.select_article(target))
            if library.selected_article_id != target or not library.diagram_descriptions:
                raise RuntimeError('La guía LTI de referencia no cargó sus esquemas.')
            measure('cas_arguments_ms', lambda: library.select_article('reference:cas-arguments', kind=3))
            if library.selected_article_id != 'reference:cas-arguments':
                raise RuntimeError('La referencia de argumentos CAS no estuvo disponible.')
            measure('library_search_ms', lambda: library.search.setText('retardo'))
            if not library.filtered:
                raise RuntimeError('La búsqueda de referencia no encontró coincidencias.')
            search_matches = len(library.filtered)
            measure('guide_from_search_ms', lambda: library.select_article(target, kind=2))
            if library.selected_article_id != target or library.search.text():
                raise RuntimeError('La guía solicitada no reemplazó correctamente la búsqueda activa.')
            window.show_home()
            app.processEvents()
            measure('recent_tool_reopen_ms', lambda: window.open_tool(route))
            navigation = [{'route': ('basic','dft'), 'first_ms': timings['recent_tool_open_ms'],
                           'reopen_ms': timings['recent_tool_reopen_ms'], 'created_on_open': created_on_open,
                           'reused': window.pages[route] is recent_page}]
            for detail in () if focus else DETAIL_ENTRIES:
                route = ROUTES[detail['key']]
                if route == ROUTES['basic','dft']:
                    continue  # This route was measured above.
                window.show_home()
                app.processEvents()
                created_on_open = route not in window.pages
                started = perf_counter()
                window.open_tool(route)
                app.processEvents()
                first = (perf_counter()-started)*1000
                page = window.pages[route]
                window.show_home()
                app.processEvents()
                started = perf_counter()
                window.open_tool(route)
                app.processEvents()
                navigation.append({'route': detail['key'], 'first_ms': first,
                                   'reopen_ms': (perf_counter()-started)*1000, 'created_on_open': created_on_open,
                                   'reused': window.pages[route] is page})
            result = {'timings': timings, 'gfx': app.platformName(), 'startup_peak_rss_bytes': startup_rss,
                      'final_peak_rss_bytes': peak_rss(), 'window': [window.width(), window.height()],
                      'shell_only_at_startup': shell_only_at_startup, 'navigation': navigation,
                      'search_matches': search_matches}
            close_profile(window)
            return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trial', action='store_true')
    parser.add_argument('--focus', action='store_true', help='Medir DFT y Biblioteca sin recorrer las demás herramientas.')
    parser.add_argument('--source', type=Path, help='Directorio que contiene el paquete signallab_pc de referencia.')
    parser.add_argument('--trials', type=int, default=3)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    source = ROOT
    if args.source is not None:
        source = args.source.resolve()
        if not (source/'signallab_pc'/'__init__.py').is_file():
            parser.error('La fuente debe contener el paquete signallab_pc.')
        if not args.trial:
            parser.error('Usá --source con --trial para medir una copia histórica.')
    if args.trial:
        print(json.dumps(trial(focus=args.focus, source=source)))
        return
    if args.output is None or args.trials < 1:
        parser.error('Indicá --output y una cantidad positiva de repeticiones.')

    from audit_workbench_ux import source_identity
    source = source_identity()
    results = []
    arguments = ['--trial','--focus'] if args.focus else ['--trial']
    for _ in range(args.trials):
        run = subprocess.run([sys.executable, '-B', '-X', 'utf8', __file__, *arguments], cwd=ROOT,
                             check=True, stdout=subprocess.PIPE, text=True, encoding='utf-8', timeout=240)
        results.append(json.loads(run.stdout.splitlines()[-1]))
    if source != source_identity():
        raise RuntimeError('Cambió el código mientras se medía la Biblioteca.')
    summary = {key: round(median(row['timings'][key] for row in results), 2) for key in results[0]['timings']}
    data = {'source': source, 'platform': platform.platform(), 'python': platform.python_version(),
            'backend': os.environ['QT_QPA_PLATFORM'], 'median_ms': summary, 'trials': results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8', newline='\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
