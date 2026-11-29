"""Bounded-memory detection of repeated states under exactly zero input."""


class ZeroInputCycle:
    """Brent detector restarted at every new run of zero input."""

    def __init__(self):
        self.start = None
        self.cycle = None

    def before(self, is_zero, states, index):
        if not is_zero:
            self.start = None
            self.cycle = None
        elif self.start is None:
            self.start = index
            self.anchor = tuple(states)
            self.power = 1
            self.length = 0

    def after(self, states, index, zero):
        if self.start is None or self.cycle is not None or not states:
            return
        self.length += 1
        current = tuple(states)
        if current == self.anchor:
            self.cycle = {'period': self.length, 'detected_at': index,
                          'nonzero_state': any(value != zero for value in current),
                          'zero_input_since': self.start}
        elif self.length == self.power:
            self.anchor = current
            self.power *= 2
            self.length = 0
