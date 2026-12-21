"""Stable autoscaling for the continuously updated SDR axes."""

import math
import sys
from time import monotonic


class LiveRange:
    """Expand with headroom; contract only after a sustained smaller range."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.pending = None
        self.hold_until = -math.inf

    def limits(self, current, low, high, *, force=False, nonnegative=False, now=None):
        now = monotonic() if now is None else now
        width = max(high-low, abs(high)*.025, 1e-12)
        lower = 0. if nonnegative else low-.2*width
        upper = min(sys.float_info.max,high+.3*width)
        lower = max(-sys.float_info.max,lower)
        if nonnegative:
            # A single transient must not generate a new range for every peak.
            exponent = math.ceil(4*math.log2(max(upper,1e-12)))/4
            upper = 2.**exponent if exponent < 1024 else sys.float_info.max
        target = (lower,upper)
        bottom,top = current
        if force or high > top or low < bottom:
            self.reset()
            if not force:
                target = (min(bottom,target[0]),max(top,target[1]))
                if top-bottom>0 and target[1]-target[0]>3*(top-bottom):
                    self.hold_until = now+5.
            return target
        # Follow level shifts too, even when the span in dB is unchanged.
        # Use the envelope of a whole refresh interval, not its last frame.
        tolerance = .075*(top-bottom)
        if max(abs(bottom-lower),abs(top-upper)) <= tolerance:
            self.pending = None
            return None
        if self.pending is None:
            self.pending = (now,lower,upper)
            return None
        since,lo,hi = self.pending
        lo,hi = min(lower,lo),max(upper,hi)
        if now-since < 1.25 or now < self.hold_until:
            self.pending = (since,lo,hi)
            return None
        self.reset()
        return (lo,hi) if max(abs(bottom-lo),abs(top-hi)) > tolerance else None
