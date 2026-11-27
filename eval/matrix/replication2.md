# Second pre-registered study: results

Unit: replicate pair on a shared draft; a collapsed final scores 0. Statistic: mean over parson, tomlc99, cjson of the per-target mean paired difference, coverage points; stratified sign flips, 100000 flips, seed 0. Per-target cells: mean (up/down/zero).

## Confirmatory family (Holm, alpha 0.05)

| hypothesis | contrast | pairs | estimate [95% CI] | parson | tomlc99 | cjson | p | Holm p | decision |
|---|---|---|---|---|---|---|---|---|---|
| K1 | names minus numbers | 60 | -1.18 [-4.46, +2.03] | -3.37 (8/12/0) | +0.43 (5/15/0) | -0.59 (6/14/0) | 0.2500 | 0.2500 | not supported |
| K2 | proxy summary minus no feedback | 60 | -0.91 [-1.70, -0.14] | -0.49 (7/13/0) | -0.87 (8/12/0) | -1.36 (6/14/0) | 0.0131 | 0.0262 | supported |

## Secondary: pairs with neither final collapsed (outside the family)

| contrast | pairs | estimate [95% CI] | parson | tomlc99 | cjson | one-sided p |
|---|---|---|---|---|---|---|
| names minus numbers | 57 | -1.45 [-2.47, -0.52] | +0.01 (8/11/0) | -3.78 (3/15/0) | -0.59 (6/14/0) | 0.0037 |
| proxy summary minus no feedback | 59 | -0.98 [-1.79, -0.19] | -0.49 (7/13/0) | -1.07 (7/12/0) | -1.36 (6/14/0) | 0.0095 |

## Descriptive

- numbers minus no feedback, all pairs: -0.41 [-3.06, +1.40]; +0.80 (12/7/1) | -2.11 (11/7/2) | +0.06 (10/10/0)
- collapsed finals: Q0 parson 0, tomlc99 1, cjson 0; Q2 parson 0, tomlc99 2, cjson 0; Q1 parson 0, tomlc99 0, cjson 0; Q3 parson 1, tomlc99 0, cjson 0
- Q0: 3 gated iterations, 2 runs with a gate fallback
- Q2: 11 gated iterations, 6 runs with a gate fallback
- Q1: 5 gated iterations, 2 runs with a gate fallback
- Q3: 3 gated iterations, 1 runs with a gate fallback
- pairs whose shared first draft failed at iteration 1: parson 1, tomlc99 4, cjson 2
- collapse parson Q3-rep16: draw exceeded 6 GB of memory
- collapse tomlc99 Q0-rep8: draw timed out after 900s
- collapse tomlc99 Q2-rep4: generator produced only 0/10000 inputs after 300 chunks (300 failed)
- collapse tomlc99 Q2-rep17: draw timed out after 900s
