"""Measure repeated CAS handoffs using the application in the current directory."""

import argparse
import json
import math
from pathlib import Path
from statistics import median
import sys
from time import perf_counter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--common', action='store_true', help='Use inputs convertible by Phase 11.')
    args = parser.parse_args()
    # Allow the identical probe to run against a separate historical checkout.
    root = Path.cwd()
    if not (root / 'signallab_pc' / 'cas_numerical.py').is_file():
        raise SystemExit('Run from the checkout being measured.')
    sys.path.insert(0, str(root))
    import numpy as np
    from signallab_pc.cas_engine import calculate
    from signallab_pc.cas_numerical import scalar_input, matrix_input
    from signallab_pc.cas_transfer import saved_answer
    from signallab_pc.numeric_formula import compile_numeric_formula

    measurements = {}
    cases = [('x^2+1', scalar_input), ('Matrix([[2,1],[0,3]])', matrix_input)]
    if not args.common:
        cases.append(('1/(x-2)', scalar_input))
    for source, convert in cases:
        cell = calculate(dict(source=source, cell=1))
        answer = saved_answer(cell, cell['state'], 1)
        samples = []
        for _ in range(4):
            start = perf_counter()
            result = convert(answer)
            samples.append(1000 * (perf_counter() - start))
            if source == 'x^2+1':
                evaluate = compile_numeric_formula(result.guarded(), ('x',))
                np.testing.assert_allclose([evaluate(0.), evaluate(3.)], [1., 10.])
            elif convert is scalar_input:
                expected = ((-math.inf, math.nextafter(2, -math.inf)),
                            (math.nextafter(2, math.inf), math.inf))
                if result.intervals != expected:
                    raise ValueError('The pole at x = 2 was lost.')
                evaluate = compile_numeric_formula(result.guarded(), ('x',))
                np.testing.assert_allclose([evaluate(0.), evaluate(3.)], [-.5, 1.])
            else:
                np.testing.assert_array_equal(result, [[2, 1], [0, 3]])
        measurements[source] = dict(first_ms=samples[0], repeated_ms=samples[1:],
                                    median_repeat_ms=median(samples[1:]))
    print(json.dumps(measurements, indent=2))


if __name__ == '__main__':
    main()
