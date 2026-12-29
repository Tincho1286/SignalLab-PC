"""Local photo import, managed copies and readable translucent backgrounds."""
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter

from signallab_pc import wallpaper
from test_desktop_session import DesktopSessionFixture


class WallpaperContracts(DesktopSessionFixture):
    def test_invalid_images_cannot_replace_the_managed_background(self):
        from tempfile import TemporaryDirectory
        from PySide6.QtCore import QSize
        from unittest.mock import Mock

        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root/'bad.png'
            source.write_bytes(b'\x89PNG\r\n\x1a\n')
            self.assertEqual(wallpaper.save_photo(''), '')
            with self.assertRaises(ValueError):
                wallpaper.save_photo(source, root/'managed')
            self.assertFalse((root/'managed').exists())
            with patch.object(wallpaper, 'appearance_folder', return_value=root/'managed'):
                wallpaper.clean_previous(None)
            self.assertEqual(wallpaper._raster_format(b'RIFF1234WEBP'), 'webp')
            reader = Mock()
            reader.size.return_value = QSize()
            with self.assertRaisesRegex(ValueError, 'dimensiones'):
                wallpaper._decode_photo(reader)
            reader.size.return_value = QSize(16, 16)
            reader.read.return_value = QImage()
            reader.errorString.return_value = 'invalid'
            with self.assertRaisesRegex(ValueError, 'decodificar'):
                wallpaper._decode_photo(reader)

    def test_palette_changes_repaint_statistical_tools_and_keep_the_saved_selector(self):
        from signallab_pc import theme_presets
        from signallab_pc.appearance import apply
        from signallab_pc.library_actions import fill_example
        from signallab_pc.session_fields import field_values, restore_fields
        from signallab_pc.workspaces import ROUTES

        window = self.window()
        window.show()
        original_theme = theme_presets.CURRENT
        errors = []
        with patch('sys.excepthook', side_effect=lambda kind, error, trace: errors.append(str(error))):
            try:
                for mode in ('campaign', 'bootstrap'):
                    route = ROUTES['statistical_experiment', mode]
                    window.open_tool(route)
                    panel = window.pages[route].panel
                    self.assertTrue(callable(panel.metric))
                    fill_example(panel, {'metric': 'probability'})
                    saved = field_values(panel, set())
                    self.assertEqual(saved['metric'], panel.statistic.currentIndex())
                    self.assertNotIn('statistic', saved)
                    fill_example(panel, {'metric': 'mean'})
                    restore_fields(panel, saved, window.project)
                    apply(window, 'light', persist=False)
                    self.app.processEvents()
                    self.assertFalse(panel.grab().isNull())
                    self.assertEqual(panel.statistic.currentData(), 'probability')
                    apply(window, 'vanta', persist=False)
                    self.app.processEvents()
            finally:
                apply(window, original_theme, persist=False)
        self.assertEqual(errors, [])

    def test_photo_backdrop_uses_only_the_opacity_needed_for_readability(self):
        colors = {'window':'#000000','panel':'#070707','muted':'#bfc0c5'}
        config = {'photo':'example.png','surface_opacity':34,'opacity':40}
        with patch.dict('signallab_pc.theme_tokens.COLORS',colors):
            self.assertEqual(wallpaper.reading_opacity(config), 34)
            bright = wallpaper.reading_opacity({**config,'opacity':100})
            self.assertGreater(bright, 34)
            self.assertLess(bright, 92)

    def write_photo(self,name,color):
        image=QImage(24,12,QImage.Format.Format_RGB32)
        image.fill(QColor(color))
        path=self.path/name
        self.assertTrue(image.save(str(path)))
        return path

    def test_managed_copies_keep_source_and_clean_only_matching_old_files(self):
        first=self.write_photo('original.png','#336699')
        second=self.write_photo('other.bmp','#ff0000')
        folder=self.path/'appearance'
        aliased_folder=folder/'..'/'appearance'
        one=Path(wallpaper.save_photo(first,aliased_folder))
        self.assertTrue(one.parent.samefile(aliased_folder))
        self.assertEqual(one.read_bytes(),first.read_bytes())
        self.assertEqual(wallpaper.save_photo(one,folder),str(one))
        two=Path(wallpaper.save_photo(second,folder))
        self.assertNotEqual(one,two)
        cached=wallpaper.pixmap(one)
        self.assertEqual(cached.toImage().pixelColor(1,1).name(),'#336699')
        self.assertEqual(wallpaper.pixmap(one).cacheKey(),cached.cacheKey())
        note=folder/'proyecto.json'
        note.write_text('{}',encoding='utf-8')
        with patch('signallab_pc.wallpaper.appearance_folder',return_value=aliased_folder):
            wallpaper.clean_previous(first)
            self.assertTrue(one.exists())
            wallpaper.clean_previous(two)
        self.assertFalse(one.exists())
        self.assertTrue(first.exists())
        self.assertTrue(second.exists())
        self.assertTrue(two.exists())
        self.assertTrue(note.exists())
        self.assertTrue(wallpaper.pixmap(one).isNull())

    def test_photo_rejects_non_raster_and_paints_cover_and_contain_at_calculated_opacity(self):
        photo=self.write_photo('red.png','#ff0000')
        bad=self.path/'unreadable.png'
        bad.write_text('Datos sin imagen.',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'imagen'):
            wallpaper.save_photo(bad,self.path/'managed')
        self.assertFalse((self.path/'managed').exists())
        with self.assertRaises(OSError):
            wallpaper.read_photo(self.path/'missing.jpg')

        def canvas(fit):
            image=QImage(40,40,QImage.Format.Format_RGB32)
            painter=QPainter(image)
            try:
                wallpaper.paint(painter,QRectF(image.rect()),{'window':'#000000'},
                                {'fit':fit,'photo':str(photo),'opacity':50})
            finally:
                painter.end()
            return image

        contained=canvas('contain')
        covered=canvas('cover')
        self.assertEqual(contained.pixelColor(20,2).red(),0)
        for image,point in [(contained,(20,20)),(covered,(20,2))]:
            color=image.pixelColor(*point)
            self.assertLessEqual(abs(color.red()-128),1)
            self.assertEqual((color.green(),color.blue()),(0,0))
