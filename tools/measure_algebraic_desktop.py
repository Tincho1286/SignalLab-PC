"""Measure algebraic correlation input, calculation and detached plot on the desktop."""
import argparse
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')


def trial():
    start = perf_counter()
    from PySide6.QtCore import QSettings, qVersion
    from PySide6.QtWidgets import QApplication, QMessageBox
    import numpy as np
    from check_resource_limits import peak_rss
    from desktop_measurement import close_profile, measure_calculation
    from signallab_pc.workbench import WorkbenchWindow
    from signallab_pc.workspaces import ROUTES

    app = QApplication([])
    with TemporaryDirectory(prefix='sl-correlation-profile-') as directory:
        settings = QSettings(str(Path(directory) / 'settings.ini'), QSettings.Format.IniFormat)
        with (patch('signallab_pc.workbench.desktop_settings', return_value=settings),
              patch('signallab_pc.update_ui.installed', return_value=None),
              patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Discard),
              patch.object(QMessageBox, 'warning') as warning):
            window = WorkbenchWindow(recovery_directory=directory)
            window.resize(1280, 850)
            window.show()
            app.processEvents()
            startup = perf_counter() - start
            route = ROUTES['correlation_algebra', 0]
            opened = []
            for _ in range(6):
                window.show_home()
                app.processEvents()
                start = perf_counter()
                window.open_tool(route)
                app.processEvents()
                opened.append(perf_counter() - start)
            panel = window.pages[route].panel
            panel.model.setCurrentIndex(2)
            pulse = 'Step(t)-Step(t-1)'
            panel.left.setText(pulse)
            panel.right.setText(pulse)
            app.processEvents()

            cpu = process_time()
            started, finished, heartbeats = measure_calculation(window)
            calculate_cpu = process_time() - cpu
            signal = panel.result.result
            np.testing.assert_allclose(signal.values, np.maximum(0, 1-abs(signal.axis)), atol=1e-12)
            canvas = panel.result.canvas
            draws = []
            callback = canvas.mpl_connect('draw_event', lambda event: draws.append(perf_counter()))
            graph = window.desktop_keys.workspace().results.action_dock.graph
            start = perf_counter()
            graph.click()
            app.processEvents()
            if warning.called or not draws or not canvas._signallab_window.isVisible():
                raise RuntimeError('No se completó el recorrido hasta el gráfico.')
            render = draws[0] - start
            canvas.mpl_disconnect(callback)
            canvas._signallab_window.close()
            close_profile(window)
    times = [started, *heartbeats, finished]
    return {'startup_seconds': startup, 'cold_tool_seconds': opened[0], 'warm_tool_seconds': opened[1:],
            'calculate_seconds': finished-started, 'desktop_calculate_cpu_seconds': calculate_cpu,
            'first_plot_seconds': render, 'peak_desktop_rss_bytes': peak_rss(), 'heartbeat_count': len(heartbeats),
            'maximum_gap_seconds': max(b-a for a,b in zip(times,times[1:])),
            'points': signal.values.size, 'qt': qVersion(), 'qt_backend': app.platformName()}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--trial', action='store_true')
    args.add_argument('--output', type=Path)
    options = args.parse_args()
    if options.trial:
        print(json.dumps(trial()))
        return
    if options.output is None:
        args.error('Indicá --output.')
    samples = []
    for _ in range(3):
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve()), '--trial'],
                                cwd=ROOT, check=True, capture_output=True, timeout=100)
        samples.append(json.loads(result.stdout.splitlines()[-1]))
    timings = ('startup_seconds', 'cold_tool_seconds', 'calculate_seconds', 'desktop_calculate_cpu_seconds',
               'first_plot_seconds', 'peak_desktop_rss_bytes', 'maximum_gap_seconds')
    summary = {key: median(row[key] for row in samples) for key in timings}
    summary['warm_tool_seconds'] = median(t for row in samples for t in row['warm_tool_seconds'])
    data = {'source': subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip(),
            'profile': 'Autocorrelación bilateral de un pulso unitario y gráfico aparte',
            'audit_scope': 'Qt fuera de pantalla y proceso de escritorio. CPU y RSS excluyen el proceso simbólico.',
            'system': platform.platform(), 'cpu': platform.processor(), 'python': sys.version.split()[0],
            'window': [1280, 850], 'trials': samples, 'median': summary}
    options.output.parent.mkdir(parents=True, exist_ok=True)
    options.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
