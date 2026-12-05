"""Navigation available beside every document."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QScrollArea, QSizePolicy, QStyle, QToolButton, QVBoxLayout, QWidget

from .design import icon
from .theme_tokens import AREA_COLORS, COLORS
from .tool_catalog import AREAS


SHORT_NAMES = {
    'signals': 'Señales', 'systems': 'Sistemas', 'filters': 'Filtros',
    'spectra': 'Fourier', 'sampling': 'Muestreo', 'transforms': 'Transformadas', 'numerical': 'Numérico',
    'random': 'Aleatorias', 'communications': 'Comunic.', 'rf': 'RF', 'experimental': 'SDR',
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
        layout.setContentsMargins(6, 10, 6, 8)
        layout.setSpacing(3)
        self.buttons = {}
        routes = [(None, 'Inicio', 'Ver todas las áreas de trabajo', 'home', 'Inicio')]
        routes.append(('workflows', 'Constructor de flujos', 'Encadenar cálculos y repetirlos con otras entradas', 'workflow', 'Flujos'))
        routes += [(*area, SHORT_NAMES.get(area[0], area[1])) for area in AREAS]
        for key, title, description, symbol, short_name in routes:
            button = QToolButton()
            button.setObjectName('desktopNavigationButton')
            button.setText(short_name)
            button.setAccessibleName(title)
            button.setToolTip(title + ' · ' + description if key else description)
            button.setCheckable(key != 'workflows')
            button.setIconSize(QSize(23, 23))
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            if key == 'workflows':
                button.clicked.connect(window.open_flow_builder)
            else:
                button.clicked.connect(lambda checked=False, area=key: window.show_area(area))
            layout.addWidget(button)
            self.buttons[key] = (button, symbol)
        layout.addStretch()
        self.setWidget(content)
        self.refresh_theme()
        self.adapt(1200, 800)

    def adapt(self, width, height):
        compact = width < 930 or height < 640
        button_height = 30 if height < 400 else 36 if height < 530 else 40 if compact else 55
        show_flows_label = width >= 740
        shape = compact, button_height, show_flows_label
        if getattr(self, '_shape', None) != shape:
            self._shape = shape
            style = Qt.ToolButtonStyle.ToolButtonIconOnly if compact else Qt.ToolButtonStyle.ToolButtonTextUnderIcon
            for key, (button, _) in self.buttons.items():
                show_text_only = compact and key == 'workflows' and show_flows_label
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly if show_text_only else style)
                button.setFixedHeight(button_height)

        # Qt accounts for styled borders and viewport margins in the maximum viewport.
        self.ensurePolished()
        viewport_insets = self.width() - self.maximumViewportSize().width()
        content_width = self.widget().minimumSizeHint().width()
        scrollbar_width = self.verticalScrollBar().sizeHint().width()
        scrollbar_spacing = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollView_ScrollBarSpacing, None, self)
        required = content_width + viewport_insets + scrollbar_width + max(0, scrollbar_spacing)
        rail_width = max(55 if compact else 94, required)
        if self.minimumWidth() != rail_width:
            self.setFixedWidth(rail_width)

    def select(self, area, *, catalog=False):
        for key, (button, _) in self.buttons.items():
            button.setChecked(key == area and (key is not None or catalog))

    def refresh_theme(self):
        for key, (button, symbol) in self.buttons.items():
            button.setIcon(icon(symbol, AREA_COLORS.get(key, COLORS['accent'])))
