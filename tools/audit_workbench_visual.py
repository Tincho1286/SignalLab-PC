"""Measure desktop geometry across the public catalog and save real Qt snapshots.

Run with the same viewport, theme and dependency environment before and after a
visual change. A zero horizontal scrollbar is not proof that every visible
label fits; inspect the recorded label/control geometry and representative PNGs.
This is an offscreen audit, not a physical-monitor or instrument qualification.
"""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
REPRESENTATIVE = {('basic', 'generate'), ('system_analysis', 0), ('course_tools', 'fir'),
                  ('basic', 'dft'), ('dsp_extensions', 'stft'), ('sampling', 0),
                  ('transform_lab', 'z'), ('transform_numeric', 0), ('numerical_interpolation', 0),
                  ('random', 'generate'), ('communications', 'link'), ('rf', 'network'),
                  ('sdr_capture', 0)}


def form_geometry(space):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QAbstractButton, QAbstractSpinBox, QComboBox, QLabel, QLineEdit, QScrollArea

    inputs = space.inputs
    scroll = inputs.content
    viewport = scroll.viewport() if isinstance(scroll, QScrollArea) else scroll
    fields = [item for cls in (QLineEdit, QComboBox, QAbstractSpinBox) for item in inputs.findChildren(cls)
              if item.isVisibleTo(inputs) and not isinstance(item.parentWidget(), (QAbstractSpinBox, QComboBox))]
    labels = [item for item in inputs.findChildren(QLabel) if item.isVisibleTo(inputs) and item.text()]
    buttons = [item for item in inputs.findChildren(QAbstractButton)
               if item.isVisibleTo(inputs) and item.text()]
    visible = sum(viewport.rect().contains(item.mapTo(viewport, QPoint(0, 0))) and
                  viewport.rect().contains(item.mapTo(viewport, QPoint(item.width()-1, item.height()-1)))
                  for item in fields)
    horizontal_overflow = [item.accessibleName() or item.objectName() or type(item).__name__
                           for item in fields if item.mapTo(viewport, QPoint(0, 0)).x() < -1 or
                           item.mapTo(viewport, QPoint(item.width()-1, 0)).x() > viewport.width()+1]
    constrained = [item.text()[:120] for item in labels
                   if item.width() > 0 and item.height() > 0 and (
                       item.wordWrap() and item.heightForWidth(item.width()) > item.height()+3 or
                       not item.wordWrap() and item.fontMetrics().horizontalAdvance(item.text()) > item.width()+3)]
    return dict(layout='tabs' if space.compact else 'split', input_width=inputs.width(),
                result_width=space.results.width(), viewport=[viewport.width(), viewport.height()],
                horizontal_scroll=scroll.horizontalScrollBar().maximum(), vertical_scroll=scroll.verticalScrollBar().maximum(),
                fields=len(fields), fields_in_view=visible,
                median_field_height=median(item.height() for item in fields) if fields else None,
                median_button_height=median(item.height() for item in buttons) if buttons else None,
                horizontally_overflowing_fields=horizontal_overflow,
                constrained_label_candidates=constrained)


def capture(widget, path):
    if not widget.grab().save(str(path)):
        raise OSError(f'No se pudo guardar {path}')


LABS = {
    "numerical": ("numerical_interpolation", 0),
    "statistics": ("statistical_experiment", "campaign"),
    "fixed": ("sampling", 5),
    "communications": ("communications", "link"),
    "channels": ("communications", "multipath"),
    "rf": ("rf", "line"),
    "sdr": ("sdr_capture", 0),
    "fourier": ("basic", "dft"),
    "filters": ("course_tools", "fir"),
    "random": ("random", "generate"),
}


def capture_labs(window, app, screenshots, directory):
    """Run finite examples with local data and a disposable campaign directory."""
    from contextlib import chdir
    from PySide6.QtCore import QDeadlineTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel, QTextEdit
    from desktop_measurement import measure_calculation
    from signallab_pc.workspaces import ROUTES

    screenshots = screenshots.resolve()
    reports = {}
    for lab, key in LABS.items():
        route = ROUTES[key]
        window.open_tool(route)
        app.processEvents()
        page = window.pages[route]
        if lab == 'numerical':
            page.panel.data.setText('0,0;1,2;3,1')
        if lab == 'statistics':
            page.panel.seed.setText('2026')
            page.panel.directory.setText('MonteCarlo')
        if lab == 'sdr':
            panel = page.panel
            if (panel.source_mode.currentData() != 'virtual' or
                    panel.capture_mode.currentData() != 'samples' or panel.samples.text() != '65536'):
                raise RuntimeError('Se requiere ruido I/Q virtual con una captura finita de 65536 muestras.')
        with chdir(directory):
            measure_calculation(window)
            deadline = QDeadlineTimer(15000)
            while lab == 'sdr' and panel._job is not None and not deadline.hasExpired():
                QTest.qWait(20)
            if (lab == 'sdr' and panel._job is not None) or window._workers:
                raise RuntimeError(f'{lab}: cálculo aún activo.')
        app.processEvents()
        if any(w.isVisible() and w.text() == 'Revisá los datos' for w in page.findChildren(QLabel)):
            raise RuntimeError(f'{lab}: revisá las entradas de la práctica.')
        reports[lab] = [w.toPlainText().replace(str(Path(directory).resolve()), '<perfil>')
                        for w in page.findChildren(QTextEdit) if w.isVisible() and w.toPlainText().strip()]
        if not reports[lab]:
            raise RuntimeError(f'{lab}: no se encontró un informe visible.')
        # The statistics report contains the local campaign path. Publish only its plot.
        if lab != 'statistics':
            capture(window, screenshots/f'lab-{lab}.png')
        if lab in ('statistics', 'communications', 'fourier', 'filters', 'random'):
            graph = page.workspace.results.graph_launcher
            entry = graph.available()[0]
            measure_calculation(window, lambda: graph.open_entry(entry))
            app.processEvents()
            figure = entry[0]()._signallab_window
            capture(figure, screenshots/f'lab-{lab}-figure.png')
            figure.hide()
            app.processEvents()
    return reports


