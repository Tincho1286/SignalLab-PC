"""Route changes must keep the input definition with the data on both layouts."""
from unittest.mock import patch

from PySide6.QtCore import QRect
from PySide6.QtGui import QScreen

from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class InputVariantLocation(DesktopSessionFixture):
    def test_source_buttons_change_route_and_keep_the_header_for_operations(self):
        window = self.window()
        with patch.object(QScreen, 'availableGeometry', return_value=QRect(0,0,1600,900)):
            window.show()
            for width, height in ((1366,768),(680,510)):
                window.resize(width,height)
                for first, second in (
                    (('dtft_symbolic',0),('fourier',0)),
                    (('dtft_symbolic',1),('inverse_dtft',0)),
                    (('fourier_symbolic',0),('fourier',1)),
                    (('fourier_symbolic',1),('fourier',3)),
                    (('correlation_algebra',0),('correlation',1)),
                    (('convolution_algebra',0),('basic','continuous_convolve')),
                    (('expression_measures','global'),('basic','measures')),
                    (('basic','generate'),('window_signal',0)),
                ):
                    with self.subTest(width=width, first=first):
                        window.open_tool(ROUTES[first])
                        for index, key in enumerate((first,second)):
                            self.app.processEvents()
                            self.assertEqual(window.current_operation, ROUTES[key])
                            workspace = window.pages[ROUTES[key]].workspace
                            surface = workspace.inputs
                            control = workspace.input_variants
                            self.assertIs(surface.content.widget().layout().itemAt(0).widget(),control)
                            self.assertTrue(surface.isAncestorOf(control))
                            self.assertTrue(control.buttons[index].isChecked())
                            self.assertTrue(all(b.isVisible() for b in control.buttons))
                            strip = window.variant_strip
                            for label,(group,_,_) in zip(strip.entry['dimensions'],strip.selectors,strict=True):
                                if label in ('Definición','Modelo','Entrada'):
                                    self.assertTrue(group.isHidden())
                            strip.prepare_short_menu()
                            for action in strip.short_choice.menu().actions():
                                self.assertNotIn('Fórmula',action.text())
                                self.assertNotIn('Muestras',action.text())
                            control.buttons[1-index].click()
                        self.assertEqual(window.current_operation,ROUTES[first])

    def test_transform_method_and_draft_survive_source_changes(self):
        window = self.window()
        window.show()
        route = ROUTES['dtft_symbolic',0]
        window.open_tool(route)
        page = window.pages[route]
        self.assertEqual([b.text() for b in page.workspace.input_variants.buttons],['Fórmula','Muestras'])
        self.assertEqual([b.text() for b in page.panel.expression.method_buttons.buttons],['Una expresión','Por tramos'])
        page.panel.expression.setText('cos(pi*n/7)')
        strip = window.variant_strip
        method = strip.header_groups[1][1]
        method.activate_choice(method.findText('Algebraico'))
        page.workspace.input_variants.buttons[1].click()
        self.assertEqual(method.currentText(),'Numérico')
        window.pages[window.current_operation].workspace.input_variants.buttons[0].click()
        self.assertEqual(page.panel.expression.text(),'cos(pi*n/7)')
        self.assertEqual(method.currentText(),'Algebraico')
        window.open_tool(ROUTES['basic','dft'])
        self.assertEqual(strip.selectors[2][1].accessibleName(),'Operación')
        window.open_tool(ROUTES['basic','convolve'])
        self.assertEqual(strip.selectors[1][1].accessibleName(),'Operación')
