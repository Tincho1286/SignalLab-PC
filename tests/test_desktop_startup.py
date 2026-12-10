"""The startup surface is visible during setup and releases the desktop."""

from unittest.mock import patch

from signallab_pc import __version__
from signallab_pc.desktop_startup import StartupSplash,build_desktop
from test_desktop_session import DesktopSessionFixture


class StartupContracts(DesktopSessionFixture):
    def visible_splash(self):
        return next(widget for widget in self.app.topLevelWidgets()
                    if isinstance(widget,StartupSplash) and widget.isVisible())

    def test_startup_paints_loading_stage_then_opens_the_real_desktop(self):
        from PySide6.QtCore import Qt
        from signallab_pc.desktop_render import VisualPreparation
        observed=[]
        prepared_views=[]
        paint = VisualPreparation.prepare

        def prepare(visual, view, **options):
            self.assertTrue(visual.window.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen))
            paint(visual, view, **options)
            self.assertIs(visual.window.stack.currentWidget(), view)
            self.assertTrue(view.isVisible())
            self.assertFalse(visual.image.isNull())
            self.assertGreater(view.width(), 0)
            page = options.get('page', view)
            workspace = getattr(page, 'workspace', None)
            if workspace is not None:
                self.assertIsNotNone(workspace.compact)
            prepared_views.append(page)

        def construct(**kwargs):
            splash=self.visible_splash()
            self.assertIn(__version__,splash.version.text())
            self.assertEqual(splash.progress.value(),20)
            self.assertIn('espacio de trabajo',splash.status.text())
            observed.append(splash)
            return self.window()

        others = set(self.app.topLevelWidgets())
        with (patch('signallab_pc.workbench.WorkbenchWindow',side_effect=construct),
              patch.object(VisualPreparation,'prepare',prepare)):
            window=build_desktop()
        self.assertFalse(window.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen))
        self.assertEqual([widget for widget in self.app.topLevelWidgets()
                          if widget not in others and widget is not window and widget.isVisible()], [])
        self.assertTrue(window.isVisible())
        self.assertEqual(observed[0].progress.value(),100)
        self.assertFalse(observed[0].isVisible())
        self.assertEqual(window.current_operation,None)
        from signallab_pc.session_desktop import capture
        from signallab_pc.tool_catalog import DETAIL_ENTRIES
        from signallab_pc.workspaces import ROUTES
        self.assertTrue(all(window.pages[detail['route']]._desktop_configured for detail in DETAIL_ENTRIES))
        self.assertEqual(len(prepared_views), len(DETAIL_ENTRIES)+3)
        self.assertTrue(all(window.pages[detail['route']] in prepared_views for detail in DETAIL_ENTRIES))
        self.assertEqual(window.documents.count(), 1)
        self.assertEqual(capture(window)['tools'], [])
        self.assertNotIn('cas', capture(window))
        route = ROUTES['system_analysis',0]
        prepared = window.pages[route]
        window.open_tool(route)
        self.assertIs(window.pages[route], prepared)
        self.assertEqual([row['route'] for row in capture(window)['tools']], [['system_analysis',0]])

    def test_restoring_session_preserves_untouched_prepared_variants_only(self):
        from signallab_pc import session
        from signallab_pc.model import Signal
        from signallab_pc.session_desktop import capture
        from signallab_pc.tool_catalog import locate
        from signallab_pc.workspaces import ROUTES
        from signallab_pc.problem_document import document_route
        from signallab_pc.cas_reference import CAS_ROUTE

        window = self.window()
        window.show()
        direct, inverse = ROUTES['basic','dft'], ROUTES['basic','idft']
        for route in (direct, inverse):
            window.prepare_tool(route, locate(route))
            window.pages[route]._startup_prepared = True
        cas = window.ensure_cas()
        cas._startup_prepared = True
        prepared = window.pages[inverse]
        document = window.pages[document_route(locate(inverse))]
        self.assertIn(direct, document.pages)
        window.open_tool(direct)
        previous = window.pages[direct]
        previous.first.mode.setCurrentIndex(1)
        previous.first.samples.setText('3, 4, 5')
        window.project.add(Signal([7,8], name='Registro restaurado'))
        path = self.path/'prepared-session.json'
        session.save(path, window.project, capture(window))
        previous.first.samples.setText('9, 9, 9')
        self.assertTrue(window.sessions.open_path(path))
        self.assertIs(window.pages[inverse], prepared)
        self.assertIs(window.pages[CAS_ROUTE], cas)
        self.assertIs(window.pages[document_route(locate(inverse))], document)
        self.assertIsNot(window.pages[direct], previous)
        self.assertEqual(window.pages[direct].first.samples.text(), '3, 4, 5')
        self.assertEqual([row['route'] for row in capture(window)['tools']], [['basic','dft']])
        self.assertNotIn('cas',capture(window))
        window.open_tool(inverse)
        self.assertIs(window.pages[inverse], prepared)
        self.assertEqual(len(capture(window)['tools']), 2)
        self.assertEqual(window.project.headers()[0]['title'], 'Registro restaurado')

    def test_loading_surface_is_closed_when_initialization_fails(self):
        observed=[]

        def fail(**kwargs):
            observed.append(self.visible_splash())
            raise RuntimeError('Carga interrumpida')

        with patch('signallab_pc.workbench.WorkbenchWindow',side_effect=fail):
            with self.assertRaisesRegex(RuntimeError,'Carga interrumpida'):
                build_desktop()
        self.assertFalse(observed[0].isVisible())
