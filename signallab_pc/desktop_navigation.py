"""Navigation available beside every document."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QScrollArea, QSizePolicy, QStyle, QToolButton, QVBoxLayout, QWidget

from .design import icon
from .theme_tokens import AREA_COLORS, COLORS
from .tool_catalog import AREAS


SHORT_NAMES = {
    'signals': 'Señales', 'systems': 'Sistemas LTI', 'filters': 'Filtros',
    'spectra': 'Fourier', 'sampling': 'Muestreo', 'transforms': 'Transformadas', 'numerical': 'Numérico',
    'random': 'Aleatorias', 'communications': 'Comunicaciones', 'rf': 'RF y microondas', 'experimental': 'Instrumentos / SDR',
}


class DesktopNavigation(QScrollArea):
    def __init__(self, window):
        super().__init__()
        self.setObjectName('desktopNavigation')
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        content = QWidget()
        content.setObjectName('desktopNavigationBody')
        layout = QVBoxLayout(content)
        layout.setContentsMargins(5, 7, 5, 6)
        layout.setSpacing(2)
        self.buttons = {}
        self.icons_only = False
        self.section_labels = []
        routes = [(None, 'Inicio', 'Ver todas las áreas de trabajo', 'home', 'Inicio')]
        routes.append(('workflows', 'Constructor de flujos', 'Encadenar cálculos y repetirlos con otras entradas', 'workflow', 'Flujos'))
        studio = getattr(window, 'studio_enabled', False)
        if studio:
            routes.insert(1, ('explore', 'Explorar', 'Buscar herramientas y acciones · Ctrl+K', 'search', 'Explorar'))
            routes.insert(2, ('project', 'Proyecto', 'Sesión y documentos abiertos', 'folder', 'Proyecto'))
            routes.extend([('experimental', 'Equipos', 'Instrumentos, SDR y registros experimentales', 'sdr', 'Equipos'),
                           ('library', 'Biblioteca', 'Guías, ejemplos y fórmulas', 'book', 'Biblioteca')])
        routes += [(*area, SHORT_NAMES.get(area[0], area[1])) for area in AREAS
                   if not studio or area[0] != 'experimental']
        routes.append(('cas', 'Calculadora CAS', 'Álgebra y cálculo simbólico', 'calculator', 'Calculadora CAS'))
        for key, title, description, symbol, short_name in routes:
            if key in (None, 'signals'):
                section = QLabel('ACTIVIDAD' if key is None else 'DISCIPLINAS')
                section.setObjectName('navigationSection')
                layout.addWidget(section)
                self.section_labels.append(section)
            button = QToolButton()
            button.setObjectName('desktopNavigationButton')
            button.setText(short_name)
            button.setAccessibleName(title)
            button.setToolTip(title + ' · ' + description if key else description)
            button.setCheckable(key not in ('workflows', 'explore', 'project', 'cas'))
            button.setIconSize(QSize(18, 18))
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            if key == 'workflows':
                button.clicked.connect(window.open_flow_builder)
            elif key == 'explore':
                button.clicked.connect(window.focus_tool_search)
            elif key in ('project', 'library', 'cas'):
                button.clicked.connect(lambda checked=False, name=key: window.command_actions[name].trigger())
            else:
                button.clicked.connect(lambda checked=False, area=key: window.show_area(area))
            layout.addWidget(button)
            self.buttons[key] = (button, symbol)
        layout.addStretch()
        self.setWidget(content)
        self.refresh_theme()
        self.adapt(1200, 800)

    def install_compact_action(self, menu):
        window = self.window()
        self.icons_only = window.settings.value('studio/icons-only', False, type=bool)
        action = menu.addAction('Mostrar solo iconos en la navegación')
        action.setCheckable(True)
        action.setChecked(self.icons_only)

        def toggle(enabled):
            self.icons_only = enabled
            window.settings.setValue('studio/icons-only', enabled)
            self.adapt(window.width(), window.height())

        action.toggled.connect(toggle)
        self.compact_action = action

    def adapt(self, width, height):
        # The desktop rail uses horizontal rows. Narrow windows keep direct
        # icon access without spending a column on truncated text.
        compact = width < 1070 or self.icons_only
        button_height = 27 if height < 570 or QApplication.instance().property('compactControls') else 33
        shape = compact, button_height
        if getattr(self, '_shape', None) != shape:
            self._shape = shape
            style = Qt.ToolButtonStyle.ToolButtonIconOnly if compact else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            for label in self.section_labels:
                label.setVisible(not compact)
            for button, _ in self.buttons.values():
                button.setToolButtonStyle(style)
                button.setProperty('railCompact', compact)
                button.style().unpolish(button)
                button.style().polish(button)
                button.setFixedHeight(button_height)

        # Qt accounts for styled borders and viewport margins in the maximum viewport.
        self.ensurePolished()
        viewport_insets = self.width() - self.maximumViewportSize().width()
        content_width = self.widget().minimumSizeHint().width()
        scrollbar_width = self.verticalScrollBar().sizeHint().width()
        scrollbar_spacing = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollView_ScrollBarSpacing, None, self)
        required = content_width + viewport_insets + scrollbar_width + max(0, scrollbar_spacing)
        rail_width = max(48 if compact else 169, required)
        if self.minimumWidth() != rail_width:
            self.setFixedWidth(rail_width)

    def select(self, area, *, catalog=False, activity=None):
        for key, (button, _) in self.buttons.items():
            button.setChecked(key == activity if activity else key == area and (key is not None or catalog))

    def refresh_theme(self):
        for key, (button, symbol) in self.buttons.items():
            button.setIcon(icon(symbol, AREA_COLORS.get(key, COLORS['accent'])))
