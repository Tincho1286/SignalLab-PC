"""The loading surface hands off to a single themed desktop."""

from unittest.mock import patch

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QWidget

from signallab_pc import __version__
from signallab_pc.desktop_startup import StartupSplash, build_desktop
from test_desktop_session import DesktopSessionFixture


class StartupContracts(DesktopSessionFixture):
    def visible_splash(self):
        return next(widget for widget in self.app.topLevelWidgets()
                    if isinstance(widget, StartupSplash) and widget.isVisible())

    def test_native_workers_use_desktop_defaults_and_respect_explicit_limits(self):
        from signallab_pc.desktop_startup import configure_compute_threads

        for cores, settings, expected in (
            (6, {}, ('1', '1')),
            (20, {}, ('4', '4')),
            (6, {'OMP_NUM_THREADS': '3'}, ('3', '3')),
            (6, {'OPENBLAS_NUM_THREADS': '2'}, ('1', '2')),
        ):
            environment = settings.copy()
            with (self.subTest(cores=cores, settings=settings),
                  patch('os.environ', environment),
                  patch('os.process_cpu_count', return_value=cores)):
                configure_compute_threads()
                self.assertEqual((environment['OMP_NUM_THREADS'], environment['OPENBLAS_NUM_THREADS']), expected)

    def test_startup_paints_loading_stage_then_opens_the_real_desktop(self):
        from signallab_pc.session_desktop import capture
        from signallab_pc.workspaces import ROUTES

        observed = []
        shows = []

        class ShowTrace(QObject):
            def eventFilter(self, watched, event):
                if event.type() == QEvent.Type.Show:
                    shows.append(watched.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen))
                return False

        trace = ShowTrace()

        def construct(**kwargs):
            splash = self.visible_splash()
            self.assertIn(__version__, splash.version.text())
            self.assertIn('espacio de trabajo', splash.status.text())
            self.assertLess(splash.progress.value(), 100)
            observed.append(splash)
            window = self.window()
            window.installEventFilter(trace)
            return window

        with patch('signallab_pc.workbench.WorkbenchWindow', side_effect=construct):
            window = build_desktop()
        self.assertEqual(shows, [False])
        self.assertTrue(window.isVisible())
        self.assertEqual(observed[0].progress.value(), 100)
        self.assertFalse(observed[0].isVisible())
        self.assertIsNone(window.current_operation)
        self.assertEqual(set(window.pages), {('browser',)})
        self.assertFalse(hasattr(window, '_workflow_builder'))
        self.assertEqual(window.documents.count(), 1)
        self.assertEqual(capture(window)['tools'], [])
        self.assertNotIn('cas', capture(window))

        route = ROUTES['system_analysis', 0]
        window.open_tool(route)
        self.app.processEvents()
        page = window.pages[route]
        self.assertTrue(page.isVisible())
        self.assertIsNotNone(page.workspace.compact)
        self.assertEqual([row['route'] for row in capture(window)['tools']], [['system_analysis', 0]])
        window.show_home()
        window.open_tool(route)
        self.assertIs(window.pages[route], page)

    def test_loading_surface_is_closed_when_initialization_fails(self):
        observed = []

        def fail(**kwargs):
            observed.append(self.visible_splash())
            raise RuntimeError('Carga interrumpida')

        with patch('signallab_pc.workbench.WorkbenchWindow', side_effect=fail):
            with self.assertRaisesRegex(RuntimeError, 'Carga interrumpida'):
                build_desktop()
        self.assertFalse(observed[0].isVisible())

    def test_first_open_assembles_each_view_in_the_desktop_and_reuses_drafts(self):
        from signallab_pc.session_desktop import capture
        from signallab_pc.toolbox import ToolPage
        from signallab_pc.cas_reference import CAS_ROUTE
        from signallab_pc.workspaces import ROUTES

        window = self.window()
        window.show()
        self.app.processEvents()
        unexpected = []

        class WindowTrace(QObject):
            def eventFilter(self, watched, event):
                if (event.type() == QEvent.Type.Show and isinstance(watched, QWidget)
                        and watched.isWindow() and watched is not window):
                    unexpected.append(type(watched).__name__)
                return False

        trace = WindowTrace()
        self.app.installEventFilter(trace)
        self.addCleanup(self.app.removeEventFilter, trace)
        routes = [ROUTES[key] for key in (('basic','generate'), ('basic','dft'), ('system_analysis',0))]
        for route in routes:
            self.assertFalse(window.has_tool_draft(route))
            window.open_tool(route)
            page = window.pages[route]
            self.app.processEvents()
            self.assertIs(page.window(), window)
            self.assertIs(window.stack.currentWidget().active_page, page)
            self.assertTrue(page.isVisible())
            window.show_home()
            with patch.object(ToolPage, '__init__', side_effect=AssertionError('Se reconstruyó el formulario')):
                window.open_tool(route)
            self.assertIs(window.pages[route], page)
        self.assertEqual({tuple(row['route']) for row in capture(window)['tools']}, {item[1:3] for item in routes})
        self.assertNotIn(CAS_ROUTE, window.pages)
        window.open_cas()
        cas = window.pages[CAS_ROUTE]
        window.show_menu('Biblioteca')
        self.app.processEvents()
        window.open_cas()
        self.assertIs(window.pages[CAS_ROUTE], cas)
        self.assertIn('cas', capture(window))
        self.assertEqual(unexpected, [])

    def test_session_recovery_replaces_open_forms_and_keeps_other_tools_lazy(self):
        from signallab_pc import session
        from signallab_pc.model import Signal
        from signallab_pc.project import Project
        from signallab_pc.session_desktop import capture
        from signallab_pc.workbench import WorkbenchWindow
        from signallab_pc.workspaces import ROUTES

        path = self.path/'recovery.slproj'
        project = Project()
        project.add(Signal([1, 2, 3]))
        session.save(path, project, session.empty_workspace())

        def construct(**options):
            window = WorkbenchWindow(recovery_directory=self.path, **options)
            self.windows.append(window)
            window.recent_tools = [('basic', 'dft')]
            return window

        with patch('signallab_pc.workbench.WorkbenchWindow', side_effect=construct):
            window = build_desktop()
        self.assertTrue(window.sessions.protected)
        dft_route = ROUTES['basic','dft']
        edited_route = ROUTES['basic','generate']
        self.assertNotIn(dft_route, window.pages)
        window.open_tool(edited_route)
        edited = window.pages[edited_route]
        edited.first.expression.setText('3*n')
        self.assertTrue(window.sessions.open_path(path, recovery=True))
        self.assertNotIn(edited_route, window.pages)
        self.assertFalse(window.has_tool_draft(dft_route))
        self.assertEqual(capture(window)['tools'], [])
        self.assertEqual(len(window.project.headers()), 1)
        window.open_tool(edited_route)
        self.assertIsNot(window.pages[edited_route], edited)
