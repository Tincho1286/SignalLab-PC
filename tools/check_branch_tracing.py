"""Calibrate exception arcs on real system-analysis requests, outside suite data."""
import ast
import json
import os
from pathlib import Path
import sys

from coverage import Coverage


ROOT=Path(__file__).resolve().parents[1]


def inspect_guard():
    from signallab_pc import symbolic
    path=Path(symbolic.__file__).resolve()
    module=ast.parse(path.read_text(encoding='utf-8-sig'))
    function=next(node for node in module.body if isinstance(node,ast.FunctionDef)
                  and node.name=='_system_analysis')
    guard=next(node for node in function.body if isinstance(node,ast.If)
               and isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name)
               and node.test.left.id=='domain')
    if not isinstance(guard.body[0],ast.Raise):
        raise ValueError('Revisá el control de dominio que calibra las ramas.')
    error=guard.lineno,(-function.lineno if guard.body[0].lineno==guard.lineno else guard.body[0].lineno)
    normal=guard.lineno,function.body[function.body.index(guard)+1].lineno
    return symbolic.execute,str(path),normal,error


def check():
    from PySide6.QtCore import QThreadPool
    from check_engineering_baseline import trace_qt_workers
    from signallab_pc.ui import _OperationWorker

    execute,path,normal,error=inspect_guard()
    pool = QThreadPool()
    pool.setMaxThreadCount(1)

    def observe(domain, *, threaded):
        # The calibration never writes a database or contributes hits to the suite.
        results = []

        def compute():
            try:
                result = execute(dict(operation='system_analysis', domain=domain, b=[2], a=[1]))
                results.append(result['transfer'])
            except ValueError as exc:
                if 'Dominio' not in str(exc):
                    raise
                results.append('rejected')

        probe = Coverage(data_file=None, branch=True, source=[str(ROOT/'signallab_pc')], config_file=False)
        probe.start()
        try:
            if threaded:
                pool.start(_OperationWorker(compute))
                if not pool.waitForDone(15000):
                    raise RuntimeError('El control del hilo Qt no terminó a tiempo.')
            else:
                compute()
        finally:
            probe.stop()
        if results != ['2' if domain == 'analog' else 'rejected']:
            raise ValueError('Resultado incorrecto en la calibración del dominio ' + domain)
        arcs = set(probe.get_data().arcs(path) or ())
        return dict(continued=normal in arcs, raised=error in arcs)

    expected = {'analog':dict(continued=True,raised=False), 'unknown':dict(continued=False,raised=True)}
    observations = {domain: observe(domain, threaded=False) for domain in expected}
    with trace_qt_workers():
        qt_observations = {domain: observe(domain, threaded=True) for domain in expected}
    return dict(core=os.environ.get('COVERAGE_CORE','auto'),observations=observations,
                qt_observations=qt_observations,
                passed=observations==qt_observations==expected)


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    result=check()
    print(json.dumps(result,sort_keys=True))
    raise SystemExit(0 if result['passed'] else 1)
