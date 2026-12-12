"""external_signals_report.py — the analysis of PLAN_external_signals.md.

Mirrors eval/rq3_report.py exactly, so the four correlations it reports can be
read off against Section 5.5's: same population, same outcome, same statistic,
same two granularities, same bootstrap.

    python eval/followup/external_signals_report.py \
        --cells eval/followup/external_signals.jsonl \
        --out eval/followup/external_signals.md
"""
from __future__ import annotations

import argparse
import json
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "eval")]
from rq3_report import spearman, boot  # noqa: E402  (same statistic, not a reimplementation)

TARGETS = ("json-parser", "parson", "tomlc99", "cjson")
SIGNALS = (("s1_acceptance", "acceptance rate"),
           ("s2_fingerprints", "distinct structural fingerprints"),
           ("s3_rejection_sigs", "distinct rejection signatures"),
           ("composite", "equal-weight composite of the available signals"))


def boot_by_replicate(groups, iters=2000, seed=0):
    """Resample REPLICATES, not points: the clustered interval Section 5.5 reports."""
    rng = random.Random(seed)
    keys = list(groups)
    vals = []
    for _ in range(iters):
        idx = [keys[rng.randrange(len(keys))] for _ in range(len(keys))]
        pts = [p for k in idx for p in groups[k]]
        if len(pts) >= 3:
            vals.append(spearman([p[0] for p in pts], [p[1] for p in pts]))
    vals = sorted(v for v in vals if v == v)
    if not vals:
        return (float("nan"),) * 2
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def zscores(v):
    m, s = st.mean(v), (st.pstdev(v) or 1.0)
    return [(x - m) / s for x in v]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cells", default="eval/followup/external_signals.jsonl")
    ap.add_argument("--out", default="eval/followup/external_signals.md")
    a = ap.parse_args()

    outcome = json.loads((ROOT / (a.cells + ".outcome.json")).read_text())
    # per generator: mean of each signal over the 3 draw seeds
    sig = defaultdict(lambda: defaultdict(list))
    errors = defaultdict(int)
    for l in (ROOT / a.cells).read_text().splitlines():
        if not l.strip():
            continue
        r = json.loads(l)
        key = (r["target"], r["arm"], r["rep"], r["iter"])
        if "error" in r:
            errors[r["target"]] += 1
            continue
        sig[key]["s2_fingerprints"].append(r["s2_fingerprints"])
        if "s3_rejection_sigs" in r:
            sig[key]["s3_rejection_sigs"].append(r["s3_rejection_sigs"])
        if r.get("n_inputs") and "n_accepted" in r:
            sig[key]["s1_acceptance"].append(r["n_accepted"] / r["n_inputs"])

    L = ["# Do an independently designed instrumentation-free signal set track coverage?", "",
         "Plan: eval/followup/PLAN_external_signals.md (frozen before the run). The three",
         "signals of Ibrahim (2026), Section III.D, computed on this study's loop-internal",
         "generators and paired with the primary outcome already measured for each",
         "(auc_branch_reach, mean over 3 draw seeds at n = 1 000). Spearman rho, pooled and",
         "within replicate, with a 2 000-resample bootstrap, exactly as eval/rq3_report.py",
         "does for the structural proxy, so the two signal sets are directly comparable.", "",
         "Signal 3 is not computable on parson: its API returns NULL with no diagnostic, so",
         "the harness has no rejection message to count. Signal 2's symbol alphabet is",
         "JSON-specific; the tomlc99 figure uses our TOML adaptation and is not a test of",
         "his specification.", ""]

    for t in TARGETS:
        L += [f"## {t}", ""]
        gens = [k for k in sig if k[0] == t]
        if not gens:
            L += ["- no rows yet", ""]
            continue
        L.append(f"- generators: {len(gens)}; cells dropped for a draw error: {errors.get(t, 0)}")
        avail = [s for s, _ in SIGNALS if s != "composite"
                 and all(sig[k].get(s) for k in gens)]
        for s, label in SIGNALS:
            pooled, groups = [], defaultdict(list)
            for k in gens:
                oc = outcome.get("|".join(map(str, k)))
                if not oc:
                    continue
                y = st.mean(oc)
                if s == "composite":
                    if len(avail) < 2:
                        continue
                    x = None   # filled after z-scoring, below
                else:
                    if not sig[k].get(s):
                        continue
                    x = st.mean(sig[k][s])
                pooled.append((k, x, y))
                groups[(k[1], k[2])].append(None)
            if s == "composite":
                if len(avail) < 2:
                    L.append(f"- {label}: not computable ({len(avail)} signal available)")
                    continue
                zs = {sub: zscores([st.mean(sig[k][sub]) for k, _, _ in pooled]) for sub in avail}
                pooled = [(k, sum(zs[sub][i] for sub in avail) / len(avail), y)
                          for i, (k, _, y) in enumerate(pooled)]
            if len(pooled) < 3:
                L.append(f"- {label}: n = {len(pooled)} (too few)")
                continue
            xs = [p[1] for p in pooled]
            ys = [p[2] for p in pooled]
            lo, hi = boot(xs, ys)
            g = defaultdict(list)
            for k, x, y in pooled:
                g[(k[1], k[2])].append((x, y))
            clo, chi = boot_by_replicate(g)
            within = [spearman([p[0] for p in v], [p[1] for p in v])
                      for v in g.values() if len(v) >= 3]
            within = [w for w in within if w == w]
            med = st.median(within) if within else float("nan")
            pos = sum(1 for w in within if w > 0)
            L.append(f"- {label}: pooled rho = {spearman(xs, ys):+.2f} "
                     f"[{lo:+.2f}, {hi:+.2f}] points, [{clo:+.2f}, {chi:+.2f}] replicates, "
                     f"n = {len(pooled)}; within-replicate median {med:+.2f} "
                     f"({pos} of {len(within)} positive)")
        L.append("")

    L += ["## For comparison: the structural proxy of this paper (Section 5.5)", "",
          "- pooled rho +0.08 (json-parser), +0.37 (parson), +0.41 (tomlc99), +0.23 (cjson)",
          "- within-replicate median +0.10, +0.00, +0.35, +0.10; 47 to 64% of replicates positive",
          ""]
    (ROOT / a.out).write_text("\n".join(L) + "\n")
    print(f"wrote {ROOT / a.out}")


if __name__ == "__main__":
    main()
