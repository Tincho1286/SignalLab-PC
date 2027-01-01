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


def records(project, *, exclude=()):
    from signallab_pc.model import Signal
    from signallab_pc.filters import Transfer
    from signallab_pc.state_space import StateModel

    headers=project.headers()
    identifiers={header['id'] for header in headers}
    rows=[]
    for header in headers:
        if header['id'] in exclude:continue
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


def prepared_input(window,page,route,guide,directory):
    """Provide real reusable records or complete the essential blank inputs."""
    import numpy as np
    from signallab_pc.model import Signal
    from signallab_pc.library_actions import fill_example
    key=tuple(route[1:3]);panel=getattr(page,'panel',page)
    def attach(editor,signal):
        identifier=window.publish(signal,operation='Entrada de referencia de auditoría')
        editor.set_source(signal,identifier)
    if key in (('basic','dft'),('basic','idft')):
        page.first.entry_modes.select(1)
        page.first.samples.setText('1, 1, 1, 1')
        page.first.origin.setText('0')
    elif key==('rational_resampling',0) and guide.key in ('tasa-0','tasa-1'):
        attach(panel.source,Signal([1,0,-1,0],metadata={'sample_rate_hz':8.}))
        panel.implementation.setCurrentIndex(panel.implementation.findData('offline'))
        panel.up.setText('2');panel.down.setText('1');panel.target.setText('16')
    elif key==('fourier',4) and guide.key=='cfs-sintesis':
        page.context.source.entry_modes.select(1)
        fill_example(page.context.source,{'samples':'1/2,0,1/2','origin':'-1'})
        panel.synthesis_period.setText('1')
    elif key==('fourier',7) and guide.key=='psd-lomb':
        times=np.array([0,.11,.30,.57,.81,1.06])
        attach(page.context.source,Signal(np.cos(2*np.pi*times)))
        panel.observation_times.setText(','.join(map(str,times)))
        panel.minimum_hz.setText('.1');panel.maximum_hz.setText('3');panel.frequency_points.setText('100')
    elif key==('statistical_experiment','bootstrap') and guide.key=='evento':
        panel.low.setText('0');panel.high.setText('1')
    elif key in (('communications','fading'),('communications','impairments'),('communications','propagation')):
        attach(panel.source,Signal(np.exp(2j*np.pi*np.arange(256)/16),metadata={'sample_rate_hz':1000.}))
        if key[1]=='propagation':panel.fields['carrier_hz'].setText('433e6')
    elif key==('communications','receive') and guide.key=='estimated':
        pilot=np.array([1.,-1.,-1.,1.]);samples=np.zeros(16);samples[::4]=pilot
        attach(panel.source,Signal(samples,metadata={'sample_rate_hz':4000.}))
        attach(panel.pilot_input,Signal(pilot));panel.fields['count'].setText('4');panel.fields['sps'].setText('4')
    elif key==('rf','network') and guide.key!='definir':
        from signallab_pc.rf_network import RFNetwork
        from signallab_pc.rf_storage import store_network
        network=RFNetwork([100e6,150e6,200e6],np.repeat([[[0,.02],[.8,0]]],3,axis=0),name='Red de referencia de auditoría')
        identifier=store_network(window.project,network)
        panel._set_input(0,network.name,identifier)
        if guide.key=='cascada':panel._set_input(1,network.name,identifier)
        elif guide.key=='convertir':panel.editors['conversion_representation'].setCurrentIndex(panel.editors['conversion_representation'].findData('Z'))
        elif guide.key=='referencias':panel.editors['new_reference'].setText('75')
        elif guide.key=='interpolar':panel.editors['frequencies'].setText('125e6,175e6')
    elif key==('rf','link') and guide.key=='incertidumbre':
        panel.editors['directory'].setText(str(Path(directory)/'rf-campaign'))
    elif key==('course_tools','analog') and guide.key=='bessel':
        panel.band_edges.edits[0].setText('1');panel.band_edges.edits[1].setText('10')
        panel.fields['dp'].setText('.2');panel.fields['ds'].setText('.2')
    elif key==('transform_numeric',0) and guide.key=='transform-invert':
        fill_example(panel,{'domain':'analog','operation':'inverse','formula':'1/(s+2)',
                            'region':1,'start':'1/4','stop':'1','count':'4'})
    elif key==('frequency_filter',0):
        discrete=panel.domain.currentIndex()==0
        panel.h.expression.setText('where(abs(w)<=pi/3,1,0)' if discrete else 'where(abs(w)<=2,1,0)')
        panel.h.origin.setText('-pi' if discrete else '-8');panel.h.step.setText('pi/32' if discrete else '1/8')
        panel.h.count.setText('65' if discrete else '129')
        if panel.operation.currentIndex()==1:
            if discrete:attach(panel.xd,Signal([1,2,1],-1))
            else:
                t=np.linspace(-4,4,65);attach(panel.xc,Signal(np.exp(-t*t),-4,.125,'s','x','continuous'))
    else:return None
    return 'Referencia explícita para '+guide.key


