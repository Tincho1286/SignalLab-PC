"""Searchable command templates for the CAS worksheet."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHeaderView, QLineEdit,
                               QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from .tool_catalog import normalize


GROUPS = (
    ('Álgebra', (
        ('Simplificar', 'simplify(expr)'), ('Desarrollar', 'expand(expr)'), ('Factorizar', 'factor(expr)'),
        ('Unificar fracción', 'together(expr)'), ('Fracciones parciales', 'apart(expr,x)'),
        ('Sustituir', 'subst(expr,x,valor)'), ('Aproximar', 'approx(expr,15)'),
        ('Proponer forma exacta', 'exact(expr)'), ('Declarar supuesto', 'assume(x>0)'),
        ('Exponenciales a trigonometría', 'exp2trig(expr)'), ('Trigonometría a exponenciales', 'trig2exp(expr)'),
        ('Comparar expresiones', 'compare(expr,referencia)'),
    )),
    ('Cálculo', (
        ('Derivar', 'diff(expr,x)'), ('Integral', 'integrate(expr,x)'), ('Integral definida', 'integrate(expr,x,a,b)'),
        ('Límite', 'limit(expr,x,0)'), ('Serie', 'series(expr,x,0,6)'),
        ('Sumatoria', 'sum(expr,n,a,b)'), ('Producto', 'prod(expr,n,a,b)'),
        ('Gradiente', 'gradient(expr,[x,y])'), ('Jacobiano', 'jacobian([expr,g],[x,y])'),
        ('Hessiana', 'hessian(expr,[x,y])'),
    )),
    ('Ecuaciones', (
        ('Resolver en complejos', 'solve(expr,x)'), ('Resolver en reales', 'solve_real(expr,x)'),
        ('Raíces en un intervalo real', 'solve_in(expr,x,a,b)'),
        ('Raíces y multiplicidades', 'poly_roots(expr,x)'),
        ('Sistema de ecuaciones', 'solve([ecuacion1,ecuacion2],[x,y])'),
        ('Sistema lineal', 'linsolve([ecuacion1,ecuacion2],[x,y])'),
        ('Raíz numérica local', 'nsolve(expr,x,1)'), ('Ecuación diferencial', 'dsolve(expr,y(x))'),
        ('Diferencial lineal con datos iniciales', 'ode_solve([a0,a1],expr,[y0])'),
        ('Recurrencia con historial', 'recurrence([a0,a1],expr,n0,[y_anterior])'),
    )),
    ('Matrices', (
        ('Crear matriz', 'matrix([[a,b],[c,d]])'), ('Determinante', 'det(expr)'), ('Inversa', 'inv(expr)'),
        ('Transpuesta', 'transpose(expr)'), ('Rango', 'rank(expr)'),
        ('Autovalores', 'eigenvalues(expr)'), ('Autovectores y multiplicidades', 'eigenvectors(expr)'),
        ('Forma escalonada reducida', 'rref(expr)'),
        ('Polinomio característico', 'charpoly(expr,s)'), ('Resolver sistema matricial', 'linear_solve(expr,vector([a,b]))'),
    )),
    ('Fourier y DTFT', (
        ('Fourier angular directa', 'fourier_transform(expr,t,w)'),
        ('Fourier angular inversa', 'inverse_fourier_transform(expr,w,t)'),
        ('DTFT bilateral', 'dtft(expr,n,w)'),
        ('DTFT con soporte explícito', 'dtft(expr,n,w,inicio,fin)'),
        ('DTFT inversa', 'inverse_dtft(expr,w,n)'),
    )),
    ('DFT e IDFT', (
        ('DFT de muestras', 'dft(expr)'),
        ('DFT con longitud N', 'dft(expr,N)'),
        ('DFT con longitud e índice inicial', 'dft(expr,N,n0)'),
        ('DFT inversa de un espectro', 'idft(expr)'),
    )),
    ('Series de Fourier', (
        ('Coeficiente continuo c[k]', 'fourier_coefficient(expr,t,k)'),
        ('Coeficiente continuo con período', 'fourier_coefficient(expr,t,k,T,t0)'),
        ('Reconstrucción continua parcial', 'fourier_series(expr,t,K)'),
        ('Coeficientes de un período discreto', 'dfs(expr)'),
        ('Reconstrucción de un período discreto', 'idfs(expr)'),
    )),
    ('Sistemas LTI', (
        ('Transferencia continua por coeficientes', 'tf([b0,b1],[a0,a1],s)'),
        ('Transferencia discreta por coeficientes', 'tf([b0,b1],[a0,a1],z)'),
        ('Polos y multiplicidades', 'poles(expr,s)'),
        ('Ceros y multiplicidades', 'zeros_of(expr,s)'),
        ('Estabilidad BIBO', 'bibo(expr,s,right)'),
        ('Respuesta al impulso', 'impulse_response(expr,s,right)'),
        ('Respuesta al escalón', 'step_response(expr,s,right)'),
    )),
    ('Espacio de estados', (
        ('Modelo continuo A, B, C, D', 'ss(A,B,C,D)'),
        ('Modelo discreto con período', 'ss(A,B,C,D,T)'),
        ('Modelo de estados a transferencia', 'ss2tf(expr,entrada,salida)'),
        ('Transferencia continua a estados', 'tf2ss(expr,s)'),
        ('Transferencia discreta a estados', 'tf2ss(expr,z,T)'),
    )),
    ('Convolución y correlación', (
        ('Convolución continua causal', 'convolve(expr,h,t)'),
        ('Convolución continua bilateral', 'convolve(expr,h,t,bilateral)'),
        ('Correlación continua bilateral', 'correlate(expr,y,t)'),
        ('Correlación continua periódica', 'correlate(expr,y,t,T)'),
        ('Convolución discreta de registros', 'convolve_samples(expr,h)'),
        ('Correlación discreta de registros', 'correlate_samples(expr,y)'),
    )),
    ('Laplace', (
        ('Laplace unilateral', 'laplace(expr,t,s)'),
        ('Laplace bilateral', 'laplace(expr,t,s,bilateral)'),
        ('Laplace inversa con ROC de origen', 'inverse_laplace(expr,s,t)'),
        ('Laplace inversa con línea interior', 'inverse_laplace(expr,s,t,sigma)'),
    )),
    ('Transformada Z', (
        ('Z directa bilateral', 'z_transform(expr,n,z)'),
        ('Z directa con soporte explícito', 'z_transform(expr,n,z,inicio,fin)'),
        ('Z inversa con ROC de origen', 'inverse_z_transform(expr,z,n)'),
        ('Z inversa exterior', 'inverse_z_transform(expr,z,n,right)'),
        ('Z inversa interior', 'inverse_z_transform(expr,z,n,left)'),
        ('Z inversa por radio', 'inverse_z_transform(expr,z,n,radio)'),
    )),
    ('Hiperbólicas', tuple((name, f'{name}(x)') for name in
                          ('sinh', 'cosh', 'tanh', 'sech', 'csch', 'coth', 'asinh', 'acosh', 'atanh', 'asech', 'acsch', 'acoth'))),
)


class CasCommandDialog(QDialog):
    def __init__(self, parent, on_insert, on_help=None):
        super().__init__(parent)
        self.on_insert = on_insert
        self.setWindowTitle('Comandos del CAS')
        self.resize(620, 475)
        root = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Buscar comando o sintaxis…')
        self.search.setAccessibleName('Buscar comandos del CAS')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.populate)
        self.search.returnPressed.connect(self.insert_selected)
        root.addWidget(self.search)
        self.commands = QTreeWidget()
        self.commands.setHeaderLabels(['Operación', 'Sintaxis'])
        self.commands.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.commands.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.commands.setColumnWidth(0, 250)
        self.commands.setAccessibleName('Plantillas de comandos CAS')
        self.commands.itemActivated.connect(self.insert_selected)
        self.commands.currentItemChanged.connect(self.update_selection)
        root.addWidget(self.commands, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText('Cerrar')
        buttons.rejected.connect(self.reject)
        self.insert_button = QPushButton('Insertar comando')
        self.insert_button.setObjectName('primary')
        self.insert_button.setAutoDefault(False)
        buttons.addButton(self.insert_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.insert_button.clicked.connect(self.insert_selected)
        if on_help is not None:
            help_button = buttons.addButton('Guía de argumentos', QDialogButtonBox.ButtonRole.HelpRole)
            help_button.setAutoDefault(False)
            help_button.clicked.connect(lambda: (self.close(), on_help()))
        root.addWidget(buttons)
        self.populate('')

    def open(self):
        self.search.clear()
        super().open()
        self.search.setFocus()

    def populate(self, value):
        words = normalize(value).split()
        self.commands.clear()
        first = None
        preferred = None
        for group, records in GROUPS:
            entries = [(name, template) for name, template in records
                       if all(word in normalize(f'{group} {name} {template}') for word in words)]
            if not entries:
                continue
            branch = QTreeWidgetItem([group])
            branch.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.commands.addTopLevelItem(branch)
            for name, template in entries:
                item = QTreeWidgetItem([name, template])
                item.setData(0, Qt.ItemDataRole.UserRole, template)
                item.setToolTip(1, template)
                branch.addChild(item)
                if first is None:
                    first = item
                if words and preferred is None and all(word in normalize(f'{name} {template}') for word in words):
                    preferred = item
            branch.setExpanded(bool(words) or group == 'Álgebra')
        if first is not None:
            self.commands.setCurrentItem(preferred or first)
        self.update_selection()

    def update_selection(self, *_):
        item = self.commands.currentItem()
        self.insert_button.setEnabled(item is not None and bool(item.data(0, Qt.ItemDataRole.UserRole)))

    def insert_selected(self, *_):
        item = self.commands.currentItem()
        template = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if template:
            self.accept()
            self.on_insert(template)
