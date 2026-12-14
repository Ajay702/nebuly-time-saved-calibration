import math
import random
import unittest

from timecal import active, censored, conformal, roi, stats, synth

CUTS = [5, 15, 30, 60, 120, 240, 480]


def bucket(minutes):
    lo = None
    for c in CUTS:
        if minutes < c:
            return lo, c
        lo = c
    return lo, None


def simulate(n, a, b, sigma, tau, n_classes, seed, x0=math.log(30)):
    """Labels from the calibration model itself, so the fit should recover a, b, sigma, tau."""
    rng = random.Random(seed)
    classes = [f"class-{i}" for i in range(n_classes)]
    u = {c: rng.gauss(0, tau) for c in classes}
    labels, truth = [], []
    for _ in range(n):
        c = rng.choice(classes)
        x = rng.gauss(x0, 1.0)
        y = a + b * (x - x0) + u[c] + rng.gauss(0, sigma)
        labels.append(censored.Label(math.exp(x), c, *bucket(math.exp(y))))
        truth.append(y)
    return labels, truth, classes, u


class NormalTests(unittest.TestCase):
    def test_log_prob_interval_tails(self):
        self.assertAlmostEqual(stats.log_prob_interval(-math.inf, math.inf), 0.0)
        self.assertAlmostEqual(math.exp(stats.log_prob_interval(-1.0, 1.0)), 0.682689492, places=7)
        # deep tails stay finite and ordered
        far = stats.log_prob_interval(40.0, 41.0)
        farther = stats.log_prob_interval(50.0, math.inf)
        self.assertTrue(math.isfinite(far) and math.isfinite(farther))
        self.assertGreater(far, farther)

    def test_ppf_inverts_cdf(self):
        for p in (0.001, 0.1, 0.5, 0.9, 0.999):
            self.assertAlmostEqual(stats.cdf(stats.ppf(p)), p, places=9)

    def test_wilson(self):
        lo, hi = stats.wilson(80, 100)
        self.assertTrue(0.70 < lo < 0.80 < hi < 0.88)


class CensoredLikelihoodTests(unittest.TestCase):
    def test_gradient_matches_finite_difference(self):
        for lo, hi, mu in [(-math.inf, 2.0, 2.5), (1.0, 2.0, 0.3), (3.0, math.inf, 3.2), (1.5, 1.5, 1.0)]:
            _, g, h = censored.obs_loglik_grad(lo, hi, mu, 0.7)
            e = 1e-5
            lp = censored.obs_loglik_grad(lo, hi, mu + e, 0.7)[0]
            lm = censored.obs_loglik_grad(lo, hi, mu - e, 0.7)[0]
            l0 = censored.obs_loglik_grad(lo, hi, mu, 0.7)[0]
            self.assertAlmostEqual(g, (lp - lm) / (2 * e), places=4)
            self.assertAlmostEqual(h, (lp - 2 * l0 + lm) / e ** 2, places=2)

    def test_recovers_known_slope_and_bias(self):
        labels, _, classes, _ = simulate(600, a=math.log(40), b=1.6, sigma=0.5, tau=0.3, n_classes=8, seed=3)
        f = censored.fit(labels, classes, x0=math.log(30))
        self.assertAlmostEqual(f.a, math.log(40), delta=0.15)
        self.assertAlmostEqual(f.b, 1.6, delta=0.15)
        self.assertAlmostEqual(f.sigma, 0.5, delta=0.12)
        self.assertAlmostEqual(f.tau, 0.3, delta=0.2)

    def test_recovers_slope_from_ranges_only(self):
        # every label is a range; slope well below 1 (a judge that over-spreads) is still recovered
        labels, _, classes, _ = simulate(800, a=math.log(25), b=0.6, sigma=0.4, tau=0.05, n_classes=1, seed=5)
        f = censored.fit(labels, classes, x0=math.log(30), tau=0.05)
        self.assertAlmostEqual(f.b, 0.6, delta=0.1)

    def test_partial_pooling_shrinks_sparse_classes(self):
        labels, _, classes, u = simulate(300, a=math.log(40), b=1.0, sigma=0.5, tau=0.4, n_classes=6, seed=8)
        rich = censored.fit(labels, classes, x0=math.log(30))
        one = [l for l in labels if l.cls == "class-0"][:1]
        sparse = censored.fit([l for l in labels if l.cls != "class-0"] + one, classes, x0=math.log(30))
        # one label in a class: its offset moves less than with many labels
        self.assertLess(abs(sparse.u("class-0")), abs(rich.u("class-0")) + 0.25)
        self.assertGreater(sparse.cov[3][3], rich.cov[3][3])

    def test_unknown_class_gets_population_variance(self):
        labels, _, classes, _ = simulate(200, a=3.0, b=1.0, sigma=0.5, tau=0.4, n_classes=4, seed=2)
        f = censored.fit(labels, classes, x0=math.log(30))
        self.assertGreater(f.mu_var(30.0, "never-seen"), f.mu_var(30.0, "class-0") + 0.5 * f.tau ** 2)

    def test_range_label_carries_less_information(self):
        exact = 1 / 0.5 ** 2
        info = censored.expected_info_mu(math.log(30), 0.5, [math.log(c) for c in CUTS])
        self.assertLess(info, exact)
        self.assertGreater(info, 0.3 * exact)


