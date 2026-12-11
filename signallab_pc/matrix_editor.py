"""Editor de matriz con celdas visibles bajo demanda y dimensiones explícitas."""
from PySide6.QtGui import QKeySequence
from PySide6.QtCore import Qt,QAbstractTableModel,QModelIndex
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QSpinBox,QTableView,QHeaderView,QApplication,QAbstractItemView,QMessageBox
from .resources import ensure_working_set

class MatrixCells(QAbstractTableModel):
    def __init__(self,parent=None):
        super().__init__(parent);self.rows=0;self.columns=0;self.cells={};self.header_prefix='';self.column_labels=();self.column_defaults={}
    def rowCount(self,parent=QModelIndex()):return 0 if parent.isValid() else self.rows
    def columnCount(self,parent=QModelIndex()):return 0 if parent.isValid() else self.columns
    def data(self,index,role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():return None
        if role in (Qt.ItemDataRole.DisplayRole,Qt.ItemDataRole.EditRole,Qt.ItemDataRole.ToolTipRole):return self.cells.get((index.row(),index.column()),self.column_defaults.get(index.column(),'0'))
        if role==Qt.ItemDataRole.TextAlignmentRole:return Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter
    def headerData(self,section,orientation,role=Qt.ItemDataRole.DisplayRole):
        if role==Qt.ItemDataRole.DisplayRole:
            if orientation==Qt.Orientation.Horizontal and section<len(self.column_labels):return self.column_labels[section]
            return self.header_prefix+str(section+1)
    def set_header_prefix(self,prefix):
        self.header_prefix=prefix
        for orientation,count in ((Qt.Orientation.Horizontal,self.columns),(Qt.Orientation.Vertical,self.rows)):
            if count:
                self.headerDataChanged.emit(orientation,0,count-1)
    def flags(self,index):return super().flags(index)|Qt.ItemFlag.ItemIsEditable
    def setData(self,index,value,role=Qt.ItemDataRole.EditRole):
        if role!=Qt.ItemDataRole.EditRole or not index.isValid():return False
        self.cells[(index.row(),index.column())]=str(value).strip()
        self.dataChanged.emit(index,index,[Qt.ItemDataRole.DisplayRole,Qt.ItemDataRole.EditRole]);return True
    def resize(self,rows,columns):
        self.beginResetModel();self.rows=rows;self.columns=columns;self.endResetModel()

class MatrixTable(QTableView):
    def keyPressEvent(self,event):
        if event.matches(QKeySequence.StandardKey.Paste):
            try:self.parentWidget().paste_text(QApplication.clipboard().text())
            except (ValueError,MemoryError) as exc:QMessageBox.warning(self,'No se pudo pegar la matriz',str(exc))
            event.accept();return
        if event.matches(QKeySequence.StandardKey.Copy):
            ranges=self.selectionModel().selection()
            try:ensure_working_set(sum(r.width()*r.height() for r in ranges),bytes_per_sample=128,live_arrays=3)
            except MemoryError as exc:
                QMessageBox.warning(self,'No se pudo copiar la matriz',str(exc));event.accept();return
            indexes=self.selectedIndexes()
            if indexes:
                top,bottom=min(i.row() for i in indexes),max(i.row() for i in indexes)
                left,right=min(i.column() for i in indexes),max(i.column() for i in indexes)
                QApplication.clipboard().setText('\n'.join('\t'.join(str(self.model().data(self.model().index(r,c))) for c in range(left,right+1)) for r in range(top,bottom+1)))
            event.accept();return
        super().keyPressEvent(event)

class MatrixEditor(QWidget):
    def __init__(self,value='',parent=None,*,editable_dimensions=True,dimension_titles=('Filas','Columnas'),
                 hint=None,fixed_columns=(),initial_rows=0,maximum_rows=2147483647,accessible_name=None):
        super().__init__(parent);self._loading=False
        self.setProperty('fullWidthParameter', True)
        self.editable_dimensions = editable_dimensions
        self.fixed_columns = tuple(fixed_columns)
        box=QVBoxLayout(self);box.setContentsMargins(0,0,0,0)
        from .figure_controls import WrappedControls
        dimensions=QWidget();bar=WrappedControls(dimensions);policy=dimensions.sizePolicy();policy.setHeightForWidth(True);dimensions.setSizePolicy(policy);box.addWidget(dimensions)
        self.rows=QSpinBox();self.columns=QSpinBox()
        for index,(title,field) in enumerate(zip(dimension_titles,(self.rows,self.columns))):
            if accessible_name:
                field.setAccessibleName(f'{title} · {accessible_name}')
            field.setRange(0,2147483647);field.setKeyboardTracking(False);field.setMinimumHeight(44)
            if index==1 and self.fixed_columns:
                field.setRange(len(self.fixed_columns),len(self.fixed_columns))
                field.setParent(self)
                field.hide()
                continue
            pair=QWidget();row=QHBoxLayout(pair);row.setContentsMargins(0,0,0,0);row.addWidget(QLabel(title));row.addWidget(field);bar.addWidget(pair)
        dimensions.setVisible(editable_dimensions)
        self.model=MatrixCells(self);self.table=MatrixTable(self);self.table.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection);self.table.setModel(self.model);self.table.setMinimumHeight(160);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive);self.table.horizontalHeader().setDefaultSectionSize(145);box.addWidget(self.table)
        if accessible_name:
            self.table.setAccessibleName(accessible_name)
        self.setFocusProxy(self.table)
        self.rows.setMaximum(maximum_rows)
        self.model.column_labels=self.fixed_columns
        if self.fixed_columns:
            self.model.column_defaults=dict.fromkeys(range(len(self.fixed_columns)),'')
            self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        note=QLabel(hint or 'Escribí complejos como 1+2i. Ctrl+V pega un bloque de la planilla desde la celda seleccionada.');note.setWordWrap(True);box.addWidget(note)
        self.rows.setToolTip('Reducir la matriz oculta celdas; al ampliar se recuperan hasta cargar otro modelo.');self.columns.setToolTip(self.rows.toolTip())
        self.rows.valueChanged.connect(self.resize_matrix);self.columns.valueChanged.connect(self.resize_matrix);self.setText(value)
        if not value and initial_rows:self.rows.setValue(initial_rows)
    def resize_matrix(self):
        if not self._loading:
            self.model.resize(self.rows.value(),self.columns.value())
            self.fit_visible_rows()

    def fit_visible_rows(self):
        if self.fixed_columns:
            header = self.table.horizontalHeader().sizeHint().height()
            rows = min(7, max(2, self.model.rows))
            height = header + rows*self.table.verticalHeader().defaultSectionSize()
            self.table.setFixedHeight(height + 2*self.table.frameWidth() + 8)

    def showEvent(self, event):
        super().showEvent(event)
        self.fit_visible_rows()

    def setText(self,value):
        value=str(value).strip();rows=[row.strip().split(',') for row in value.split(';')] if value else []
        columns=len(rows[0]) if rows else 0
        if any(len(row)!=columns for row in rows):raise ValueError('Todas las filas deben tener la misma cantidad de columnas.')
        if len(rows)>self.rows.maximum() or columns>self.columns.maximum():raise ValueError('La matriz supera las dimensiones admitidas por el editor.')
        cells = {(r,c):cell.strip() for r,row in enumerate(rows) for c,cell in enumerate(row)}
        self.replace_cells(len(rows),columns,cells)

    def replace_cells(self, rows, columns, cells):
        if self.fixed_columns:
            expected=len(self.fixed_columns)
            if (rows,columns)==(0,0):columns=expected
            if columns!=expected or any(not 0<=c<expected for _,c in cells):
                raise ValueError(f'La tabla requiere exactamente {expected} columnas.')
        self._loading = True
        self.model.beginResetModel()
        try:
            self.model.cells = cells
            self.model.rows = rows
            self.model.columns = columns
            self.rows.setValue(rows)
            self.columns.setValue(columns)
        finally:
            self._loading = False
            self.model.endResetModel()
        self.fit_visible_rows()
    def paste_text(self,value):
        value=value.strip('\r\n')
        if not value.strip():return
        lines=value.replace(';','\n').splitlines();separator='\t' if '\t' in value else ','
        rows=[line.split(separator) for line in lines];columns=len(rows[0])
        if any(len(row)!=columns for row in rows):raise ValueError('El bloque pegado debe tener igual cantidad de columnas en cada fila.')
        ensure_working_set(len(rows)*columns,bytes_per_sample=128,live_arrays=3)
        current=self.table.currentIndex();top=current.row() if current.isValid() else 0;left=current.column() if current.isValid() else 0
        row_limit = self.rows.maximum() if self.editable_dimensions else self.model.rows
        column_limit = self.columns.maximum() if self.editable_dimensions else self.model.columns
        if top+len(rows)>row_limit or left+columns>column_limit:
            raise ValueError('El bloque excede las dimensiones admitidas por la tabla.')
        self._loading=True;self.rows.setValue(max(self.rows.value(),top+len(rows)));self.columns.setValue(max(self.columns.value(),left+columns));self._loading=False
        self.model.resize(self.rows.value(),self.columns.value())
        self.fit_visible_rows()
        for r,row in enumerate(rows):
            for c,cell in enumerate(row):
                column=left+c
                self.model.cells[(top+r,column)]=cell.strip() or self.model.column_defaults.get(column,'0')
        self.model.dataChanged.emit(self.model.index(top,left),self.model.index(top+len(rows)-1,left+columns-1))
    def text(self):
        ensure_working_set(self.model.rows*self.model.columns,bytes_per_sample=128,live_arrays=3)
        if not self.model.rows or not self.model.columns:return ''
        return '; '.join(', '.join(self.model.cells.get((r,c),self.model.column_defaults.get(c,'0')) for c in range(self.model.columns)) for r in range(self.model.rows))
