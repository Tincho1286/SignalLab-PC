from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from check_quality_gate_06 import _demonstrators
from numerical_engineering_demonstrators import DEMONSTRATORS,run


class EngineeringDemonstratorTests(unittest.TestCase):
    def test_complete_profiles_produce_reproducible_evidence_and_project_archives(self):
        with TemporaryDirectory() as directory:
            destination=Path(directory)
            receipts=run(destination)
            self.assertEqual(tuple(receipts),DEMONSTRATORS)
            self.assertTrue(_demonstrators(destination,receipts,DEMONSTRATORS))
            self.assertTrue((destination/'B'/'cascade.slproj').is_file())
            self.assertTrue((destination/'J'/'engineering.slproj').is_file())

    def test_figure_render_keeps_existing_colorbar_geometry(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        from signallab_pc.plot_view import prepare_figure

        figure=Figure(layout='tight')
        axis=figure.add_subplot(111)
        plot=axis.imshow([[0,1],[2,3]])
        scale=figure.colorbar(plot)
        previous=figure.get_layout_engine()
        prepare_figure(figure)
        FigureCanvasAgg(figure).draw()
        self.assertIs(figure.get_layout_engine(),previous)
        self.assertEqual(scale.mappable.get_clim(),(0,3))
