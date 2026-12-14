"""Interval-censored log-normal calibration with partial pooling across task classes.

Model, on log-minutes (x = log raw estimate, xbar_c = mean of x over ALL of class c's interactions, labelled or not):
    y_i = a + b * (x_i - xbar_c) + c * (xbar_c - x0) + u_c + e_i,     e_i ~ N(0, sigma^2),  u_c ~ N(0, tau^2)

  * b is the within-class slope: how true time moves with the raw estimate inside one class.
  * c is the between-class slope. Keeping it separate (the Mundlak device) matters: a compressed judge squeezes
    differences between classes and within them by different amounts, and a single slope would push that mismatch
    into the class offsets, which the pooling prior then shrinks the wrong way.
  * u_c is the class offset, shrunk toward the global line by tau.

Labels are ranges [lo, hi] (either end may be open), so label i contributes
    P(lo <= y_i <= hi) = Phi((hi - mu_i)/sigma) - Phi((lo - mu_i)/sigma);
exact timings (lo == hi) use the normal density.

Fit: theta = (a, b, c, u_1..u_C) by damped Newton (analytic gradient, Hessian from per-label second derivatives).
sigma and tau are set by Laplace-EM: given the posterior of theta, sigma^2 is the average expected squared residual
(truncated-normal second moment within each label's range, plus the posterior variance of mu_i) and tau^2 the average
posterior second moment of the labelled classes' offsets. Joint MAP of sigma with this many class offsets shrinks
sigma badly (each class with one label can explain its label exactly), which biases expected times low.
The inverse Hessian at the optimum is the Laplace posterior covariance of theta, reused by conformal, ROI and active
labelling.
"""
import math

from . import stats

OFF = 3                    # index of the first class offset in theta
PRIOR_A = (0.0, 10.0)      # a ~ N(0, 10^2)
PRIOR_B = (1.0, 1.0)       # b, c ~ N(1, 1): weakly centred on "the judge is right up to scale"
SIGMA_MIN, SIGMA_MAX = 0.05, 3.0
TAU_MIN, TAU_MAX = 0.03, 2.5


class Label:
    __slots__ = ("x", "cls", "lo", "hi")

    def __init__(self, raw_minutes, cls, lo_minutes, hi_minutes):
        self.x = math.log(raw_minutes)
        self.cls = cls
        self.lo = math.log(lo_minutes) if lo_minutes else -math.inf
        self.hi = math.log(hi_minutes) if hi_minutes else math.inf


def _std(lo, hi, mu, sig):
    al = (lo - mu) / sig if lo != -math.inf else -math.inf
    be = (hi - mu) / sig if hi != math.inf else math.inf
    return al, be


def obs_loglik_grad(lo, hi, mu, sig):
    """Log-likelihood of one label and its first and second derivatives in mu."""
    if lo == hi:  # exact timing
        z = (lo - mu) / sig
        return -0.5 * z * z - math.log(sig) - stats.LOG_SQRT_2PI, z / sig, -1.0 / sig ** 2
    al, be = _std(lo, hi, mu, sig)
    lp = stats.log_prob_interval(al, be)
    P = math.exp(lp)
    if P < 1e-300:  # far outside the range: behave like an exact observation at the nearer edge
        edge = lo if mu < lo else hi
        z = (edge - mu) / sig
        return lp, z / sig, -1.0 / sig ** 2
    pa, pb = stats.pdf(al), stats.pdf(be)
    r = (pa - pb) / P
    ta = al * pa if pa else 0.0
    tb = be * pb if pb else 0.0
    g = r / sig
    h = ((ta - tb) / P - r * r) / sig ** 2
    return lp, g, h


def expected_sq_resid(lo, hi, mu, sig):
    """E[(y - mu)^2] for y ~ N(mu, sig^2) restricted to [lo, hi] (truncated-normal second moment)."""
    if lo == hi:
        return (lo - mu) ** 2
    al, be = _std(lo, hi, mu, sig)
    P = math.exp(stats.log_prob_interval(al, be))
    if P < 1e-12:
        edge = lo if mu < lo else hi
        return (edge - mu) ** 2
    ta = al * stats.pdf(al) if al != -math.inf else 0.0
    tb = be * stats.pdf(be) if be != math.inf else 0.0
    return sig ** 2 * max(1.0 + (ta - tb) / P, 0.0)


