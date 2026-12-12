# Do an independently designed instrumentation-free signal set track coverage?

Plan: eval/followup/PLAN_external_signals.md (frozen before the run). The three
signals of Ibrahim (2026), Section III.D, computed on this study's loop-internal
generators and paired with the primary outcome already measured for each
(auc_branch_reach, mean over 3 draw seeds at n = 1 000). Spearman rho, pooled and
within replicate, with a 2 000-resample bootstrap, exactly as eval/rq3_report.py
does for the structural proxy, so the two signal sets are directly comparable.

Signal 3 is not computable on parson: its API returns NULL with no diagnostic, so
the harness has no rejection message to count. Signal 2's symbol alphabet is
JSON-specific; the tomlc99 figure uses our TOML adaptation and is not a test of
his specification.

## json-parser

- generators: 207; cells dropped for a draw error: 3
- acceptance rate: pooled rho = +0.25 [+0.11, +0.38] points, [-0.01, +0.47] replicates, n = 207; within-replicate median +0.30 (27 of 43 positive)
- distinct structural fingerprints: pooled rho = +0.33 [+0.20, +0.46] points, [+0.08, +0.55] replicates, n = 207; within-replicate median +0.10 (22 of 43 positive)
- distinct rejection signatures: pooled rho = -0.00 [-0.13, +0.13] points, [-0.24, +0.21] replicates, n = 207; within-replicate median -0.50 (13 of 43 positive)
- equal-weight composite of the available signals: pooled rho = +0.29 [+0.17, +0.41] points, [+0.06, +0.48] replicates, n = 207; within-replicate median -0.40 (14 of 43 positive)

## parson

- generators: 192; cells dropped for a draw error: 0
- acceptance rate: pooled rho = -0.08 [-0.22, +0.06] points, [-0.31, +0.17] replicates, n = 192; within-replicate median +0.10 (21 of 38 positive)
- distinct structural fingerprints: pooled rho = -0.10 [-0.25, +0.04] points, [-0.37, +0.18] replicates, n = 192; within-replicate median +0.20 (22 of 38 positive)
- distinct rejection signatures: n = 0 (too few)
- equal-weight composite of the available signals: pooled rho = -0.16 [-0.30, -0.02] points, [-0.42, +0.11] replicates, n = 192; within-replicate median +0.10 (21 of 38 positive)

## tomlc99

- generators: 202; cells dropped for a draw error: 10
- acceptance rate: pooled rho = +0.13 [-0.02, +0.27] points, [-0.15, +0.37] replicates, n = 202; within-replicate median -0.33 (17 of 44 positive)
- distinct structural fingerprints: pooled rho = +0.16 [+0.02, +0.30] points, [-0.10, +0.41] replicates, n = 202; within-replicate median +0.50 (29 of 44 positive)
- distinct rejection signatures: pooled rho = +0.49 [+0.37, +0.59] points, [+0.26, +0.67] replicates, n = 202; within-replicate median +0.55 (34 of 44 positive)
- equal-weight composite of the available signals: pooled rho = +0.41 [+0.27, +0.53] points, [+0.13, +0.64] replicates, n = 202; within-replicate median +0.59 (28 of 44 positive)

## cjson

- generators: 175; cells dropped for a draw error: 0
- acceptance rate: pooled rho = -0.20 [-0.34, -0.06] points, [-0.46, +0.07] replicates, n = 175; within-replicate median -0.40 (10 of 37 positive)
- distinct structural fingerprints: pooled rho = +0.13 [-0.02, +0.27] points, [-0.14, +0.38] replicates, n = 175; within-replicate median +0.10 (19 of 37 positive)
- distinct rejection signatures: pooled rho = +0.21 [+0.07, +0.36] points, [-0.05, +0.46] replicates, n = 175; within-replicate median +0.20 (23 of 37 positive)
- equal-weight composite of the available signals: pooled rho = +0.06 [-0.09, +0.21] points, [-0.20, +0.30] replicates, n = 175; within-replicate median -0.37 (17 of 37 positive)

## For comparison: the structural proxy of this paper (Section 5.5)

- pooled rho +0.08 (json-parser), +0.37 (parson), +0.41 (tomlc99), +0.23 (cjson)
- within-replicate median +0.10, +0.00, +0.35, +0.10; 47 to 64% of replicates positive

