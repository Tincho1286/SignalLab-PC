"""Labels for wall time spent executing a finite calculation."""


def elapsed_label(seconds):
    if seconds < .001:
        return 'Tiempo de cálculo · < 1 ms'
    if seconds < 1:
        return f'Tiempo de cálculo · {seconds * 1000:.0f} ms'
    return f'Tiempo de cálculo · {seconds:.2f} s'.replace('.', ',')
