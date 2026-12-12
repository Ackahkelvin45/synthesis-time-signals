# Plan: do an independently designed instrumentation-free signal set track coverage?

Status: FROZEN and RUN. Written 2026-12-12; frozen by commit 8a1a7a16 at
08:35 the same day, before any code to compute the signals existed (the
measurement script first appears at b29eb9e5, 09:08). All 2 337 cells were
measured by 17:30; results in external_signals.md, data in
external_signals.jsonl. Nothing in the hypotheses or the analysis below was
edited after the freeze.

## Why

Section 5.5 measures one instrumentation-free signal, the structural proxy,
against a coverage oracle and finds it carries less of the coverage it stands
in for than its use assumes. Numbered result 3 reports that, and the third
limit in Section 1 concedes what it cannot reach: the proxy is ours, so the
result is an existence proof that such a signal can fail its premise, not a
statement about the class of signals the paper's framing is about.

Ibrahim (2026) specifies three instrumentation-free signals precisely enough
to reimplement. Scoring those against the coverage this study already
measured turns result 3 from a claim about our proxy into a claim about two
independently designed signal sets, one of which we did not design and had no
hand in choosing. That is the single cheapest thing that makes the paper's
framing match its title. It needs no API spend and touches no frozen value.

## The signals, as specified in the source

Quoted definitions, from the preprint's Section III.D. Implement these and not
a paraphrase; any departure is a deviation and goes in the deviations file.

1. **Acceptance rate.** The fraction of generated inputs the parser accepts.
   Already recorded per cell as `acceptance` in the measurement rows, so this
   one costs nothing.

2. **Structural diversity.** The count of distinct structural fingerprints.
   "A fingerprint maps each byte of an input to one of six symbols (the six
   structural characters `{}[]:,` are kept literal, whitespace maps to `_`,
   ASCII digits map to `#`, the double-quote maps to `"`, and every other byte
   maps to `x`), concatenates the result, and truncates it to 256 characters."

3. **Rejection signatures.** The count of distinct parser rejection messages
   and offsets seen.

## Population

The RQ3 population, unchanged: the 779 loop-internal generators Section 5.5
already analyses, n = 208 json-parser, 192 parson, 204 tomlc99, 175 cJSON.
Using the same population and the same outcome is the point, since it makes
the new correlations directly comparable with the four in result 3 rather
than a separate study.

**Format restriction.** Signal 2's symbol alphabet is JSON-specific. The
primary analysis is therefore the three JSON parsers, n = 575. tomlc99 is
secondary, under a stated TOML adaptation of the alphabet (keep `[]=.,`
literal, whitespace to `_`, digits to `#`, quote to `"`, else `x`), labelled
as our adaptation and not his specification. Do not present the TOML figure
as a test of his signal.

## Outcome

Measured branch coverage of the parse-reachable region, as already recorded
for these cells. Same outcome as Section 5.5. No new coverage measurement.

## Analysis, mirroring Section 5.5 exactly

For each signal and each target:

- Spearman rho against measured coverage, pooled across arms, with the
  independent-points bootstrap CI and the replicate-resampling bootstrap CI.
- Within-replicate rho: the median over replicates, and the fraction of
  replicates positive. This is the granularity the loop uses when it picks a
  best iteration and decides a rollback, and it is where our proxy was
  weakest, so it is the comparison that matters.
- The three signals individually and as the equal-weight composite his loop
  shows the proposer.

Report the same two granularities in the same order as 5.5 so the two signal
sets can be read off against each other.

## Hypotheses, stated before computing

State these now; do not revise them after seeing the numbers.

- **E1.** Each of his three signals, taken alone, shows a pooled rho with
  measured coverage that is weak to moderate and in the same range as our
  proxy's (+0.08 to +0.41).
- **E2.** Within a replicate, every one of his signals has a median rho below
  +0.4, as our proxy does (+0.00 to +0.35).
- **E3.** Acceptance rate is the weakest of the three on the within-replicate
  comparison, because it saturates. His own Discussion V.A names this risk.

E1 and E2 failing would be the interesting outcome and must be reported as
such: it would mean an instrumentation-free signal can carry coverage well
and ours simply did not, which narrows result 3 to our proxy rather than
supporting the paper's framing. Write the paper to survive that result before
running it.

## Feasibility, checked

- **Generators: available.** 5,759 strategy files are released under `runs/`
  (4,484 loop-internal `strategy.py`, 913 `final_strategy.py`, 276
  `strategy_fix.py`, 86 `strategy_orig.py`).
- **Inputs: not stored, must be re-drawn.** Only `input_set` hashes and
  `distinct_inputs` counts are kept. Draws are deterministic given strategy
  and seed, which is what the hash records, so re-drawing reproduces the exact
  input sets. Verify by recomputing `input_set` and comparing to the stored
  hash before computing any signal; a mismatch invalidates the cell.
- **Signal 1: free.** Already in the rows.
- **Signal 2: needs the inputs only.** Pure computation once drawn.
- **Signal 3: needs new parser runs.** `eval/cell.py` captures the draw
  process's stderr and the parser's exit code, not a per-input rejection
  message. Capturing messages and offsets means re-running the parsers over
  the re-drawn inputs with per-input stderr capture. This is the only part
  that needs new harness code.

## Cost

No API spend; every generator already exists. Compute is dominated by
re-drawing and re-parsing: 779 cells at 3 draw seeds and 1,000 inputs, the
same budget Section 5.5's pairing uses, is about 2.3M draws plus the parser
runs. Expect a few hours on one machine. Run it detached and check the STATUS
file only.

## What this can and cannot show

**Can.** Whether a second, independently designed instrumentation-free signal
set orders generators the way coverage does, pooled and within a run, on the
same population and outcome as result 3.

**Cannot.** Anything about his study. His loop, model, target version,
budget and outcome measure all differ, and his signals are being scored here
on our generators, not his. This is a validity test of the signals as
specifications, not a replication of his result, and the write-up must say so
in those words. It also cannot speak to whether his loop works, since a
weakly coverage-correlated signal may still drive a useful acceptance-rate
gain, which is the outcome he reports.

## Deviations

Record every departure from this file in
`eval/followup/DEVIATIONS_external_signals.md` before analysis, dated, as the
two replication studies do.
