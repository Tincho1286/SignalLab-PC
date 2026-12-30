"""Matched two-port link budgets and the conversion to baseband Eb/N0."""
from dataclasses import replace
import math
import unittest

import numpy as np

from signallab_pc.communications_experiment import ExperimentSpec
from signallab_pc.project import Project
from signallab_pc.rf_application import RFRequest
from signallab_pc.rf_communications import RFFlatLinkRequest, calibrate_experiment, project_rf_flat_link
from signallab_pc.rf_network import RFNetwork
from signallab_pc.rf_storage import store_network


class FlatLinkContracts(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        self.settings = dict(transmitted_dbm=0., carrier_hz=1e9, bandwidth_hz=1e6,
                             propagation={'model': None}, receive_stages=[dict(name='LNA', gain_db=15, noise_figure_db=3)])
        self.request = RFFlatLinkRequest(RFRequest('link', self.settings), 50, 50, 1e6, .01)
        self.frequencies = 1e9 + np.arange(-2, 3)*250000.
        self.through = np.broadcast_to([[0, .5], [.5, 0]], (5, 2, 2))

    def test_matched_attenuator_is_applied_once_to_the_link_budget(self):
        request = RFFlatLinkRequest.from_parameters(self.request.parameters())
        key = store_network(self.project, RFNetwork(self.frequencies, self.through))
        link = project_rf_flat_link(self.project, key, request)
        spec = ExperimentSpec(eb_n0_db=None)
        calibrated, report = calibrate_experiment(self.project, link, spec)
        self.assertAlmostEqual(report['received_at_antenna_dbm'], 20*math.log10(.5))
        self.assertAlmostEqual(calibrated.eb_n0_db, report['received_at_antenna_dbm']
                               - report['input_noise_density_dbm_per_hz']
                               - 10*math.log10(spec.symbol_rate_hz*spec.constellation.bits_per_symbol))
        self.assertEqual(self.project.dependencies()[link], (key,))
        from signallab_pc.communications_experiment import run_experiment
        from signallab_pc.communications_storage import store_experiment

        before = self.project.headers()
        with self.assertRaisesRegex(ValueError, 'presupuesto RF'):
            store_experiment(self.project, run_experiment(replace(spec, bit_count=80)), rf_link_record=link)
        self.assertEqual(self.project.headers(), before)
        for bad in (ExperimentSpec(), replace(spec, symbol_rate_hz=2e6)):
            with self.assertRaises(ValueError):
                calibrate_experiment(self.project, link, bad)
        with self.assertRaises(ValueError):
            calibrate_experiment(self.project, key, spec)

    def test_invalid_or_nonflat_networks_never_publish_a_link(self):
        for values, ref in ((self.through, 75), (self.through*0, 50), (self.through*3, 50),
                            (self.through*np.linspace(.9, 1.1, 5)[:, None, None], 50)):
            key = store_network(self.project, RFNetwork(self.frequencies, values, reference_ohm=ref))
            before = self.project.headers()
            with self.assertRaises(ValueError):
                project_rf_flat_link(self.project, key, self.request)
            self.assertEqual(self.project.headers(), before)
        key = store_network(self.project, RFNetwork(self.frequencies, self.through))
        with self.assertRaises(TypeError):
            project_rf_flat_link(self.project, key, {})
        with self.assertRaises(ValueError):
            project_rf_flat_link(self.project, 'missing', self.request)
        for stages in ({}, [{}]*128):
            request = replace(self.request, link=RFRequest('link', self.settings | dict(transmit_stages=stages)))
            with self.assertRaises(ValueError):
                project_rf_flat_link(self.project, key, request)

    def test_invalid_requests_rejected_at_both_entry_points(self):
        for change in (dict(link=None), dict(load_ohm='50'), dict(source_ohm=0)):
            with self.assertRaises(ValueError):
                replace(self.request, **change)
        for change in (dict(extra=True), dict(load_ohm=50), dict(link=[])):
            with self.assertRaises(ValueError):
                RFFlatLinkRequest.from_parameters(self.request.parameters() | change)
