"""Run the worked Monte Carlo and bootstrap examples with independent references."""

from math import e, exp, pi, sqrt, erf
from unittest.mock import patch

import numpy as np

from signallab_pc.guide_context import configured_guide, field_in_focus
from signallab_pc.library_actions import apply_example
from signallab_pc.library_catalog import guided_example_records, sections
from signallab_pc.operation_guides import operation_guides
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class CampaignExamples(DesktopSessionFixture):
    def test_campaign_examples_cover_models_and_match_their_statistical_references(self):
        expected = {
            'bernoulli': (.25, 3/16, .25), 'binomial': (1, .75, .75**4),
            'negative_binomial': (2, 4, .25), 'poisson': (3, 3, exp(-3)), 'geometric': (4, 12, .25),
            'hypergeometric': (.8, 32/75, 1/3), 'discrete_uniform': (0, 2, .2),
            'categorical': (1, .5, .5), 'uniform': (1, 4/3, .25), 'normal': (-1, 4, erf(1/sqrt(2))/2),
            'exponential': (2, 4, 1-1/e), 'gamma': (6, 12, 1-2.5/e), 'beta': (.4, .04, 11/16),
            'rayleigh': (sqrt(2*pi), 8-2*pi, 1-exp(-.5)), 'rician': (sqrt(pi/2), 2-pi/2, 1-exp(-.5)),
            'nakagami': (sqrt(pi)/2, 1-pi/4, 1-1/e), 'weibull': (2, 4, 1-1/e),
            'lognormal': (sqrt(e), e*(e-1), .5), 'chi_square': (4, 8, 1-2/e),
            'student_t': (0, 1.5, 43/(32*sqrt(2))), 'f': (1.25, 125/48, 1-(5/6)**5),
            'laplace': (2, 18, (1-1/e)/2), 'cauchy': (None,None,.5),
        }
        key = ('statistical_experiment','campaign')
        route = ROUTES[key]
        cases = [example for example in guided_example_records() if example['id'].startswith('campana-')]
        self.assertEqual({item['id'] for item in cases}, {guide.key for guide in operation_guides()[key]})
        article = next(item for item in sections() if item['content_kind']=='tool' and item['route']==route)
        for example in cases:
            self.assertIn(example['id'],article['examples_by_operation'][example['id']])
        self.assertIn('monte-carlo-bernoulli-extremos',article['examples_by_operation']['campana-media-bernoulli'])
        window = self.window()
        for index,example in enumerate(cases):
            mode, family = (example['form'][name] for name in ('metric','family'))
            with self.subTest(mode=mode,family=family):
                apply_example(window,example)
                page = window.pages[route]
                panel = getattr(page,'panel',page)
                guide = configured_guide(route,page).operation
                self.assertEqual(guide.key,example['id'])
                for name, control in panel.example_fields.items():
                    if control.property('calculationInput'):
                        label = field_in_focus(page,control,guide)
                        self.assertEqual(label,guide.field_labels[name])
                        self.assertEqual(control.toolTip(),guide.fields[name])
                folder = self.path/f'campaign-{index}'
                panel.directory.setText(str(folder))
                theory = expected[family][('mean','variance','probability').index(mode)]
                with patch('signallab_pc.monte_carlo_panel.show_input_error') as rejected:
                    window.calculate_active()
                    self.wait_for_calculation(window)
                if theory is None:
                    self.assertIn('momento poblacional',str(rejected.call_args.args[-1]))
                    self.assertFalse(folder.exists())
                    continue
                rejected.assert_not_called()
                result = panel.campaign
                self.assertTrue(result.folder.samefile(folder))
                self.assertEqual(result.report['replicas'],32)
                report, = result.report['summaries']
                self.assertAlmostEqual(report['theory']['value'],theory)
                values = np.asarray(result.replicas)[:,0]
                if mode == 'probability':
                    self.assertEqual(report['trials'],32*128)
                    self.assertAlmostEqual(report['value'],sum(values)/(32*128))
                    self.assertLessEqual(abs(report['value']-theory), 6*sqrt(theory*(1-theory)/(32*128)))
                else:
                    self.assertTrue(np.isfinite(values).all())
                    self.assertAlmostEqual(report['value'],float(np.mean(values)))
                self.assertTrue(panel.tabs.isTabVisible(1))
                graph, = panel.figure.axes[0].lines
                self.assertAlmostEqual(graph.get_ydata()[-1],report['value'])
        self.warning.assert_not_called()

    def test_bootstrap_examples_match_observations_and_resampling_invariants(self):
        route = ROUTES['statistical_experiment','bootstrap']
        cases = [example for example in guided_example_records() if example['id'].startswith('bootstrap-')]
        self.assertEqual(len(cases),4)
        window = self.window()
        for example in cases:
            with self.subTest(example=example['id']):
                previous = {item['id'] for item in window.project.headers()}
                apply_example(window,example)
                page = window.pages[route]
                panel = getattr(page,'panel',page)
                guide = configured_guide(route,page).operation
                self.assertEqual(field_in_focus(page,panel.source.samples,guide),guide.field_labels['samples'])
                window.calculate_active()
                self.wait_for_calculation(window)
                record, = [item for item in window.project.headers() if item['id'] not in previous
                           and item['operation']=='Incertidumbre por bootstrap']
                output = window.project.get(record['id'])
                self.assertTrue(panel.tabs.isTabVisible(1))
                self.assertEqual(len(output['replicate_estimates']),16)
                target = {'bootstrap-media':3,'bootstrap-varianza':4/3,'bootstrap-evento':.5,
                          'bootstrap-sin-eventos':0}[example['id']]
                self.assertAlmostEqual(output['estimate'],target)
                if example['id']=='bootstrap-evento':
                    self.assertTrue(set(output['replicate_estimates']) <= {0,.25,.5,.75,1.})
                    self.assertLess(output['interval'][0],output['interval'][1])
                else:
                    np.testing.assert_allclose(output['replicate_estimates'],target)
                    if example['id']=='bootstrap-sin-eventos':
                        self.assertIsNone(output['interval'])
                    else:
                        np.testing.assert_allclose(output['interval'],[target,target])
        self.warning.assert_not_called()
