"""Execute public desktop routes with a fresh local project and record their outcomes."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import platform
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from audit_workbench_ux import ROOT, source_identity
from desktop_measurement import close_profile, measure_calculation


def records(project):
    from signallab_pc.model import Signal
    from signallab_pc.filters import Transfer
    from signallab_pc.state_space import StateModel

    headers=project.headers()
    identifiers={header['id'] for header in headers}
    rows=[]
    for header in headers:
        value=project.get(header['id'])
        row={name:header[name] for name in ('kind','title','operation')}
        row['parents']=len(header['parents'])
        if not set(header['parents'])<=identifiers:
            raise ValueError('La operación guardó referencias de origen inexistentes.')
        if isinstance(value,Signal):
            row.update(samples=int(value.values.size),origin=value.origin,step=value.step,
                       domain=value.domain,units=value.units,
                       sample_rate=value.metadata.get('sample_rate_hz'))
        elif isinstance(value,Transfer):
            row.update(domain=value.domain,numerator=len(value.b),denominator=len(value.a))
        elif isinstance(value,StateModel):
            row.update(states=value.A.shape[0],inputs=value.B.shape[1],outputs=value.C.shape[0])
        rows.append(row)
    return rows


def select_guide(page, route, guide):
    """Select the authored configuration using the real controls and context.

    A result-only operation cannot be qualified by clicking the input action;
    callers record it separately until a suitable result has been prepared.
    """
    from PySide6.QtWidgets import QAbstractButton,QComboBox
    from signallab_pc.guide_context import configured_guide
    from signallab_pc.operation_guides import field_option,panel_fields
    fields=panel_fields(page)
    for name,value in guide.when.items():
        control=fields.get(name)
        if field_option(control)==value and control is not None:continue
        if isinstance(control,QComboBox):
            index=next((i for i in range(control.count()) if (control.itemData(i) if control.itemData(i) is not None else i)==value),-1)
            if index>=0:control.setCurrentIndex(index)
        elif isinstance(control,QAbstractButton) and type(value) is bool:control.setChecked(value)
    context=configured_guide(route,page)
    unresolved={name:value for name,value in guide.when.items() if name not in fields or field_option(fields[name])!=value}
    if unresolved or context is None or context.operation is not guide:
        return {'unresolved':unresolved,'active_guide':context.operation.key if context is not None and context.operation is not None else None}
    return None


def audit_case(app, route, example=None, *, guide=None,open_figure=False,isolated_destinations=False):
    from PySide6.QtCore import QSettings, QCoreApplication, QEvent
    from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox
    from signallab_pc.workbench import WorkbenchWindow
    from signallab_pc.library_actions import fill_example

    alerts=[]

    def warning(_parent,title,message,*_args,**_options):
        alerts.append({'kind':'warning','title':title,'message':str(message)})
        return QMessageBox.StandardButton.Ok

    def internal(_parent,title,error,**_options):
        alerts.append({'kind':'internal','title':str(title),'message':str(error),'details':str(_options.get('details',''))})

    def file_dialog(*_args,**_kwargs):
        raise ValueError('La operación requiere elegir un archivo o una carpeta.')

    result={'route':list(route[1:3]),'case':example['id'] if example else guide.key if guide is not None else 'defaults'}
    if guide is not None:result['conditions']=guide.when
    with TemporaryDirectory(prefix='sl-operation-audit-') as directory:
        settings=QSettings(str(Path(directory)/'settings.ini'),QSettings.Format.IniFormat)
        with (patch('signallab_pc.workbench.desktop_settings',return_value=settings),
              patch('signallab_pc.desktop_settings.desktop_settings',return_value=settings),
              patch('signallab_pc.update_ui.installed',return_value=None),
              patch.object(QMessageBox,'warning',side_effect=warning),
              patch.object(QMessageBox,'critical',side_effect=warning),
              patch.object(QMessageBox,'information',side_effect=warning),
              patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Cancel),
              patch.object(QDialog,'exec',return_value=QDialog.DialogCode.Rejected),
              patch.object(QFileDialog,'getOpenFileName',side_effect=file_dialog),
              patch.object(QFileDialog,'getSaveFileName',side_effect=file_dialog),
              patch.object(QFileDialog,'getExistingDirectory',side_effect=file_dialog),
              patch('signallab_pc.runtime_diagnostics.report_error',side_effect=internal)):
            window=WorkbenchWindow(recovery_directory=directory)
            window.resize(1280,850)
            window.show()
            app.processEvents()
            try:
                started=perf_counter()
                window.open_tool(route)
                app.processEvents()
                result['open_ms']=round((perf_counter()-started)*1000,2)
                page=window.pages[route]
                if example:
                    fill_example(page.panel,example['form'])
                    if isolated_destinations and tuple(route[1:3]) in (('statistical_experiment','campaign'),('communications','sweep')):
                        from signallab_pc.operation_guides import panel_fields
                        destination=Path(directory)/'campaign-output'
                        panel_fields(page.panel)['directory'].setText(str(destination))
                        result['destination']='isolated temporary campaign directory'
                    app.processEvents()
                if guide is not None:
                    unresolved=select_guide(page,route,guide)
                    app.processEvents()
                    if unresolved is not None:
                        result.update(outcome='guide-needs-setup',guide_selection=unresolved)
                        return result
                window._refresh_primary_action()
                if window.current_calculate is None or not window.current_calculate.isEnabled():
                    result['outcome']='requires-action'
                else:
                    started,finished,ticks=measure_calculation(window)
                    app.processEvents()
                    result['calculate_ms']=round((finished-started)*1000,2)
                    times=[started,*ticks,finished]
                    result['largest_gap_ms']=round(max(b-a for a,b in zip(times,times[1:]))*1000,2)
                    workspace=getattr(page,'workspace',None)
                    issue=getattr(workspace,'input_issue',None)
                    if issue is not None and not issue.isHidden():
                        result['input_issue']=issue.message.toolTip() or issue.message.text()
                    result['records']=records(window.project)
                    result['outcome']='internal' if any(alert['kind']=='internal' for alert in alerts) else (
                        'rejected' if alerts or result.get('input_issue') else
                        'records-delivered' if result['records'] else 'no-records')
                    if open_figure and result['outcome']=='records-delivered' and workspace is not None:
                        graph=workspace.results.action_dock.graph
                        if graph is not None and hasattr(graph,'available') and graph.isEnabled():
                            entries=graph.available()
                            if entries:
                                canvas=max(entries,key=graph.active_path_score)[0]()
                                if hasattr(canvas,'figure'):
                                    result['figure_before_open']={'axes':len(canvas.figure.axes),'window':getattr(canvas,'_signallab_window',None) is not None}
                                    started,_,_=measure_calculation(window,graph.click)
                                    app.processEvents()
                                    figure=getattr(canvas,'_signallab_window',None)
                                    if figure is None or not figure.isVisible() or not canvas.figure.axes:
                                        raise RuntimeError('La acción gráfica no abrió una figura con ejes.')
                                    canvas.draw()
                                    result['figure_open_ms']=round((perf_counter()-started)*1000,2)
                                    result['figure_axes']=len(canvas.figure.axes)
                                    figure.hide()
            except Exception as error:
                result.update(outcome='exception',error_type=type(error).__name__,error=str(error))
            finally:
                result['alerts']=alerts
                close_profile(window)
                window.deleteLater()
                QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
                app.processEvents()
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--area',action='append')
    parser.add_argument('--route',action='append',help='Restrict to a public key, e.g. basic/shift or numerical_interpolation/0')
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--examples',action='store_true',help='Run all authored example forms within the selected areas')
    modes.add_argument('--guides',action='store_true',help='Run the actual primary action after selecting each authored operation configuration')
    parser.add_argument('--guide',action='append',help='Restrict --guides to these guide identifiers')
    parser.add_argument('--repeat',type=int,default=1)
    parser.add_argument('--open-figure',action='store_true',help='Measure opening the primary result figure as a separate action')
    parser.add_argument('--isolated-destinations',action='store_true',help='Provide an explicit temporary destination for authored campaign examples')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.repeat<1:parser.error('--repeat debe ser positivo')
    if args.guide and not args.guides:parser.error('--guide requiere --guides')
    sys.path.insert(0,str(ROOT))
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
    os.environ.setdefault('OMP_NUM_THREADS','1')

    from PySide6.QtWidgets import QApplication
    from signallab_pc.tool_catalog import DETAILS_BY_KEY
    from signallab_pc.workspaces import ROUTES

    app=QApplication([])
    source=source_identity()
    keys=[key for key,detail in DETAILS_BY_KEY.items() if not args.area or detail['area'] in args.area]
    if args.route:
        keys=[key for key in keys if '/'.join(map(str,key)) in args.route]
        missing=set(args.route)-{'/'.join(map(str,key)) for key in keys}
        if missing:parser.error('Rutas desconocidas o fuera de las áreas elegidas: '+', '.join(sorted(missing)))
    # Physical instruments and captures require explicitly prepared virtual or
    # recorded sources. This path never chooses hardware or destination files.
    keys=[key for key in keys if key[0] not in ('sdr_capture','instrument_scope')]
    if args.examples:
        examples=json.loads((ROOT/'signallab_pc/assets/library/guided-examples.json').read_text(encoding='utf-8'))['examples']
        cases=[(ROUTES[tuple(example['tool'])],example,None) for example in examples
               if 'form' in example and tuple(example['tool']) in keys]
    elif args.guides:
        from signallab_pc.operation_guides import operation_guides
        cases=[(ROUTES[key],None,guide) for key in keys for guide in operation_guides().get(key,()) if not args.guide or guide.key in args.guide]
        if args.guide and (missing:=set(args.guide)-{guide.key for _,_,guide in cases}):parser.error('Guías desconocidas o fuera de las rutas elegidas: '+', '.join(sorted(missing)))
    else:
        cases=[(ROUTES[key],None,None) for key in keys]
    rows=[]
    for repetition in range(args.repeat):
        for route,example,guide in cases:
            row=audit_case(app,route,example,guide=guide,open_figure=args.open_figure,isolated_destinations=args.isolated_destinations)
            if args.repeat>1:row['repetition']=repetition+1
            rows.append(row)
            print(row['route'],row['case'],row['outcome'],row.get('calculate_ms'),flush=True)
    if source_identity()!=source:
        raise RuntimeError('Cambió el árbol de código durante la auditoría.')
    result=dict(source=source,backend=app.platformName(),platform=platform.platform(),python=platform.python_version(),
                scope='Desktop execution and publication smoke audit; individual mathematical oracles remain required.',
                counts=dict(Counter(row['outcome'] for row in rows)),cases=rows)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(result['counts'],flush=True)


if __name__=='__main__':
    main()