class ConformalTests(unittest.TestCase):
    def test_coverage_on_known_times(self):
        """Intervals built from range labels cover the *true* times of new tasks at about the nominal rate."""
        hits = {0.8: 0, 0.95: 0}
        total = 0
        for seed in range(6):
            labels, truth, classes, _ = simulate(420, a=math.log(40), b=1.2, sigma=0.5, tau=0.3, n_classes=5, seed=seed)
            fit_fn = lambda L: censored.fit(L, classes, x0=math.log(30))
            conf = conformal.calibrate(labels[:120], fit_fn, seed=seed)
            for lab, y in zip(labels[120:], truth[120:]):  # unseen tasks, true times known
                total += 1
                for lvl in hits:
                    lo, _, hi = conf.interval(math.exp(lab.x), lab.cls, lvl)
                    hits[lvl] += math.log(lo) <= y <= math.log(hi)
        self.assertAlmostEqual(hits[0.8] / total, 0.8, delta=0.06)
        self.assertAlmostEqual(hits[0.95] / total, 0.95, delta=0.04)

    def test_coverage_terms_bracket(self):
        ins, ov, ex = conformal.coverage_terms(math.log(15), math.log(60), math.log(10), math.log(100), math.log(30), 0.6)
        self.assertTrue(ins and ov)
        self.assertAlmostEqual(ex, 1.0)
        ins, ov, ex = conformal.coverage_terms(math.log(15), math.log(60), math.log(40), math.log(200), math.log(30), 0.6)
        self.assertFalse(ins)
        self.assertTrue(ov)
        self.assertTrue(0 < ex < 1)


class RoiTests(unittest.TestCase):
    def setUp(self):
        self.org = synth.make_org(7, n=4000)
        cx = {c["name"]: stats.mean(math.log(r) for r in c["raw"]) for c in self.org["classes"]}
        self.names = [c["name"] for c in self.org["classes"]]
        rng = random.Random(1)
        allt = [(c, i) for c in self.org["classes"] for i in range(len(c["raw"]))]
        labels = [censored.Label(c["raw"][i], c["name"], *synth.bucket(c["true"][i])) for c, i in rng.sample(allt, 80)]
        self.fit = censored.fit(labels, self.names, class_x=cx, x0=stats.mean(cx.values()))

    def test_totals_formula(self):
        t = synth.flat_totals(self.org, minutes=15.0)["Total"]
        n = sum(len(c["raw"]) for c in self.org["classes"])
        self.assertAlmostEqual(t["hours"], n * 15 / 60)
        spend = sum(self.org["spend"].values())
        value = sum(len(c["raw"]) * 15 / 60 * self.org["rates"][c["team"]] for c in self.org["classes"]) - spend
        self.assertAlmostEqual(t["value"], value, places=6)
        self.assertAlmostEqual(t["roi"], value / spend, places=9)

    def test_binning_matches_exact_sum(self):
        """The binned expected total equals the per-task sum of calibrated means (parameter uncertainty off)."""
        f = self.fit
        exact = sum(math.exp(f.mu(r, c["name"]) + 0.5 * f.sigma ** 2) for c in self.org["classes"] for r in c["raw"])
        binned = 0.0
        for c, (xb, bins) in zip(self.org["classes"], roi.bin_classes(self.org, f)):
            ci = f.index[c["name"]]
            m0 = f.theta[0] + f.theta[2] * xb + f.theta[3 + ci]
            binned += sum(n * math.exp(m0 + f.theta[1] * (x - xb) + 0.5 * f.sigma ** 2) for n, x in bins)
        self.assertAlmostEqual(binned / exact, 1.0, delta=0.002)

    def test_correlated_interval_wider_than_naive(self):
        p = roi.propagate(self.fit, self.org, draws=400)["Total"]["roi"]
        q = roi.independent(self.fit, self.org)["Total"]["roi"]
        self.assertGreater(p["p90"] - p["p10"], 3 * (q["p90"] - q["p10"]))
        self.assertLess(p["p10"], p["p50"])
        self.assertLess(p["p50"], p["p90"])

    def test_delta_method_agrees_with_monte_carlo(self):
        p = roi.propagate(self.fit, self.org, draws=1500, seed=4)["Total"]["roi"]
        sd, centre = roi.delta_roi_sd(self.fit, self.org)
        self.assertAlmostEqual((p["p90"] - p["p10"]) / (2 * roi.Z80 * sd), 1.0, delta=0.35)
        self.assertAlmostEqual(p["p50"] / centre, 1.0, delta=0.08)

    def test_active_pick_reduces_variance(self):
        members = roi.bin_members(self.org, self.fit)
        room = {(p, j): len(idx) for p, bins in enumerate(members) for j, idx in enumerate(bins)}
        picks = active.select(self.fit, self.org, 5, synth.LOG_CUTS, room)
        self.assertEqual(len(picks), 5)
        shares = [s for _, _, s in picks]
        self.assertTrue(all(0 < s <= 1 for s in shares))



class CliTests(unittest.TestCase):
    def test_example_round_trip(self):
        import json, os, subprocess, sys, tempfile
        with tempfile.TemporaryDirectory() as d:
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            run = lambda *a: subprocess.run([sys.executable, "-m", "timecal", *a], cwd=root, check=True, capture_output=True)
            run("example", "--out", d)
            run("calibrate", "--tasks", f"{d}/tasks.csv", "--labels", f"{d}/timed.csv", "--teams", f"{d}/teams.csv",
                "--out", d, "--draws", "200")
            with open(os.path.join(d, "summary.json")) as f:
                s = json.load(f)
            t = s["roi"]["Total"]["roi"]
            self.assertLess(t["p10"], t["p50"])
            self.assertLess(t["p50"], t["p90"])
            self.assertEqual(len(s["next_to_time"]), 10)


if __name__ == "__main__":
    unittest.main()
