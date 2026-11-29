"""Progressive controls for selecting arithmetic boundaries in one filter."""

from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QLineEdit, QWidget

from .fixed_application import parse_rational
from .fixed_filter import FilterFormats, FixedFilterRequest, MAX_WORD_BITS
from .form_options import AdvancedOptions
from .figure_controls import WrappedControls
from .numeric_input import integer_field
from .precision import Encoding
from .validation import invalid


STRUCTURE_LABELS = {
    'direct_i':'Forma directa I',
    'direct_ii':'Forma directa II',
    'transposed_ii':'Forma directa II transpuesta',
}


class FixedFilterControls(QWidget):
    def __init__(self):
        super().__init__()
        form=QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setProperty('stackFields',True)
        self.fields={}
        self.structure=QComboBox()
        for key in ('transposed_ii','direct_i','direct_ii'):
            self.structure.addItem(STRUCTURE_LABELS[key],key)
        self.fields['structure']=self.structure
        form.addRow('Estructura de la realización',self.structure)
        self.policy=QComboBox()
        for key,label in [('saturate','Saturación'),('wrap','Volver al otro extremo'),('error','Detener si desborda')]:
            self.policy.addItem(label,key)
        self.fields['policy']=self.policy
        form.addRow('Si una etapa desborda',self.policy)
        advanced=AdvancedOptions(form)
        self.cast_products=QCheckBox('Convertir productos')
        self.cast_sums=QCheckBox('Convertir las sumas al acumulador')
        self.trace=QCheckBox('Guardar códigos de cada estado por muestra')
        for key,field in [('cast_products',self.cast_products),('cast_sums',self.cast_sums),('trace',self.trace)]:
            self.fields[key]=field
            advanced.form.addRow(field)
        self.sweep=QLineEdit()
        self.sweep.setPlaceholderText('Vacío · sólo el formato indicado')
        self.fields['sweep']=self.sweep
        advanced.form.addRow('Longitudes del acumulador separadas por coma',self.sweep)
        self.cast_sums.toggled.connect(lambda visible:advanced.form.setRowVisible(self.sweep,visible))
        advanced.form.setRowVisible(self.sweep,False)
        self._encoding_fields={}
        for key,label in [('input','Entrada'),('coefficient','Coeficientes'),('state','Estados'),
                          ('output','Salida de sección'),('product','Producto'),('accumulator','Acumulador')]:
            container=QWidget()
            policy=container.sizePolicy();policy.setHeightForWidth(True);container.setSizePolicy(policy)
            row=WrappedControls(container)
            row.setContentsMargins(0,0,0,0)
            integer=QLineEdit()
            fraction=QLineEdit()
            for widget,part in [(integer,'Enteros'),(fraction,'Fraccionarios')]:
                widget.setPlaceholderText(part)
                widget.setMaximumWidth(112)
                widget.setAccessibleName(f'{label} · bits {part.lower()}')
                widget.setToolTip('Vacío usa los bits del formato base. Los bits enteros incluyen el signo cuando corresponde.')
                row.addWidget(widget)
            unsigned=QCheckBox('Sin signo')
            row.addWidget(unsigned)
            advanced.form.addRow(label,container)
            for part,field in [('integer',integer),('fraction',fraction),('unsigned',unsigned)]:
                self.fields[f'{key}_{part}']=field
            self._encoding_fields[key]=(integer,fraction,unsigned)
            switch={'product':self.cast_products,'accumulator':self.cast_sums}.get(key)
            if switch is not None:
                switch.toggled.connect(lambda enabled,w=container:advanced.form.setRowVisible(w,enabled))
                advanced.form.setRowVisible(container,False)
        advanced.refresh()

    def request(self, base, initial, tail, keep_sections):
        encodings={}
        for key,(integer,fraction,unsigned) in self._encoding_fields.items():
            if (key=='product' and not self.cast_products.isChecked()
                    or key=='accumulator' and not self.cast_sums.isChecked()):
                encodings[key]=None
                continue
            signed=not unsigned.isChecked()
            integers=integer_field(integer,minimum=int(signed),maximum=MAX_WORD_BITS) if integer.text().strip() else base.integer_bits
            fractions=integer_field(fraction,minimum=0,maximum=MAX_WORD_BITS) if fraction.text().strip() else base.fractional_bits
            if not 1<=integers+fractions<=MAX_WORD_BITS:
                invalid(fraction,'la longitud total está fuera de rango.',f'Ingresá de 1 a {MAX_WORD_BITS} bits en total.')
            encodings[key]=Encoding('fixed',integers,fractions,base.rounding,signed)
        text=initial.text().strip()
        try:
            values=tuple(parse_rational(value) for value in text.split(',')) if text else ()
        except ValueError as exc:
            invalid(initial,str(exc),'Ingresá una lista de racionales separados por comas.')
        return FixedFilterRequest(FilterFormats(**encodings),self.structure.currentData(),
                                  self.policy.currentData(),values,tail,keep_sections,self.trace.isChecked())

    def sweep_widths(self):
        if not self.cast_sums.isChecked() or not self.sweep.text().strip():return ()
        try:
            values=tuple(parse_rational(value) for value in self.sweep.text().split(','))
            if len(values)>8 or not all(value.denominator==1 and 1<=value<=MAX_WORD_BITS for value in values):
                raise ValueError('Ingresá hasta ocho longitudes enteras de hasta 256 bits.')
            return tuple(map(int,values))
        except ValueError as exc:
            invalid(self.sweep,str(exc))
