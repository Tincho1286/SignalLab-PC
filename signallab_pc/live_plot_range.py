"""Stable autoscaling for the continuously updated SDR axes."""

import math
import sys
from time import monotonic


class LiveRange:
    """Expand with headroom; contract only after a sustained smaller range."""

    def __init__(self):
        self.shrink_since = None

    def reset(self):
        self.shrink_since = None

    def limits(self, current, low, high, *, force=False, nonnegative=False, now=None):
        now = monotonic() if now is None else now
        width = max(high-low, abs(high)*.025, 1e-12)
        lower = 0. if nonnegative else low-.2*width
        upper = min(sys.float_info.max,high+.3*width)
        lower = max(-sys.float_info.max,lower)
        if nonnegative:
            # A single transient must not generate a new range for every peak.
            exponent = math.ceil(math.log2(max(upper,1e-12)))
            upper = 2.**exponent if exponent < 1024 else sys.float_info.max
        target = (lower,upper)
        bottom,top = current
        if force or high > top or low < bottom:
            self.reset()
            if not force:
                target = (min(bottom,target[0]),max(top,target[1]))
            return target
        # A short-lived peak never causes a rapid expansion/contraction cycle.
        if top-bottom > 3*(target[1]-target[0]):
            if self.shrink_since is None:
                self.shrink_since = now
            elif now-self.shrink_since >= 5:
                self.reset()
                return target
        else:
            self.reset()
        return None
