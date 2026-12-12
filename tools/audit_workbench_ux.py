"""Inventory public routes and exercise their form choices with an isolated desktop profile."""

import argparse
from contextlib import nullcontext
from collections import Counter
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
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


def labels(form, page, context):
    from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QHeaderView, QLineEdit, QPlainTextEdit, QSpinBox, QWidget
    from signallab_pc.guide_context import field_in_focus
    from signallab_pc.numeric_input import field_name

    editors = (QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QCheckBox, QAbstractItemView)
    operation = context.operation if context is not None else None
    fields = []
    for item in form.findChildren(QWidget):
        if not isinstance(item, editors) or isinstance(item,QHeaderView) or not item.isVisibleTo(form):
            continue
        if isinstance(item, (QLineEdit, QAbstractItemView)) and isinstance(item.parentWidget(), (QSpinBox, QDoubleSpinBox, QComboBox)):
            continue
        name = field_name(item)
        if isinstance(item, QCheckBox) and item.text():
            name = item.text()
        default = None
        if isinstance(item, QComboBox):
            default = item.currentText()
        elif isinstance(item, (QDoubleSpinBox, QSpinBox)):
            default = item.value()
        elif isinstance(item, QCheckBox):
            default = item.isChecked()
        elif isinstance(item, QLineEdit):
            default = item.text()
        elif isinstance(item, QPlainTextEdit):
            default = item.toPlainText()
        fields.append({'name': name, 'widget': type(item).__name__, 'help': item.toolTip(),
                       'enabled': item.isEnabled(), 'default': default,
                       'focused_help': field_in_focus(page, item, operation),
                       'focused_operation': operation.key if operation is not None else None})
    return fields


def selectors(page):
    from PySide6.QtWidgets import QComboBox
    from signallab_pc.operation_guides import panel_fields

    by_id = {}
    for name, item in panel_fields(page).items():
        if isinstance(item, QComboBox) and item.count() > 1:
            by_id.setdefault(id(item), (name, item))
    return sorted(by_id.values(), key=lambda row: row[0])


def expanded_options(form, page, context, application):
    """Observe advanced editors wherever the current operation enables them."""
    from signallab_pc.field_section import FieldSection
    from signallab_pc.form_options import AdvancedOptions

    panel = getattr(page, 'panel', page)
    buttons = [option.button for option in vars(panel).values() if isinstance(option, AdvancedOptions)]
    buttons.extend(section.toggle for section in form.findChildren(FieldSection))
    collapsed = list(dict.fromkeys(button for button in buttons if button.isVisibleTo(form) and not button.isChecked()))
    if not collapsed:
        return []
    before = labels(form, page, context)
    try:
        for button in collapsed:
            button.setChecked(True)
        application.processEvents()
        return [field for field in labels(form, page, context) if field not in before]
    finally:
        for button in reversed(collapsed):
            button.setChecked(False)


def input_alternatives(form, page, route, application):
    """Observe source buttons and the fields enabled by the piecewise editor."""
    from signallab_pc.expression_editor import ExpressionEditor
    from signallab_pc.guide_context import configured_guide
    from signallab_pc.toolbox import LocalInput

    def observe(scope, selector, option, index):
        application.processEvents()
        context = configured_guide(route, page)
        return {'selector': selector, 'option': option, 'index': index,
                'fields': labels(scope, page, context), 'context': context.label if context else None}

    def piecewise(editor, caption):
        button = editor.method_buttons.buttons[1]
        if not button.isVisibleTo(form) or not button.isEnabled() or editor.mode.currentIndex() == 1:
            return
        initial = editor.text()
        try:
            editor.mode.setCurrentIndex(1)
            yield observe(editor, caption, button.text(), 1)
        finally:
            editor.setText(initial)
            editor.mode.setCurrentIndex(0)

    source_expressions = set()
    for source in form.findChildren(LocalInput):
        source_expressions.add(source.expression)
        selector = source.entry_modes
        if not selector.isVisibleTo(form) or not selector.isEnabled():
            continue
        initial = selector.view
        try:
            for index, button in enumerate(selector.buttons):
                if not button.isVisibleTo(form) or not button.isEnabled():
                    continue
                selector.select(index)
                if index != initial:
                    yield observe(source, source.title(), button.text(), index)
                if index == 0:
                    yield from piecewise(source.expression, source.title())
        finally:
            selector.select(initial)
    for editor in form.findChildren(ExpressionEditor):
        if editor not in source_expressions and editor.isVisibleTo(form) and editor.isEnabled():
            yield from piecewise(editor, editor.accessibleName() or 'Editor de expresión')


