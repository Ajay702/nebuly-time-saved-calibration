# Time-saved calibration for Nebuly AI ROI

A calibration layer that turns an AI-estimated "time a person would take" into calibrated time saved with error bars,
and the ROI headline into a p10 / p50 / p90 range. Unofficial demo for [Nebuly](https://www.nebuly.com), built only
from public information. Not affiliated with or endorsed by Nebuly.

## The problem

Nebuly's ROI is time saved x hourly cost - AI spend, and "Nebuly uses proprietary AI models to estimate the average time
required" per task ([ROI settings](https://docs.nebuly.com/documentation/setup/roi-settings.md)); until calibrated it
uses 15 minutes per action ([changelog](https://docs.nebuly.com/changelog/product-changelog.md)). Published checks find
such estimates biased: Anthropic's are "much more compressed than humans"
([Anthropic](https://www.anthropic.com/research/estimating-productivity-gains)), METR's judge "usually predicted longer
times than humans" ([METR](https://metr.org/notes/2026-02-17-exploratory-transcript-analysis-for-estimating-time-savings-from-coding-agents/)).
That error depends on the kind of task, so it doesn't average out, and a single "4,200 hours returned" can't say whether
it means 2,000 or 8,000.

## Run it

```bash
npm install && npm run dev                  # the page (reads committed results; offline, no keys)
python3 -m unittest discover -s tests       # 17 tests, Python standard library only
python3 -m timecal.eval                     # full evaluation, ~7 min, no model calls (judge answers are cached)
python3 -m timecal example && python3 -m timecal calibrate --tasks examples/tasks.csv \
    --labels examples/timed.csv --teams examples/teams.csv   # the CLI on a small synthetic org
```

## How it works (`timecal/`)

- `censored.py`: log true minutes = a + b(x - class mean x) + c(class mean x) + class offset + noise, x = log raw
  estimate. Timings may be ranges ("15 min to 1 h"), so the likelihood is interval-censored. Class offsets are pooled
  toward the global line; noise and pooling variances are set by Laplace-EM (joint MAP shrinks the noise and biases
  expected times low). Separate within/between-class slopes stop a compressed judge's class-level error leaking into the
  offsets. Damped Newton with analytic derivatives; a fit takes ~50 ms.
- `conformal.py`: 80% / 95% ranges per task. Scores need a true value; a range label gets one by drawing from the fitted
  model inside the range. Cross-fitted, so small label sets aren't split. Optional per-class (Mondrian) quantiles.
- `roi.py`: draws every parameter from its posterior, so an error in a class moves all its tasks together, then sums
  to hours, value and ROI per team. Also the naive independent-error band, to show why it fails.
- `active.py`: picks the next tasks to time by how much each would shrink the ROI variance, counting that a range label
  carries less information than a stopwatch. O(1) per candidate per pick.
- `judge.py`: the raw estimator. Claude Sonnet via the `claude` CLI (100 calls, 5 issues each), cached in `cache/`.

## Measured results

**SWE-bench Verified** (500 GitHub issues, annotated fix-time range), 5-fold CV, 12 label draws per fold:

| | Right range (95% CI) | Typical error | 80% range coverage |
|---|---|---|---|
| Flat 15 min | 52.2% | 2.28x | none given |
| Raw judge | 60.8% | 1.80x | none given |
| Calibrated, 50 timed | **66.2%** (62.7-69.7%) | **1.78x** | **81.4%** (79.8-82.9%), width 5.6x |
| Calibrated, 100 timed | 66.9% (63.3-70.7%) | 1.76x | 81.0% |

Paired log-error gain over the raw judge at 50 labels: -0.037 (95% CI -0.061 to -0.014). Calibration slope (true on
estimate, ideal 1): raw 0.80, calibrated 0.93. Coverage with range labels is a model-based estimate; label ranges
overlap the interval 98% of the time (upper bound). Misses: 158 of 500 issues stay in the wrong range at 100 labels,
e.g. `matplotlib-26208` (2-line fix, annotated <15 min, judge 75, calibrated 50) and `django-13212` (1-4 h, judge 25,
calibrated 21). Calibration fixes the systematic error, not an issue the judge misreads.

**Synthetic enterprise** (200 orgs, 20k interactions, 40 O*NET task classes, judge slope 0.5 and +28% bias, timings as
ranges, 50 timed tasks): the p10-p90 ROI range held the true ROI in **82.5%** of orgs (95% Wilson CI 76.6-87.1%;
target 80%). Independent-error bands: 4.5%. Median ROI error: flat default 87%, raw judge 29%, calibrated p50 8.7%.

**Choosing what to time** (60 orgs): timed tasks needed to halve the ROI range, chosen by expected variance reduction vs at random: mean 29.8 vs 48.5 (medians 20 vs 35), **38% fewer** (95% bootstrap CI 31-46%). Orgs not halved by 150 labels count as 160 (0 chosen, 2 random).

## How it would plug into Nebuly

Inputs already exist in the product: the per-interaction time estimate, taxonomy class, team, hourly cost and AI spend.
New input: a few dozen timed tasks per taxonomy, as ranges. It would sit between the time estimate and the ROI page,
feeding ranges to the ROI breakdowns and a "time these next" list to admins. Classes map to O*NET tasks in the
Anthropic Economic Index, and classes whose range misses the public 95% CI are flagged (9 of 40 here; all 9 correct).

## Limits

- SWE-bench labels are annotator guesses in four coarse ranges, for Python bug fixes only. Enterprise results are simulated.
- If a real judge errs in a way the model can't express (error growing with task length), ranges will be too narrow.
- Timings must be honest samples; time a person would take isn't time saved (rework is not modelled).
- Claude Sonnet stands in for Nebuly's proprietary estimator. AEI times are Claude estimates too: a prior, not truth.

## Data and licences

SWE-bench Verified ([HF](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified); no licence tag on the card,
the SWE-bench project is MIT): only ids, repo, range, title and patch size are committed. Anthropic Economic Index,
release 2026-01-15 ([HF](https://huggingface.co/datasets/Anthropic/EconomicIndex)), data CC-BY, code MIT. See
`data/licenses/`. Raw downloads go to `data/raw/` (git-ignored). Code: MIT.
