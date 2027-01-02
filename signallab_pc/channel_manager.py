"""Desktop channel selection and atomic processing in the current project."""
from PySide6.QtCore import QSignalBlocker,Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox,QColorDialog,QComboBox,QDialog,QFileDialog,
    QHBoxLayout,QInputDialog,QLabel,QLineEdit,QMenu,QMessageBox,QPlainTextEdit,
    QPushButton,QTreeWidget,QTreeWidgetItem,QVBoxLayout,QWidget)

from .channels import OPERATIONS,channel_plan,load_maps,plot_inputs,prepare_batch,statistics
from .import_progress import read_with_progress
from .stft_profiles import PROFILES
from .theme_tokens import COLORS


def _bar(layout):
    row=QHBoxLayout()
    layout.addLayout(row)
    return row


def _button(layout,label,action):
    button=QPushButton(label)
    button.setAutoDefault(False)
    button.clicked.connect(action)
    layout.addWidget(button)
    return button


def _check(enabled):
    return Qt.CheckState.Checked if enabled else Qt.CheckState.Unchecked


class ChannelManager(QDialog):
    def __init__(self,window):
        super().__init__(window,Qt.WindowType.Window)
        self.owner=window
        self.project=window.project
        self.setWindowTitle('Gestor de señales · SignalLab')
        area=window.screen().availableGeometry()
        self.resize(min(1000,area.width()-32),min(650,area.height()-48))
        self.plots={}
        layout=QVBoxLayout(self)
        header=_bar(layout)
        self.status=QLabel()
        header.addWidget(self.status,1)
        _button(header,'Seleccionar todos',lambda:self.select('all'))
        _button(header,'Invertir selección',lambda:self.select('invert'))
        _button(header,'Actualizar',self.refresh)
        _button(header,'Importar señales…',self.import_signals)
        demo=_button(header,'Ejemplo DTMF…',self.example)
        demo.setToolTip('Prepará un MAT temporal con dos canales a 48 kHz. Elegí Todos los canales para comparar el retardo.')
        self.table=QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setHeaderLabels(['Procesar','Ver','Señal','Muestras','Reloj','Amplitud','Origen'])
        self.table.setAlternatingRowColors(True)
        self.table.setAccessibleName('Señales disponibles para procesamiento y visualización')
        self.table.itemChanged.connect(self.toggle)
        self.table.currentItemChanged.connect(self.details)
        layout.addWidget(self.table,3)
        self.actions=QWidget()
        actions=QHBoxLayout(self.actions)
        actions.setContentsMargins(0,0,0,0)
        layout.addWidget(self.actions)
        _button(actions,'Renombrar…',self.rename)
        self.remove_button = _button(actions,'Eliminar…',self.remove_current)
        self.remove_button.setToolTip('Eliminar la señal seleccionada del proyecto. El archivo de origen se conserva.')
        self.archive_button = _button(actions, 'Archivar', self.archive_current)
        self.archive_button.setToolTip('Quitar de las herramientas. Podés restaurarla desde Resultados.')
        _button(actions,'Color…',self.color)
        _button(actions,'Estadísticas',self.measure)
        _button(actions,'Historial',self.history)
        export=QPushButton('Exportar')
        menu=QMenu(export)
        menu.addAction('Canal actual…',self.export)
        self.export_selected=menu.addAction('Canales marcados…',self.export_batch)
        export.setMenu(menu)
        actions.addWidget(export)
        reuse=QPushButton('Usar señal en…')
        self.menu=QMenu(reuse)
        self.menu.aboutToShow.connect(self.destinations)
        reuse.setMenu(self.menu)
        actions.addWidget(reuse)
        self.info=QPlainTextEdit()
        self.info.setReadOnly(True)
        self.info.setAccessibleName('Propiedades, historial y medidas de la señal activa')
        layout.addWidget(self.info,1)
        plot=_bar(layout)
        plot.addWidget(QLabel('Graficar visibles'))
        self.mode=QComboBox()
        for key,title in [('linked','Separados · zoom sincronizado'),('overlay','Superpuestos'),
                          ('independent','Ejes independientes'),('xy','Plano XY · dos canales')]:
            self.mode.addItem(title,key)
        plot.addWidget(self.mode,1)
        self.shared=QCheckBox('Misma escala vertical')
        plot.addWidget(self.shared)
        self.mode.currentIndexChanged.connect(lambda:self.shared.setEnabled(self.mode.currentData()=='linked'))
        self.plot_button=_button(plot,'Abrir gráfico',self.plot)
        process=_bar(layout)
        process.addWidget(QLabel('Procesar marcados'))
        self.operation=QComboBox()
        for key,title in OPERATIONS.items():
            self.operation.addItem(title,key)
        process.addWidget(self.operation,1)
        self.reference=QComboBox()
        self.reference.setPlaceholderText('Elegí la entrada X')
        self.reference.setToolTip('Entrada X. Se compara cada otro canal marcado con esta referencia.')
        self.reference.setMaximumWidth(250)
        process.addWidget(self.reference)
        self.system=QComboBox()
        self.system.setPlaceholderText('Elegí un filtro digital')
        self.profile=QComboBox()
        for key,title in PROFILES.items():
            self.profile.addItem(title,key)
        self.custom=QWidget()
        custom=QHBoxLayout(self.custom)
        custom.setContentsMargins(0,0,0,0)
        self.settings={}
        for key,label in [('length','Ventana Hann (muestras)'),('overlap','Solape (muestras)'),('nfft','Puntos FFT')]:
            edit=self.settings[key]=QLineEdit()
            edit.setPlaceholderText('Auto')
            edit.setAccessibleName(label)
            edit.editingFinished.connect(self.preview)
            custom.addWidget(QLabel(label))
            custom.addWidget(edit)
        layout.addWidget(self.custom)
        self.edits=QWidget()
        edits=QHBoxLayout(self.edits)
        edits.setContentsMargins(0,0,0,0)
        self.delay,self.gain,self.offset=QLineEdit('1'),QLineEdit('1'),QLineEdit('0')
        self.edit_controls=[]
        for op,field,label,hint in (
            ('shift',self.delay,'Retardo (muestras)','Positivo para retrasar y negativo para adelantar.'),
            ('scale',self.gain,'Ganancia a','Multiplica cada muestra por a. Se admiten valores complejos.'),
            ('scale',self.offset,'Suma b','Se suma después de multiplicar. Usá las unidades de la señal.')):
            caption=QLabel(label)
            caption.setBuddy(field)
            field.setAccessibleName(label)
            field.setToolTip(hint)
            edits.addWidget(caption)
            edits.addWidget(field,1)
            self.edit_controls.append((op,caption,field))
        layout.addWidget(self.edits)
        self.first,self.last=QLineEdit(),QLineEdit()
        self.up,self.down=QLineEdit('2'),QLineEdit('1')
        self.ratio=QWidget()
        ratio=QHBoxLayout(self.ratio)
        ratio.setContentsMargins(0,0,0,0)
        for widget,label in ((self.up,'L'),(self.down,'M')):
            widget.setAccessibleName('Factor de remuestreo '+label)
            widget.setMaximumWidth(65)
            ratio.addWidget(QLabel(label))
            ratio.addWidget(widget)
        process.addWidget(self.ratio)
        for widget,hint in ((self.first,'Inicio'),(self.last,'Final incluido')):
            widget.setPlaceholderText(hint)
            widget.setAccessibleName(hint+' en índices o segundos según el dominio')
            widget.setMaximumWidth(130)
        for widget in (self.first,self.last,self.system,self.profile):
            process.addWidget(widget)
        self.run_button=_button(process,'Procesar',self.run)
        self.run_button.setObjectName('primary')
        self.operation.currentIndexChanged.connect(self.options)
        self.profile.currentIndexChanged.connect(self.options)
        self.options()
        self.notice=QLabel('Marcá «Procesar» para calcular y «Ver» para graficar. Cada salida conserva su origen.')
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)

    def import_signals(self):
        self.owner.import_signal_file()
        self.refresh()

    def prepare_spectrograms(self, source_id, profile, settings):
        """Open the shared channel processor without running or committing a calculation."""
        self.operation.setCurrentIndex(self.operation.findData('stft'))
        self.profile.setCurrentIndex(self.profile.findData(profile))
        for key, field in self.settings.items():
            field.setText(settings.get(key, ''))
        source = self.rows.get(source_id)
        if source is not None and source['kind'] == 'temporal' and not self.keys(0):
            group = source['metadata'].get('channel_group')
            related = [key for key, row in self.rows.items()
                       if row['kind'] == 'temporal' and (key == source_id or
                           group and row['metadata'].get('channel_group') == group)]
            self.project.set_channel_views({key: {'selected': True} for key in related})
            self.refresh()
        self.notice.setText('Marcá los canales en «Procesar». Usá señales con el mismo reloj, origen y cantidad de muestras. '
                            'Los espectrogramas por canal usan ventana Hann y comparten los ejes.')
        self.preview()

    def example(self):
        from tempfile import TemporaryDirectory
        from .data_import import load_signal
        from .dtmf_example import create_example
        from .project import Project
        try:
            with TemporaryDirectory() as folder:
                path=read_with_progress(self,create_example,folder,title='Preparando dos canales DTMF…')
                if path is None:
                    return
                source=load_signal(self,'import',path,multiple=True)
                if source is None:
                    return
            if self.owner.project is not self.project:
                raise ValueError('Cambió el proyecto durante la importación.')
            if not isinstance(source,Project):
                selected=Project()
                selected.add(source,operation='Ejemplo DTMF')
                source=selected
            self.project.incorporate(source,operation_prefix='Ejemplo DTMF · ')
            self.owner.refresh_project()
            self.refresh()
            self.notice.setText('DTMF sintético · Marcá los canales importados. Buscá 697 y 1209 Hz con el perfil DTMF. '
                                'La guía de Espectro por ventanas explica cómo comparar los canales.')
        except Exception as exc:
            self.warning(exc)

    def options(self):
        op=self.operation.currentData()
        self.run_button.setText('Ver espectrogramas' if op == 'stft' else 'Procesar')
        self.first.setVisible(op=='crop')
        self.last.setVisible(op=='crop')
        self.system.setVisible(op=='filter')
        self.reference.setVisible(op=='compare')
        self.profile.setVisible(op=='stft')
        self.custom.setVisible(op=='stft' and self.profile.currentData()=='custom')
        self.ratio.setVisible(op=='resample')
        self.edits.setVisible(op in ('shift','scale'))
        for action,caption,field in self.edit_controls:
            caption.setVisible(action==op)
            field.setVisible(action==op)
        if hasattr(self,'rows'):
            self.details()

    def stft_settings(self):
        from .numeric_input import integer_field
        if self.operation.currentData()!='stft' or self.profile.currentData()!='custom':
            return {}
        return {k:integer_field(edit,minimum=0 if k=='overlap' else 2)
                for k,edit in self.settings.items() if edit.text().strip()}

    def preview(self):
        if self.operation.currentData()!='stft':
            return
        try:
            plan=channel_plan([self.rows[k] for k in self.keys(0)],self.profile.currentData(),
                              **self.stft_settings())
            self.info.setPlainText('STFT · Ventana Hann · Estimación previa\n'+plan.describe())
        except (ValueError,ArithmeticError,MemoryError,RuntimeError) as exc:
            self.info.setPlainText(str(exc))

    def done(self,result):
        from .plot_view import hide_plot
        for plot in self.plots.values():
            hide_plot(plot.canvas)
            plot.data=()
            plot.figure.clear()
        self.menu.clear()
        self._actions=None
        if getattr(self.owner,'channels_dialog',None) is self:
            self.owner.channels_dialog=None
        super().done(result)
        self.deleteLater()

    def refresh(self):
        if self.owner.project is not self.project:
            self.close()
            return
        current=self.current_key()
        self.rows={}
        palette=('blue','green','amber','purple','red','cyan')
        with QSignalBlocker(self.table):
            self.table.clear()
            for index,row in enumerate(self.project.channel_headers()):
                key=row['id']
                self.rows[key]=row
                meta=row['metadata']
                rate=meta.get('sample_rate_hz')
                if row['domain']=='continuous' and row['units']=='s':
                    rate=1/row['step']
                clock=f'{rate:.8g} Hz' if isinstance(rate,(float,int)) else row['units']
                item=QTreeWidgetItem(['','',row['title'],str(row['count']),clock,
                    str(meta.get('amplitude_units','—')),str(meta.get('source_file') or row['operation'])])
                item.setData(2,Qt.ItemDataRole.UserRole,key)
                item.setCheckState(0,_check(row['view'].get('selected',False)))
                item.setCheckState(1,_check(row['view'].get('visible',True)))
                row['color']=row['view'].get('color',COLORS[palette[index%len(palette)]])
                item.setForeground(2,QColor(row['color']))
                self.table.addTopLevelItem(item)
                if current==key or index==0:self.table.setCurrentItem(item)
            for col in range(6):
                self.table.resizeColumnToContents(col)
                self.table.setColumnWidth(col,min(300,self.table.columnWidth(col)+8))
        previous=self.system.currentData()
        self.system.clear()
        for record in self.project.headers('system',include_archived=False):
            if self.project.describe(record['id'])['domain']=='digital':
                self.system.addItem(record['title'],record['id'])
        self.system.setCurrentIndex(self.system.findData(previous))
        previous=self.reference.currentData()
        self.reference.clear()
        for i,row in enumerate(self.rows.values(),1):
            if row['kind']=='temporal' and row['domain']=='discrete':
                self.reference.addItem(f"X · {i} · {row['title']}",row['id'])
        self.reference.setCurrentIndex(self.reference.findData(previous))
        self.actions.setEnabled(bool(self.rows))
        self.details()
        self.counts()

    def current_key(self):
        item=self.table.currentItem()
        return item.data(2,Qt.ItemDataRole.UserRole) if item else None

    def keys(self,column):
        items=(self.table.topLevelItem(i) for i in range(self.table.topLevelItemCount()))
        return [item.data(2,Qt.ItemDataRole.UserRole) for item in items if item.checkState(column)==_check(True)]

    def counts(self):
        selected,visible=len(self.keys(0)),len(self.keys(1))
        self.status.setText(f'{len(self.rows)} señales · {selected} para procesar · {visible} visibles')
        self.run_button.setEnabled(bool(selected))
        self.export_selected.setEnabled(bool(selected))
        self.plot_button.setEnabled(bool(visible))
        self.preview()

    def toggle(self,item,column):
        if column in (0,1):
            key=item.data(2,Qt.ItemDataRole.UserRole)
            self.project.set_channel_views({key:{('selected','visible')[column]:item.checkState(column)==_check(True)}})
            self.counts()

    def select(self,mode):
        selected=set(self.keys(0))
        self.project.set_channel_views({k:{'selected':mode=='all' or k not in selected} for k in self.rows})
        self.refresh()

    def details(self,*_):
        row=self.rows.get(self.current_key())
        self.remove_button.setEnabled(bool(row))
        self.archive_button.setEnabled(bool(row))
        if not row:
            self.info.setPlainText('Importá una señal temporal o calculá una DFT para comenzar.')
            return
        meta=row['metadata']
        fields=[row['title'],f"Inicio {row['origin']} · paso {row['step']} {row['units']} · {row['count']} muestras"]
        for key,label in (('time_start_s','Inicio físico (s)'),('source_file','Archivo'),
                          ('source_variable','Variable'),('channel_index','Canal de origen'),('channel_id','ID del canal')):
            if key in meta:fields.append(f'{label} · {meta[key]}')
        self.info.setPlainText('\n'.join(fields))
        self.preview()

    def archive_current(self):
        key = self.current_key()
        if key and self.owner.project is self.project and not self.owner._workers:
            self.project.organize(key, archived=True)
            self.owner.refresh_project(changed_record=key)
            self.owner.statusBar().showMessage('Señal archivada. Podés recuperarla desde Resultados.')

    def remove_current(self):
        from .session_desktop import capture
        key = self.current_key()
        if not key or self.owner.project is not self.project or self.owner._workers:
            return
        name = self.rows[key]['title']
        buttons = QMessageBox.StandardButton
        if QMessageBox.question(self, 'Eliminar señal del proyecto',
                                f'¿Eliminar «{name}» de esta sesión? El archivo de origen se conserva.',
                                buttons.Yes | buttons.Cancel, buttons.Cancel) != buttons.Yes:
            return
        try:
            self.project.remove_unreferenced(key, workspace=capture(self.owner))
        except ValueError as error:
            if QMessageBox.question(self, 'Señal en uso',
                                    f'{error}\n\n¿Archivarla para quitarla del gestor y conservar sus vínculos?',
                                    buttons.Yes | buttons.Cancel, buttons.Cancel) != buttons.Yes:
                return
            self.archive_current()
            return
        except KeyError:
            self.refresh()
            return
        self.owner.refresh_project(changed_record=key)

    def history(self):
        headers={row['id']:row for row in self.project.headers()}
        stack=[self.current_key()]
        seen=set()
        lines=[]
        while stack:
            key=stack.pop()
            if key in seen:continue
            seen.add(key)
            row=headers[key]
            lines.append(f"{row['title']} · {row['operation'] or 'Entrada'} · {row.get('created','')}")
            stack.extend(reversed(row['parents']))
        self.info.setPlainText('\n'.join(lines))

    def rename(self):
        key=self.current_key()
        title,ok=QInputDialog.getText(self,'Renombrar canal','Nombre en el proyecto',text=self.rows[key]['title'])
        if ok:
            try:
                self.project.organize(key,title=title)
                self.owner.refresh_project(changed_record=key)
            except ValueError as exc:self.warning(exc)

    def color(self):
        key=self.current_key()
        color=QColorDialog.getColor(QColor(self.rows[key]['color']),self,'Color del canal')
        if color.isValid():
            self.project.set_channel_views({key:{'color':color.name()}})
            self.refresh()

    def measure(self):
        key=self.current_key()
        try:
            data=read_with_progress(self,lambda:statistics(self.project.get(key)),title='Midiendo canal…')
            if data is not None:
                mean=complex(*data['mean'])
                self.info.setPlainText(f"Media {mean:.7g} · RMS {data['rms']['text']}\n"
                    f"Potencia media {data['power']['text']} · Energía {data['energy']['text']}\n{data['scope']}")
        except Exception as exc:self.warning(exc)

    def export_batch(self):
        from pathlib import Path
        from .data_import import confirm_export_target
        from .channel_exchange import save_selection,EXPORT_FORMATS
        keys=self.keys(0)
        if not keys:return
        source=self.project.snapshot()
        parents=source.origin_count(keys)
        title=f'Exportar {len(keys)} canales y {parents} registros de origen'
        path,choice=QFileDialog.getSaveFileName(self,title,'canales',';;'.join(EXPORT_FORMATS))
        if not path:return
        target=Path(path)
        if not target.suffix:
            target=target.with_suffix(EXPORT_FORMATS.get(choice,'.slproj'))
        try:
            if choice in EXPORT_FORMATS and target.suffix.lower()!=EXPORT_FORMATS[choice]:
                raise ValueError('El formato seleccionado requiere la extensión '+EXPORT_FORMATS[choice]+'.')
            if not confirm_export_target(self,path,target):return
            count=read_with_progress(self,save_selection,target,source,keys,title='Exportando canales…')
            if count is not None:
                self.notice.setText(f'{len(keys)} canales exportados con {count-len(keys)} registros de origen.')
        except Exception as exc:self.warning(exc)

    def export(self):
        from .data_import import SIGNAL_EXPORTS,signal_export_path,confirm_export_target
        from .storage import save_signal_file
        key=self.current_key()
        if not key or key not in self.rows:return
        source=self.project.snapshot()
        title=self.rows[key]['title']
        path,choice=QFileDialog.getSaveFileName(self,'Exportar canal','canal',SIGNAL_EXPORTS)
        if path:
            try:
                target=signal_export_path(path,choice)
                if not confirm_export_target(self,path,target):return
                def save():
                    value=source.get(key)
                    value.name=title
                    save_signal_file(value,target)
                    return True
                if read_with_progress(self,save,title='Exportando canal…'):
                    self.notice.setText('Canal exportado.')
            except Exception as exc:self.warning(exc)

    def destinations(self):
        from .navigation import MENUS
        from .toolbox import signal_destinations
        from .result_reuse import populate_destinations
        self.menu.clear()
        key=self.current_key()
        if key:
            source=self.project.get(key)
            candidates=signal_destinations(source,[item for entries in MENUS.values() for item in entries])
            def send(route):
                self.owner.send_signal(source,key,route)
                self.close()
            self._actions=populate_destinations(self.menu,candidates,send)

    def show_plot(self,data,*,maps=False,mode='linked',shared=False):
        from .channel_plot import ChannelPlot
        if maps not in self.plots:
            self.plots[maps]=ChannelPlot(self,maps=maps)
        self.plots[maps].present(data,mode,shared)

    def plot(self):
        mode=self.mode.currentData()
        keys=self.keys(1)
        shared=mode=='overlay' or (mode=='linked' and self.shared.isChecked())
        try:
            if mode=='xy' and len(keys)!=2:
                raise ValueError('Para XY marcá dos canales visibles. El primero define X y el segundo Y.')
            inputs=read_with_progress(self,plot_inputs,self.project.snapshot(),keys,linked=mode!='independent',
                                      shared_units=shared,title='Preparando canales…')
            if inputs:
                for row,_ in inputs:row['color']=self.rows[row['id']]['color']
                self.show_plot(inputs,mode=mode,shared=shared)
        except Exception as exc:self.warning(exc)

    def run(self):
        op=self.operation.currentData()
        try:
            from .numeric_input import integer_field,complex_field
            edit={}
            if op=='shift':
                edit['delay']=integer_field(self.delay)
            elif op=='scale':
                edit.update(gain=complex_field(self.gain),offset=complex_field(self.offset))
            ratio=tuple(integer_field(edit,minimum=1) for edit in (self.up,self.down)) if op=='resample' else (1,1)
            profile=self.profile.currentData()
            batch=read_with_progress(self,prepare_batch,self.project.snapshot(),self.keys(0),op,
                interval=(self.first.text(),self.last.text()),system=self.system.currentData(),
                profile=profile,ratio=ratio,reference_key=self.reference.currentData(),
                stft_settings=self.stft_settings(),title=OPERATIONS[op]+'…',**edit)
            if batch is None:return
            if op=='stft':
                maps=read_with_progress(self,load_maps,batch.prepared,batch.keys,title='Preparando mapas…')
                if not maps:return
            if self.project is not self.owner.project:
                raise ValueError('Cambió el proyecto durante el cálculo.')
            keys=batch.commit(self.project)
            self.owner.refresh_project()
            self.notice.setText(f'{len(keys)} resultados disponibles en el proyecto · {OPERATIONS[op]}')
            if op in ('compare','statistics'):
                self.info.setPlainText(self.project.get(keys[-1])['report'])
            if op=='stft':
                self.show_plot(maps,maps=True,mode='dtmf' if profile=='dtmf' else 'linked')
        except Exception as exc:self.warning(exc)

    def warning(self,exc):
        QMessageBox.warning(self,'Revisá los canales',str(exc))