def select_guide(page, route, guide):
    """Select the authored configuration using the real controls and context.

    A result-only operation cannot be qualified by clicking the input action;
    callers record it separately until a suitable result has been prepared.
    """
    from PySide6.QtWidgets import QAbstractButton,QComboBox
    from signallab_pc.guide_context import configured_guide
    from signallab_pc.operation_guides import field_option,panel_fields
    panel=getattr(page,'panel',page);study=getattr(panel,'loop_study',None)
    scope=study if study is not None and panel.result_tabs.currentWidget() is study else page
    fields=panel_fields(scope)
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


def apply_form(window, page, example, directory, isolated_destinations):
    from signallab_pc.library_actions import fill_example
    from signallab_pc.operation_guides import panel_fields

    form = example['form']
    fill_example(page, form)
    if tuple(example['tool']) == ('rational_resampling', 0) and form.get('stream_filter_mode') == 'project':
        from signallab_pc.filters import Transfer
        taps = [.5, .5] if form['mode'] == 0 else [1, 1]
        fir = Transfer(taps, [1], name='FIR del ejemplo')
        identifier = window.publish(fir, operation='Definir FIR para la conversión')
        with patch.object(window, 'choose_record', return_value=identifier):
            page.panel.choose_stream_filter()
    if isolated_destinations and 'directory' in form:
        panel_fields(page)['directory'].setText(str(Path(directory) / 'campaign-output'))
        return {'destination': 'isolated temporary campaign directory'}
    return {}


def audit_case(app, route, example=None, *, guide=None,open_figure=False,isolated_destinations=False,prepared_guides=False):
    from PySide6.QtCore import QSettings, QCoreApplication, QEvent
    from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox
    from signallab_pc.workbench import WorkbenchWindow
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
                panel=getattr(page,'panel',page)
                action=None
                if example:
                    result.update(apply_form(window, page, example, directory, isolated_destinations))
                    app.processEvents()
                if guide is not None:
                    if prepared_guides and tuple(route[1:3])==('system_analysis',0) and guide.when.get('mode') in ('locus','sensitivity','parameter'):
                        measure_calculation(window)
                        panel=page.panel
                        panel.result_tabs.setCurrentIndex(panel.loop_study_index)
                        app.processEvents()
                        action=panel.loop_study.calculate
                        result['fixture']='Sistema analizado y estudio de lazo abierto'
                    unresolved=select_guide(page,route,guide)
                    app.processEvents()
                    if unresolved is not None:
                        result.update(outcome='guide-needs-setup',guide_selection=unresolved)
                        return result
                    if prepared_guides and action is None:
                        key=tuple(route[1:3])
                        fixture_first=key in (('basic','dft'),('basic','idft')) or (
                            key==('rational_resampling',0) and guide.key in ('tasa-0','tasa-1'))
                        prepare=getattr(panel,'load_example',None)
                        if fixture_first:
                            result['fixture']=prepared_input(window,page,route,guide,directory)
                            app.processEvents()
                        elif callable(prepare):
                            prepare()
                            result['fixture']='Ejemplo del método seleccionado'
                            app.processEvents()
                        else:
                            from signallab_pc.library_catalog import guided_example_records
                            compatible=[item for item in guided_example_records() if tuple(item['tool'])==tuple(route[1:3])
                                        and all(item['form'].get(name,value)==value for name,value in guide.when.items())]
                            if compatible:
                                chosen=compatible[0]
                                result.update(apply_form(window, page, chosen, directory, isolated_destinations))
                                result['fixture']=chosen['id']
                                app.processEvents()
                            elif fixture:=prepared_input(window,page,route,guide,directory):
                                result['fixture']=fixture
                                app.processEvents()
                        unresolved=select_guide(page,route,guide)
                        if unresolved is not None:
                            result.update(outcome='guide-needs-setup',guide_selection=unresolved)
                            return result
                window._refresh_primary_action()
                if action is None and (window.current_calculate is None or not window.current_calculate.isEnabled()):
                    result['outcome']='requires-action'
                else:
                    existing={header['id'] for header in window.project.headers()}
                    started,finished,ticks=measure_calculation(window,action)
                    app.processEvents()
                    result['calculate_ms']=round((finished-started)*1000,2)
                    times=[started,*ticks,finished]
                    result['largest_gap_ms']=round(max(b-a for a,b in zip(times,times[1:]))*1000,2)
                    workspace=getattr(page,'workspace',None)
                    issue=getattr(workspace,'input_issue',None)
                    if issue is not None and not issue.isHidden():
                        result['input_issue']=issue.message.toolTip() or issue.message.text()
                    result['records']=records(window.project,exclude=existing)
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
    parser.add_argument('--prepared-guides',action='store_true',help='Populate the method-specific built-in or authored example after selecting its guide')
    parser.add_argument('--repeat',type=int,default=1)
    parser.add_argument('--open-figure',action='store_true',help='Measure opening the primary result figure as a separate action')
    parser.add_argument('--isolated-destinations',action='store_true',help='Provide an explicit temporary destination for authored campaign examples')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.repeat<1:parser.error('--repeat debe ser positivo')
    if args.guide and not args.guides:parser.error('--guide requiere --guides')
    if args.prepared_guides and not args.guides:parser.error('--prepared-guides requiere --guides')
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
        from signallab_pc.library_catalog import guided_example_records
        examples=guided_example_records()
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
            row=audit_case(app,route,example,guide=guide,open_figure=args.open_figure,isolated_destinations=args.isolated_destinations,prepared_guides=args.prepared_guides)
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
