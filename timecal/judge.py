"""Raw time estimator: the uncalibrated 'how long would a person take' number that the calibrator corrects.

Two sources:
  * an LLM judge (Claude Sonnet via the `claude` CLI), METR-style framing: an experienced engineer, shown the issue and
    the fix. Five issues per call to stay inside the call budget; the prompt asks for independent estimates.
    Answers are cached in cache/judge/ and committed, so nothing here needs a key at run time.
  * a deterministic fallback from patch size, used by the tests and when an answer is not cached.
"""
import json
import math
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

from . import llm, swebench

MODEL = "sonnet"
BATCH = 5
SYSTEM = ("You estimate software engineering effort. Be concrete and calibrated. Give each task its own estimate; "
          "do not compare tasks with each other.")
SCHEMA = {"type": "object", "required": ["estimates"], "properties": {"estimates": {"type": "array", "items": {
    "type": "object", "required": ["id", "minutes"],
    "properties": {"id": {"type": "string"}, "minutes": {"type": "number"}}}}}}


def _clip(text, n):
    text = text.strip()
    return text if len(text) <= n else text[:n] + "\n[... truncated]"


def prompt_for(tasks):
    parts = ["For each GitHub issue below you see the issue text and the patch that fixed it. Estimate how many minutes "
             "an experienced software engineer, who has had a few hours to get familiar with this repository, would "
             "need to understand the issue, find the relevant code and write and test this fix. Reply with one number "
             "of minutes per task id.\n"]
    for t in tasks:
        parts.append(f"=== Task id: {t['instance_id']} (repository {t['repo']})\n--- Issue\n"
                     f"{_clip(t['problem_statement'], 2500)}\n--- Patch\n{_clip(t['patch'], 2500)}\n")
    return "\n".join(parts)


def batches():
    raw = swebench.load_raw()
    ids = sorted(raw)
    random.Random(7).shuffle(ids)
    return [[raw[i] for i in ids[k:k + BATCH]] for k in range(0, len(ids), BATCH)]


def fallback_minutes(task):
    """Deterministic offline estimate from patch size. Deliberately simple: a stand-in judge, not a good one."""
    lines = task["added"] + task["removed"]
    return round(10.0 * (1 + lines) ** 0.45 * (1 + 0.25 * (task["files"] - 1)) * (1 + 0.05 * (task["hunks"] - 1)), 1)


def run(workers=6, offline=False):
    """Fill the cache; returns {instance_id: minutes} for every task the judge answered."""
    out = {}

    def one(batch):
        try:
            ans = llm.ask("judge", MODEL, SYSTEM, prompt_for(batch), SCHEMA, offline=offline)
        except Exception as e:  # noqa: BLE001
            print("judge batch failed:", str(e)[:200], file=sys.stderr)
            return {}
        want = {t["instance_id"] for t in batch}
        return {e["id"]: float(e["minutes"]) for e in ans.get("estimates", [])
                if e.get("id") in want and isinstance(e.get("minutes"), (int, float)) and e["minutes"] > 0}

    with ThreadPoolExecutor(workers) as ex:
        for res in ex.map(one, batches()):
            out.update(res)
    return out


def estimates(tasks):
    """Raw minutes per derived task: cached judge answers, fallback where missing. Returns (minutes, source)."""
    path = os.path.join(llm.ROOT, "data", "judge_minutes.json")
    judged = {}
    if os.path.exists(path):
        with open(path) as f:
            judged = json.load(f)
    mins, src = [], []
    for t in tasks:
        if t["id"] in judged:
            mins.append(judged[t["id"]]); src.append("judge")
        else:
            mins.append(fallback_minutes(t)); src.append("fallback")
    return mins, src


if __name__ == "__main__":
    res = run(offline="--offline" in sys.argv)
    with open(os.path.join(llm.ROOT, "data", "judge_minutes.json"), "w") as f:
        json.dump(res, f, indent=0, sort_keys=True)
    print(len(res), "tasks judged; median minutes", sorted(res.values())[len(res) // 2] if res else None)