def operation_rows(tools):
    """List actionable configurations and keep observation distinct from qualification."""
    for tool in tools:
        base={'route':tool['route'],'area':tool['area'],'title':tool['title'],'variant':tool['variant']}
        initial={**base,'configuration':'initial','form':'observed',
                 'fields':tool['default_fields'],
                 'first_open_ms':round(1000*tool['open_seconds'],2),'review':'pending'}
        if 'expanded_fields' in tool:
            initial['expanded_fields']=[field for field in tool['expanded_fields'] if field not in tool['default_fields']]
        yield initial
        for guide in tool['guides']:
            yield {**base,'configuration':'guide','operation':guide['id'],'label':guide['title'],
                   'when':guide['conditions'],'form':'observed' if guide['active'] else 'unconfirmed',
                   'fields':[field['name'] for field in guide.get('fields',())],
                   'expanded_fields':[field['name'] for field in guide.get('expanded_fields',())],
                   'review':'pending'}
            for choice in guide.get('input_choices', ()):
                yield {**base, 'configuration':'guide-input', 'operation':guide['id'],
                       'selector':choice['selector'], 'option':choice['option'],
                       'fields':[field['name'] for field in choice['fields']], 'review':'pending'}
        for choice in tool['choices']:
            yield {**base,'configuration':'selector','selector':choice['selector'],'option':choice['option'],
                   'option_index':choice['index'],
                   'form':'observed','fields':[field['name'] for field in choice['fields']],
                   'review':'pending'}
        for choice in tool.get('input_choices', ()):
            yield {**base, 'configuration':'input', 'selector':choice['selector'], 'option':choice['option'],
                   'fields':[field['name'] for field in choice['fields']], 'review':'pending'}


