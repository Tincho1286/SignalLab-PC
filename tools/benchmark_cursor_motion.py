"""Compare desktop cursor latency using deterministic figures and cached data."""

import argparse
import json
import os
import platform
from time import perf_counter_ns
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import matplotlib
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
import numpy as np
from PySide6.QtCore import QEvent, qVersion
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from signallab_pc import __version__
from signallab_pc.communications_figures import constellation_figure, eye_figure
from signallab_pc.loop_study_panel import draw_locus
from signallab_pc.model import Signal
from signallab_pc.plot_probe import PlotProbe
from signallab_pc.visible_curve import VisibleCurve


def spectrum(figure):
    axis = figure.add_subplot()
    omega = np.linspace(.01, np.pi, 250001)
    VisibleCurve(axis, omega, -20 * np.log10(1 + omega ** 2), label='Módulo')
    VisibleCurve(axis, omega, -16 * np.log10(1 + 2 * omega ** 2), label='Comparación')
    axis.set(xscale='log', xlabel='ω (rad/muestra)', ylabel='Módulo (dB)')
    return axis


def overlays(figure):
    axes=figure.subplots(3,1,sharex=True)
    omega=np.linspace(.01,np.pi,8193)
    for panel,axis in enumerate(axes):
        for curve in range(6):
            values=np.sin(omega*(curve+2))+.45*curve
            VisibleCurve(axis,omega,values,label=f'Comparación {panel+1}.{curve+1}')
    return axes[0]


def constellation(figure):
    rng = np.random.default_rng(271)
    reference = np.array([1+1j, 1-1j, -1+1j, -1-1j])
    observed = rng.choice(reference, 4096) + .16 * (rng.standard_normal(4096) + 1j * rng.standard_normal(4096))
    constellation_figure(figure, reference, observed)
    return figure.axes[0]


def eye(figure):
    n = np.arange(10000)
    record = Signal(np.sin(n / 10) + 1j * np.cos(n / 13), -4)
    eye_figure(figure, record, 64, 64, 128)
    return figure.axes[0]


def locus(figure):
    axis = figure.add_subplot()
    gains = np.linspace(0., 24., 4096)
    branch = np.arange(1., 25.)[None, :]
    poles = -.04 * gains[:, None] - .1 * branch + 1j * branch / (8 + gains[:, None])
    study = SimpleNamespace(poles=poles, gains=gains, domain='analog',
                            uncertain_links=np.zeros(len(gains) - 1, dtype=bool), multiple_roots=())
    draw_locus(axis, study)
    return axis


def scalarmap(figure):
    axis = figure.add_subplot()
    values = np.cos(np.linspace(0, 12, 1024)) * np.sin(np.linspace(0, 6, 512))[:, None]
    image = axis.imshow(values, extent=(0, 3, 0, np.pi), origin='lower', aspect='auto')
    figure.colorbar(image, ax=axis, label='Intensidad')
    return axis


def measure(app, build, events):
    figure = Figure()
    axis = build(figure)
    host = QWidget()
    layout = QVBoxLayout(host)
    canvas = FigureCanvasQTAgg(figure)
    toolbar = NavigationToolbar2QT(canvas, host)
    layout.addWidget(toolbar)
    layout.addWidget(canvas, 1)
    probe = PlotProbe(canvas, toolbar, layout)
    host.resize(1100, 680)
    host.show()
    app.processEvents()
    begin = perf_counter_ns()
    canvas.draw()
    render_ms = (perf_counter_ns() - begin) / 1e6
    x, y, w, h = axis.bbox.bounds
    inverse = axis.transData.inverted()
    movements = [inverse.transform((x + w * (0.1 + (i % 73) / 100),
                                    y + h * (0.17 + (i * 17 % 61) / 100))) for i in range(events + 28)]
    delays = []
    first_motion = None
    for index, (xdata, ydata) in enumerate(movements):
        event = SimpleNamespace(inaxes=axis, xdata=xdata, ydata=ydata)
        before = perf_counter_ns()
        probe.motion(event, force=True)
        delay = (perf_counter_ns() - before) / 1e6
        if index == 0:
            first_motion = delay
        if index >= 28:
            delays.append(delay)
    result = {
        'traces': len(probe.traces),
        'figure_render_ms': round(render_ms, 3),
        'first_motion_ms': round(first_motion, 3),
        'motion_median_ms': round(float(np.median(delays)), 3),
        'motion_p95_ms': round(float(np.percentile(delays, 95)), 3),
        'cursor_background_bytes': int(probe.background.nbytes) if probe.background is not None else 0,
    }
    host.close()
    host.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events', type=int, default=240)
    args = parser.parse_args()
    if args.events < 80:
        parser.error('Use at least 80 measured events.')
    app = QApplication([])
    metrics = {profile.__name__: measure(app, profile, args.events)
               for profile in (spectrum, overlays, constellation, eye, locus, scalarmap)}
    print(json.dumps({'version': __version__, 'platform': platform.system(), 'python': platform.python_version(),
                      'qt': qVersion(), 'matplotlib': matplotlib.__version__, 'events': args.events,
                      'profiles': metrics}, indent=2))


if __name__ == '__main__':
    main()
