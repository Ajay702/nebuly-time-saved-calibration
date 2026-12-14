"""Per-task prediction intervals with conformal calibration, adapted to labels that are ranges.

Standard split conformal needs a true value per calibration point to score it. Here a calibration label only says
"between 15 and 60 minutes". The score used:

    s_i = |y_i - m_i| / sd_i,   y_i drawn from the fitted predictive N(m_i, sd_i^2) restricted to the label's range,

averaged over several draws (each draw carries weight 1/draws). If the model's shape is right, the imputed y has the
same distribution as the real one given its label, so the scores are exchangeable with the real ones; whether that
holds is checked empirically (synthetic data with known times, and bounds on SWE-bench below).

To avoid spending half of a small label budget on a calibration split, scores come from K-fold cross-fitting: each
label is scored by a model fitted without its fold (CV+ style). The interval for a new task is m +/- q * sd, with q the
conformal quantile of the scores. The Mondrian variant uses a class's own scores once it has at least MIN_CLASS of
them, and the pooled scores otherwise.

Coverage against range labels is reported as three numbers: the share of label ranges fully inside the interval (a
lower bound on true coverage), the share that overlap it (an upper bound) and the model-based expected coverage.
"""
import math
import random

from . import stats

MIN_CLASS = 8


class Conformal:
    def __init__(self, fit, scores, class_scores):
        self.fit, self.scores, self.class_scores = fit, scores, class_scores

    def q(self, level, cls=None):
        pool = self.class_scores.get(cls) if cls is not None else None
        if not pool or len(pool) < MIN_CLASS * DRAWS:
            pool = self.scores
        n = len(pool) / DRAWS
        k = min(1.0, math.ceil((n + 1) * level) / n)
        return stats.weighted_quantile([s for s, _ in pool], [w for _, w in pool], k)

    def interval(self, raw_minutes, cls, level=0.8, mondrian=False):
        """(lo, median, hi) in minutes."""
        m, sd = self.fit.predictive(raw_minutes, cls)
        q = self.q(level, cls if mondrian else None)
        return math.exp(m - q * sd), math.exp(m), math.exp(m + q * sd)


DRAWS = 10


def calibrate(labels, fit_fn, k=5, seed=0):
    """Cross-fitted conformal scores. fit_fn(list[Label]) -> censored.Fit."""
    rng = random.Random(seed)
    order = list(range(len(labels)))
    rng.shuffle(order)
    k = max(2, min(k, len(labels)))
    folds = [order[i::k] for i in range(k)]
    scores, class_scores = [], {}
    for f in folds:
        held = set(f)
        model = fit_fn([labels[i] for i in order if i not in held])
        for i in f:
            lab = labels[i]
            m, sd = model.predictive(math.exp(lab.x), lab.cls)
            for _ in range(DRAWS):
                y = stats.truncnorm_sample(rng, m, sd, lab.lo, lab.hi)
                s = (abs(y - m) / sd, 1.0 / DRAWS)
                scores.append(s)
                class_scores.setdefault(lab.cls, []).append(s)
    return Conformal(fit_fn(labels), scores, class_scores)


def coverage_terms(lo, hi, pl, pu, m, sd):
    """For one range label [lo, hi] and interval [pl, pu] (all log minutes): (inside, overlaps, expected)."""
    inside = lo >= pl and hi <= pu
    overlaps = not (hi < pl or lo > pu)
    a, b = max(lo, pl), min(hi, pu)
    if b <= a:
        exp_cov = 0.0
    else:
        num = math.exp(stats.log_prob_interval((a - m) / sd, (b - m) / sd))
        den = math.exp(stats.log_prob_interval((lo - m) / sd if lo != -math.inf else -math.inf,
                                               (hi - m) / sd if hi != math.inf else math.inf))
        exp_cov = min(1.0, num / den) if den > 0 else float(inside)
    return inside, overlaps, exp_cov