def expected_info_mu(mu, sigma, cuts):
    """Expected Fisher information about mu from one label that reports which of the ranges set by `cuts` (log
    minutes) the true time fell in. An exact timing would give 1/sigma^2; ranges give less."""
    edges = [-math.inf] + list(cuts) + [math.inf]
    info = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        al, be = _std(lo, hi, mu, sigma)
        P = math.exp(stats.log_prob_interval(al, be))
        if P > 1e-12:
            info += (stats.pdf(al) - stats.pdf(be)) ** 2 / P
    return info / sigma ** 2


class Fit:
    """A fitted calibration. theta = [a, b, c, u_1..u_C]; cov is the Laplace posterior covariance of theta."""

    def __init__(self, theta, cov, classes, class_x, x0, sigma, tau, labels_per_class):
        self.theta, self.cov, self.classes, self.class_x = theta, cov, classes, class_x
        self.x0, self.sigma, self.tau = x0, sigma, tau
        self.index = {c: i for i, c in enumerate(classes)}
        self.labels_per_class = labels_per_class
        self.n_labels = sum(labels_per_class.values())

    a = property(lambda self: self.theta[0])
    b = property(lambda self: self.theta[1])
    c = property(lambda self: self.theta[2])

    def xbar(self, cls, x):
        return self.class_x.get(cls, x)

    def u(self, cls):
        i = self.index.get(cls)
        return self.theta[OFF + i] if i is not None else 0.0

    def design(self, raw_minutes, cls):
        """d mu / d theta as a sparse {index: value} map."""
        x = math.log(raw_minutes)
        xb = self.xbar(cls, x)
        z = {0: 1.0, 1: x - xb, 2: xb - self.x0}
        i = self.index.get(cls)
        if i is not None:
            z[OFF + i] = 1.0
        return z

    def mu(self, raw_minutes, cls):
        return sum(self.theta[i] * v for i, v in self.design(raw_minutes, cls).items())

    def mu_var(self, raw_minutes, cls):
        """Posterior variance of mu (parameter uncertainty only). Classes outside the fit get the full tau^2."""
        z = self.design(raw_minutes, cls)
        v = sum(z[i] * z[j] * self.cov[i][j] for i in z for j in z)
        if cls not in self.index:
            v += self.tau ** 2
        return v

    def predictive(self, raw_minutes, cls):
        """(mean, sd) of log true minutes for a new task: parameter uncertainty plus residual sigma."""
        return self.mu(raw_minutes, cls), math.sqrt(self.mu_var(raw_minutes, cls) + self.sigma ** 2)

    def median_minutes(self, raw_minutes, cls):
        return math.exp(self.mu(raw_minutes, cls))

    def mean_minutes(self, raw_minutes, cls):
        """Expected minutes (log-normal mean): the right quantity to add up into hours returned."""
        m, sd = self.predictive(raw_minutes, cls)
        return math.exp(m + 0.5 * sd * sd)


def _rows(labels, cls_idx, class_x, classes, x0):
    rows = []
    for lab, ci in zip(labels, cls_idx):
        xb = class_x.get(classes[ci], lab.x)
        rows.append((lab.lo, lab.hi, (1.0, lab.x - xb, xb - x0), OFF + ci))
    return rows


def _mu(theta, row):
    z = row[2]
    return theta[0] * z[0] + theta[1] * z[1] + theta[2] * z[2] + theta[row[3]]


def _objective(theta, rows, sig, tau):
    val = sum(obs_loglik_grad(r[0], r[1], _mu(theta, r), sig)[0] for r in rows)
    val -= 0.5 * ((theta[0] - PRIOR_A[0]) / PRIOR_A[1]) ** 2
    val -= 0.5 * (((theta[1] - PRIOR_B[0]) / PRIOR_B[1]) ** 2 + ((theta[2] - PRIOR_B[0]) / PRIOR_B[1]) ** 2)
    val -= 0.5 * sum(t * t for t in theta[OFF:]) / tau ** 2
    return -val


def _grad_hess(theta, rows, sig, tau):
    d = len(theta)
    g = [0.0] * d
    H = [[0.0] * d for _ in range(d)]
    for r in rows:
        _, gm, hm = obs_loglik_grad(r[0], r[1], _mu(theta, r), sig)
        idx = (0, 1, 2, r[3])
        z = r[2] + (1.0,)
        for k in range(4):
            g[idx[k]] -= gm * z[k]
            for m in range(4):
                H[idx[k]][idx[m]] -= hm * z[k] * z[m]
    g[0] += (theta[0] - PRIOR_A[0]) / PRIOR_A[1] ** 2; H[0][0] += 1 / PRIOR_A[1] ** 2
    for i in (1, 2):
        g[i] += (theta[i] - PRIOR_B[0]) / PRIOR_B[1] ** 2; H[i][i] += 1 / PRIOR_B[1] ** 2
    for i in range(OFF, d):
        g[i] += theta[i] / tau ** 2
        H[i][i] += 1 / tau ** 2
    return g, H


