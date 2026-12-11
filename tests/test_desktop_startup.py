"""The loading surface hands off to a single themed desktop."""

from unittest.mock import patch

from PySide6.QtCore import QEvent, QObject, Qt

from signallab_pc import __version__
from signallab_pc.desktop_startup import StartupSplash, build_desktop
from test_desktop_session import DesktopSessionFixture


class StartupContracts(DesktopSessionFixture):
    def visible_splash(self):
        return next(widget for widget in self.app.topLevelWidgets()
                    if isinstance(widget, StartupSplash) and widget.isVisible())

    def test_native_workers_use_desktop_defaults_and_respect_explicit_limits(self):
        from os import environ
        from signallab_pc.desktop_startup import configure_compute_threads

        for cores, settings, expected in (
            (6, {}, ('1', '1')),
            (20, {}, ('4', '4')),
            (6, {'OMP_NUM_THREADS': '3'}, ('3', '3')),
            (6, {'OPENBLAS_NUM_THREADS': '2'}, ('1', '2')),
        ):
            with (self.subTest(cores=cores, settings=settings),
                  patch.dict(environ, settings, clear=True),
                  patch('os.process_cpu_count', return_value=cores)):
                configure_compute_threads()
                self.assertEqual((environ['OMP_NUM_THREADS'], environ['OPENBLAS_NUM_THREADS']), expected)

    def test_startup_paints_loading_stage_then_opens_the_real_desktop(self):
        from signallab_pc.session_desktop import capture
        from signallab_pc.tool_catalog import DETAIL_ENTRIES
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
        self.assertTrue(all(detail['route'] not in window.pages for detail in DETAIL_ENTRIES))
        self.assertEqual(window.documents.count(), 1)
        self.assertEqual(capture(window)['tools'], [])
        self.assertNotIn('cas', capture(window))

        route = ROUTES['system_analysis', 0]
        previous = window.stack.currentWidget()
        configure = window._configure_readable_layouts

        def check_configuration(page, view):
            self.assertIs(window.stack.currentWidget(), previous)
            self.assertTrue(previous.isVisible())
            self.assertFalse(view.isVisible())
            self.assertFalse(page.isVisible())
            configure(page, view)

        with patch.object(window, '_configure_readable_layouts', side_effect=check_configuration) as preparation:
            window.open_tool(route)
        preparation.assert_called_once()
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
