"""Which tasks to get timed next: greedy value of information for the ROI interval.

The total value V is (to first order) linear in theta, so Var(V) ~= g' S g with g = dV/dtheta and S the posterior
covariance. Timing one more task j adds information along its design vector z_j (1, x - xbar, xbar, class j):
    S' = S - w S z z' S / (1 + w z' S z),
where w is the expected Fisher information of one *range* label at that task's predicted time (a range tells you
less than a stopwatch, and less still when the prediction sits in the middle of a wide range). The drop in Var(V) is
    w (g' S z)^2 / (1 + w z' S z).
Greedy batch selection applies the rank-one update after each pick, so the next pick accounts for what the previous
ones already taught. Tasks are grouped by (class, raw-estimate bin): every candidate in a bin has the same z.
Everything here is O(1) per candidate per pick and O(d^2) per accepted pick.
"""
import math

from . import censored, roi
from .censored import OFF


def candidates(fit, org, binned=None):
    """[(class_pos, bin_pos, z as {index: value}, mu)] for every (class, bin) cell."""
    binned = binned or roi.bin_classes(org, fit)
    out = []
    for pos, (c, (xb, bins)) in enumerate(zip(org["classes"], binned)):
        ci = fit.index.get(c["name"])
        for j, (_, x) in enumerate(bins):
            z = {0: 1.0, 1: x - xb, 2: xb}
            if ci is not None:
                z[OFF + ci] = 1.0
            mu = sum(fit.theta[i] * v for i, v in z.items())
            out.append((pos, j, z, mu))
    return out


def select(fit, org, n, cuts, room):
    """Pick n cells to time next. room: {(class_pos, bin_pos): untimed tasks left}, decremented in place.
    Returns [(class_pos, bin_pos, share of the current ROI variance this pick is expected to remove)]."""
    binned = roi.bin_classes(org, fit)
    g, _ = roi.value_gradient(fit, org, binned)
    S = [row[:] for row in fit.cov]
    d = len(S)
    A = [sum(S[i][j] * g[j] for j in range(d) if g[j]) for i in range(d)]      # S g
    var0 = sum(g[i] * A[i] for i in range(d))
    cands = candidates(fit, org, binned)
    w = [censored.expected_info_mu(mu, fit.sigma, cuts) for _, _, _, mu in cands]
    picks = []
    for _ in range(n):
        best, best_red = None, -1.0
        for k, (pos, cell, z, _) in enumerate(cands):
            if room.get((pos, cell), 0) <= 0:
                continue
            gz = sum(v * A[i] for i, v in z.items())
            zz = sum(vi * vj * S[i][j] for i, vi in z.items() for j, vj in z.items())
            red = w[k] * gz * gz / (1 + w[k] * zz)
            if red > best_red:
                best, best_red = k, red
        if best is None:
            break
        pos, cell, z, _ = cands[best]
        Sz = [sum(S[i][j] * v for j, v in z.items()) for i in range(d)]
        zSz = sum(z[i] * Sz[i] for i in z)
        za = sum(z[i] * A[i] for i in z)
        f = w[best] / (1 + w[best] * zSz)
        for i in range(d):
            if Sz[i]:
                Si = S[i]
                fi = f * Sz[i]
                for j in range(d):
                    if Sz[j]:
                        Si[j] -= fi * Sz[j]
                A[i] -= f * Sz[i] * za
        room[(pos, cell)] -= 1
        picks.append((pos, cell, best_red / var0 if var0 > 0 else 0.0))
    return picks