def _newton(theta, rows, sig, tau, iters=60):
    f = _objective(theta, rows, sig, tau)
    for _ in range(iters):
        g, H = _grad_hess(theta, rows, sig, tau)
        lam = 0.0
        while True:  # Levenberg damping until positive definite
            Hd = [row[:] for row in H]
            for i in range(len(Hd)):
                Hd[i][i] += lam
            L = stats.cholesky(Hd)
            if L is not None:
                break
            lam = max(lam * 10, 1e-4)
        step = stats.chol_solve(L, g)
        t = 1.0
        while t > 1e-8:
            cand = [th - t * st for th, st in zip(theta, step)]
            fc = _objective(cand, rows, sig, tau)
            if fc <= f + 1e-12:
                break
            t *= 0.5
        if t <= 1e-8:
            break
        done = f - fc < 1e-10
        theta, f = cand, fc
        if done:
            break
    _, H = _grad_hess(theta, rows, sig, tau)
    return theta, H


def fit(labels, classes=None, class_x=None, x0=None, sigma=None, tau=None, em_iters=40):
    """Fit the calibration to interval labels.

    labels  : list of Label
    classes : every class the ROI will need (labelled or not); unlabelled classes keep their prior N(0, tau^2)
    class_x : {class: mean log raw estimate over all its interactions}; defaults to the labels' own mean
    x0      : centre for log raw estimates (pass the deployment-wide mean so fits are comparable)
    sigma, tau : fix instead of estimating
    """
    classes = list(classes) if classes is not None else sorted({l.cls for l in labels})
    for l in labels:
        if l.cls not in classes:
            classes.append(l.cls)
    index = {c: i for i, c in enumerate(classes)}
    cls_idx = [index[l.cls] for l in labels]
    if class_x is None:
        acc = {}
        for l in labels:
            acc.setdefault(l.cls, []).append(l.x)
        class_x = {k: stats.mean(v) for k, v in acc.items()}
    if x0 is None:
        x0 = stats.mean(class_x.values()) if class_x else 0.0
    rows = _rows(labels, cls_idx, class_x, classes, x0)
    theta = [_init_a(labels), 1.0, 1.0] + [0.0] * len(classes)
    est_s, est_t = sigma is None, tau is None
    sig = 0.8 if est_s else sigma
    tau = 0.4 if est_t else tau
    seen = sorted(set(cls_idx))
    H = None
    for _ in range(em_iters if (est_s or est_t) else 1):
        theta, H = _newton(theta, rows, sig, tau)
        if not (est_s or est_t) or not rows:
            break
        cov = stats.chol_inverse(stats.cholesky(H))
        new_s, new_t = sig, tau
        if est_s:
            tot = 0.0
            for r in rows:
                idx = (0, 1, 2, r[3])
                z = r[2] + (1.0,)
                vmu = sum(z[k] * z[m] * cov[idx[k]][idx[m]] for k in range(4) for m in range(4))
                tot += expected_sq_resid(r[0], r[1], _mu(theta, r), sig) + vmu
            new_s = min(max(math.sqrt(tot / len(rows)), SIGMA_MIN), SIGMA_MAX)
        if est_t and seen:
            new_t = math.sqrt(stats.mean(theta[OFF + c] ** 2 + cov[OFF + c][OFF + c] for c in seen))
            new_t = min(max(new_t, TAU_MIN), TAU_MAX)
        moved = abs(new_s - sig) + abs(new_t - tau)
        sig, tau = new_s, new_t
        if moved < 1e-4:
            break
    theta, H = _newton(theta, rows, sig, tau)
    cov = stats.chol_inverse(stats.cholesky(H))
    per = {c: 0 for c in classes}
    for l in labels:
        per[l.cls] += 1
    return Fit(theta, cov, classes, dict(class_x), x0, sig, tau, per)


def _init_a(labels):
    mids = []
    for l in labels:
        if l.lo != -math.inf and l.hi != math.inf:
            mids.append(0.5 * (l.lo + l.hi))
        elif l.lo != -math.inf:
            mids.append(l.lo + 0.7)
        elif l.hi != math.inf:
            mids.append(l.hi - 0.7)
    return stats.mean(mids) if mids else 3.0
