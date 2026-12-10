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
        observed=[]

        def construct(**kwargs):
            splash=self.visible_splash()
            self.assertIn(__version__,splash.version.text())
            self.assertEqual(splash.progress.value(),20)
            self.assertIn('espacio de trabajo',splash.status.text())
            observed.append(splash)
            return self.window()

        with patch('signallab_pc.workbench.WorkbenchWindow',side_effect=construct):
            window=build_desktop()
        self.assertTrue(window.isVisible())
        self.assertEqual(observed[0].progress.value(),100)
        self.assertFalse(observed[0].isVisible())
        self.assertEqual(window.current_operation,None)
        from signallab_pc.session_desktop import capture
        from signallab_pc.tool_catalog import DETAIL_ENTRIES
        from signallab_pc.workspaces import ROUTES
        self.assertTrue(all(window.pages[detail['route']]._desktop_configured for detail in DETAIL_ENTRIES))
        self.assertEqual(capture(window)['tools'], [])
        self.assertNotIn('cas', capture(window))
        route = ROUTES['system_analysis',0]
        prepared = window.pages[route]
        window.open_tool(route)
        self.assertIs(window.pages[route], prepared)
        self.assertEqual([row['route'] for row in capture(window)['tools']], [['system_analysis',0]])

    def test_loading_surface_is_closed_when_initialization_fails(self):
        observed=[]

        def fail(**kwargs):
            observed.append(self.visible_splash())
            raise RuntimeError('Carga interrumpida')

        with patch('signallab_pc.workbench.WorkbenchWindow',side_effect=fail):
            with self.assertRaisesRegex(RuntimeError,'Carga interrumpida'):
                build_desktop()
        self.assertFalse(observed[0].isVisible())
