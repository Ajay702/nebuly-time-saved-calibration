"""Numerical helpers, stdlib only: the normal distribution, small dense linear algebra, quantiles and intervals."""
import math
import random

SQRT2 = math.sqrt(2.0)
LOG_SQRT_2PI = 0.5 * math.log(2 * math.pi)


# ---- normal distribution -------------------------------------------------------------------------------------------

def pdf(z):
    if math.isinf(z):
        return 0.0
    return math.exp(-0.5 * z * z - LOG_SQRT_2PI)


def cdf(z):
    if z == -math.inf:
        return 0.0
    if z == math.inf:
        return 1.0
    return 0.5 * math.erfc(-z / SQRT2)


def sf(z):
    """Upper tail 1 - cdf(z), accurate for large z."""
    return cdf(-z)


def _log_sf(z):
    """log(1 - cdf(z)) without underflow for large z (Mills-ratio expansion beyond z = 30)."""
    if z < 30:
        return math.log(max(sf(z), 1e-320))
    # asymptotic: sf(z) ~ pdf(z)/z * (1 - 1/z^2 + 3/z^4)
    return -0.5 * z * z - LOG_SQRT_2PI - math.log(z) + math.log(1 - 1 / z ** 2 + 3 / z ** 4)


def log_prob_interval(a, b):
    """log(cdf(b) - cdf(a)) for a < b, stable in both tails. a may be -inf, b may be +inf."""
    if a == -math.inf and b == math.inf:
        return 0.0
    if a > 0:  # reflect into the lower tail where differences are exact
        a, b = -b, -a
    if b == math.inf:
        return _log_sf(a)
    if a == -math.inf:
        return _log_sf(-b)
    hi = cdf(b)
    lo = cdf(a)
    d = hi - lo
    if d > 1e-300:
        return math.log(d)
    # both deep in the lower tail: cdf(b) - cdf(a) = sf(-b) - sf(-a)
    lb = _log_sf(-b)
    la = _log_sf(-a)
    return lb + math.log1p(-math.exp(la - lb)) if la < lb else lb - 50


def ppf(p):
    """Inverse normal CDF (Acklam's rational approximation refined by one Halley step)."""
    if p <= 0:
        return -math.inf
    if p >= 1:
        return math.inf
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    pl = 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    elif p <= 1 - pl:
        q = p - 0.5
        r = q * q
        x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
            (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    else:
        q = math.sqrt(-2 * math.log(1 - p))
        x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    e = cdf(x) - p
    u = e * math.sqrt(2 * math.pi) * math.exp(x * x / 2)
    return x - u / (1 + x * u / 2)


def truncnorm_sample(rng, mu, sd, lo, hi):
    """Draw from N(mu, sd^2) truncated to [lo, hi] by inverse CDF (lo/hi may be infinite)."""
    a = cdf((lo - mu) / sd) if lo != -math.inf else 0.0
    b = cdf((hi - mu) / sd) if hi != math.inf else 1.0
    if b - a < 1e-12:  # interval far in a tail: put the draw at the nearer edge
        return lo if abs(lo - mu) < abs(hi - mu) else hi
    u = a + rng.random() * (b - a)
    return mu + sd * ppf(min(max(u, 1e-15), 1 - 1e-15))


# ---- linear algebra on lists ---------------------------------------------------------------------------------------

def cholesky(A):
    """Lower-triangular L with L L^T = A, or None if A is not positive definite."""
    n = len(A)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        Li = L[i]
        for j in range(i + 1):
            Lj = L[j]
            s = A[i][j] - sum(Li[k] * Lj[k] for k in range(j))
            if i == j:
                if s <= 0:
                    return None
                Li[i] = math.sqrt(s)
            else:
                Li[j] = s / Lj[j]
    return L


def chol_solve(L, b):
    n = len(L)
    y = [0.0] * n
    for i in range(n):
        y[i] = (b[i] - sum(L[i][k] * y[k] for k in range(i))) / L[i][i]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - sum(L[k][i] * x[k] for k in range(i + 1, n))) / L[i][i]
    return x


def chol_inverse(L):
    n = len(L)
    cols = [chol_solve(L, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def mat_vec(A, v):
    return [sum(a * b for a, b in zip(row, v)) for row in A]


def dot(u, v):
    return sum(a * b for a, b in zip(u, v))


# ---- summaries -----------------------------------------------------------------------------------------------------

def quantile(xs, q):
    s = sorted(xs)
    if not s:
        return float("nan")
    pos = q * (len(s) - 1)
    i = int(math.floor(pos))
    j = min(i + 1, len(s) - 1)
    return s[i] + (s[j] - s[i]) * (pos - i)


def weighted_quantile(values, weights, q):
    """Smallest v with cumulative weight >= q * total (the conformal 'upper' quantile)."""
    pairs = sorted(zip(values, weights))
    total = sum(weights)
    acc = 0.0
    for v, w in pairs:
        acc += w
        if acc >= q * total - 1e-12:
            return v
    return pairs[-1][0]


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def wilson(k, n, z=1.959964):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def bootstrap_ci(xs, stat=mean, reps=2000, seed=0, level=0.95):
    rng = random.Random(seed)
    xs = list(xs)
    n = len(xs)
    vals = sorted(stat([xs[rng.randrange(n)] for _ in range(n)]) for _ in range(reps))
    lo = (1 - level) / 2
    return (quantile(vals, lo), quantile(vals, 1 - lo))
