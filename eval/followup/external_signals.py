"""external_signals.py — do Ibrahim (2026)'s three instrumentation-free signals
track measured coverage on OUR generators?

Plan: eval/followup/PLAN_external_signals.md (frozen before this ran).

Population: the RQ3 population, every loop-internal generator, 779 of them,
joined to the primary outcome already measured for it (auc_branch_reach, mean
over the 3 draw seeds at n=1000) exactly as eval/rq3_report.py joins it.

Signals, as specified in the preprint's Section III.D:
  s1 acceptance   fraction of drawn inputs the parser accepts (already recorded)
  s2 fingerprints count of distinct structural fingerprints (his byte->6-symbol
                  map, concatenated, truncated to 256 chars)
  s3 rejections   count of distinct parser rejection messages and offsets

Writes one row per (target, arm, rep, iter, draw seed) to a jsonl, so the run
is resumable: re-running skips cells already present.

    python eval/followup/external_signals.py --out eval/followup/external_signals.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "eval"), str(ROOT / "fuzz"), str(ROOT / "fuzz" / "loop")]

TARGETS = ("json-parser", "parson", "tomlc99", "cjson")
_RX = re.compile(r"^run:([A-Za-z0-9]+)-rep(\d+):(\d+)$")

# parson's API returns NULL with no diagnostic, so its harness has no rejection
# message to count: signal 3 is not computable there. Checked empirically, not
# assumed (see the plan's feasibility section).
NO_REJECT_MESSAGE = {"parson"}

# His alphabet, verbatim: the six structural characters kept literal, whitespace
# to _, ASCII digits to #, double-quote kept, every other byte to x.
_JSON_KEEP = set('{}[]:,"')
# Our TOML adaptation, labelled as ours and not his specification (plan).
_TOML_KEEP = set('[]=.,"')


def fingerprint(text: str, keep: set[str]) -> str:
    out = []
    for ch in text[:256] if len(text) >= 256 else text:
        if ch in keep:
            out.append(ch)
        elif ch.isspace():
            out.append("_")
        elif ch.isdigit() and ch.isascii():
            out.append("#")
        else:
            out.append("x")
    return "".join(out)[:256]


def cell_signals(job: tuple) -> dict:
    """One (generator, draw seed) cell. Runs in a worker process."""
    target, arm, rep, it, ref, seed, want_reject = job
    from cell import draw_examples, input_set_id, DrawError
    rec = {"target": target, "arm": arm, "rep": rep, "iter": it, "seed": seed,
           "strategy_ref": ref, "input_set": input_set_id(ref, 1000, seed)}
    try:
        inputs = draw_examples(ref, 1000, seed)
    except (DrawError, Exception) as e:          # a generator that cannot draw is a data point
        rec["error"] = f"{type(e).__name__}: {e}"[:200]
        return rec
    keep = _TOML_KEEP if target == "tomlc99" else _JSON_KEEP
    rec["n_inputs"] = len(inputs)
    rec["s2_fingerprints"] = len({fingerprint(s, keep) for s in inputs})
    import targets as _t
    from collections import Counter
    from runner import run_once
    binary = ROOT / "build" / _t.binary_name(target)
    msgs, accepted, rejected, other = set(), 0, 0, 0
    # Identical inputs get identical verdicts, so only distinct inputs need a
    # process; the counts stay exact by weighting each verdict by multiplicity.
    for s, mult in Counter(inputs).items():
        r = run_once(binary, s.encode("utf-8", "surrogatepass"))
        if r.exit_code == 0:
            accepted += mult
        elif r.exit_code == 2:
            rejected += mult
            msgs.add((r.stderr or b"").decode("utf-8", "replace").strip()[:300])
        else:
            other += mult
    rec.update(n_accepted=accepted, n_rejected=rejected, n_other=other)
    if want_reject:                              # parson returns NULL with no diagnostic
        rec["s3_rejection_sigs"] = len(msgs)
    return rec


def jobs_from_rq3(cells_glob: str) -> tuple[list, dict]:
    """The RQ3 population and its measured outcome, joined as rq3_report.py does."""
    outcome = defaultdict(list)
    refs = {}
    for f in sorted(Path(ROOT).glob(cells_glob)):
        for l in f.read_text().splitlines():
            if not l.strip():
                continue
            r = json.loads(l)
            m = _RX.match(r.get("condition") or "")
            if not m:
                continue
            key = (r["target"], m.group(1), int(m.group(2)), int(m.group(3)))
            outcome[key].append(0.0 if "error" in r else r["auc_branch_reach"])
            if r.get("strategy_ref"):
                refs[key] = r["strategy_ref"]
            if r.get("acceptance") is not None:
                outcome[("s1",) + key].append(r["acceptance"])
    jobs = []
    for key, ref in sorted(refs.items()):
        t = key[0]
        for seed in (0, 1, 2):
            jobs.append((t, key[1], key[2], key[3], ref, seed, t not in NO_REJECT_MESSAGE))
    return jobs, outcome


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cells", default="eval/matrix/rq3_*.jsonl")
    ap.add_argument("--out", default="eval/followup/external_signals.jsonl")
    ap.add_argument("--status", default="eval/followup/external_signals.STATUS")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) - 2))
    ap.add_argument("--limit", type=int, default=0, help="smoke test: first N cells")
    ap.add_argument("--no-reject", action="store_true", help="skip signal 3 (fast pass)")
    a = ap.parse_args()

    jobs, outcome = jobs_from_rq3(a.cells)
    if a.no_reject:
        jobs = [j[:-1] + (False,) for j in jobs]
    out = ROOT / a.out
    done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                done.add((r["target"], r["arm"], r["rep"], r["iter"], r["seed"]))
    todo = [j for j in jobs if (j[0], j[1], j[2], j[3], j[5]) not in done]
    if a.limit:
        todo = todo[:a.limit]
    status = ROOT / a.status
    status.write_text(f"STATUS 0/{len(todo)} cells ({len(done)} already done)\n")

    (ROOT / (a.out + ".outcome.json")).write_text(json.dumps(
        {"|".join(map(str, k)): v for k, v in outcome.items()}))

    n = errs = 0
    with out.open("a") as fh, ProcessPoolExecutor(max_workers=a.workers) as ex:
        for rec in ex.map(cell_signals, todo, chunksize=1):
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            n += 1
            errs += 1 if "error" in rec else 0
            if n % 10 == 0 or n == len(todo):
                status.write_text(
                    f"STATUS {n}/{len(todo)} cells, {errs} errors; last "
                    f"{rec['target']} {rec['arm']}-rep{rec['rep']}:{rec['iter']} seed{rec['seed']}\n")
    status.write_text(f"STATUS done {n}/{len(todo)} cells\n")
    print(f"wrote {n} rows to {out}")


if __name__ == "__main__":
    main()