def write_operation_inventory(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    rows=list(operation_rows(data['tools']))
    counts=Counter((row['configuration'] for row in rows))
    index={key:data[key] for key in ('source','platform','python','graphics','window')}
    index.update(counts=dict(counts),scope='Public calculation routes, declared guides and individually observed choices',
                 qualification='Form observations only; see OPERATION_VERIFICATION.md for calculations and reuse')
    header=json.dumps(index,ensure_ascii=False,indent=2)
    body=',\n'.join('    '+json.dumps(row,ensure_ascii=False) for row in rows)
    path.write_text(header[:-2]+',\n  "operations": [\n'+body+'\n  ]\n}\n',encoding='utf-8',newline='\n')


def review(window, application, screenshots):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QTabWidget
    from signallab_pc.choice_buttons import ChoiceButtons
    from signallab_pc.guide_context import configured_guide
    from signallab_pc.library_catalog import sections
    from signallab_pc.library_fields import field_rows
    from signallab_pc.operation_guides import field_option, panel_fields
    from signallab_pc.tool_catalog import AREAS, ENTRIES, DETAILS_BY_KEY
    from signallab_pc.tool_flows import TOOL_FLOWS
    from signallab_pc.workspaces import ROUTES

    articles = {section['route'][1:3]: section for section in sections()
                if section['content_kind'] == 'tool' and section.get('route') is not None}
    if set(TOOL_FLOWS) != set(DETAILS_BY_KEY):
        raise ValueError('Cada ruta del catálogo requiere un recorrido propio.')
    keys=[key for entry in ENTRIES for key,_ in entry['variants']]
    if set(keys)!=set(DETAILS_BY_KEY) or len(keys)!=len(set(keys)):
        raise ValueError('Las variantes de las herramientas deben incluir cada ruta del catálogo una vez.')
    counts = Counter()
    tools = []
    navigation = {}
    views = {('rf', 'network'): 'define', ('rf', 'line'): 'line', ('rf', 'link'): 'noise',
             ('communications', 'link'): None, ('communications', 'fading'): None,
             ('estimation', 'adaptive'): None}
    for area, *_ in AREAS:
        started = perf_counter()
        window.show_area(area)
        application.processEvents()
        navigation[area] = perf_counter() - started
        for entry in (entry for entry in ENTRIES if entry['area'] == area):
            for key, variant in entry['variants']:
                route = ROUTES[key]
                started = perf_counter()
                window.open_tool(route)
                application.processEvents()
                opened = perf_counter() - started
                page = window.pages[route]
                panel = getattr(page, 'panel', page)
                workspace = getattr(page, 'workspace', None)
                if workspace is not None:
                    workspace.show_inputs()
                form = workspace.inputs if workspace is not None else panel
                result = workspace.results if workspace is not None else getattr(panel, 'result', panel)
                article = articles[key]
                initial_context = configured_guide(route, page)
                record = {'area': area, 'route': list(key), 'title': entry['title'], 'variant': list(variant),
                          'summary': entry['summary'], 'open_seconds': opened, 'default_fields': labels(form, page, initial_context),
                          'article_sections': [title for title, _ in article['blocks']],
                          'field_help': list(field_rows(route)), 'examples': article.get('examples', []),
                          'result_tabs': sorted({tab.tabText(i) for tab in result.findChildren(QTabWidget)
                                                 for i in range(tab.count())}), 'choices': [], 'guides': []}
                counts['routes'] += 1
                if workspace is not None:
                    record['horizontal_scroll_pixels'] = workspace.inputs.content.horizontalScrollBar().maximum()
                if initial_context is not None:
                    counts['default_contexts'] += 1
                for name, selector in selectors(page):
                    proxy = selector.parentWidget()
                    presented = proxy if isinstance(proxy, ChoiceButtons) else selector
                    if not form.isAncestorOf(presented) or not presented.isVisibleTo(form) or not presented.isEnabled():
                        continue
                    default = selector.currentIndex()
                    model = selector.model()
                    names = [(i, selector.itemText(i)) for i in range(selector.count())
                             if model.flags(model.index(i, selector.modelColumn(), selector.rootModelIndex()))
                             & Qt.ItemFlag.ItemIsSelectable]
                    for index, title in names:
                        selector.setCurrentIndex(index)
                        application.processEvents()
                        context = configured_guide(route, page)
                        record['choices'].append({'selector': name, 'option': title, 'index': index, 'fields': labels(form, page, context),
                                                  'context': context.label if context is not None else None})
                        counts['choices'] += 1
                    selector.setCurrentIndex(default)
                fields = panel_fields(page)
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
                        context = configured_guide(route, page)
                        live = not unavailable and context is not None and context.operation is guide
                        input_choices = list(input_alternatives(guide_form, page, route, application)) if live else []
                        record['guides'].append({'id': guide.key, 'title': guide.title, 'conditions': guide.when,
                                                 'chapters': [title for title, _ in guide.blocks],
                                                 'unavailable_options': unavailable,
                                                 'active': live, 'fields': labels(guide_form, page, context),
                                                 'input_choices': input_choices,
                                                 'expanded_fields': expanded_options(guide_form, page, context, application) if live else []})
                        counts['operation_guides'] += 1
                        counts['guide_input_choices'] += len(input_choices)
                        if not live:
                            counts['unreachable_guides'] += 1
                    finally:
                        for restore, previous in reversed(changes):
                            restore(previous)
                        if restore_tab is not None:
                            panel.result_tabs.setCurrentIndex(restore_tab)
                extra = expanded_options(form, page, configured_guide(route, page), application)
                if extra:
                    record['expanded_fields'] = extra
                record['input_choices'] = list(input_alternatives(form, page, route, application))
                counts['input_choices'] += len(record['input_choices'])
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
    return {'areas': len(AREAS), 'counts': dict(counts), 'tools': tools, 'cas_opened': True,
            'area_navigation_seconds': navigation}


def main():
    started = perf_counter()
    cpu_start = process_time()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--screenshots', type=Path)
    parser.add_argument('--operations', type=Path, help='Save a compact matrix of routes, guides and observed alternatives')
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    from check_resource_limits import peak_rss
    from desktop_measurement import close_profile
    from visual_measurement_environment import visual_environment
    from signallab_pc.workbench import WorkbenchWindow

    app = QApplication([])
    before = source_identity()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='signallab-ux-') as directory:
        settings = QSettings(str(Path(directory) / 'settings.ini'), QSettings.Format.IniFormat)
        environment=visual_environment(app,1280,850) if os.environ.get('SIGNALLAB_VISUAL_PROFILE')=='1' else nullcontext()
        with (environment, patch('signallab_pc.workbench.desktop_settings', return_value=settings),
              patch('signallab_pc.update_ui.installed', return_value=None),
              patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Discard)):
            window = WorkbenchWindow(recovery_directory=Path(directory))
            window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            window.resize(1280, 850)
            window.show()
            app.processEvents()
            actual_window=[window.width(),window.height()]
            if os.environ.get('SIGNALLAB_VISUAL_PROFILE')=='1' and actual_window != [1280,850]:
                raise RuntimeError(f'Geometría del perfil inesperada: {actual_window}')
            startup_seconds = perf_counter() - started
            data = review(window, app, args.screenshots)
            close_profile(window)
            app.processEvents()
    after = source_identity()
    if before != after:
        raise RuntimeError('Cambió el árbol de código durante la auditoría.')
    data.update(source=before, graphics=app.platformName(), platform=platform.platform(),
                python=sys.version.split()[0], window=actual_window, startup_seconds=startup_seconds,
                peak_rss_bytes=peak_rss(), process_cpu_seconds=process_time()-cpu_start)
    args.output.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
    if args.operations:
        write_operation_inventory(args.operations,data)
    print(json.dumps(data['counts']), flush=True)


if __name__ == '__main__':
    main()
