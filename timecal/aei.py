"""Anthropic Economic Index (release 2026-01-15, 1P API, 2025-11-13 to 2025-11-20): public per-O*NET-task times.

`human_only_time` is the AEI's estimate of how long a person would take without AI, in hours, with a 95% CI for the
mean. Note it is itself a model estimate (Claude reading conversations), so it is a public prior, not ground truth.

`prepare()` reads the raw CSV once and writes data/aei_tasks.json: 40 high-volume tasks, eight for each of five
enterprise teams, which the synthetic enterprise uses as its task classes.
"""
import csv
import json
import os

from .llm import ROOT

RAW = os.path.join(ROOT, "data", "raw", "aei", "aei_raw_1p_api_2025-11-13_to_2025-11-20.csv")
DERIVED = os.path.join(ROOT, "data", "aei_tasks.json")

TEAMS = {
    "Engineering": ["software", "program", "debug", "code", "computer systems", "web site", "database"],
    "Data & analytics": ["data", "statistic", "model", "analyze"],
    "Marketing & sales": ["market", "sales", "advertis", "customer", "promot", "brand"],
    "Finance & legal": ["financ", "accounting", "tax", "legal", "contract", "budget", "investment"],
    "Operations & support": ["schedul", "reformat", "edit copy", "correspond", "letters", "memos", "policies",
                             "procedures", "records", "meeting", "train"],
}
EXCLUDE = {"Operations & support": ["program", "software", "code", "computer", "debug"],
           "Marketing & sales": ["program", "software"],
           "Data & analytics": ["program", "software", "code"]}
PER_TEAM = 8


def read_times():
    """{task: {mean, lo, hi, median, count, with_ai}} for every O*NET task in the global 1P API slice (hours)."""
    want = {"onet_task_human_only_time_mean": "mean", "onet_task_human_only_time_mean_ci_lower": "lo",
            "onet_task_human_only_time_mean_ci_upper": "hi", "onet_task_human_only_time_median": "median",
            "onet_task_human_only_time_count": "count", "onet_task_human_with_ai_time_mean": "with_ai"}
    out = {}
    with open(RAW, newline="") as f:
        for r in csv.DictReader(f):
            if r["geo_id"] != "GLOBAL" or not r["facet"].startswith("onet_task::human_"):
                continue
            key = want.get(r["variable"])
            if key and r["cluster_name"] and r["cluster_name"] != "none":
                out.setdefault(r["cluster_name"], {})[key] = float(r["value"])
    return {k: v for k, v in out.items() if {"mean", "lo", "hi", "count"} <= set(v)}


def prepare():
    times = read_times()
    ranked = sorted(times.items(), key=lambda kv: -kv[1]["count"])
    used, out = set(), []
    for team, words in TEAMS.items():
        n = 0
        for task, v in ranked:
            if n == PER_TEAM:
                break
            if task in used or v["count"] < 300 or not any(w in task for w in words) or \
                    any(w in task for w in EXCLUDE.get(team, [])):
                continue
            used.add(task)
            n += 1
            out.append({"task": task, "team": team, **{k: round(x, 4) for k, x in v.items()}})
    with open(DERIVED, "w") as f:
        json.dump(out, f, indent=1)
    return out


def load():
    with open(DERIVED) as f:
        return json.load(f)


if __name__ == "__main__":
    for t in prepare():
        print(f"{t['team'][:12]:12} {t['mean'] * 60:6.0f} min  n={t['count']:6.0f}  {t['task'][:90]}")
