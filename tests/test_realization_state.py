import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from numpy.testing import assert_allclose
import unittest

from signallab_pc.realization_graph import Block,RealizationGraph,Wire
from signallab_pc.realization_state import compile_realization
from signallab_pc import session


class GraphSimulationTests(unittest.TestCase):
    def test_parallel_paths_wait_for_both_inputs_before_summing(self):
        ports = RealizationGraph.empty('digital').blocks
        blocks = ports + (Block(3, 'gain', 1, 0, gain='2'), Block(4, 'gain', 1, 1, gain='3'),
                          Block(5, 'sum', 2, 0, input_signs=(1, 1)))
        wires = (Wire(1, 3), Wire(1, 4), Wire(3, 5, target_port=1),
                 Wire(4, 5, target_port=2), Wire(5, 2))
        result = compile_realization(RealizationGraph('digital', blocks, wires), period_s=.1)
        np.testing.assert_array_equal(result.model.D, [[5]])

    def test_static_transfers_and_graph_limits_are_checked_before_simulation(self):
        from signallab_pc.resources import ResourceLimitError

        def chain(formulas):
            blocks = [Block(1, 'input', 0, 0)]
            blocks.extend(Block(i+2, 'transfer', i+1, 0, formula=f) for i, f in enumerate(formulas))
            blocks.append(Block(len(blocks)+1, 'output', len(blocks), 0))
            return RealizationGraph('digital', tuple(blocks), tuple(Wire(i, i+1) for i in range(1, len(blocks))))

        with self.assertRaises(TypeError):
            compile_realization(None)
        model = compile_realization(chain(('2',)), period_s=.1).model
        self.assertEqual(model.states, 0)
        np.testing.assert_array_equal(model.D, [[2]])
        for formulas, error in ((('1/z^129',), 'bloque 2'),
                                (('1/z^65', '1/z^65'), '128 estados'),
                                (('1',)*127, '128 bloques')):
            with self.subTest(error=error), self.assertRaisesRegex(ResourceLimitError, error):
                compile_realization(chain(formulas), period_s=.1)

    def test_editor_rejects_corrupt_blocks_and_connections_before_compiling(self):
        from copy import deepcopy

        graph = RealizationGraph('digital', (Block(1, 'input', 0, 0), Block(2, 'output', 4, 0),
                                             Block(3, 'gain', 2, 0, gain='2')),
                                 (Wire(1, 3), Wire(3, 2)))
        original = graph.to_document()
        for update in (dict(kind='other'), dict(version=99), dict(domain='invalid')):
            with self.subTest(update=update), self.assertRaises(ValueError):
                RealizationGraph.from_document({**original, **update})
        for changes, message in (
                (dict(id=True), 'bloque desconocido'), (dict(id=0), 'bloque desconocido'),
                (dict(id=1), 'repetido'), (dict(kind='unknown'), 'desconocido'),
                (dict(x=float('nan')), 'posición'), (dict(y=1e8), 'posición'),
                (dict(x='0'), 'posición'), (dict(gain=2), 'fórmula'), (dict(formula=None), 'fórmula'),
                (dict(input_signs=[1]), 'signos'), (dict(input_signs=[1, 0]), 'signos'),
                (dict(input_signs=[True, -1]), 'signos'), (dict(input_signs=[-1, 1]), 'signos'),
                (dict(sample_period_s=1), 'reloj'), (dict(kind='transfer', sample_period_s='1'), 'reloj')):
            document = deepcopy(original)
            document['blocks'][2].update(changes)
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, message):
                RealizationGraph.from_document(document)
        for changes, message in (
                (dict(source=4), 'conexión'), (dict(target=5), 'conexión'),
                (dict(source=True), 'conexión'), (dict(target=2.0), 'conexión'),
                (dict(sign=0), 'conexión'), (dict(sign=False), 'conexión'),
                (dict(target_port=1), 'puerto'), (dict(source=2), 'sólo emite'),
                (dict(target=1), 'sólo emite'), (dict(target=2), 'sumador')):
            document = deepcopy(original)
            document['wires'][0].update(changes)
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, message):
                RealizationGraph.from_document(document)
        with self.assertRaisesRegex(ValueError, 'entrada x'):
            RealizationGraph.from_document({**original, 'blocks': original['blocks'][1:]})
        with self.assertRaisesRegex(ValueError, 'camino'):
            RealizationGraph('digital', graph.blocks, (Wire(3, 3), Wire(3, 2))).transfer()
        with self.assertRaisesRegex(ValueError, 'ganancia'):
            RealizationGraph('digital', (*graph.blocks[:2], Block(3, 'gain', 2, 0, gain='n')),
                             graph.wires).transfer()
        self.assertEqual(RealizationGraph.from_document(original).transfer(), 2)

    def test_well_posed_algebraic_feedback_matches_the_gain(self):
        nodes = (Block(1,'input',0,0),Block(2,'output',650,0),Block(3,'sum',200,0),
                 Block(4,'gain',420,10,gain='1/2'))
        wires = (Wire(1,3,target_port=1),Wire(3,2),Wire(3,4),Wire(4,3,target_port=2))
        graph = RealizationGraph('analog',nodes,wires)
        result = compile_realization(graph)
        self.assertIsNone(result.direct_order)
        self.assertGreater(result.instant_condition,1)
        self.assertEqual(result.model.states,0)
        assert_allclose(result.model.D,[[2/3]],atol=1e-12)
        self.assertAlmostEqual(float(graph.transfer()),2/3)

    def test_singular_and_near_singular_loops_are_refused(self):
        wires = (Wire(1,3,target_port=1),Wire(3,2),Wire(3,4),Wire(4,3,target_port=2))
        for gain,message in [('-1','singular'),('-1+1e-12','condicionado')]:
            nodes = (Block(1,'input',0,0),Block(2,'output',650,0),Block(3,'sum',200,0),Block(4,'gain',420,10,gain=gain))
            with self.subTest(gain=gain), self.assertRaisesRegex(ValueError,message):
                compile_realization(RealizationGraph('analog',nodes,wires))

    def test_dynamic_feedback_preserves_the_integrator_initial_state(self):
        nodes = (Block(1,'input',0,0),Block(2,'output',650,0),Block(3,'sum',200,0),
                 Block(4,'memory',420,10))
        wires = (Wire(1,3,target_port=1),Wire(3,2),Wire(3,4),Wire(4,3,target_port=2))
        compiled = compile_realization(RealizationGraph('analog',nodes,wires))
        self.assertEqual(compiled.direct_order[0],4)
        self.assertEqual(compiled.state_slices,{4:(0,1)})
        time, output, states = compiled.model.simulate([0,0,0],step=.25,initial=compiled.initial({4:[2]}))
        assert_allclose(states[:,0],2*np.exp(-time),atol=1e-12)
        assert_allclose(output[:,0],-2*np.exp(-time),atol=1e-12)

    def test_hidden_state_is_preserved_and_digital_clock_is_enforced(self):
        nodes = (Block(1,'input',0,0),Block(2,'output',650,0),Block(3,'sum',200,0),
                 Block(4,'transfer',420,10,formula='1/z',sample_period_s=.25),Block(5,'gain',490,0,gain='0'))
        wires = (Wire(1,3,target_port=1),Wire(3,2),Wire(1,4),Wire(4,5),Wire(5,3,target_port=2))
        graph = RealizationGraph.from_document(RealizationGraph('digital',nodes,wires).to_document())
        compiled = compile_realization(graph)
        self.assertEqual(compiled.model.dt,.25)
        self.assertEqual(compiled.model.states,1)
        time,y,x = compiled.model.simulate([2,3,4],initial=compiled.initial({4:[7]}))
        assert_allclose(time,[0,.25,.5])
        assert_allclose(y[:,0],[2,3,4])
        assert_allclose(x[:,0],[7,2,3])
        with self.assertRaisesRegex(ValueError,'relojes'):
            compile_realization(graph,period_s=.5)

    def test_cli_exports_a_valid_model_without_qt(self):
        graph = RealizationGraph('analog',(Block(1,'input',0,0),Block(2,'output',650,0),
                                             Block(3,'transfer',200,0,formula='2/(s+3)')),
                                 (Wire(1,3),Wire(3,2)))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder,'graph.json')
            output = Path(folder,'compiled.json')
            path.write_text(json.dumps(graph.to_document()),encoding='utf-8')
            bootstrap = (
                "import sys; from signallab_pc.__main__ import main; result=main(sys.argv[1:]); "
                "assert not any(k.startswith(('PySide6','PyQt')) for k in sys.modules); raise SystemExit(result)"
            )
            run = subprocess.run([sys.executable,'-B','-X','utf8','-c',bootstrap,'realization',
                                  '--diagram',str(path),'--output',str(output)],
                                 capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            receipt = json.loads(run.stdout)
            project,_ = session.load(output)
            model = project.get(receipt['model_id'])
            frequencies = np.array([0,1,3])
            assert_allclose(model.response(frequencies).ravel(),2/(3+1j*frequencies),atol=1e-12)
            report = project.get(receipt['result_id'])
            self.assertEqual(report['state_slices'],{'3':[0,1]})
            self.assertEqual(report['diagram'],graph.to_document())


if __name__ == '__main__':
    unittest.main()
