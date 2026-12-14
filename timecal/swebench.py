"""SWE-bench Verified: 500 GitHub issues with a human-annotated fix-time bucket.

The buckets are ranges, not times, so each becomes an interval in minutes and is used as an interval-censored label.
`prepare()` turns the raw download (data/raw/swebench/verified.json, converted from the parquet) into the small derived
file data/swebench_verified.json that the rest of the code and the UI use.
"""
import json
import math
import os
import re

from .llm import ROOT

RAW = os.path.join(ROOT, "data", "raw", "swebench", "verified.json")
DERIVED = os.path.join(ROOT, "data", "swebench_verified.json")

# bucket -> (lo, hi) minutes; None means unbounded on that side
BUCKETS = [
    ("<15 min fix", None, 15.0),
    ("15 min - 1 hour", 15.0, 60.0),
    ("1-4 hours", 60.0, 240.0),
    (">4 hours", 240.0, None),
]
BUCKET_INDEX = {name: i for i, (name, _, _) in enumerate(BUCKETS)}
SHORT = ["<15m", "15m-1h", "1-4h", ">4h"]
# representative point per bucket (geometric middle; open ends use one bucket-width in log space)
REPRESENTATIVE = [7.5, 30.0, 120.0, 480.0]
CUTS = [15.0, 60.0, 240.0]


def log_interval(bucket):
    _, lo, hi = BUCKETS[BUCKET_INDEX[bucket]] if isinstance(bucket, str) else BUCKETS[bucket]
    return (math.log(lo) if lo else -math.inf, math.log(hi) if hi else math.inf)


def bucket_of(minutes):
    for i, c in enumerate(CUTS):
        if minutes < c:
            return i
    return len(CUTS)


def patch_stats(patch):
    files = len(re.findall(r"^diff --git ", patch, flags=re.M))
    hunks = len(re.findall(r"^@@ ", patch, flags=re.M))
    added = sum(1 for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in patch.splitlines() if l.startswith("-") and not l.startswith("---"))
    return {"files": files, "hunks": hunks, "added": added, "removed": removed}


def prepare():
    with open(RAW) as f:
        rows = json.load(f)
    out = []
    for r in rows:
        title = next((l.strip() for l in r["problem_statement"].splitlines() if l.strip()), "")[:140]
        out.append({"id": r["instance_id"], "repo": r["repo"], "bucket": r["difficulty"], "title": title,
                    "issue_chars": len(r["problem_statement"]), **patch_stats(r["patch"])})
    with open(DERIVED, "w") as f:
        json.dump(out, f, indent=0)
    return out


def load():
    with open(DERIVED) as f:
        return json.load(f)


def load_raw():
    with open(RAW) as f:
        return {r["instance_id"]: r for r in json.load(f)}


if __name__ == "__main__":
    print(len(prepare()), "tasks written to", DERIVED)
