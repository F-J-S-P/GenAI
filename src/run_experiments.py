#!/usr/bin/env python3
"""Run 2 prompting strategies x 3 paper pairs through GitHub Copilot CLI and save the JSON answers.

Setup (once):
  1. Install GitHub Copilot CLI and authenticate (run `copilot` once and log in, or export
     COPILOT_GITHUB_TOKEN - never commit tokens). See docs.github.com -> "Copilot CLI".
  2. Optional: export LLM_MODEL=<model name>   # passed as `copilot --model`; unset = CLI default

Usage:
  python src/run_experiments.py --check                   # show which copilot binary/version is used
  python src/run_experiments.py --dry-run                 # print prompts, no model call
  python src/run_experiments.py                           # all 6 runs (skips existing outputs)
  python src/run_experiments.py --strategies structured --force

Each prompt is sent with `copilot -p <prompt> -s` (non-interactive, answer only) from an empty
temporary directory and with no tool permissions granted, so the agent cannot read repo files.
Temperature cannot be set through Copilot CLI, so outputs may vary between runs; every run's raw
response is therefore saved. Output: outputs/<pair>_<strategy>.json
"""
import argparse
import datetime
import json
import os
import re
import sys
import shutil
import subprocess
import tempfile
import time
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA, PROMPTS, OUT = ROOT / "data", ROOT / "prompts", ROOT / "outputs"

COPILOT_BIN = os.environ.get("COPILOT_BIN", "copilot")
MODEL = os.environ.get("LLM_MODEL", "")  # empty = use the CLI's default model
TIMEOUT_S = 300
MAX_RETRIES = 3

PAIRS = ["pair1", "pair2", "pair3"]
STRATEGIES = {"zero_shot": "zero_shot.txt", "structured": "structured.txt"}

CONFLICT_TYPES = {
    "contradictory_results": "the studies report opposing findings for the same question",
    "methodological_disagreement": "differences in methods, data, or experimental setups lead to different conclusions",
    "replication_failure": "a later study cannot reproduce a result reported by an earlier study",
    "definition_scope_mismatch": "the apparent conflict may come from different definitions, populations, or conditions",
    "effect_size_disagreement": "both studies find an effect in the same direction but estimate very different magnitudes",
    "outdated_information": "a claim from an earlier paper is challenged by more recent evidence",
}
EXPECTED_KEYS = {"conflicting_claim", "conflict_type", "explanation"}


class ParseError(Exception):
    pass


def build_prompt(strategy: str, pair: str) -> str:
    template = (PROMPTS / STRATEGIES[strategy]).read_text(encoding="utf-8")
    types = "\n".join(f"- {k}: {v}" for k, v in CONFLICT_TYPES.items())
    paper_a = (DATA / f"{pair}_a.txt").read_text(encoding="utf-8").strip()
    paper_b = (DATA / f"{pair}_b.txt").read_text(encoding="utf-8").strip()
    # str.replace (not .format) because the templates contain literal braces/quotes
    return (template.replace("{conflict_types}", types)
                    .replace("{paper_a}", paper_a)
                    .replace("{paper_b}", paper_b))


def _copilot_exe() -> str:
    exe = shutil.which(COPILOT_BIN)
    if not exe:
        sys.exit(f"'{COPILOT_BIN}' not found on PATH. Install GitHub Copilot CLI (or set COPILOT_BIN).")
    return exe


@lru_cache(maxsize=1)
def copilot_version() -> str:
    proc = subprocess.run([_copilot_exe(), "--version"], capture_output=True, text=True, timeout=60)
    return (proc.stdout or proc.stderr).strip().splitlines()[0] if (proc.stdout or proc.stderr).strip() else "unknown"


def call_llm(prompt: str) -> str:
    cmd = [_copilot_exe(), "-p", prompt, "-s"]
    if MODEL:
        cmd += ["--model", MODEL]
    env = {**os.environ, "NO_COLOR": "1"}
    last_err = ""
    for attempt in range(1, MAX_RETRIES + 1):
        # empty temp dir: no repo files / instruction files for the agent to pick up
        with tempfile.TemporaryDirectory() as tmp:
            try:
                proc = subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, text=True,
                                      encoding="utf-8", timeout=TIMEOUT_S)
            except subprocess.TimeoutExpired:
                last_err = f"timed out after {TIMEOUT_S}s"
            else:
                if proc.returncode == 0 and proc.stdout.strip():
                    return proc.stdout
                last_err = f"exit code {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:500]}"
        if attempt < MAX_RETRIES:
            wait = 10 * attempt
            print(f"  copilot failed ({last_err}); retrying in {wait}s (attempt {attempt}/{MAX_RETRIES})", file=sys.stderr)
            time.sleep(wait)
    # earlier outputs are already on disk; fix the problem (login, quota, model name) and re-run to resume
    sys.exit(f"Copilot CLI failed after {MAX_RETRIES} attempts: {last_err}")