def run(theme, width, height, screenshots, *, labs=False):
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    from signallab_pc.workbench import WorkbenchWindow
    from signallab_pc.tool_catalog import DETAILS_BY_KEY
    from signallab_pc.workspaces import ROUTES
    from signallab_pc.workflow_desktop import open_workflow_builder
    from signallab_pc.model import Signal
    from desktop_measurement import close_profile, measure_calculation
    from visual_measurement_environment import visual_environment

    app = QApplication([])
    with TemporaryDirectory(prefix='sl-visual-') as directory:
        settings = QSettings(str(Path(directory)/'settings.ini'), QSettings.Format.IniFormat)
        settings.setValue('appearance/theme', theme)
        with (visual_environment(app, width, height),
              patch('signallab_pc.workbench.desktop_settings', return_value=settings),
              patch('signallab_pc.desktop_settings.desktop_settings', return_value=settings),
              patch('signallab_pc.update_ui.installed', return_value=None),
              patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Discard),
              patch.object(QMessageBox, 'warning') as warnings,
              patch('signallab_pc.runtime_diagnostics.report_error') as errors):
            window = WorkbenchWindow(recovery_directory=Path(directory))
            window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            window.resize(width, height)
            window.show()
            app.processEvents()
            if (window.width(), window.height()) != (width, height):
                raise RuntimeError(f'Geometría efectiva {window.size()} distinta de {width} x {height}.')
            capture(window, screenshots/'home.png')
            if labs:
                reports = capture_labs(window, app, screenshots, directory)
                if warnings.called or errors.called:
                    raise RuntimeError(f'Diagnósticos inesperados: {warnings.call_args_list}, {errors.call_args_list}')
                close_profile(window)
                app.processEvents()
                return dict(theme=theme, viewport=[width,height], backend=app.platformName(),
                            routes=list(LABS.values()), reports=reports,
                            screenshots=sorted(path.name for path in screenshots.glob('*.png')))
            rows = []
            for key, detail in DETAILS_BY_KEY.items():
                route = ROUTES[key]
                start = perf_counter()
                window.open_tool(route)
                app.processEvents()
                page = window.pages[route]
                space = getattr(page, 'workspace', None)
                row = {'route': list(key), 'area': detail['area'], 'open_ms': round((perf_counter()-start)*1000,2)}
                if space is not None:
                    space.show_inputs()
                    app.processEvents()
                    row.update(form_geometry(space))
                rows.append(row)
                if key in REPRESENTATIVE:
                    capture(window, screenshots/f'{key[0]}-{key[1]}.png')
            route = ROUTES['basic', 'generate']
            window.open_tool(route)
            page = window.pages[route]
            page.first.expression.setText('cos(pi*n/4)')
            page.first.count.setText('64')
            measure_calculation(window)
            app.processEvents()
            capture(window, screenshots/'calculated-report.png')
            graph = page.workspace.results.graph_launcher
            entry = next(entry for entry in graph.available() if entry[0]() is page.basic_result.canvas)
            measure_calculation(window, lambda: graph.open_entry(entry))
            app.processEvents()
            figure = page.basic_result.canvas._signallab_window
            capture(figure, screenshots/'figure.png')
            figure.hide()
            window.open_cas()
            app.processEvents()
            capture(window, screenshots/'cas.png')
            window.ensure_cas().input.setPlainText('solve(x^2-2,x)')
            measure_calculation(window)
            app.processEvents()
            capture(window, screenshots/'cas-result.png')
            window.publish(Signal([1, 2, 1], -1, name='Registro de referencia'), operation='Auditoría visual')
            window.show_menu('Proyecto')
            app.processEvents()
            capture(window, screenshots/'project.png')
            window.show_menu('Biblioteca')
            app.processEvents()
            capture(window, screenshots/'library.png')
            editor = open_workflow_builder(window)
            editor.open_live_filter_example()
            app.processEvents()
            editor.canvas.fit_scene()
            capture(editor, screenshots/'workflow.png')
            editor.discard()
            app.processEvents()
            if warnings.called or errors.called:
                raise RuntimeError(f'Diagnósticos inesperados: {warnings.call_args_list}, {errors.call_args_list}')
            close_profile(window)
            app.processEvents()
    return dict(theme=theme, viewport=[width,height], backend=app.platformName(), routes=rows,
                screenshots=sorted(path.name for path in screenshots.glob('*.png')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--theme', choices=('navy','light'), required=True)
    parser.add_argument('--width', type=int, default=1280)
    parser.add_argument('--height', type=int, default=850)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--labs', action='store_true', help='Capturar prácticas de laboratorio con datos sintéticos.')
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
    os.environ.setdefault('OMP_NUM_THREADS', '1')
    from audit_workbench_ux import source_identity
    before = source_identity()
    args.output.mkdir(parents=True, exist_ok=True)
    report = run(args.theme, args.width, args.height, args.output, labs=args.labs)
    if source_identity() != before:
        raise RuntimeError('Cambió el código durante la auditoría visual.')
    report['source'] = before
    (args.output/'geometry.json').write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n', encoding='utf8')
    print(f"{args.theme}: {len(report['routes'])} rutas, {len(report['screenshots'])} capturas", flush=True)


if __name__ == '__main__':
    main()
