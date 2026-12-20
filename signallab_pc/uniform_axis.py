"""Validate and inspect sampled coordinates on their original grid."""
from bisect import bisect_left
import math
import numpy as np


def sample_coordinate(source, index):
    if source.domain == 'discrete':
        return int(source.origin) + index
    return source.origin + source.step * index


def sample_index(source, coordinate, *, base=0):
    """Nearest stored sample inside the axis; ties use the earlier row."""
    count = source.values.size
    if not count:
        return None
    first = sample_coordinate(source, 0) - base
    last = sample_coordinate(source, count - 1) - base
    if not min(first, last) <= coordinate <= max(first, last):
        return None
    if source.domain == 'discrete':
        offset = coordinate - first
        index = int(offset)
        return index + int(offset - index > 0.5)
    direction = 1 if source.step > 0 else -1
    after = bisect_left(range(count), direction * coordinate,
                        key=lambda index: direction * (sample_coordinate(source, index) - base))
    candidates = range(max(0, after - 1), min(count, after + 1))
    return min(candidates, key=lambda index: abs(sample_coordinate(source, index) - base - coordinate))


def interval_slice(source, low, high, *, include_low=True, include_high=True, aligned=False):
    """Slice in storage order for a physical interval on a uniform real axis."""
    count = len(source.values)
    reverse = source.step < 0

    def physical(row):
        index = count - 1 - row if reverse else row
        return sample_coordinate(source, index)

    def boundary(value, after):
        position = bisect_left(range(count), value, key=physical)
        neighbors = range(max(0, position - 1), min(count, position + 1))
        row = min(neighbors, key=lambda i: abs(physical(i) - value))
        index = count - 1 - row if reverse else row
        expected = physical(row)
        error = max(math.ulp(x) for x in (value, expected, source.origin, index * source.step))
        if abs(value - expected) <= min(abs(source.step) / 16, 8 * error):
            return row + int(after)
        if aligned:
            raise ValueError('Los límites deben coincidir con puntos del registro; no se remuestrea el tramo.')
        if position in (0, count):
            raise ValueError('Los límites deben estar dentro del registro.')
        return position

    if not count or not math.isfinite(low) or not math.isfinite(high) or low > high:
        raise ValueError('Se necesitan límites finitos y ordenados dentro del registro.')
    start = boundary(low, not include_low)
    stop = max(start, boundary(high, include_high))
    return slice(count - stop, count - start) if reverse else slice(start, stop)


def uniform_step(coordinates):
    values=np.asarray(coordinates,dtype=float)
    offsets=values-values[0]
    step=float(offsets[-1])/(len(values)-1)
    if not math.isfinite(step) or step<=0 or np.any(np.diff(values)<=0):
        raise ValueError('El eje debe ser uniforme y estrictamente creciente.')
    # Absolute coordinates may carry one ulp of rounding. Tolerance must
    # stay below a meaningful fraction of a sample interval.
    ulp=max(math.ulp(float(values[0])),math.ulp(float(values[-1])))
    tolerance=min(step/4,max(step*1e-7,ulp))
    predicted=values[0]+step*np.arange(len(values),dtype=float)
    if np.any(abs(offsets-step*np.arange(len(values)))>max(tolerance,ulp/2)) or np.any(abs(values-predicted)>tolerance):
        raise ValueError('El eje no es uniforme con la precisión de entrada. No se remuestrean las coordenadas.')
    return step
