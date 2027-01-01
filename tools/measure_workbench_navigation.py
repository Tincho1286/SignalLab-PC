"""Profile Workbench navigation, interactive actions and scientific figures."""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import platform
from statistics import median, quantiles
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ROUTES = {'generate': ('basic', 'generate'), 'temporal': ('systems', 9),
          'link': ('communications', 'link')}
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')


def workload(name, page):
    if name == 'generate':
        page.first.expression.setText('cos(pi*n/3)')
        page.first.origin.setText('-2')
        page.first.count.setText('65')
        return page.basic_result.canvas
    if name == 'temporal':
        page.panel.duration.setText('1')
        page.panel.count.setText('33')
        return page.panel.output.canvas
    page.panel.fields['manual_bits'].setText('00011110' * 20)
    page.panel.fields['noise_enabled'].setChecked(False)
    return page.panel.canvas['Constelación'][0]


def verify(name, page, window):
    import numpy as np

    if name == 'generate':
        signal = page.basic_result.result
        np.testing.assert_array_equal(signal.axis, np.arange(-2, 63))
        np.testing.assert_allclose(signal.values, np.cos(np.pi*signal.axis/3), atol=1e-13)
    elif name == 'temporal':
        signal = page.panel.output.result
        np.testing.assert_array_equal(signal.axis, np.linspace(0, 1, 33))
        np.testing.assert_allclose(signal.values, -np.expm1(-signal.axis), atol=1e-13)
    else:
        from signallab_pc.communications_storage import load_experiment

        key = next(row['id'] for row in window.project.headers() if row['title'] == 'Experimento de comunicaciones')
        metrics = load_experiment(window.project, key).report['metrics']
        if (metrics['ber']['errors'], metrics['ber']['evaluated'], metrics['ser']['errors']) != (0, 160, 0):
            raise ValueError(f'La verificación del enlace sin ruido falló: {metrics}')


def trial(name, width):
    start = perf_counter()
    from PySide6.QtCore import QSettings, qVersion
    from PySide6.QtWidgets import QApplication, QMessageBox
    from check_resource_limits import peak_rss
    from desktop_measurement import close_profile, measure_calculation
    from visual_measurement_environment import visual_environment
    from signallab_pc.workbench import WorkbenchWindow
    from signallab_pc.workspaces import ROUTES as workbench_routes

    app = QApplication([])
    with TemporaryDirectory(prefix='sl-navigation-') as directory:
        settings = QSettings(str(Path(directory)/'settings.ini'), QSettings.Format.IniFormat)
        environment = visual_environment(app,width,850) if os.environ.get('SIGNALLAB_VISUAL_PROFILE') == '1' else nullcontext()
        with (environment, patch('signallab_pc.workbench.desktop_settings', return_value=settings),
              patch('signallab_pc.update_ui.installed', return_value=None),
              patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Discard),
              patch.object(QMessageBox, 'warning') as warning):
            window = WorkbenchWindow(recovery_directory=directory)
            window.resize(width, 850)
            window.show()
            app.processEvents()
            if os.environ.get('SIGNALLAB_VISUAL_PROFILE') == '1' and (window.width(),window.height()) != (width,850):
                raise RuntimeError(f'Geometría del perfil inesperada: {window.size()}')
            startup = perf_counter()-start
            route = workbench_routes[ROUTES[name]]
            opened = []
            for _ in range(6):
                window.show_home()
                app.processEvents()
                cpu = process_time()
                start = perf_counter()
                window.open_tool(route)
                app.processEvents()
                opened.append(perf_counter()-start)
                if len(opened) == 1:
                    first_open_cpu = process_time()-cpu
            page = window.pages[route]
            open_rss = peak_rss()
            canvas = workload(name, page)
            start, end, ticks = measure_calculation(window)
            verify(name, page, window)
            graph = page.workspace.results.graph_launcher
            entry = next(entry for entry in graph.available() if entry[0]() is canvas)
            draws = []
            callback = canvas.mpl_connect('draw_event', lambda _: draws.append(perf_counter()))
            start_plot, _, _ = measure_calculation(window, lambda: graph.open_entry(entry))
            app.processEvents()
            if warning.called or not draws or not canvas._signallab_window.isVisible() or not canvas.figure.axes:
                raise RuntimeError('No se pudo verificar la primera figura del resultado.')
            canvas.mpl_disconnect(callback)
            canvas._signallab_window.close()
            close_profile(window)
    times = [start, *ticks, end]
    return {'startup_ms': startup*1000, 'open_ms': opened[0]*1000, 'open_cpu_ms': first_open_cpu*1000,
            'reopen_ms': median(opened[1:])*1000, 'calculate_ms': (end-start)*1000,
            'largest_calculation_gap_ms': max(b-a for a,b in zip(times, times[1:]))*1000,
            'figure_ms': (draws[0]-start_plot)*1000, 'open_peak_rss_bytes': open_rss,
            'end_peak_rss_bytes': peak_rss(), 'qt': qVersion(), 'layout': 'compact' if page.workspace.compact else 'wide',
            'actual_window': [window.width(),window.height()]}