def parse_response(text: str) -> tuple[dict, list[str]]:
    """Extract and validate the JSON answer. Raises ParseError if malformed."""
    m = re.search(r"<answer>(.*?)</answer>", text, re.S)
    body = (m.group(1) if m else text).strip()
    body = re.sub(r"^```(?:json)?\s*|\s*```$", "", body, flags=re.I).strip()
    try:
        obj = json.loads(body)
    except json.JSONDecodeError:
        # tolerate stray text around the object, but still validate strictly below
        start, end = body.find("{"), body.rfind("}")
        if start == -1 or end <= start:
            raise ParseError("no JSON object found in response")
        try:
            obj = json.loads(body[start:end + 1])
        except json.JSONDecodeError as e:
            raise ParseError(f"invalid JSON: {e}")
    if not isinstance(obj, dict):
        raise ParseError("JSON is not an object")
    if set(obj) != EXPECTED_KEYS:
        raise ParseError(f"keys {sorted(obj)} != expected {sorted(EXPECTED_KEYS)}")
    if not all(isinstance(obj[k], str) and obj[k].strip() for k in EXPECTED_KEYS):
        raise ParseError("all values must be non-empty strings")
    if obj["conflict_type"] not in CONFLICT_TYPES:
        raise ParseError(f"conflict_type '{obj['conflict_type']}' not in allowed categories")
    warnings = []
    n_sent = len([s for s in re.split(r"(?<=[.!?])\s+", obj["explanation"].strip()) if s])
    if not 2 <= n_sent <= 4:
        warnings.append(f"explanation has {n_sent} sentences (expected 2-4)")
    return obj, warnings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", nargs="+", default=PAIRS, choices=PAIRS)
    ap.add_argument("--strategies", nargs="+", default=list(STRATEGIES), choices=list(STRATEGIES))
    ap.add_argument("--force", action="store_true", help="re-run even if output exists")
    ap.add_argument("--dry-run", action="store_true", help="print prompts, make no API calls")
    ap.add_argument("--check", action="store_true", help="print the copilot binary and version, then exit")
    args = ap.parse_args()
    if args.check:
        print(f"{_copilot_exe()}  ({copilot_version()})  model: {MODEL or 'CLI default'}")
        return 0

    OUT.mkdir(exist_ok=True)
    failures, rows = [], []
    for pair in args.pairs:
        for strategy in args.strategies:
            out_path = OUT / f"{pair}_{strategy}.json"
            if args.dry_run:
                print(f"\n########## {pair} / {strategy} ##########\n{build_prompt(strategy, pair)}")
                continue
            if out_path.exists() and not args.force:
                print(f"[skip] {out_path.name} exists (use --force to re-run)")
                rec = json.loads(out_path.read_text(encoding="utf-8"))
                if rec.get("parsed"):
                    rows.append((pair, strategy, rec["parsed"]["conflict_type"]))
                continue

            prompt = build_prompt(strategy, pair)
            raw = call_llm(prompt)
            record = {
                "pair": pair, "strategy": strategy, "provider": "github-copilot-cli", "model": MODEL or "cli-default",
                "cli_version": copilot_version(), "temperature": "not configurable via Copilot CLI", "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "prompt": prompt, "raw_response": raw, "parsed": None, "warnings": [], "error": None,
            }
            try:
                record["parsed"], record["warnings"] = parse_response(raw)
                rows.append((pair, strategy, record["parsed"]["conflict_type"]))
                print(f"[ok]   {pair}/{strategy}: {record['parsed']['conflict_type']}"
                      + (f"  WARN: {record['warnings']}" if record["warnings"] else ""))
            except ParseError as e:
                record["error"] = str(e)
                failures.append(f"{pair}/{strategy}: {e}")
                print(f"[FAIL] {pair}/{strategy}: {e}", file=sys.stderr)
            # raw response is always saved, even when parsing fails
            out_path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if rows:
        print("\npair   strategy     predicted conflict_type")
        for pair, strategy, ctype in rows:
            print(f"{pair:6} {strategy:12} {ctype}")
    if failures:
        print("\nMalformed outputs (raw responses were saved; inspect or re-run with --force):", file=sys.stderr)
        for f in failures:
            print("  -", f, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
