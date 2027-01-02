"""Responsive catalog with direct access to tools and recent work."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from .design import icon
from .theme_tokens import AREA_COLORS, COLORS
from .tool_catalog import AREAS, AREA_BY_ID, BY_KEY, DETAILS_BY_KEY, ENTRIES
from .tool_search import find_tools
from .workspaces import ROUTES


SHORTCUTS = (('basic', 'generate'), ('system_analysis', 0), ('course_tools', 'fir'), ('fourier', 0))


def label(text, name):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(True)
    return widget


class CatalogCard(QPushButton):
    def __init__(self, title, summary, symbol, area, callback, *, role='toolLink'):
        super().__init__()
        self.area = area
        self.symbol = symbol
        self.setObjectName(role)
        self.setAccessibleName(title)
        self.setAccessibleDescription(summary)
        self.setToolTip(summary or title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        size_policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        size_policy.setHeightForWidth(True)
        self.setSizePolicy(size_policy)
        self.setMinimumWidth(0)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 9, 12, 9)
        row.setSpacing(12)
        self.mark = QLabel()
        self.mark.setObjectName('catalogMark')
        self.mark.setFixedSize(36, 36)
        self.mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignVCenter)
        column = QVBoxLayout()
        column.setSpacing(2)
        self.title = label(title, 'linkTitle')
        self.summary = label(summary, 'catalogSummary')
        column.addWidget(self.title)
        column.addWidget(self.summary)
        row.addLayout(column, 1)
        self.arrow = label('›', 'linkArrow')
        self.arrow.setWordWrap(False)
        row.addWidget(self.arrow)
        for child in self.findChildren(QLabel):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.summary.setVisible(bool(summary))
        self.clicked.connect(callback)
        self.refresh_theme()

    def minimumSizeHint(self):
        return QSize(0, 38)

    def sizeHint(self):
        return QSize(245, self.heightForWidth(245))

    def heightForWidth(self, width):
        row = self.layout()
        margins = row.contentsMargins()
        text_width = max(30, width - margins.left() - margins.right()
                         - self.mark.width() - self.arrow.sizeHint().width() - 2 * row.spacing())
        title_height = self.title.heightForWidth(text_width)
        summary_height = 0
        if not self.summary.isHidden():
            summary_height = self.summary.heightForWidth(text_width) + 3
        return max(38, margins.top() + margins.bottom() + max(self.mark.height(),title_height + summary_height) + 2)

    def refresh_theme(self):
        color = AREA_COLORS.get(self.area, COLORS['accent'])
        tint = QColor(color)
        self.mark.setStyleSheet(
            f'background:rgba({tint.red()},{tint.green()},{tint.blue()},30);border-radius:10px;'
        )
        self.mark.setPixmap(icon(self.symbol, color).pixmap(22, 22))


class CardGrid(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('catalogRows')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        self.cards = []
        self.columns = 1

    def arrange(self, cards, columns):
        if self.cards == cards and self.columns == columns:
            return
        for index in range(self.grid.count() - 1, -1, -1):
            self.grid.takeAt(index)
        for column in range(max(self.columns, columns)):
            self.grid.setColumnStretch(column, int(column < columns))
        self.cards = list(cards)
        self.columns = columns
        for index, card in enumerate(cards):
            row, column = divmod(index, columns)
            self.grid.addWidget(card, row, column)


class CatalogSection(QWidget):
    def __init__(self, title):
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(5)
        self.heading = label(title, 'catalogSectionTitle')
        box.addWidget(self.heading)
        self.cards = CardGrid()
        self.shown_cards = []
        box.addWidget(self.cards)


class ToolBrowser(QScrollArea):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.area = None
        self.setObjectName('catalogScroll')
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.content.setObjectName('catalogCanvas')
        self.setWidget(self.content)
        self.groups = QVBoxLayout(self.content)
        self.groups.setContentsMargins(18, 13, 18, 18)
        self.groups.setSpacing(13)

        self.hero = QFrame()
        self.hero.setObjectName('welcomeCard')
        header = QVBoxLayout(self.hero)
        header.setContentsMargins(16, 12, 16, 14)
        header.setSpacing(10)
        introduction = QVBoxLayout()
        introduction.setSpacing(8)
        self.title = label('Herramientas de ingeniería', 'welcomeTitle')
        self.description = label(f'{len(DETAILS_BY_KEY)} operaciones de cálculo en {len(AREAS)} disciplinas.', 'catalogIntro')
        introduction.addWidget(self.title)
        introduction.addWidget(self.description)
        self.flow_builder = QPushButton('Constructor de flujos…')
        self.flow_builder.setIcon(icon('workflow', COLORS['accent']))
        self.flow_builder.setToolTip('Armá, guardá o repetí una secuencia de cálculos.')
        self.flow_builder.clicked.connect(window.open_flow_builder)
        if window.studio_enabled:
            from .wrapping_row import WrappingRow
            from .studio_shell import recent_sessions
            self.session_actions = WrappingRow()
            for key in ('new-session', 'open', 'import', 'recover'):
                action = window.command_actions[key]
                button = QPushButton(action.icon(), action.text())
                button.setToolTip(action.toolTip())
                button.clicked.connect(action.trigger)
                self.session_actions.flow.addWidget(button)
            self.recent_sessions = QPushButton('Sesiones recientes')
            self.recent_sessions.setMenu(recent_sessions(window, self.recent_sessions))
            self.session_actions.flow.addWidget(self.recent_sessions)
            self.session_actions.flow.addWidget(self.flow_builder)
            introduction.addWidget(self.session_actions)
        else:
            introduction.addWidget(self.flow_builder, 0, Qt.AlignmentFlag.AlignLeft)
        self.home_search = QLineEdit()
        self.home_search.setObjectName('homeSearch')
        self.home_search.setAccessibleName('Filtrar las herramientas de esta área')
        self.home_search.setPlaceholderText('Filtrar en esta área…')
        self.home_search.setClearButtonEnabled(True)
        self.search_icon = self.home_search.addAction(icon('search'), QLineEdit.ActionPosition.LeadingPosition)
        introduction.addWidget(self.home_search)
        header.addLayout(introduction)
        self.groups.addWidget(self.hero)

        self.favorites = CatalogSection('Favoritos')
        self.groups.addWidget(self.favorites)
        from .command_palette import TOOL_COMMANDS, commands
        self.labs = CatalogSection('Herramientas')
        self.groups.addWidget(self.labs)
        self.lab_cards = {}
        for choice in commands():
            key = choice.target[1]
            if key in TOOL_COMMANDS:
                action = window.command_actions[key]
                self.lab_cards[choice] = CatalogCard(choice.title, choice.detail, choice.symbol,
                                                     TOOL_COMMANDS[key], action.trigger)
        self.quick = CatalogSection('Accesos directos')
        self.groups.addWidget(self.quick)
        self.areas = CatalogSection('Áreas de trabajo')
        self.area_cards = [
            CatalogCard(title, description, symbol, key, lambda checked=False, area=key: window.show_area(area),
                        role='catalogArea')
            for key, title, description, symbol in AREAS
        ]
        self.groups.addWidget(self.areas)

        self.search_results = CatalogSection('Coincidencias')
        self.hits = []
        self.groups.addWidget(self.search_results)
        self.empty = label('No hay coincidencias en esta área.', 'catalogIntro')
        self.groups.addWidget(self.empty)
        self.search_global = QPushButton('Buscar en todas las áreas')
        self.search_global.clicked.connect(lambda: self.window.focus_tool_search(self.home_search.text()))
        self.groups.addWidget(self.search_global, 0, Qt.AlignmentFlag.AlignLeft)
        self.sections = {}
        self._mounted_areas = set()
        self.groups.addStretch()
        self.home_search.textChanged.connect(self.apply_query)
        self.home_search.returnPressed.connect(self.open_search_match)
        self.select_area(None)

    def mount_area(self, area):
        if area in self._mounted_areas or area is None:
            return
        for entry in ENTRIES:
            if entry['area'] != area:
                continue
            key = area, entry['section']
            if key not in self.sections:
                section = CatalogSection(entry['section'])
                self.sections[key] = section, []
                self.groups.insertWidget(self.groups.count() - 1, section)
            _, links = self.sections[key]
            links.append((entry, self.tool_link(entry)))
        self._mounted_areas.add(area)

    def tool_link(self, entry, *, role='toolLink', key=None):
        _, area, _, symbol = AREA_BY_ID[entry['area']]
        callback = (lambda: self.window.open_tool(ROUTES[key])) if key else (lambda: self.open_entry(entry))
        title = DETAILS_BY_KEY[key]['title'] if key is not None else entry['title']
        summary = entry['summary'] if role == 'toolLink' else area if key is not None else ''
        return CatalogCard(title, summary, symbol, entry['area'], callback, role=role)

    def refresh_shortcuts(self):
        favorite = tuple(self.window.favorite_tools)
        recent = tuple(key for key in self.window.recent_tools if key not in favorite)
        keys = recent or (() if favorite else SHORTCUTS)
        self.quick.heading.setText('Herramientas recientes' if recent else 'Accesos directos')
        self.set_shortcuts(self.favorites, favorite, 'favoriteShortcut', exact=True)
        self.set_shortcuts(self.quick, keys, 'catalogShortcut', exact=bool(recent))
        self.show_home_sections()

    def set_shortcuts(self, section, keys, role, *, exact):
        signature = (keys, exact)
        if signature == getattr(section, 'shortcut_signature', None):
            return
        for card in section.shown_cards:
            card.hide()
            card.deleteLater()
        section.shortcut_signature = signature
        section.shown_cards = [self.tool_link(BY_KEY[key], role=role, key=key if exact else None) for key in keys]

    def show_home_sections(self):
        at_home = self.area is None and not self.home_search.text().strip()
        self.areas.setVisible(at_home)
        for section in (self.favorites, self.quick):
            section.setVisible(at_home and bool(section.shown_cards))

    def select_area(self, area):
        self.area = area
        self.mount_area(area)
        catalog = area is None
        self.flow_builder.setVisible(catalog)
        self.home_search.setVisible(not catalog or self.window.studio_enabled)
        if self.window.studio_enabled:
            self.session_actions.setVisible(catalog)
            self.home_search.setPlaceholderText('Buscar por nombre, sigla o expresión…' if catalog else 'Filtrar en esta área…')
        self.title.setText(('Inicio' if self.window.studio_enabled else 'Herramientas de ingeniería') if catalog else AREA_BY_ID[area][1])
        self.description.setText('' if catalog and self.window.studio_enabled else
                                 f'{len(DETAILS_BY_KEY)} operaciones de cálculo en {len(AREAS)} disciplinas.' if catalog else AREA_BY_ID[area][2])
        self.description.setVisible(bool(self.description.text()))
        self.refresh_shortcuts()
        if self.home_search.text():
            self.home_search.clear()
        else:
            self.apply_query('')

    def open_entry(self, entry):
        self.window.open_workflow(entry)

    def apply_query(self, text):
        from .tool_search import tokens
        query = text.strip()
        self.show_home_sections()
        terms = tokens(query)
        matches = []
        for choice, card in self.lab_cards.items():
            score = choice.search_rank(terms) if query else (0, 0, 0)
            show = (self.area is None or self.area == card.area) and score is not None
            card.setVisible(show)
            if show:
                matches.append((score, card))
        matches.sort(key=lambda match: match[0])
        self.lab_score = matches[0][0] if matches else None
        self.labs.shown_cards = [card for _, card in matches]
        self.labs.setVisible(bool(matches))
        hits = find_tools(query, area=self.area) if query else []
        if hits != self.hits:
            for card in self.search_results.shown_cards:
                card.hide()
                card.deleteLater()
            self.hits = hits
            cards = []
            for hit in hits:
                symbol = AREA_BY_ID[hit.area][3]
                card = CatalogCard(hit.title, hit.summary, symbol, hit.area,
                                   lambda checked=False, match=hit: self.window.open_tool_search(match.key, match.settings, match.field))
                cards.append(card)
            self.search_results.shown_cards = cards
        self.search_results.setVisible(bool(hits))
        for (area, topic), (section, links) in self.sections.items():
            shown = [link for _, link in links] if area == self.area and not query else []
            for _, link in links:
                link.setVisible(link in shown)
            section.shown_cards = shown
            section.setVisible(bool(shown))
        empty = bool(query) and not hits and not self.labs.shown_cards
        self.empty.setVisible(empty)
        self.search_global.setVisible(empty)
        self.adapt_grid()
        self.verticalScrollBar().setValue(0)

    def adapt_grid(self):
        width = self.viewport().width()
        area_columns = 3 if width >= 940 else 2 if width >= 570 else 1
        tool_columns = 2 if width >= 670 else 1
        self.areas.cards.arrange(self.area_cards, area_columns)
        self.labs.cards.arrange(self.labs.shown_cards, tool_columns)
        shortcut_columns = 4 if width >= 1000 else area_columns
        for section in (self.favorites, self.quick):
            section.cards.arrange(section.shown_cards, shortcut_columns)
        for section, _ in self.sections.values():
            section.cards.arrange(section.shown_cards, tool_columns)
        self.search_results.cards.arrange(self.search_results.shown_cards, tool_columns)

    def open_search_match(self):
        if self.lab_score is not None and self.home_search.text().strip() and (
                not self.hits or self.lab_score < self.hits[0].score):
            self.labs.shown_cards[0].click()
            return
        if self.hits:
            first = self.hits[0]
            self.window.open_tool_search(first.key, first.settings, first.field)

    def refresh_theme(self):
        self.search_icon.setIcon(icon('search'))
        for card in self.findChildren(CatalogCard):
            card.refresh_theme()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'sections'):
            self.adapt_grid()
