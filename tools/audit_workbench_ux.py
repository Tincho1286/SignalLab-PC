"""Inventory public routes and exercise their form choices with an isolated desktop profile."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def source_identity():
    from hashlib import sha256
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    patch_bytes = subprocess.check_output(['git', 'diff', '--binary', 'HEAD'], cwd=ROOT)
    untracked = subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', '-z'], cwd=ROOT)
    additions = {name: sha256((ROOT / name).read_bytes()).hexdigest()
                 for name in untracked.decode('utf-8').split('\0') if name and name.startswith(('signallab_pc/', 'tests/'))}
    return {'commit': revision, 'patch_sha256': sha256(patch_bytes).hexdigest(), 'untracked_source': additions}


def labels(form):
    from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit, QSpinBox, QWidget
    from signallab_pc.numeric_input import field_name

    editors = (QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QCheckBox, QAbstractItemView)
    fields = []
    for item in form.findChildren(QWidget):
        if not isinstance(item, editors) or not item.isVisibleTo(form):
            continue
        if isinstance(item, (QLineEdit, QAbstractItemView)) and isinstance(item.parentWidget(), (QSpinBox, QDoubleSpinBox, QComboBox)):
            continue
        name = field_name(item)
        if isinstance(item, QCheckBox) and item.text():
            name = item.text()
        fields.append({'name': name, 'widget': type(item).__name__, 'help': item.toolTip(), 'enabled': item.isEnabled()})
    return fields


def selectors(panel):
    from PySide6.QtWidgets import QComboBox

    by_id = {}
    candidates = list(vars(panel).items())
    for attribute in ('fields', 'editors'):
        mapping = getattr(panel, attribute, None)
        if isinstance(mapping, dict):
            candidates.extend(mapping.items())
    for name, item in candidates:
        if isinstance(item, QComboBox) and item.count() > 1:
            by_id.setdefault(id(item), (name, item))
    return sorted(by_id.values(), key=lambda row: row[0])


def verify_steps(workspace):
    """Open every available section and confirm it reveals the actual form control."""
    flow = workspace.input_flow
    from PySide6.QtWidgets import QTabWidget

    tabs = [(tabs, tabs.currentIndex()) for tabs in workspace.inputs.findChildren(QTabWidget)]
    scroll = workspace.inputs.content.verticalScrollBar()
    offset = scroll.value()
    steps = []
    for button, paths, _ in flow.steps:
        unresolved = [path for path in paths if flow.resolve(path) is None]
        available = flow.target(paths)[0] is not None
        field = flow.open_section(paths) if available else None
        steps.append({'label': button.text(), 'controls': paths, 'unresolved': unresolved,
                      'available': available, 'revealed': field is not None and field.isVisibleTo(workspace.inputs)})
    for widget, index in reversed(tabs):
        widget.setCurrentIndex(index)
    scroll.setValue(offset)
    return steps


def review(window, application, screenshots):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QTabWidget
    from signallab_pc.form_options import AdvancedOptions
    from signallab_pc.guide_context import configured_guide
    from signallab_pc.library_catalog import sections
    from signallab_pc.library_fields import field_rows
    from signallab_pc.operation_guides import field_option, panel_fields
    from signallab_pc.tool_catalog import AREAS, ENTRIES, DETAILS_BY_KEY
    from signallab_pc.tool_flows import TOOL_FLOWS
    from signallab_pc.workspaces import ROUTES

    articles = {section['route'][1:3]: section for section in sections() if section['content_kind'] == 'tool'}
    if set(TOOL_FLOWS) != set(DETAILS_BY_KEY):
        raise ValueError('Cada ruta del catálogo requiere un recorrido propio.')
    counts = Counter()
    tools = []
    views = {('rf', 'network'): 'define', ('rf', 'line'): 'line', ('rf', 'link'): 'noise',
             ('communications', 'link'): None, ('communications', 'fading'): None,
             ('estimation', 'adaptive'): None}
    for area, *_ in AREAS:
        window.show_area(area)
        application.processEvents()
        for entry in (entry for entry in ENTRIES if entry['area'] == area):
            for key, variant in entry['variants']:
                route = ROUTES[key]
                window.open_tool(route)
                application.processEvents()
                page = window.pages[route]
                panel = getattr(page, 'panel', page)
                workspace = getattr(page, 'workspace', None)
                if workspace is not None:
                    workspace.show_inputs()
                form = workspace.inputs if workspace is not None else panel
                result = workspace.results if workspace is not None else getattr(panel, 'result', panel)
                article = articles[key]
                record = {'area': area, 'route': list(key), 'title': entry['title'], 'variant': list(variant),
                          'summary': entry['summary'], 'default_fields': labels(form),
                          'article_sections': [title for title, _ in article['blocks']],
                          'field_help': list(field_rows(route)), 'examples': article.get('examples', []),
                          'result_tabs': sorted({tab.tabText(i) for tab in result.findChildren(QTabWidget)
                                                 for i in range(tab.count())}), 'choices': [], 'guides': []}
                counts['routes'] += 1
                record['input_steps'] = verify_steps(workspace)
                for step in record['input_steps']:
                    counts['input_steps'] += 1
                    if step['revealed']:
                        counts['revealed_steps'] += 1
                    if step['unresolved'] or step['available'] != step['revealed']:
                        counts['invalid_steps'] += 1
                if not any(step['revealed'] for step in record['input_steps']):
                    counts['routes_without_steps'] += 1
                if configured_guide(route, panel) is not None:
                    counts['default_contexts'] += 1
                for name, selector in selectors(panel):
                    if not form.isAncestorOf(selector) or not selector.isVisibleTo(form) or not selector.isEnabled():
                        continue
                    default = selector.currentIndex()
                    model = selector.model()
                    names = [(i, selector.itemText(i)) for i in range(selector.count())
                             if model.flags(model.index(i, selector.modelColumn(), selector.rootModelIndex()))
                             & Qt.ItemFlag.ItemIsSelectable]
                    for index, title in names:
                        selector.setCurrentIndex(index)
                        application.processEvents()
                        context = configured_guide(route, panel)
                        record['choices'].append({'selector': name, 'option': title, 'fields': labels(form),
                                                  'context': context.label if context is not None else None})
                        counts['choices'] += 1
                    selector.setCurrentIndex(default)
                fields = panel_fields(panel)
                study = getattr(panel, 'loop_study', None)
                if study is not None:
                    from signallab_pc.filters import Transfer
                    panel.inspect_system_roots(Transfer([1], [1, 1], domain='analog'))
                for guide in article.get('operations', ()):
                    changes = []
                    guide_fields = fields
                    guide_form = form
                    restore_tab = None
                    if study is not None and any(name not in fields for name in guide.when):
                        restore_tab = panel.result_tabs.currentIndex()
                        panel.result_tabs.setCurrentWidget(study)
                        guide_fields = panel_fields(study)
                        guide_form = study
                    missing = [name for name in guide.when if name not in guide_fields]
                    if missing:
                        record['guides'].append({'id': guide.key, 'title': guide.title, 'conditions': guide.when,
                                                 'active': False, 'missing_fields': missing})
                        counts['operation_guides'] += 1
                        counts['unreachable_guides'] += 1
                        if restore_tab is not None:
                            panel.result_tabs.setCurrentIndex(restore_tab)
                        continue
                    try:
                        unavailable = []
                        for name, value in guide.when.items():
                            widget = guide_fields[name]
                            if field_option(widget) == value:
                                continue
                            if isinstance(widget, QComboBox):
                                changes.append((widget.setCurrentIndex, widget.currentIndex()))
                                choice = widget.findData(value)
                                if choice != -1:
                                    widget.setCurrentIndex(choice)
                                elif type(value) is int and 0 <= value < widget.count():
                                    widget.setCurrentIndex(value)
                                else:
                                    unavailable.append(name)
                            elif isinstance(widget, QAbstractButton):
                                changes.append((widget.setChecked, widget.isChecked()))
                                widget.setChecked(value)
                        context = configured_guide(route, panel)
                        live = not unavailable and context is not None and context.operation is guide
                        record['guides'].append({'id': guide.key, 'title': guide.title, 'conditions': guide.when,
                                                 'chapters': [title for title, _ in guide.blocks],
                                                 'unavailable_options': unavailable,
                                                 'active': live, 'fields': labels(guide_form)})
                        counts['operation_guides'] += 1
                        if not live:
                            counts['unreachable_guides'] += 1
                    finally:
                        for restore, previous in reversed(changes):
                            restore(previous)
                        if restore_tab is not None:
                            panel.result_tabs.setCurrentIndex(restore_tab)
                advanced = next((obj for obj in vars(panel).values() if isinstance(obj, AdvancedOptions)), None)
                if advanced is not None and advanced.button.isVisibleTo(form):
                    advanced.button.setChecked(True)
                    application.processEvents()
                    record['expanded_fields'] = labels(form)
                    advanced.button.setChecked(False)
                if screenshots and key in views:
                    mode = views[key]
                    if mode is not None:
                        panel.mode.setCurrentIndex(panel.mode.findData(mode))
                    if workspace is not None:
                        workspace.show_inputs()
                    application.processEvents()
                    filename = screenshots / f'{key[0]}-{key[1]}.png'
                    if not window.grab().save(str(filename)):
                        raise OSError(f'No se pudo guardar {filename.name}.')
                    counts['screenshots'] += 1
                tools.append(record)
    window.open_cas()
    application.processEvents()
    if not window.ensure_cas().input.isVisible():
        raise RuntimeError('No se pudo abrir la hoja CAS en el recorrido de auditoría.')
    return {'areas': len(AREAS), 'counts': dict(counts), 'tools': tools, 'cas_opened': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    from signallab_pc.workbench import WorkbenchWindow

    app = QApplication([])
    before = source_identity()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='signallab-ux-') as directory:
        settings = QSettings(str(Path(directory) / 'settings.ini'), QSettings.Format.IniFormat)
        with (patch('signallab_pc.workbench.desktop_settings', return_value=settings),
              patch('signallab_pc.update_ui.installed', return_value=None),
              patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Discard)):
            window = WorkbenchWindow(recovery_directory=Path(directory))
            window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            window.resize(1280, 850)
            window.show()
            app.processEvents()
            data = review(window, app, args.screenshots)
            window.close()
            app.processEvents()
    after = source_identity()
    if before != after:
        raise RuntimeError('Cambió el árbol de código durante la auditoría.')
    data.update(source=before, graphics=app.platformName())
    args.output.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(data['counts']), flush=True)
    if data['counts'].get('invalid_steps') or data['counts'].get('routes_without_steps'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
