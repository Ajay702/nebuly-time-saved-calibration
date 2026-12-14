"""Tiny cached LLM client: the `claude` CLI in print mode, or the Anthropic API when ANTHROPIC_API_KEY is set.

Every answer is cached on disk under cache/ keyed by a hash of (model, system, prompt, schema), so the
evaluation re-runs offline with no keys once the cache is committed.
"""
import hashlib
import json
import os
import subprocess
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "cache")


def _key(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(json.dumps(p, sort_keys=True).encode())
        h.update(b"\0")
    return h.hexdigest()[:24]


def cached(namespace, model, system, prompt, schema):
    path = os.path.join(CACHE, namespace, _key(model, system, prompt, schema) + ".json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)["answer"]
    return None


def ask(namespace, model, system, prompt, schema, offline=False):
    """Return the structured answer (a dict). Cached; raises if offline and not cached."""
    hit = cached(namespace, model, system, prompt, schema)
    if hit is not None:
        return hit
    if offline:
        raise LookupError("not cached and offline")
    if os.environ.get("ANTHROPIC_API_KEY"):
        answer = _api(model, system, prompt, schema)
    else:
        answer = _cli(model, system, prompt, schema)
    path = os.path.join(CACHE, namespace, _key(model, system, prompt, schema) + ".json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump({"model": model, "answer": answer}, f, indent=1)
    return answer


def _cli(model, system, prompt, schema):
    cmd = ["claude", "-p", "--model", model, "--output-format", "json", "--json-schema", json.dumps(schema),
           "--append-system-prompt", system, prompt]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd="/tmp")
    if out.returncode != 0:
        raise RuntimeError(out.stderr[-500:] or out.stdout[-500:])
    data = json.loads(out.stdout)
    if isinstance(data.get("structured_output"), dict):
        return data["structured_output"]
    return json.loads(data["result"])


def _api(model, system, prompt, schema):
    ids = {"sonnet": "claude-sonnet-4-5"}
    body = {"model": ids.get(model, model), "max_tokens": 2000, "system": system,
            "tools": [{"name": "answer", "description": "Return the answer", "input_schema": schema}],
            "tool_choice": {"type": "tool", "name": "answer"},
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                 headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "content-type": "application/json",
                                          "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.load(r)
    for block in data["content"]:
        if block.get("type") == "tool_use":
            return block["input"]
    raise RuntimeError("no tool_use block")