def interaction_profile(width):
    """Time normal desktop actions after loading both documents and warming up Qt."""
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QMessageBox
    from desktop_measurement import close_profile
    from visual_measurement_environment import visual_environment
    from signallab_pc.workbench import WorkbenchWindow
    from signallab_pc.workspaces import ROUTES as tools

    app = QApplication([])
    with TemporaryDirectory(prefix='sl-interaction-') as folder, visual_environment(app, width, 768):
        settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.Format.IniFormat)
        with (patch('signallab_pc.workbench.desktop_settings', return_value=settings),
              patch('signallab_pc.update_ui.installed', return_value=None),
              patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Discard)):
            window = WorkbenchWindow(recovery_directory=folder)
            window.resize(width, 768)
            window.show()
            app.processEvents()
            try:
                route = tools['basic', 'dft']
                window.open_tool(route)
                window.open_cas()
                window.open_tool(route)
                app.processEvents()
                actions = {
                    'switch_document': lambda: window.desktop_keys.document(1 if window.current_operation == route else -1),
                    'inspector': window.command_actions['inspector'].trigger,
                    'focus': window.focus_document,
                    'navigation': window.navigation.compact_action.trigger,
                }
                result = {}
                for name, action in actions.items():
                    timings = []
                    for _ in range(26):
                        start = perf_counter()
                        action()
                        app.processEvents()
                        timings.append((perf_counter() - start) * 1000)
                    samples = timings[2:]
                    result[name] = {'median_ms': median(samples),
                                    'p95_ms': quantiles(samples, n=100, method='inclusive')[94],
                                    'samples_ms': samples}
                return result
            finally:
                close_profile(window)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trial', choices=ROUTES)
    parser.add_argument('--interactions', action='store_true')
    parser.add_argument('--width', type=int, default=1280)
    parser.add_argument('--trials', type=int, default=3)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.interactions:
        if args.output is None:
            parser.error('Indicá --output para guardar las mediciones.')
        from audit_workbench_ux import source_identity
        report = {'source': source_identity(), 'width': args.width, 'height': 768,
                  'backend': os.environ['QT_QPA_PLATFORM'], 'actions': interaction_profile(args.width)}
        args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
        return
    if args.trial:
        print(json.dumps(trial(args.trial, args.width)))
        return
    if args.output is None or args.trials < 1:
        parser.error('Indicá --output y una cantidad positiva de pasadas.')
    from audit_workbench_ux import source_identity

    source = source_identity()
    results = {}
    for name in ROUTES:
        samples = []
        for _ in range(args.trials):
            run = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve()),
                                  '--trial', name, '--width', str(args.width)], cwd=ROOT, timeout=90,
                                 check=True, stdout=subprocess.PIPE, text=True, encoding='utf-8')
            samples.append(json.loads(run.stdout.splitlines()[-1]))
        summary = {key: round(median(row[key] for row in samples), 3)
                   for key, value in samples[0].items() if isinstance(value, (float, int))}
        results[name] = {'route': ROUTES[name], 'median': summary, 'trials': samples}
        print(f'{name}: {json.dumps(summary)}', flush=True)
    if source_identity() != source:
        raise RuntimeError('Cambió el código durante el perfil.')
    data = {'source': source, 'system': platform.platform(), 'python': platform.python_version(),
            'cpu': platform.processor(), 'backend': os.environ['QT_QPA_PLATFORM'], 'window': [args.width, 850],
            'openblas_threads': os.environ['OPENBLAS_NUM_THREADS'], 'results': results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
