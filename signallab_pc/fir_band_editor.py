"""Editable labeled band table using the shared spreadsheet controls."""

from .fir_band_design import FIRBand, MAX_BANDS
from .matrix_editor import MatrixEditor
from .scalar_expression import real_value
from .validation import invalid


class FIRBandEditor(MatrixEditor):
    def __init__(self):
        super().__init__('0.1*pi, 0.35*pi, 1, 1, 1; 0.45*pi, pi, 0, 1, 0',
                         dimension_titles=('Bandas','Columnas'),
                         accessible_name='Bandas del diseño FIR',
                         hint='Usá rad/muestra en los bordes y dejá un intervalo libre entre bandas. '
                              'Un peso mayor da prioridad a esa banda. Podés pegar celdas de una planilla.')
        self.rows.setRange(1,MAX_BANDS)
        self.columns.setRange(5,5)
        self.columns.parentWidget().hide()
        self.model.column_labels=('Inicio ω','Fin ω','Ganancia','Peso','Ganancia final')
        self.model.column_defaults={3:'1'}
        self.table.horizontalHeader().setDefaultSectionSize(100)
        self.set_mode('equiripple')

    def set_mode(self,method):
        self.table.setColumnHidden(4,method!='least_squares')

    def replace_cells(self,rows,columns,cells):
        if not 1<=rows<=MAX_BANDS or columns!=5:
            raise ValueError('La tabla FIR requiere al menos una banda y cinco columnas de datos.')
        super().replace_cells(rows,columns,cells)

    def bands(self,method):
        result=[]
        for row in range(self.model.rows):
            try:
                values=[real_value(self.model.data(self.model.index(row,col))) for col in range(4)]
                if method=='least_squares':
                    end=self.model.cells.get((row,4),'').strip()
                    if end:values.append(real_value(end))
                result.append(FIRBand(*values))
            except (ValueError,TypeError,SyntaxError) as exc:
                invalid(self.table,f'Revisá la banda {row+1}. {exc}',name='Bandas del FIR')
        return tuple(result)
