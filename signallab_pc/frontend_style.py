"""Shared styling for the desktop, tool forms and result surfaces."""
from PySide6.QtWidgets import QApplication

from .theme_tokens import colorize

STYLE='''
QWidget {font-size:10pt;}
QDialog {background:@window@;border-radius:@panelRadius@;}
QMenu {border-radius:@controlRadius@;padding:5px;}
QMenu::item,QMenuBar::item {border-radius:@controlRadius@;}
QDockWidget {background:@panel@;border:1px solid @border@;border-radius:@panelRadius@;}
QDockWidget::title {border-top-left-radius:@panelRadius@;border-top-right-radius:@panelRadius@;}
QMainWindow::separator {background:@window@;width:7px;height:7px;}
QMainWindow::separator:hover {background:@accent@;}
QToolButton:pressed,QPushButton:pressed {background:@selected@;}
QToolButton:checked {background:@selected@;border-color:@accent@;}
QMainWindow,QWidget#desktop {background:@window@;}
QWidget#documentHeading {background:@window@;border-bottom:1px solid @rule@;}
QLabel#pageTitle {font-size:16pt;font-weight:700;}
QLabel#pageTitle[shortHeader="true"] {font-size:13pt;}
QToolButton#documentArea {text-align:left;color:@accent@;font-size:9pt;font-weight:600;border:1px solid transparent;border-radius:@controlRadius@;padding:1px 5px;}
QToolButton#documentArea:hover {background:@hover@;}
QLabel#brand {font-size:19pt;}
QMenuBar {background:@window@;padding:2px 10px;}
QToolButton {border-radius:@controlRadius@;padding:4px 7px;}
QPushButton {border-radius:@controlRadius@;padding:4px 9px;min-height:17px;}
QPushButton#primary,QPushButton[primaryAction="true"] {border-radius:@controlRadius@;padding:5px 15px;font-weight:700;}
QToolButton#contextHelp {border:1px solid @rule@;border-radius:@controlRadius@;background:@panel@;padding:4px 8px;}
QToolButton#favoriteTool {border:1px solid @rule@;border-radius:@controlRadius@;background:@panel@;padding:4px;}
QToolButton#favoriteTool:hover,QToolButton#favoriteTool:focus {border-color:@amber@;}
QToolButton#favoriteTool:checked {border-color:@amber@;background:@selected@;}
QToolButton#resultLayoutAction {border:1px solid @rule@;border-radius:@controlRadius@;background:@panel@;padding:4px 7px;}
QToolButton#resultLayoutAction:checked {background:@selected@;border-color:@accent@;}
QLineEdit[clockInput="true"]:read-only {background:@panel@;color:@muted@;}
QLineEdit:focus,QComboBox:focus {border:1px solid @accent@;}
QWidget#documentStrip,QTabBar#documents {background:@chrome@;}
QWidget#documentStrip {border-bottom:1px solid @border@;}
QTabBar#documents {padding:0 2px;}
QToolButton#documentIndex {border:1px solid transparent;padding:3px 7px;}
QToolButton#documentIndex:hover,QToolButton#documentIndex:focus {border-color:@accent@;background:@hover@;}
QToolButton#documentIndex::menu-indicator {image:none;width:0;}
QLabel#desktopStatus {color:@muted@;padding:0 9px;border-left:1px solid @rule@;}
QLabel#calculationStatus {color:@muted@;padding:0 6px;}
QStackedWidget#documentStack {background:transparent;}
QLabel#workspaceSection {color:@text@;font-size:9pt;font-weight:700;padding:4px 0;border-bottom:1px solid @rule@;}
QLabel#instrumentStatus,QLabel#casWorksheetStatus {background:@chrome@;color:@muted@;border:1px solid @rule@;padding:4px 7px;}
QLabel#instrumentStatus[workflowIssue="true"] {background:@input@;color:@text@;border:1px solid @amber@;border-left:5px solid @amber@;font-weight:600;}
QLabel#workflowIssueCount {background:@amber@;color:@input@;padding:5px 9px;font-weight:700;border-radius:@controlRadius@;}
QLabel#workflowFieldIssue {color:@amber@;font-weight:600;border-left:3px solid @amber@;padding:3px 6px;}
QPushButton#workflowIssueJump {border:2px solid @amber@;color:@amber@;font-weight:700;}
QPushButton#workflowIssueJump:hover {background:@hover@;}
QTextBrowser#casWorksheetReport {background:@report@;border:1px solid @rule@;border-radius:@panelRadius@;padding:4px;}
QGraphicsView#workflowCanvas {background:@report@;border:1px solid @border@;border-radius:@panelRadius@;}
QDialog#workflowEditor {background:@window@;}
QWidget#workflowCatalog,QWidget#workflowInspector {background:@chrome@;}
QTabBar#documents::tab {color:@muted@;border:1px solid transparent;border-bottom:2px solid transparent;border-top-left-radius:@controlRadius@;border-top-right-radius:@controlRadius@;padding:5px 11px;min-width:65px;margin:3px 2px 0 0;}
QTabBar#documents::scroller {width:46px;}
QTabBar#documents QToolButton::left-arrow,QTabBar#documents QToolButton::right-arrow {width:12px;height:12px;}
QTabBar#documents::tab:selected {color:@text@;background:@selected@;font-weight:700;border-bottom-color:@accent@;}
QTabBar#documents QToolButton#documentClose {background:transparent;border:0;border-radius:@controlRadius@;padding:0;}
QTabBar#documents QToolButton#documentClose:hover {background:@selected@;}
QTabWidget::pane {border:0;background:transparent;}
QTabBar::tab {border:0;background:transparent;border-radius:@controlRadius@;padding:5px 8px;margin:0 2px 3px 0;}
QTabBar::tab:selected {background:@selected@;border:0;color:@text@;}
QFrame#inputSurface QScrollArea > QWidget > QWidget {background:transparent;}
QWidget#workspaceInputForm,QWidget#workspaceInputForm > QWidget {background:transparent;}
QWidget#workflowTray {background:@panel@;border:1px solid @rule@;border-radius:@controlRadius@;}
QLabel#variantCaption {color:@muted@;font-size:9pt;font-weight:600;padding-left:2px;}
QComboBox#workflowChoice,QToolButton#workflowCompactChoice {
    background:@input@;color:@text@;border:1px solid @border@;border-radius:@controlRadius@;
    padding:3px 25px 3px 7px;min-height:16px;font-weight:600;
}
QComboBox#workflowChoice::drop-down {subcontrol-origin:border;subcontrol-position:right center;width:26px;border:0;}
QToolButton#workflowCompactChoice::menu-indicator {subcontrol-origin:padding;subcontrol-position:right center;right:8px;width:12px;height:12px;}
QLabel#workflowFixed {color:@text@;min-height:16px;padding:3px 7px 3px 1px;font-weight:600;}
QToolButton#variantCopyButton {background:transparent;color:@accent@;border:1px solid transparent;border-radius:@controlRadius@;padding:5px 9px;min-height:16px;}
QToolButton#advancedOptions {background:@input@;border:1px solid @border@;border-radius:@controlRadius@;padding:6px 10px;}
QToolButton#advancedOptions:hover,QToolButton#advancedOptions:checked {background:@selected@;color:@text@;}
QToolButton#advancedOptions:focus {border-color:@accent@;}
QComboBox#workflowChoice:hover,QComboBox#workflowChoice:focus,QComboBox#workflowChoice:on,
QToolButton#workflowCompactChoice:hover,QToolButton#workflowCompactChoice:focus,
QToolButton#variantCopyButton:hover,QToolButton#variantCopyButton:focus {background:@selected@;border-color:@accent@;}
QComboBox#workflowChoice:disabled {background:@chrome@;color:@disabled@;border-color:@rule@;}
QComboBox#workflowChoice::down-arrow:disabled {image:none;}
QMenu#variantMenu::item {padding:6px 18px 6px 25px;}
QMenu#variantMenu::indicator {width:14px;height:14px;}
QMenu#variantMenu::item:disabled {color:@accent@;background:@chrome@;padding:5px 16px 5px 10px;font-weight:700;}
QWidget#toolWorkspace {background:transparent;}
QLabel#surfaceTitle {font-size:11pt;font-weight:700;color:@text@;}
QLabel[parameterLabel="true"] {color:@muted@;}
QFrame#inputSurface QLabel#surfaceTitle {color:@accent@;}
QLabel#surfaceCaption {font-size:9pt;color:@muted@;}
QLabel[resultStale="true"] {color:@amber@;}
QLabel#resultEmpty {font-size:11pt;color:@muted@;padding:16px;}
QLabel#inputGridPreview {color:@accent@;background:@input@;border:1px solid @rule@;border-radius:@controlRadius@;padding:5px 8px;}
QWidget#resultActionBar {background:transparent;}
QWidget#resultActionBar QPushButton,QWidget#resultActionBar QToolButton {min-height:18px;border-radius:@controlRadius@;padding:6px 8px;font-size:9pt;}
QWidget#resultActionBar QPushButton:disabled {border:1px solid @rule@;background:transparent;color:@disabled@;}
QToolButton#plotLauncher,QPushButton#plotLauncher {background:@selected@;border:1px solid @border@;padding:6px 10px;}
QTabWidget#workspaceModes > QTabBar::tab {padding:7px 15px;font-weight:600;}
QTextBrowser#resultReport {border:1px solid @rule@;border-radius:@panelRadius@;background:@report@;padding:5px;}
QTableWidget,QTableView,QPlainTextEdit {border:1px solid @rule@;border-radius:@panelRadius@;}
QHeaderView::section {padding:5px 7px;}
QTableView#resultValues QHeaderView::section:vertical {padding:3px 8px;}
QToolButton#resultPageStep {border:1px solid @rule@;background:@panel@;border-radius:@controlRadius@;padding:8px;}
QToolButton#resultPageStep:hover,QToolButton#resultPageStep:focus {border-color:@accent@;}
QPushButton#resultTableCopy {padding-right:24px;}
QPushButton#resultTableCopy::menu-indicator {subcontrol-origin:padding;subcontrol-position:right center;right:7px;}
QScrollBar:vertical {width:10px;background:transparent;}
QScrollBar::handle:vertical {border:2px solid transparent;border-radius:@controlRadius@;background:@disabled@;}
QDockWidget::title {padding:6px 9px;font-size:10pt;font-weight:700;color:@text@;background:@panel@;border:0;}
QScrollArea#catalogScroll,QWidget#catalogCanvas {background:@window@;}
QFrame#welcomeCard {background:@panel@;border:1px solid @border@;border-radius:@panelRadius@;}
QLabel#welcomeTitle {font-size:20pt;font-weight:700;}
QLabel#catalogIntro {color:@muted@;font-size:10pt;}
QLabel#catalogSectionTitle {color:@text@;font-size:12pt;font-weight:700;padding:3px 0;}
QWidget#catalogRows {background:transparent;border:0;}
QLineEdit#homeSearch {
    font-size:10pt;padding:9px 11px;
    border-radius:@controlRadius@;background:@input@;border:1px solid @border@;
}
QLineEdit#homeSearch:focus {border-color:@accent@;}
QPushButton#catalogArea,QPushButton#toolLink,QPushButton#catalogShortcut,QPushButton#favoriteShortcut {
    text-align:left;background:@panel@;border:1px solid @rule@;border-radius:@controlRadius@;padding:0;
}
QPushButton#catalogShortcut {background:@panel@;border-radius:@panelRadius@;}
QPushButton#favoriteShortcut {border-left:2px solid @amber@;}
QPushButton#catalogArea:hover,QPushButton#toolLink:hover,QPushButton#catalogShortcut:hover,QPushButton#favoriteShortcut:hover {
    background:@hover@;border-color:@accent@;
}
QPushButton#catalogArea:pressed,QPushButton#toolLink:pressed,QPushButton#catalogShortcut:pressed,QPushButton#favoriteShortcut:pressed {background:@selected@;}
QLabel#catalogMark {border:0;}
QLabel#linkTitle {font-size:11pt;font-weight:700;color:@text@;}
QLabel#catalogSummary {font-size:10pt;color:@muted@;}
QLabel#linkArrow {color:@accent@;font-size:16pt;}
QLabel#sectionTitle {font-size:10pt;font-weight:700;color:@muted@;padding:7px 9px 6px;border-bottom:1px solid @rule@;}
QStatusBar {border:0;padding:2px 10px;}
QToolBar#studioToolbar {background:@chrome@;border:0;border-bottom:1px solid @rule@;padding:5px 10px;spacing:6px;}
QLabel#studioBrand {font-size:14pt;font-weight:700;padding:0 8px 0 2px;}
QToolButton#applicationMenu,QToolButton#chromeAction,QToolButton#studioSearch {background:transparent;border:1px solid transparent;border-radius:@controlRadius@;padding:7px 9px;}
QToolButton#studioSearch {background:@panel@;border-color:@border@;color:@text@;}
QToolButton#applicationMenu:hover,QToolButton#chromeAction:hover,QToolButton#studioSearch:hover {background:@hover@;border-color:@accent@;color:@text@;}
QToolButton#applicationMenu::menu-indicator {image:none;width:0;}
QScrollArea#desktopNavigation,QWidget#desktopNavigationBody {background:@chrome@;}
QScrollArea#desktopNavigation {border-right:1px solid @rule@;}
QToolButton#desktopNavigationButton {
    border:1px solid transparent;border-left:2px solid transparent;border-radius:@controlRadius@;
    color:@muted@;font-size:10pt;font-weight:600;padding:3px 7px;text-align:left;
}
QToolButton#desktopNavigationButton[railCompact="true"] {padding:3px;text-align:center;}
QLabel#navigationSection {font-size:9pt;font-weight:600;color:@muted@;padding:7px 5px 3px;}
QToolButton#desktopNavigationButton:hover {background:@hover@;border-color:@accent@;color:@text@;}
QToolButton#desktopNavigationButton:checked {border-color:@accent@;background:@selected@;color:@text@;}
QToolButton#desktopNavigationButton:focus {border-color:@accent@;}
QDialog#commandPalette {background:@chrome@;border-radius:@panelRadius@;}
QLabel#searchTitle {font-size:20pt;font-weight:700;}
QLineEdit#commandSearch {font-size:11pt;padding:10px 12px;border-radius:@controlRadius@;}
QListWidget#commandResults {background:@window@;border:1px solid @rule@;border-radius:@panelRadius@;padding:4px;}
QLabel#commandHint {color:@muted@;font-size:9pt;padding:3px 2px;}
QFrame#inputSurface {background:@panel@;border:1px solid @border@;border-radius:@panelRadius@;}
QFrame#resultSurface {background:@panel@;border:1px solid @border@;border-radius:@panelRadius@;}
QFrame#inputSurface QLabel#surfaceTitle,QFrame#resultSurface QLabel#surfaceTitle {padding:3px 2px 7px;border-bottom:1px solid @rule@;}
QGroupBox {background:transparent;border:0;border-radius:0;padding:8px 0px;margin-top:16px;}
QGroupBox::title {left:0;color:@text@;font-size:10pt;}
QToolButton[segment="true"] {background:@input@;border:1px solid @rule@;border-radius:@controlRadius@;padding:4px 8px;}
QToolButton[segment="true"]:checked {background:@selected@;border:1px solid @accent@;font-weight:700;}
QWidget#resultViews QToolButton[segment="true"] {padding:3px 9px;border-radius:@controlRadius@;}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox {background:@input@;border:1px solid @border@;border-radius:@controlRadius@;padding:3px 7px;}
QAbstractSpinBox QLineEdit {background:transparent;border:0;padding:0;}
QLineEdit:hover,QComboBox:hover {border-color:@accent@;}
QWidget#resultActionDock {background:transparent;border:0;}
QWidget#resultActionDock QPushButton,QWidget#resultActionDock QToolButton {padding:5px 8px;border-radius:@controlRadius@;}
QWidget#resultActionDock QPushButton::menu-indicator {subcontrol-origin:padding;subcontrol-position:right center;right:6px;}
QWidget#resultActionDock QToolButton#plotLauncher[hasPlotChoices="true"] {padding-right:38px;text-align:left;}
QToolButton#plotLauncher,QPushButton#plotLauncher {background:@selected@;border:1px solid @accent@;font-weight:700;}
QSplitter::handle {background:@window@;border:0;}
QSplitter::handle:horizontal:hover {background:@accent@;border:2px solid @window@;border-radius:4px;}
QSplitter#toolSplit::handle:horizontal {background:@window@;border:2px solid @window@;border-radius:4px;}
QSplitter#toolSplit::handle:horizontal:hover {background:@accent@;}
QWidget#bandEdgesEditor {background:transparent;}
QLabel#bandEdgeBadge {background:@panel@;border-radius:@controlRadius@;font-weight:600;}
QLabel#bandEdgeBadge[bandRole="pass"] {color:@green@;border:1px solid @green@;}
QLabel#bandEdgeBadge[bandRole="stop"] {color:@amber@;border:1px solid @amber@;}
QLabel#bandStatus {color:@muted@;}
QWidget#libraryIndex {background:@panel@;border:1px solid @rule@;border-radius:@panelRadius@;}
QWidget#libraryArticle {background:@report@;border:1px solid @rule@;border-radius:@panelRadius@;}
QSplitter#librarySplit::handle {background:transparent;border:3px solid transparent;border-radius:@controlRadius@;}
QSplitter#librarySplit::handle:hover {background:@border@;}
QTreeWidget#libraryTopics::item {padding:2px 4px;}
QPushButton#guideChapter {background:@input@;border:1px solid @rule@;border-radius:@controlRadius@;padding:5px 9px;}
QPushButton#guideChapter:hover,QPushButton#guideChapter:focus {border-color:@accent@;}
QListWidget#savedResults {background:@input@;border:1px solid @rule@;border-radius:@controlRadius@;padding:4px;}
QLineEdit#resultHistorySearch {border-radius:@controlRadius@;}
QLabel#resultHistoryTitle {font-size:15pt;font-weight:600;color:@text@;}
QToolButton#formulaMenu,QToolButton#libraryOutline {background:@panel@;border-color:@border@;border-radius:@controlRadius@;padding:6px 21px 6px 9px;}
QToolButton#formulaMenu::menu-indicator,QToolButton#libraryOutline::menu-indicator {subcontrol-position:right center;right:6px;width:8px;}
QTextBrowser#formulaPreview {background:@report@;border:1px solid @rule@;border-radius:@controlRadius@;padding:2px;}
QToolButton#fieldSectionToggle {background:@input@;border:1px solid @border@;border-radius:@controlRadius@;padding:6px 8px;text-align:left;}
QToolButton#fieldSectionToggle:hover,QToolButton#fieldSectionToggle:checked {background:@selected@;}
QWidget#fieldSectionBody {background:@panel@;border-radius:@controlRadius@;}
QFrame#inputHandoff {background:@panel@;border:1px solid @border@;border-left:2px solid @green@;border-radius:@panelRadius@;}
QFrame#inputHandoff QPushButton,QFrame#inputHandoff QToolButton {padding:3px 7px;border-radius:@controlRadius@;}
QFrame#inputHandoff QToolButton#inputHandoffDismiss {padding:0;background:transparent;border:1px solid transparent;color:@muted@;font-size:13pt;}
QFrame#inputHandoff QToolButton#inputHandoffDismiss:hover,QFrame#inputHandoff QToolButton#inputHandoffDismiss:focus {background:@hover@;border-color:@border@;color:@text@;}
QToolButton#resultHistoryMenu {background:@panel@;border-color:@border@;border-radius:@controlRadius@;padding:7px 22px 7px 9px;}
QToolButton#resultHistoryMenu::menu-indicator {subcontrol-position:right center;right:6px;width:8px;}
QDialog#scientificFigure {background:@window@;}
QLabel#figureHeading {font-size:13pt;font-weight:700;color:@text@;}
QLabel#figureOrigin {font-size:9pt;color:@muted@;}
QToolButton#figureAlternatives,QToolButton#figureRepresentation,QToolButton#figureFocus,QToolButton#figureCompactControls {
    background:@panel@;border:1px solid @border@;border-radius:@controlRadius@;padding:7px 9px;
}
QToolButton#figureAlternatives,QToolButton#figureRepresentation {padding-right:22px;}
QToolButton#figureAlternatives::menu-indicator,QToolButton#figureRepresentation::menu-indicator {subcontrol-position:right center;right:7px;width:8px;}
QToolButton#figureAlternatives:hover,QToolButton#figureRepresentation:hover,QToolButton#figureFocus:hover,QToolButton#figureFocus:checked,QToolButton#figureCompactControls:hover,QToolButton#figureCompactControls:checked {
    background:@selected@;border-color:@accent@;
}
QFrame#figureCanvasFrame {background:@report@;border:1px solid @rule@;border-radius:@controlRadius@;}
QSplitter#figureSplit::handle:hover {background:@hover@;border-radius:@controlRadius@;}
QFrame#curveInspector {background:@panel@;border:1px solid @border@;border-radius:@controlRadius@;}
QWidget#curveInspectorPage {background:@panel@;}
QLabel#curveInspectorTitle {font-size:13pt;font-weight:700;}
QToolButton#curveInspectorClose {font-size:13pt;padding:1px 7px;}
QLabel#curveMeasureSummary {background:@input@;border:1px solid @rule@;border-radius:@controlRadius@;padding:6px;}
QTabWidget#curveInspectorTabs QTabBar::tab {padding:6px 8px;margin-bottom:2px;}
QDialog#realizationEditor {background:@window@;}
QLabel#diagramTitle {font-size:18pt;font-weight:700;}
QLabel#diagramDomain {background:@selected@;border-radius:@controlRadius@;color:@text@;padding:5px 8px;}
QLabel#diagramSectionTitle {font-size:11pt;font-weight:700;}
QFrame#diagramPalette {background:@chrome@;border:1px solid @rule@;border-radius:@controlRadius@;}
QGraphicsView#diagramCanvas {background:@report@;border:1px solid @border@;border-radius:@controlRadius@;}
QPushButton#diagramBlockButton {text-align:left;background:@panel@;border-radius:@controlRadius@;padding:8px 9px;}
QToolButton#diagramTool,QToolButton#diagramFileMenu,QToolButton#diagramConnect {
    background:@panel@;border:1px solid @border@;border-radius:@controlRadius@;padding:5px 8px;
}
QToolButton#diagramTool:hover,QToolButton#diagramFileMenu:hover,QToolButton#diagramConnect:hover,QToolButton#diagramConnect:checked {
    background:@selected@;border-color:@accent@;
}
QToolButton#diagramFileMenu {padding-right:22px;}
QToolButton#diagramFileMenu::menu-indicator {subcontrol-position:right center;right:7px;width:8px;}
QToolButton#diagramConnect {padding-right:30px;}
QToolButton#diagramConnect::menu-button {subcontrol-origin:border;subcontrol-position:right center;width:24px;border-left:1px solid @border@;}
QLabel#diagramHint {color:@muted@;padding:2px 3px;}
QLabel#diagramConnectionState {color:@amber@;font-weight:600;}
QLabel#diagramConnectionState[complete="true"] {color:@green@;}
QToolBar#figureNavigation {background:@chrome@;border:1px solid @rule@;border-radius:@panelRadius@;padding:2px 4px;spacing:3px;}
QToolBar#figureNavigation QToolButton {padding:4px 6px;border-radius:@panelRadius@;}
QToolBar#figureNavigation QToolButton:checked {background:@selected@;border-color:@accent@;}
QToolBar#figureNavigation QToolButton#figureViewMenu {background:@panel@;border:1px solid @rule@;padding:4px 26px 4px 10px;}
QToolBar#figureNavigation QToolButton#figureViewMenu::menu-indicator {subcontrol-origin:padding;subcontrol-position:right center;right:8px;width:12px;height:10px;}
QToolButton[figureControl="true"] {background:@panel@;border:1px solid @rule@;border-radius:@controlRadius@;padding:4px 8px;}
QToolButton[figureControl="true"]:checked,QToolButton[figureControl="true"]:hover {background:@selected@;border-color:@accent@;}
QToolButton#figureScale {padding-right:19px;}
QToolButton#figureScale::menu-indicator {subcontrol-position:right center;right:6px;}
QWidget#cursorPanel {background:@chrome@;border:1px solid @rule@;border-radius:@panelRadius@;}
QLabel#sampleReadout {color:@green@;}
QLabel#cursorReadout {font-family:'Consolas';font-size:9pt;color:@text@;padding:2px 0;}
QWidget#cursorPanel QPushButton,QWidget#cursorPanel QToolButton {min-height:16px;padding:3px 8px;border-radius:@controlRadius@;font-size:9pt;}
QWidget#cursorPanel QToolButton {border:1px solid @rule@;}
QWidget#cursorPanel QToolButton:checked {background:@selected@;border-color:@accent@;}
QWidget#cursorPanel QToolButton#cursorCurveMenu {background:@selected@;border-color:@border@;padding-right:22px;}
QToolButton#cursorCurveMenu::menu-indicator {subcontrol-position:right center;right:6px;width:8px;}
QTableWidget#cursorTable {border-radius:@controlRadius@;padding:0;}
QTableWidget#cursorTable QHeaderView::section {padding:3px 7px;}
QPushButton:focus,QToolButton:focus,QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus,QPlainTextEdit:focus,QTableView:focus {border:1px solid @accent@;}
QFrame#inputIssue {background:@input@;border:1px solid @amber@;border-left:5px solid @amber@;border-radius:@panelRadius@;}
QLabel#inputIssueTitle {color:@amber@;font-weight:700;}
QFrame#inputIssue QPushButton,QFrame#inputIssue QToolButton {min-height:16px;padding:3px 7px;}
QLabel[inputError="true"] {background:@selected@;color:@amber@;border-left:4px solid @amber@;padding:3px 6px;font-weight:600;}
QGroupBox[inputError="true"]::title {background:@selected@;color:@amber@;font-weight:600;}
QComboBox[inputError="true"],QLineEdit[inputError="true"],QPushButton[inputError="true"],QCheckBox[inputError="true"],
QSpinBox[inputError="true"],QDoubleSpinBox[inputError="true"],QPlainTextEdit[inputError="true"],
QTableView[inputError="true"],QWidget[inputError="true"] QLineEdit {background:@selected@;border:2px solid @amber@;color:@text@;}
QToolButton#documentArea:focus,QToolButton#studioSearch:focus,QPushButton#catalogArea:focus,QPushButton#toolLink:focus,QPushButton#catalogShortcut:focus,QPushButton#favoriteShortcut:focus {border:1px solid @accent@;}
QToolButton[segment="true"]:focus {border:1px solid @text@;}
QPushButton#primary:focus,QPushButton[primaryAction="true"]:focus {border:1px solid @text@;}
'''

COMPACT = '''
QToolButton,QPushButton,QPushButton#primary,QPushButton[primaryAction="true"] {padding:2px 7px;min-height:16px;}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox {padding:1px 6px;}
QAbstractSpinBox QLineEdit {padding:0;}
QToolBar#studioToolbar {padding:2px 6px;spacing:3px;}
QToolButton#studioSearch,QToolButton#applicationMenu,QToolButton#chromeAction {padding:3px 6px;}
QTabBar#documents::tab {padding:3px 9px;margin-top:1px;}
QWidget#resultActionDock QPushButton,QWidget#resultActionDock QToolButton {padding:2px 6px;}
QWidget#resultViews QToolButton[segment="true"],QToolButton[segment="true"] {padding:2px 7px;}
QHeaderView::section,QTreeWidget::item,QListWidget::item {padding:2px 4px;}
QDockWidget::title {padding:3px 8px;}
'''


def stylesheet():
    app = QApplication.instance()
    compact = app and app.property('compactControls')
    rules = STYLE + (COMPACT if compact else '')
    rules = rules.replace('@controlRadius@', '6px' if compact else '9px')
    return colorize(rules.replace('@panelRadius@', '12px' if compact else '16px'))
