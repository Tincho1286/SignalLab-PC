"""Distribution metadata shared by the probability engine and the library."""

from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class Family:
    label: str
    backend: str
    parameters: tuple[tuple[str, str, str], ...]
    discrete: bool = False


# Each parameter has a public name, a SciPy keyword and a domain.
FAMILIES = MappingProxyType({
    'bernoulli': Family('Bernoulli', 'bernoulli', (('p', 'p', 'probability'),), True),
    'binomial': Family('Binomial', 'binom', (('trials', 'n', 'count'), ('p', 'p', 'probability')), True),
    'negative_binomial': Family('Binomial negativa', 'nbinom', (
        ('successes', 'n', 'positive_count'), ('p', 'p', 'positive_probability')), True),
    'poisson': Family('Poisson', 'poisson', (('rate', 'mu', 'nonnegative'),), True),
    'geometric': Family('Geométrica', 'geom', (('p', 'p', 'positive_probability'),), True),
    'hypergeometric': Family('Hipergeométrica', 'hypergeom', (
        ('population', 'M', 'positive_count'), ('successes', 'n', 'count'), ('draws', 'N', 'count')), True),
    'discrete_uniform': Family('Uniforme discreta', 'randint', (
        ('low', 'low', 'integer'), ('high', 'high', 'integer')), True),
    'categorical': Family('Categórica', 'rv_discrete', (('probabilities', 'probabilities', 'vector'),), True),
    'uniform': Family('Uniforme continua', 'uniform', (('low', 'loc', 'real'), ('high', 'scale', 'real'))),
    'normal': Family('Normal', 'norm', (('mean', 'loc', 'real'), ('std', 'scale', 'positive'))),
    'exponential': Family('Exponencial', 'expon', (('scale', 'scale', 'positive'),)),
    'gamma': Family('Gamma', 'gamma', (('shape', 'a', 'positive'), ('scale', 'scale', 'positive'))),
    'beta': Family('Beta', 'beta', (('alpha', 'a', 'positive'), ('beta', 'b', 'positive'))),
    'rayleigh': Family('Rayleigh', 'rayleigh', (('scale', 'scale', 'positive'),)),
    'rician': Family('Rician', 'rice', (('ratio', 'b', 'nonnegative'), ('scale', 'scale', 'positive'))),
    'nakagami': Family('Nakagami', 'nakagami', (('shape', 'nu', 'nakagami'), ('scale', 'scale', 'positive'))),
    'weibull': Family('Weibull', 'weibull_min', (('shape', 'c', 'positive'), ('scale', 'scale', 'positive'))),
    'lognormal': Family('Lognormal', 'lognorm', (
        ('log_mean', 'scale', 'real'), ('log_std', 's', 'positive'))),
    'chi_square': Family('Chi-cuadrado', 'chi2', (('df', 'df', 'positive'),)),
    'student_t': Family('Student t', 't', (('df', 'df', 'positive'),)),
    'f': Family('F', 'f', (('df_num', 'dfn', 'positive'), ('df_den', 'dfd', 'positive'))),
    'laplace': Family('Laplace', 'laplace', (('location', 'loc', 'real'), ('scale', 'scale', 'positive'))),
    'cauchy': Family('Cauchy', 'cauchy', (('location', 'loc', 'real'), ('scale', 'scale', 'positive'))),
})
