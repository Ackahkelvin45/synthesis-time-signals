# Draft: Section 5 (Results) and Section 6 (Mechanism), third draft, 2026-09-15, revised to the blueprint.

## 5. Results

Section 4 pre-specified five questions. We answer the confirmatory one first,
RQ2, because everything else is read in its light: 5.1 explains why the
development target's rows test no signal, 5.2 gives the family and 5.3 the
refinement delta. RQ1 (5.4), RQ3 (5.5), RQ4 (5.6) and RQ5 (5.7) follow,
then cost (5.8) and the design's sensitivity (5.9). Table 3 holds the
per-arm numbers every subsection draws on: for each target and arm the final generator's level on the primary outcome, the number of collapsed replicates, the per-replicate delta against the seed with the count of replicates that entered the test, and the last working iteration's level where it differs from the final. Tables and figures list the three held-out targets first and the development target last, for the reason Section 5.1 gives. Figure 2 shows the
coverage curves behind those numbers. Each subsection ends with its answer.

<!-- TABLE:T2 -->

![Branch coverage of the parse-reachable region against inputs drawn, per target and arm: median over replicates with the interquartile band; the seed mean and the stronger Grammarinator variant as dashed and dotted lines.](figures/f1_curves.pdf)

### 5.1 The development target's steered arms are one loop, read first

json-parser's default build aborts on any object input with at least one member, a
standards-violating NULL-offset idiom found by the pilot, and the steered arms treat a crash as their highest-priority event
(Section 3.2). On json-parser
every iteration therefore sees a crash. Table 4 counts which refinement
instruction each arm issued over its forty refinements per target, and the
json-parser rows are unlike the others. The proxy arm issued its own edits
0 times in 40, and the oracle arms issued "increase branch coverage" or
"cover function" 0 times. Each of the three steered arms issued "mutate around the
crash" 30 to 36 times in 40, the remainder being repairs, and none rolled
back in any of its ten replicates; the C2' follow-up arm issued it 33
times with one roll-back. On the three held-out targets the same
arms issued their intended edits 22 to 39 times in 40, and the proxy arm
rolled back 8, 5 and 0 times on parson, tomlc99 and cJSON, the
named-function arm 9 times on tomlc99, the coverage-scalar arm once there,
and the C2' follow-up four times.

<!-- TABLE:T5 -->

The consequence is that the json-parser rows of every table below compare
four rounds of one fixed instruction against "improve", not one signal
against another. They are reported because the analysis plan requires
it and because json-parser is the in-sample target the proxy was designed
on, but every claim about signals in this paper rests on parson, tomlc99
and cJSON. Section 7 returns to what this confound says about loop design.

### 5.2 RQ2, the confirmatory family: no result survives correction; one target shows an oracle effect before correction

Which of the four signals makes refinement work?

**Design.** The family per target is
H1, the proxy against no steering, and H2, the coverage oracle with and
without names against the proxy, on the final generator's primary outcome
over ten replicates. Figure 3 shows every contrast's A12 with its
bootstrap interval against the pre-specified bands; Table 5 gives the numbers with the mean difference, permutation and Holm-corrected p-values.

**Table 5. RQ2, the confirmatory family: between-arm contrasts per target.**

| target | contrast | Δ mean [95% CI] | A12 [95% CI] | perm. p | Holm p |
|----------|--------------------------|-----------------|---------------|------|------|
| parson | H1: proxy vs no steering | −5.5 [−19.8, +2.7] | 0.59 [0.32, 0.84] | 0.90 | 1.00 |
| parson | H2s: coverage vs proxy | +8.3 [+0.4, +22.4] | 0.76 [0.52, 0.96] | 0.044 | 0.13 |
| parson | H2n: coverage+names vs proxy | +5.1 [−2.9, +19.2] | 0.33 [0.09, 0.59] | 0.96 | 1.00 |
| tomlc99 | H1 | −7.2 [−20.5, +1.9] | 0.39 [0.14, 0.66] | 0.29 | 0.86 |
| tomlc99 | H2s | +2.2 [−13.7, +18.9] | 0.60 [0.35, 0.86] | 0.65 | 1.00 |
| tomlc99 | H2n | +4.5 [−4.6, +18.1] | 0.47 [0.21, 0.74] | 0.71 | 1.00 |
| cJSON | H1 | −8.5 [−23.0, −0.3] | 0.25 [0.06, 0.49] | 0.046 | 0.14 |
| cJSON | H2s | +2.4 [−18.2, +22.6] | 0.78 [0.52, 0.98] | 0.49 | 0.97 |
| cJSON | H2n | +4.8 [−5.4, +20.2] | 0.54 [0.28, 0.80] | 0.74 | 0.97 |
| json-parser | H1 | −12.7 [−31.0, +0.9] | 0.36 [0.14, 0.63] | 0.24 | 0.71 |
| json-parser | H2s | −2.1 [−25.1, +19.3] | 0.36 [0.11, 0.62] | 0.67 | 1.00 |
| json-parser | H2n | +3.9 [−15.4, +23.7] | 0.36 [0.12, 0.63] | 0.96 | 1.00 |

cJSON is the Stage 2 target (Section 4.6) and json-parser the development target (Section 5.1). Δ mean is the difference of arm means in coverage points, collapsed replicates included at zero, with a 5 000-resample percentile bootstrap interval that is descriptive: the frozen plan fixed the permutation test for this difference, not an interval on it; it is wide wherever an arm holds a collapse, and A12, which is rank-based, is the pre-specified effect size.

![Vargha-Delaney A12 with bootstrap 95% CI for every between-arm contrast run, per target; the shaded bands are the pre-specified negligible and small ranges.](figures/f2_forest.pdf)

**Results.** Across four targets and twelve pre-specified contrasts, no p-value survives Holm's correction within its family, and two reach 0.05 before it. H1 is
null on every target; its A12 favours no steering on three of the four
(parson 0.59 is the exception) and its mean difference on all four. The mean differences behind H1 are driven by the proxy arm's
collapsed replicates, two on json-parser and one on each other target,
which score zero under the rule of Section 4.4; among usable generators the two arms are
indistinguishable on the three Stage 1 targets (json-parser 63.7 against
63.7; parson A12 0.66 [0.38, 0.89]; tomlc99 0.43 [0.16, 0.71]). cJSON is
the one target where the proxy arm sits below no steering among usable
generators as well (68.7 against 70.3, A12 0.28 [0.07, 0.53], p 0.09), and
its H1 reaches p 0.046 before correction and 0.14 after.

The spread is in H2s. On the development target and on tomlc99 the
coverage oracle does no better than the proxy. On parson it is the one
cell in the family with a detectable advantage before correction. Its finals
reach 69.1 ± 1.1 against the proxy's 60.9 ± 15.4 (67.7 among usable
generators) and no steering's 66.3 ± 1.6. A12 is 0.76 against the proxy
and 0.87 [0.68, 1.00] (p 0.004) against no steering, and every one of its
ten replicates produced a usable generator. Holm over the three-member family
takes its p to 0.13, so by the pre-specified rule the family is null on parson
too. cJSON repeats the pattern in a weaker form: A12 0.78 [0.52, 0.98]
against the proxy, 0.84 [0.60, 1.00] (p 0.017) among usable generators,
with the permutation p on the mean difference at 0.49 because each arm
has one collapsed replicate. Against no steering the same arm is A12 0.62
[0.35, 0.88], p 0.83. On cJSON, measured coverage beats the proxy and does
not detectably beat leaving the model alone.

The exception in the family is H2n, and it runs the wrong way. Telling the
model which functions were least covered never beat the proxy (A12 0.33 to
0.54 on the held-out targets), and on parson it is clearly below the
scalar oracle, A12 0.09 [0.00, 0.26], p 0.001, in an exploratory contrast
outside the family. A cheap model can apparently act on "do better" with a
number attached, but not on "cover function F" when F is a name whose body
it has never seen; the F it was given was, on each held-out parser, a
function no input ever entered (Section 3.4), so this is one of two
readings, and Section 7 takes it further.

**Finding 1.** No comparison in the pre-specified family survives correction
on any of four targets, and under the first model the proxy
never detectably beats no steering; its mean difference favours no steering
on all four targets. Measured coverage is the only signal with a detectable advantage before
correction, on parson; on cJSON it sits in the practical band against the
proxy by A12 but not by the pre-specified test. On parson, naming the
functions to cover did worse than giving the number (exploratory).

### 5.3 RQ2, the refinement delta: four refinement rounds rarely change the seed by more than two points, in either direction

The family compares arms with each other.

**Design.** Whether any arm improves its own first draft is a different
question, answered by the per-replicate delta
between the final and the seed generator on the same twenty draw seeds.
Figure 4 plots every replicate's delta by target and arm, with the arm mean
as a bar; Table 3 gives the means, the up and down counts and the sign-flip
p. Replicates whose seed generator could not draw and whose final works are set aside, because their delta is the whole final level and says nothing about refinement; a replicate whose seed failed and whose final also collapsed enters as a zero delta. Table 3 counts both cases, and its up, down and zero counts say how many replicates entered each test. Every statement about refinement in this paper is therefore conditional on a first working draft that drew.

![Per-replicate change of the primary outcome from seed to final, per target and arm; bar = arm mean, dotted = mean without the above-scale replicates only (triangles: above, a delta inflated by a failed seed generator; below, a delta past -8 points, a collapsed final or, on cJSON, a final whose draws time out, which the dotted mean retains).](figures/f3_deltas.pdf)

**Results.** On the three held-out targets every arm's mean
delta lies between −3.3 and +1.8 points on a scale where the seeds sit at
50 to 70, and about half are within one point of zero. Two arms move their seed upward with a consistent sign, both on parson and
both before any correction: the coverage scalar, +1.59 ± 0.86 (8 of 10 up,
sign-flip p 0.008), and the proxy, +0.89 ± 0.50 (7 up, 1 down, p 0.016). No steering (+0.54, p 0.16) and the
named-function oracle (−0.16, 5 up, 5 down) are within noise there. On
tomlc99 every arm is within noise once the flagged replicates are set aside:
proxy −0.01, no steering +1.80, coverage +0.22, coverage+names −0.70, and
−1.41 for C2', the re-seed-repair follow-up arm of Section 6.3 (exploratory). On cJSON the proxy moves its seed down, −0.51 ± 0.46 (2 up, 7 down, p
0.039). No steering moves up within noise, +1.35 ± 1.69 (p 0.11), as does
the coverage scalar, +1.15 ± 2.10 over the nine replicates that entered the test, eight of whose seeds drew
(p 0.23). The named-function oracle is −3.28 ± 6.23 over eight replicates,
one of which lost 21 points to a final whose draws time out (Section 8).

The exception is the development target, and it moves every steered arm
down: proxy −1.02 (p 0.03), coverage −1.60 (p 0.06), coverage+names −9.2
with its collapse and −0.1 to −6.5 without it (10 of 10 down, p 0.002),
C2' −1.32, while no steering is within noise. The mechanism is the one
of 5.1: four rounds of mutating around a crash that any object input with
at least one member already reaches narrow the generator, and the primary outcome is measured
on the whole reachable region.

**Finding 2.** Four rounds of feedback rarely change the seed's coverage by
more than two points on the held-out targets; the only consistent upward
moves, before correction, are under measured coverage and the proxy on
parson. The grammar-seeded first working draft is most
of the generator the loop delivers.

### 5.4 RQ1: whether the first working draft beats the grammar alone depends on the target

Does the model's first working draft beat random text and Grammarinator on the
identical grammar?

**Design.** Table 6 and Figure 5 set the twenty seed generators per
target (the seeds of the proxy and no-steering replicates, which share one
seed prompt) against the two fixed references, each measured on the same
twenty draw seeds. The unit is the generator: A12 is the probability that a
random healthy LLM seed generator's mean exceeds a random Grammarinator
input set's value.

![The twenty LLM seed generators per target against random text and Grammarinator on the identical grammar, each over 20 draw seeds.](figures/f4_rq1.pdf)

<!-- TABLE:T3 -->

**Results.** The pre-specified lower bound first. Random text, Hypothesis's plain text
strategy with no grammar, reaches 26.4, 21.7, 17.1 and 36.0 points on
json-parser, parson, tomlc99 and cJSON, and every healthy LLM seed generator beats
every random draw on every target (A12 1.00). Having the grammar is worth
roughly 30 to 45 points, depending on the target and on whether the
generators that never drew are counted, and everything else in this section is about the
remaining few.

Against Grammarinator the answer changes with the target. On json-parser
the healthy seeds tie the depth-matched variant, A12 0.62 [0.43, 0.80], and
beat the defaults, 0.83 [0.66, 0.97]. On parson they are ahead, 0.70 [0.51,
0.87]. On tomlc99 they are clearly behind, 0.13 [0.02, 0.28], with 2 of 17
healthy seeds above Grammarinator's mean; Grammarinator also beats every
loop arm's finals there (A12 0.14 against no steering, 0.13 against the
proxy), and in Figure 2 the oracle arms only reach its curve at 10 000
inputs. Three of twenty tomlc99 seed generators could not draw at all.

The tomlc99 exception has a plausible mechanism and one caveat. The TOML
grammar is two files with lexer modes, the harder authoring task in our
set; it is also the target with the most guard events (Section 5.7), and
the model's seeds lose there to a mechanical expansion of the same grammar.
The caveat is that the TOML Grammarinator was not depth-calibrated (Section
8), so the comparison is against its defaults only. On cJSON the seeds
are clearly ahead: the healthy seeds average 69.1 (65.6 over all twenty,
with one generator that never drew scored zero) against Grammarinator's
61.6 (defaults) and 65.0 (depth-matched) and random text's 36.0, A12 0.94
[0.87, 0.99] against the stronger variant, with 19 of 20 seeds healthy.

**Finding 3.** LLM authorship beats random text everywhere and ties or
beats the grammar's own expansion on the three JSON targets, a tie on
json-parser, ahead on parson and clearly ahead on cJSON; on TOML it loses
to Grammarinator clearly, at the seed and after refinement.

### 5.5 RQ3: the proxy tracks coverage weakly to moderately across generators, and less consistently across a run's own iterations

Does the proxy score track measured coverage?

**Design.** Every loop-internal strategy
that ran, 779 across the arms on the four targets (604 on the three
Stage 1 targets, 175 on cJSON), was measured on three fresh draw seeds at 1 000 inputs and paired with the
proxy score the loop recorded for it. Figure 6 plots the pairs, one point
per strategy, coloured by arm; the question is whether the cloud has a
monotone trend, and whether the points of one replicate do.

![Proxy score recorded by the loop against the measured primary outcome of the same iteration's generator, one point per loop-internal strategy, coloured by arm.](figures/f5_rq3.pdf)

**Results.** Across generators the relation is weak to moderate. Pooled over arms,
Spearman rho between the proxy and the primary outcome is +0.08 [−0.06,
+0.21] on json-parser (n 208), +0.37 [+0.23, +0.49] on parson (192),
+0.41 [+0.28, +0.52] on tomlc99 (204) and +0.23 [+0.08, +0.36] on cJSON
(175). Those intervals treat the points as independent, which they are not, since one replicate contributes up to five; a bootstrap that resamples replicates widens them to [−0.08, +0.24], [+0.12, +0.57], [+0.17, +0.60] and [−0.03, +0.45] (computed in an interactive session over the released per-iteration data, not by a released script; the report script gives the independent-points intervals only). The relation is monotone on parson and tomlc99, not distinguishable from zero on cJSON once clustering is respected, and absent on the development target. Under the coverage arms the loop also recorded branch
coverage on the same inputs the proxy was computed from, which removes
measurement noise: rho +0.35, +0.53, +0.51 and +0.30, above the pooled
value on every target, though over the coverage arms only.

Within a run the relation is weaker and inconsistent, and that is the
granularity that
matters. The loop uses the proxy to decide which of one replicate's five
iterations is best and whether to roll back, and there the median
within-replicate rho is +0.10, +0.00, +0.35 and +0.10 (23, 18, 28 and 20
of 43, 38, 44 and 37 replicates positive). Pooled over one arm's generators rather than
within a run, the correlation is highest inside the no-steering arm on
parson and tomlc99 (+0.55 and +0.59) and lower inside the steered arms;
that ordering does not hold on cJSON (no steering +0.21 against the
proxy's +0.45) or on the development target, and it is a statistic over an
arm's generators, not over a run's iterations, so we read it as suggestive
rather than general.

The frozen weights do not drive this. Recomputing the score over 14 weight settings, including each component alone, keeps the pooled rho between +0.26 and +0.44 on parson and tomlc99 under every setting except cap mass alone (+0.03 and +0.15), and leaves the within-run ordering weak under every setting except that same one, whose within-run median is +0.70 on tomlc99 and -0.21 on parson and is undefined on the other two targets (artifact, eval/matrix/proxy_weight_sweep.md); novelty alone does as well as the frozen combination.

**An independently designed signal set.** Result 3 bears on this proxy, not
on instrumentation-free steering in general, so after the review we put the
same question to a signal set we did not design. Ibrahim (2026), discussed in
Section 9, steers a comparable loop on three signals computed without
instrumentation: the fraction of generated inputs the parser accepts, the
number of distinct structural fingerprints among them under a fixed
abstraction that keeps his six structural characters literal and folds every
other byte into one of whitespace, digit, quote or other, and the number of
distinct rejection messages the parser emits. We computed all three to his specification on the 779
generators of the population above, three draw seeds each at 1 000 inputs,
and paired them with the primary outcome already measured for each. The
analysis plan, with three hypotheses and the statement that their failure
would be the more interesting outcome, was frozen and committed at 8a1a7a16
before any of it was computed (eval/followup/PLAN_external_signals.md); the
measurement script followed at b29eb9e5 and the data at 17:30 the same day.
His loop, model, target version, budget and outcome measure all differ from
ours, and his signals are scored here on our generators rather than his, so
this is a validity test of the signals as specifications and not a
replication of his result. It bears on whether these signals carry coverage,
and says nothing about whether his loop works, since his reported outcome is
acceptance rather than coverage. The primary
comparison is the three JSON parsers, since the fingerprint alphabet is
JSON-specific and the tomlc99 figure uses our adaptation of it. Signal 3 is
not computable on parson, whose API returns NULL with no diagnostic.
Thirteen of the 2 337 cells are dropped because the generator could not draw:
three exceeded 6 GB and ten could not fill 1 000 inputs in 30 attempts. Table 7
sets his three signals beside ours on each target.

**Table 7. An independently designed instrumentation-free signal set against the primary outcome.**

| target | acceptance rate | distinct fingerprints | distinct rejection messages | this paper's proxy |
|---|---|---|---|---|
| json-parser | +0.25 (+0.30) | +0.33 (+0.10) | −0.00 (−0.50) | +0.08 (+0.10) |
| parson | −0.08 (+0.10) | −0.10 (+0.20) | not computable | +0.37 (+0.00) |
| tomlc99 | +0.13 (−0.33) | +0.16 (+0.50) | +0.49 (+0.55) | +0.41 (+0.35) |
| cJSON | −0.20 (−0.40) | +0.13 (+0.10) | +0.21 (+0.20) | +0.23 (+0.10) |

Pooled Spearman rho, with the within-replicate median in parentheses
(eval/followup/external_signals.md). The plan also asked for the equal-weight
composite of the available signals, the form his loop shows the proposer:
pooled +0.29 (−0.40) on json-parser, −0.16 (+0.10) on parson, +0.41 (+0.59)
on tomlc99 and +0.06 (−0.37) on cJSON.

Under the bootstrap that resamples replicates rather than points, four of the
fifteen signal-target pairs exclude zero: distinct fingerprints on json-parser
(+0.33 [+0.08, +0.55]), distinct rejection messages on tomlc99 (+0.49
[+0.26, +0.67]) and the composite on both of those targets (+0.29
[+0.06, +0.48] and +0.41 [+0.13, +0.64]). Our own proxy excludes zero on two
of the four targets. On parson, the one target where the coverage oracle found
something to do, every computable signal of his is flat to slightly negative
pooled, against our proxy's +0.37. The pooled comparison is the one that
favours our proxy, and it is not the only one: within a replicate his best
signal equals or exceeds the proxy on all four targets (+0.30 against +0.10,
+0.20 against +0.00, +0.55 against +0.35 and +0.20 against +0.10), so the
claim that his signals do no better is a claim about the pooled ordering
alone. Acceptance rate runs negative on cJSON, which would mean that
accepting more inputs goes with reaching less of the parser, but the
replicate-level interval [−0.46, +0.07] does not exclude zero and we do not
claim the sign. Within a replicate, the granularity the loop uses when it
picks a best iteration, every one of his signals on every JSON parser has a
median rho at or below +0.30.

E1 and E3 fail outright; E2 holds on the primary population and fails on the
secondary target. E1 predicted that each signal alone would fall in the
weak-to-moderate band our proxy occupies; six of the eleven pairs do. E3 predicted that acceptance rate would be the weakest within a
replicate, because it saturates; that holds on parson, tomlc99 and cJSON but
not on the development target, where it is the strongest of the three. E2,
that every signal's within-replicate median would sit below +0.4, holds on
all three JSON parsers and fails on tomlc99, where the fingerprint, rejection
and composite medians are +0.50, +0.55 and +0.59. The exception to the whole
picture is tomlc99's rejection messages, on the target the plan designated
secondary, which carry more of the coverage than any instrumentation-free
signal this study steered on, and which are his specification
unmodified, so our TOML adaptation does not account for them. That signal is
computable on three of our four targets, and across those three it gives
−0.00, +0.21 and +0.49, ordered as 9, 13 and 53 parse-reachable functions;
with three points we note the ordering and do not test it. Message count is
not message content: cJSON emits by far the most distinct messages, a median
of 266 against tomlc99's 45, because its diagnostic embeds a byte offset, and
of the two it is the weaker signal. No arm of this study steered on the
parser's refusal, so what the tomlc99 figure licenses is the experiment named
in Section 9, not a conclusion about it.

**Finding 4.** The proxy orders different generators roughly the way coverage does on two held-out targets (rho 0.4 on parson and tomlc99, with intervals excluding zero under a replicate-level bootstrap; 0.2 on cJSON, not excluding zero), and does not
reliably order five variants of the same generator, which is the job the
loop gives it. Three signals designed independently of ours, measured on the
same generators under a plan frozen beforehand, do no better on the three
JSON parsers and worse on parson; the one exception, distinct rejection
messages on the secondary target tomlc99, carries more of the coverage than
any instrumentation-free signal tested here and was never given to a loop.

### 5.6 RQ4: ground-truth bugs

Do the final generators reach known bugs within a fixed budget?

**Design.** Each arm's ten final generators ran a 30-minute campaign against each bug build, pre-fix or, where the bug
is unfixed upstream, the pinned HEAD;
a campaign counts as triggered when an input's normalised crash signature
matches the proof of concept's. Figure 7 shows, per bug, the fraction of an
arm's campaigns that had triggered it after n inputs, with the fixed
references dashed; Table 8 counts triggered campaigns; the last column is the mutation baseline added after the review (Section 4.5; its campaigns are in eval/campaigns/rq4_mut.jsonl and are tabulated separately from eval/matrix/rq4_report.md, which covers the arms and the pre-specified references only), two variants on JSON and one on TOML, three seeds each, with the median inputs to trigger.

![Fraction of an arm's campaigns that had triggered the bug after n inputs, per ground-truth bug; baselines dashed (Grammarinator), dotted (random text) and dash-dot (Grammarinator with mutation).](figures/f6_rq4.pdf)

**Table 8. RQ4: campaigns that triggered each ground-truth bug, per arm and reference.**

| bug | C2 proxy | A5 no steering | C3s coverage | C3n coverage+names | random text | Grammarinator | Grammarinator + mutation (follow-up) |
|---|---|---|---|---|---|---|---|
| json-parser issue 78 | 3 of 10 | 9 of 10 | 5 of 10 | 5 of 10 | 0 (3.0 M inputs) | 0 (6 to 10 M) | 6 of 6 (median 2 to 86) |
| json-parser issue 68 or 78 | 4 of 10 | 9 of 10 | 5 of 10 | 6 of 10 | 0 (3.0 M) | 0 (5.6 to 10 M) | 6 of 6 (2 to 86) |
| tomlc99 issue 50 | 8 of 10 | 9 of 10 | 9 of 10 | 9 of 10 | 0 (6.2 M) | 1 of 1 (10 969 inputs) | 3 of 3 (10 969) |
| tomlc99 recursion | 0 | 0 | 0 | 0 | 0 | 0 | 0 of 3 (5.1 M) |
| cJSON CVE-2023-53154 | 0 of 10 | 6 of 10 | 4 of 10 | 0 of 10 | 0 (7.3 M) | 0 (10 M) | 6 of 6 (261 to 2 973) |

**Results.** Two facts shape the reading. json-parser's two bugs, both one-byte
over-reads at the end of the buffer inside the same function, normalise to
the same signature, and the issue-68 pre-fix build also contains issue 78,
so the issue-78 row is one bug and the issue-68 row measures either
over-read. And a first pass of the campaigns ran nine at a time under heavy
load, which made 13 positive controls time out; those 13 were rerun on a
quiet machine after the runner was changed to fail a timed-out control.

The reachable json-parser and tomlc99 bugs are reached by every LLM arm. The
analysis plan predicted that neither tomlc99 bug would be reached within
the budget; issue 50, a NULL dereference on a key-value line, was reached by
8 to 9 of 10 replicates in every arm, in a median of 3 700 to 45 000
inputs, and by Grammarinator after 10 969. The prediction was wrong about
that bug and right about the recursion overflow, which needs about 20 000
nesting levels and was reached by nothing in 0.4 to 6.2 million inputs. That
row says little about whether a steered loop can reach a deep-recursion bug:
the seed prompt names that depth and then asks for nesting at 1500 to 2048
instead (Section 3.1), and the proxy's cap mass scores depth beyond the band
at zero, so both the prompt and the only depth signal in the loop pointed
away from the bug. Grammarinator with the mutation stage missed it too, in
0 of 3 campaigns at 5.1 million inputs, which argues that reachability
rather than steering is the barrier.

The spread is on json-parser, and it separates the arms in the direction
of 5.1. The no-steering arm's generators triggered both bugs in 9 of 10
campaigns and the proxy arm's in 3 and 4 (issue 78: Fisher p 0.02 before
correction); the
oracle arms sit between. The proxy arm's two collapsed finals count as
never triggering, but the gap remains among usable generators (3 of 8
against 9 of 10 on issue 78). The mechanism is the degenerate loop: the
proxy arm spent its rounds mutating around the finding-#1 crash, which
any object input with at least one member already reaches, and its finals emit fewer of the
truncated literals and escapes the two bugs need.

The exception is the fixed references. Random text triggered nothing in 3
to 7.3 million inputs on any build, and Grammarinator triggered nothing on
json-parser in 5.6 to 10 million. A grammar-driven generator emits complete
productions, and both json-parser bugs need a value cut off at the end of
the buffer, which the LLM seeds emit because the prompt asks for near-valid malformed inputs. That capability was supplied by the prompt, and the follow-up baseline shows it is all the gap was. Grammarinator with the one-step mutation stage triggered both json-parser bugs in every one of six campaigns, in a median of 2 inputs for the depth-matched variant and 86 for the defaults, against the arms' 513 to 5 286; it triggered issue 50 in all three campaigns and the recursion overflow in none, like everything else. Every other crash signature seen in the campaigns
occurred on a pre-fix source, a known UBSan integer overflow in old
json-parser and, in old tomlc99, scan_string over-reads (fixed upstream
since) and one over-read under toml_rtoi reached through parse_array (39
inputs, on the pre-fix issue-50 build); the remaining signatures are draw
timeouts, which are not crashes. The pinned HEAD build produced no crash
signature, so there are no new findings.

The cJSON campaigns, run after the confirmatory results were known, add a fifth bug and
the sharpest separation of the arms. CVE-2023-53154 (National Vulnerability Database 2025) is a one-byte over-read in string parsing that needs a string cut off at the end of the buffer. The no-steering arm's generators triggered it in 6 of 10 campaigns
(median 12 700 inputs), the coverage arm's in 4 of 10 (median 2 600), and
the proxy and coverage-with-names arms' in 0 of 10 each after up to 2.6
million inputs per campaign (no steering against the proxy: Fisher p
0.011 before correction, 0.055 after Holm over the five
no-steering-against-proxy contrasts and 0.165 over all fifteen campaign
contrasts; coverage against the proxy: p 0.087 before correction). The proxy arm's one collapsed
final counts as never triggering, as does the coverage arm's. Random text and both grammar-only Grammarinator variants triggered nothing in 7.3 to 10 million inputs, for the reason above: the bug needs a truncated value. With the mutation stage both variants triggered it in all three campaigns each, in a median of 261 (depth-matched) and 2 973 (defaults) inputs, against the no-steering arm's 12 700 and the coverage arm's 2 600. We report
this as a consistent direction, not a finding: on both bug targets where
the arms differed, json-parser and cJSON, the proxy arm triggered least,
but no campaign contrast survives correction. The bug is reached most often by the no-steering arm, whose generators
stay close to their first drafts.
Three of the forty cJSON campaigns had a failed positive control on the
first pass and were rerun by the Stage 1 rule; one control failed under
the scheduler in every attempt and passed in every direct call, so that
campaign was run directly with the same command (decision log, D30).

**Finding 5.** No steered loop found a known bug more often than the no-steering arm, whose generators stay close to their first drafts, and no LLM arm found a bug that Grammarinator with a one-step truncation mutator does not also find. On the two bugs where the arms differed, json-parser and cJSON, the mutator reached them in a median of 2 to 2 973 inputs against the arms' hundreds to tens of thousands; on tomlc99 issue 50 the proxy and no-steering arms reached the bug in a median of fewer inputs (6 361 and 3 693) than the mutator's 10 969, whose three seeds ranged from 443 to 11 568. In the campaigns, then, the generators' only advantage over the grammar-only baseline was the truncated values the prompt asked for; on coverage they were ahead of Grammarinator on two of the four targets (Finding 3). On the development target, where the crash-first rule acted, the proxy loop found the bugs less often than no steering did.

### 5.7 RQ5: how the author fails

How does the model fail, and what does the loop do about it?

**Design.** Every guard event in the 180 replicates of the five DeepSeek arms was coded from its
recorded exception or rejection text into a cause class; Table 9 gives the
classes by arm.

<!-- TABLE:T4 -->

**Results.** There are 121 events over 180 replicates, and 44 of the 180 first
drafts failed at least one guard. The largest classes are unparseable
responses (24) and strategy-versus-value confusion (24): concatenating a
strategy object to a string, or calling a strategy as a value, the error of
Section 1.1. Generic Python errors (18), hallucinated Hypothesis API names
(13) and recursion or health-check failures (13, ten of them in the
coverage-scalar arm, whose "reach code the inputs never execute"
instruction invites deeper recursion) follow. By target, tomlc99 has 46
events, json-parser 42, cJSON 25 and parson 8; the two-file, mode-based
TOML grammar is the harder authoring task and the one where Grammarinator
wins (Section 5.4).

One class belongs to a single arm. Hypothesis's ExceptionGroup wrapper
accounts for 13 events, all in the proxy arm, and its message names no
exception, line or construct, because the loop's error formatter forwards
the wrapper rather than its sub-exceptions; those repair prompts carried no
information. The proxy arm is also the arm with the most collapsed
replicates (five of the ten across the four targets). Whether the empty
message, or something the arms share, is what turns a first-draft error
into a generator that never recovers is a question the taxonomy cannot
answer, because it counts events and not what the model did next. Section
6 follows the collapsed replicates iteration by iteration.

**Finding 6.** The cheap model fails a guard in about a quarter of its
first drafts, mostly by returning unparseable code or by confusing a
strategy with a value; the failures cluster on the harder grammar and on
the arm whose instruction invites recursion.

### 5.8 Cost

Table 11 gives the API cost and wall clock per run by target and served model. The 240 runs cost 8.12 USD in total, 4.63 USD for the 180 deepseek-flash runs and 3.48 USD for the 60 gpt-5-mini runs; the three follow-up studies of Sections 5.11 to 5.13 add 2.09, 5.03 and 6.32 USD, about 21.6 USD of API spend in all. Table 11 costs synthesis only: the 10 200 measurement cells, 237 bug campaigns and 20 AFL++ runs are local compute, and the hand work per target is described in Section 3.3. A deepseek-flash run costs 0.018 to 0.041 USD (mean
0.026) and 3.2 to 9.4 minutes of wall clock (mean 4.4), with 12 000 to
29 000 tokens in and about the same out. A gpt-5-mini run costs 0.044 USD
on parson and 0.066 to 0.076 USD on tomlc99 and takes 5.5 to 14 minutes:
the model returns more output tokens for the same prompts and is priced
higher per token. Gentoo reports 7.5
to 12.8 USD per synthesis, so twenty independent first drafts on one target cost less than one of theirs. Whether several first drafts beat one refined generator at equal spend was asked after the review, from the existing measurements: for each arm, k of its ten first drafts are drawn without replacement, the best by the held-out outcome is kept, and it is compared with a random replicate's refined final (2 000 resamples; three drafts cost about three fifths of one refined run). The selection uses the held-out outcome, which no real selector has, so Table 10 is an upper bound on what picking among drafts can do.

**Table 10. Best of k first drafts against one refined final, under an oracle selection.**

| target | arm | one refined final | one first draft | best of 3 drafts | best of 5 drafts | P(best of 3 > final) |
|---|---|---|---|---|---|---|
| parson | C2 proxy | 60.9 | 60.0 | 68.1 | 68.7 | 0.56 |
| parson | A5 no steering | 66.3 | 65.8 | 67.5 | 67.8 | 0.70 |
| parson | C3s coverage | 69.1 | 67.5 | 69.0 | 69.6 | 0.49 |
| parson | C3n coverage+names | 66.0 | 66.1 | 67.7 | 68.2 | 0.84 |
| tomlc99 | C2 proxy | 52.9 | 46.5 | 62.6 | 64.8 | 0.73 |
| tomlc99 | A5 no steering | 60.2 | 52.6 | 62.0 | 64.0 | 0.61 |
| tomlc99 | C3s coverage | 55.1 | 54.9 | 64.0 | 65.4 | 0.72 |
| tomlc99 | C3n coverage+names | 57.4 | 51.8 | 61.6 | 63.3 | 0.73 |
| cJSON | C2 proxy | 61.8 | 62.3 | 71.0 | 72.0 | 0.85 |
| cJSON | A5 no steering | 70.3 | 68.9 | 70.9 | 71.5 | 0.59 |
| cJSON | C3s coverage | 64.2 | 55.9 | 70.5 | 70.7 | 0.30 |
| cJSON | C3n coverage+names | 66.6 | 55.0 | 70.2 | 70.9 | 0.73 |

Means in coverage points, collapsed finals and failed drafts at zero; the development target's rows are in the artifact (eval/matrix/equal_budget.md). Under that oracle selection the best of three drafts beats a random refined final in 10 of the 12 held-out cells, partly because a collapsed final counts at zero and three drafts rarely all fail. Seven of the twelve held-out cells hold no collapsed final; in two of them (parson C3s, cJSON A5) the two are within a point, and in the other five the best of three drafts is 1.2 to 4.2 points above the refined final. Collapsed finals are therefore part of the gap but not all of it. Among replicates whose first draft drew, a run
buys at most two points of coverage over that draft, and only under
measured coverage and the proxy on one of the three held-out targets (Section 5.3); the
larger arm-level gaps in Table 10 come from first drafts that
failed and score zero. On tomlc99, where Grammarinator
wins at the seed, the same three cents would be better spent on the
grammar and the adaptation note than on any refinement.

<!-- TABLE:T6 -->

**The AFL++ reference.** Table 12 gives what a coverage-guided fuzzer
reaches on the same region with no grammar at all: afl-fuzz with default
settings, one valid seed per format, no dictionary, one hour per run, five
runs per target, and the final queue replayed in creation order through
the study's coverage build. In one hour and about 5.9 to 6.2 million executions
AFL++ reaches 81.2, 81.5, 82.8 and 89.5% of the reachable branches on
json-parser, parson, cJSON and tomlc99, with under one point of spread
across runs and no crash saved. That is above the best LLM arm's primary
outcome on every target (63.9 on json-parser, counting the C2' follow-up,
and 69.1, 70.3 and 60.2) and above Grammarinator's (63.9, 64.8, 65.0 and
65.1). Those are the averaged outcome of Section 4.4 rather than the
curve's last point, and AFL's figure is its final queue, so the like-for-like
comparison is against the generators' coverage at 10 000 inputs. There the
best arm reaches 76.2, 81.6, 81.8 and 80.4 and Grammarinator 69.3, 71.2,
70.4 and 80.3, so AFL++ leads by 5.0 points on json-parser, 1.0 on cJSON
and 9.1 on tomlc99, and on parson it trails the coverage arm by 0.1. The
comparison is not at equal budget either way: the generators are measured
on ten thousand inputs drawn once, the fuzzer on five hundred times as many
executions with feedback. The row still bounds what the region allows and
shows that branches the generators leave unreached are reachable. Setting
the fuzzer against the best arm understates that headroom, since the best
arm is by construction the one with least of it. Measured against the arm a
signal would have to improve on, the no-steering arm, the fuzzer leads by
2.8 points on parson, 1.0 on cJSON, 9.1 on tomlc99 and 4.7 on json-parser,
and against the proxy arm by 10.8 to 20.6. On the three held-out parsers,
eleven of the thirteen arm cells sit 2.8 to 17.8 points below the fuzzer,
and on the development target all five sit 4.7 to 20.8 below. The two
exceptions are parson's coverage arm, which reaches 81.6 against the
fuzzer's 81.5, and cJSON's no-steering arm at 1.0 point. parson is the
informative case: its no-steering arm sat 2.8 points short and its coverage
arm closed that gap, on the one target where the pre-specified test found a
detectable oracle advantage, so a signal did consume the headroom that was
there. On cJSON's no-steering arm, by contrast, 1.0 point leaves too little
for that arm's null to say anything about what a signal could have found.

**Table 12.** AFL++ reference row: afl-clang-fast without sanitizers,
afl-fuzz defaults, one valid seed, 3 600 s per run, five runs per target;
the final queue replayed through the coverage build.

| target | runs | queue size | execs/s | crashes saved | branch coverage of reachable region (final queue) |
|---|---|---|---|---|---|
| json-parser | 5 | 760 | 1709 | 0 | 81.2 ± 0.4 |
| parson | 5 | 430 | 1713 | 0 | 81.5 ± 0.8 |
| cJSON | 5 | 484 | 1652 | 0 | 82.8 ± 0.1 |
| tomlc99 | 5 | 1004 | 1673 | 0 | 89.5 ± 0.3 |

### 5.9 Sensitivity of the design

With ten replicates per arm and the between-replicate SD of the usable
generators of the two Stage 1 arms pooled per target (3.3, 2.2, 5.2 and 2.1
AUC points on json-parser, parson, tomlc99 and cJSON; eval/sensitivity.py
reports the two arms separately), the pre-specified permutation test reaches
80% power at a mean shift of 4.5, 3.0, 7.0 and 3.0 points, a true A12 of about 0.83.
That statement describes the usable generators and the uncorrected test, and neither is the population or the rule the primary analysis uses. As analysed, collapsed replicates enter at zero and raise the SD of every arm that holds one to 19 to 27 points; under the same simulation the test then needs a mean shift of 27 to 38 points for 80% power, a shift no arm could show except through collapses, so the between-arm permutation tests on means are, as analysed, tests of the collapse counts first and of the usable generators' levels second. Holm over the three-member family lowers the per-test level to about 0.017, at which the usable-generator SD needs a shift of 4 to 10 points, a true A12 of about 0.9. The pooled SDs, the shifts they imply and both variants extend eval/sensitivity.py, whose released form takes each arm's SD separately, fixes the level at 0.05 and searches shifts only to 19.5 points; all were computed in an interactive session. Effects below a true A12 of about 0.83 uncorrected, and about 0.9 under the family correction, are therefore not reliably detectable by this design; that covers much of the pre-specified practical band (A12 at or beyond 0.64 with an interval excluding 0.5), so every between-arm null above reads "no large effect", not "no effect".

The refinement delta is bounded much more tightly, because it is paired
within a replicate. On the three held-out targets, the upper end of the
95% interval of the mean delta (Table 3) is at most 4.1 coverage points for
every arm under either model, and at most 2.5 points for 15 of the 19
arm-target cells. The data therefore exclude more than a few points of
improvement from four rounds of refinement under any signal tested, which
is the claim the paper makes about refinement, and it is conditional: the bound is over replicates whose first working draft drew, which Table 3 counts, and says nothing about the two held-out-target replicates in which no iteration drew (four across all four targets; Section 4). For the comparison between arms the data exclude only large effects, which is the claim the paper makes about signals. Collapsed replicates dominate the between-arm mean differences in the family (Section 5.2); the next section explains where they come from.

### 5.10 Exploratory: the second model, the same loop, a different ranking

Does the ranking of the signals survive a change of author?

**Design.** The three arms behind the family's two Stage 1 contrasts,
proxy, no steering and coverage scalar, were rerun with gpt-5-mini (served
as gpt-5-mini-2025-08-07, at the provider's default temperature because
the model rejects the study's 0.7) on tomlc99, as pre-specified, and on
parson, added because it is the target on which the oracle effect appeared
under the first model. Ten replicates per cell, the same loop, prompts,
guards and measurement; Table 3 lists the arms beside the first model's.
Every contrast here is exploratory and outside the family, and Table 13 gives
each contrast under both models.

**Table 13. The second model: A12 with bootstrap interval and permutation p, both models.**

| target, model | proxy vs no steering | coverage vs proxy | coverage vs no steering |
|---|---|---|---|
| parson, deepseek-flash | 0.59 [0.32, 0.84], p 0.90 | 0.76 [0.52, 0.96], p 0.044 | 0.87 [0.68, 1.00], p 0.004 |
| parson, gpt-5-mini | 0.79 [0.56, 0.96], p 0.022 | 0.35 [0.12, 0.61], p 0.22 | 0.69 [0.42, 0.91], p 0.10 |
| tomlc99, deepseek-flash | 0.39 [0.14, 0.66], p 0.29 | 0.60 [0.35, 0.86], p 0.65 | 0.49 [0.23, 0.76], p 0.70 |
| tomlc99, gpt-5-mini | 0.46 [0.20, 0.74], p 0.74 | 0.39 [0.14, 0.66], p 0.14 | 0.41 [0.16, 0.68], p 0.12 |

**Results.** On tomlc99 the second model repeats the null: no arm is
distinguishable from another, and the coverage arm collapsed twice in ten,
once in a replicate whose generators draw too slowly to be measured within
the limit and once in a replicate whose five generators were all rejected
at build. On parson the ranking changes. Under gpt-5-mini the
proxy arm's finals reach 62.9 ± 1.2 against no steering's 60.2 ± 2.2, A12
0.79 [0.56, 0.96], p 0.022: the direction the proxy was designed for, which
under the first model was nominally present on parson by A12 (0.59, with the
mean difference still favouring no steering) but detectable on no target. Measured coverage, the one
detectable advantage under the first model, does not beat the proxy here
(62.0 ± 1.1, A12 0.35) and is A12 0.69 against no steering. No gpt-5-mini
replicate collapsed on parson. The refinement deltas are as small as
before, within one point for the proxy and coverage arms and -1.1 ± 0.8
for no steering (8 of 10 down, sign-flip p 0.008), so under this model the
unsteered loop makes its first draft slightly worse.

The second fact holds by effect size on every arm run on both targets: gpt-5-mini is the weaker author there. On the same arm its finals sit below deepseek-flash's on both
parsers, A12 0.97 [0.88, 1.00] (p 0.0001) for no steering and 1.00 for the
coverage arm on parson, 0.85 [0.65, 0.98] (p 0.005) and 0.84 on tomlc99. On the proxy arm the effect
size points the same way, A12 0.87 [0.65, 1.00] on parson and 0.76 [0.50,
0.97] on tomlc99, but neither is detectable (p 1.00 and 0.95) and on parson
the mean difference favours gpt-5-mini, because deepseek's one collapsed
replicate there enters at zero;
its parson generators reach 60 to 63 points where the first model's reach
66 to 69 among usable generators (60.9 for the proxy arm as analysed, with
its one collapse at zero). It also fails more guards on the harder grammar: 8, 7 and 5 of
10 tomlc99 replicates had at least one guard event under the proxy,
no-steering and coverage arms, against 7, 3 and 7 under the first model
(Table 9 counts the first model's events only). A run costs 0.044 to 0.076
USD and 5.5 to 14 minutes, about twice the first model's.

**Finding 7.** Under a second model the signal ranking on parson reverses:
the proxy beats no steering and measured coverage no longer beats the
proxy; tomlc99 is null under both. The reversal rests on one parser and
is exploratory; it suggests that which signal helps, when one does,
may depend on the author. The second model is by effect size the weaker author on every arm run on these two parsers.

### 5.11 Exploratory: one shared first draft, one policy, four kinds of feedback

**Design.** Added after the review and outside the confirmatory family. For each replicate number, the no-steering arm's first draft was copied unchanged into four new arms, which all receive the instruction "make it a better fuzzer for this grammar, using the run feedback above where it is given", keep the last generator that passed the guards, and never repair in place. Only the feedback differs: none (SF0), the proxy's summary (SF1), the two coverage numbers (SF2), or the numbers with the least-covered functions' names (SF3). Ten replicates ran on parson and cJSON and nine on tomlc99, whose tenth draft never drew: 116 deepseek-flash runs, four refinement rounds, measured as in Section 5.2. The provider reported a different backend fingerprint from every September run, so these arms are compared only with each other and their shared draft. Each contrast is paired on the draft, with a 95% bootstrap interval and an exact sign-flip p, uncorrected (Table 14).

**Table 14. Shared-seed follow-up (exploratory): mean paired difference in coverage points, 95% bootstrap interval and exact sign-flip p, uncorrected.**

| paired contrast | parson (10 pairs) | tomlc99 (9 pairs) | cJSON (10 pairs) |
|---|---|---|---|
| none: final − shared draft | +0.8 [-0.1, +1.6], p 0.12 | +2.6 [+1.2, +4.1], p 0.004 | +1.4 [+0.2, +2.9], p 0.071 |
| proxy − none | -0.9 [-1.7, +0.1], p 0.14 | -3.0 [-4.8, -1.4], p 0.015 | -1.3 [-2.9, -0.2], p 0.049 |
| numbers − none | +1.0 [-0.3, +2.7], p 0.26 | -1.0 [-3.0, +1.5], p 0.42 | +0.8 [-0.2, +1.9], p 0.22 |
| names − numbers | -1.7 [-3.2, -0.6], p 0.018 | -5.3 [-8.0, -2.5], p 0.007 | -1.5 [-2.5, -0.5], p 0.031 |

**Results.** No kind of feedback detectably beat no feedback on any target; the coverage numbers were a point above it on parson and cJSON and a point below on tomlc99, none distinguishable from zero (Table 14). Adding the function names lowered the final against the numbers alone on all three targets, by 1.5 to 5.3 points, and the proxy summary ended below no feedback on all three, by 0.9 to 3.0. Four rounds of the plain instruction with no feedback raised the shared draft by 0.8 to 2.6 points, the size of the refinement deltas of Section 5.3. All 116 finals drew. None of the 18 between-arm contrasts survives a Holm correction. A run cost 0.018 USD and a median of 3.9 minutes.

**Finding 8.** With the first draft and the edit policy held fixed, no kind of feedback detectably beat none on any held-out parser, and richer feedback did worse: function names below coverage numbers on all three, the proxy summary below no feedback on all three. These directions are exploratory and uncorrected; Section 5.12 tests them under a frozen plan.

### 5.12 Frozen replication of the shared-seed directions

**Design.** Three directions of Section 5.11 were fixed in a plan frozen before any run (artifact commit 3edb0af, 2 November 2026): names below numbers (H1) and the proxy summary below no feedback (H2), one-sided, and numbers within 2 points of no feedback (H3, two one-sided tests), Holm at 0.05. Twelve new no-steering runs per parser (B5) gave fresh drafts; the first ten drawing on all 20 seeds were branched into arms built as SF0 to SF3 (R0 to R3). The statistic is the mean over parsers of the mean paired difference, tested by stratified sign flips; each cell that still errors scores 0 in its final's mean, and a final holding any such cell is labelled collapsed, as in Section 5.13 (here all seven collapsed finals errored on every one of their 20 seeds, so each scores 0). Exploratory arms added the least-covered function's source (R4) or the proxy's menu of four named edits, without (E0) or with (E1) the proxy summary. 246 runs, 2 to 4 November 2026, 5.03 USD; one analysis after all measurement.

**Table 15. Frozen replication: pooled mean paired difference in coverage points with 95% bootstrap interval, as planned (collapsed finals at 0, Holm-corrected) and with pairs containing a collapsed final dropped (not pre-specified; artifact, eval/matrix/replication.md).**

| hypothesis | as planned (30 pairs) | Holm p | parson / tomlc99 / cJSON | collapsed pairs dropped |
|---|---|---|---|---|
| H1 names − numbers < 0 | +1.6 [-3.0, +8.0] | 1.00 | +5.8 / +1.4 / -2.3 | -2.6 [-3.6, -1.5] (28) |
| H2 proxy − none < 0 | +0.5 [-2.6, +5.6] | 1.00 | +5.7 / -3.7 / -0.4 | -1.8 [-2.9, -0.8] (29) |
| H3 numbers − none, ±2 | -1.1 [-8.5, +5.8] | not equivalent | +0.7 / -5.6 / +1.6 | +1.2 [+0.1, +2.2] (27) |

**Results.** None of the three hypotheses was supported (Table 15), and H3's equivalence bound was not met. Seven of the 210 arm finals did not draw at the measurement size (R0 one, R2 two, R4 one, E0 three, none in the 90 proxy-summary or names runs), and three of them reverse the pooled signs of H1 and H2. With the pairs containing a collapse dropped, which the plan did not specify, names fell below numbers and the proxy summary below no feedback on all three parsers. The bridge put the current backend 7.7 to 16.9 points below September's no-steering finals (interval excluding zero on parson only). The function's source did not help (-2.2 against names alone, p 0.63); the function whose source it showed lay outside the parse-reachable region in 135 of the 136 R4 iterations that recorded a list (Section 3.4); under the menu, the proxy summary sat 6.8 points above no feedback [+0.1, +14.1], p 0.14.

**Correction.** Version 18 said these seven finals passed the loop's guards. They had not. In the frozen code the fallback to the last working generator applied only to build failures; a generator still below the acceptance gate after its in-iteration repair was kept and repaired in place in the next round. 15 of the 210 runs had such a round, and all seven collapsed finals are round-5 generators that had failed the gate. None of the 116 runs of Section 5.11 had one. The result stands as run; Section 5.13 repeats two directions with the rule as stated.

**Finding 9.** Under the frozen plan, the shared-seed directions were not confirmed: three gate-failed finals, kept by an implementation error, reversed them. Among pairs whose finals drew, they recurred on every parser, by 0.4 to 4.3 points. Whether a generator survives measurement outweighed what the feedback did to it, the same ordering as Sections 5.3 and 6.

### 5.13 Second frozen study: the stated rule

**Design.** A policy, strict, discards a generator still below the gate after its one in-iteration repair, so the next round refines the last working generator; earlier policies are unchanged. A plan frozen with its code before any run (artifact commit c087c6c9, 5 November 2026) and pushed to the public repository before the first run fixed two one-sided hypotheses, Holm at 0.05: names below numbers (K1, Q3 minus Q2) and the proxy summary below no feedback (K2, Q1 minus Q0). From 24 new no-steering runs per parser (B6), the first twenty drafts that drew were branched into arms built as R0 to R3 under strict (Q0 to Q3): 60 pairs, twice Section 5.12. Statistic, test and collapse rule are as there: each cell still erroring after the one re-measurement scores 0 in its final's mean, and a final holding any such cell is labelled collapsed, which selects the pairs the secondary rows drop. Both contrasts over pairs with neither final collapsed were pre-specified as secondary, outside the family. The 312 retained runs ran from 5 to 13 November 2026 for 6.32 USD; the analysis was run once, after all 4 800 arm cells.

**Deviations.** Seven, each recorded before the analysis (eval/followup/DEVIATIONS_replication2.md). Five are infrastructure (launcher failures, a balance gate, a host restart, sleep on battery) and changed no cell. Two touch the protocol. The draft rule's code accepts a draft when the earliest iteration with a generator draws, not iteration 1 as written, so eight pairs (parson 2, tomlc99 4, cJSON 2) begin by repairing a failed draft, in seven of them in every arm; the arms of a pair still share the draft, and the gate-repair prompt carries no arm signal, so where the repair succeeded in one arm and not in another the two diverge by sampling alone. (The report's descriptive line counts 1, 4 and 2, reading the no-feedback run only.) And a 6 GB memory cap on draws was added after one final (parson Q3, replicate 16) restarted the host; it changes no value below the cap, and that final is collapsed either way; after the one re-measurement it errors on 19 of 20 seeds. Under the rule as written, tomlc99 would have yielded only 16 drawing drafts of 23 (parson 20, cJSON 21) and the study would have needed further no-steering replicates; the rule as computed was kept for the 59 pairs already run, and pair 19 of tomlc99 was taken from replicate 24, the only unused tomlc99 replicate whose iteration-1 cells all draw, after the code had accepted a replicate whose iteration 1 wrote no generator at all. Within a pair the four arms still share one draft, so the paired contrasts are unaffected; what the deviation changes is which pairs entered. Four of the eight affected pairs are tomlc99's, and tomlc99 is the parser whose cell runs against the pooled direction on K1, so K1's tomlc99 estimate is the figure in this study most sensitive to the rule.

**Table 16. Second frozen study: pooled mean paired difference in coverage points [95% CI], erroring cells at 0; per parser, mean (pairs up/down). Holm over K1 and K2; secondary rows uncorrected.**

| contrast | pairs | pooled [95% CI] | parson | tomlc99 | cJSON | p (Holm) |
|------------------------------|-----|---------------------|-------------|-------------|-------------|-------------|
| K1 names minus numbers | 60 | -1.18 [-4.46, +2.03] | -3.37 (8/12) | +0.43 (5/15) | -0.59 (6/14) | 0.25 (0.25) |
| K2 proxy minus none | 60 | -0.91 [-1.70, -0.14] | -0.49 (7/13) | -0.87 (8/12) | -1.36 (6/14) | 0.013 (0.026) |
| K1, no collapse (secondary) | 57 | -1.45 [-2.47, -0.52] | +0.01 (8/11) | -3.78 (3/15) | -0.59 (6/14) | 0.004 |
| K2, no collapse (secondary) | 59 | -0.98 [-1.79, -0.19] | -0.49 (7/13) | -1.07 (7/12) | -1.36 (6/14) | 0.009 |

**Results.** K2 was supported: the proxy summary lowered the final below no feedback by 0.91 points [-1.70, -0.14], Holm p 0.026, negative on all three parsers. K1 was not: -1.18 [-4.46, +2.03], Holm p 0.25, positive on tomlc99. Four of 240 finals collapsed, none kept by the error. Three passed the gate and failed at 10 000 inputs: tomlc99 Q0 replicate 8 and Q2 replicate 17 timed out on 4 and 6 of 20 seeds, and the runaway parson final. The fourth, tomlc99 Q2 replicate 4, never produced a working generator at any iteration, so the rule had nothing to fall back to and returned its iteration-2 generator, which had also failed the gate. Collapsed pairs decide two of the three per-parser cells behind the pooled K1 estimate. The two tomlc99 numbers finals decide K1's sign there: without collapsed pairs tomlc99 turns from +0.43 to -3.78. Parson's -3.37 is the mirror image, one collapsed pair against the other nineteen, which average +0.01 (Table 16, secondary row). K1 pooled over the pairs with neither final collapsed is -1.45, p 0.004, a lead resting on one parser rather than support. K2 barely moves (-0.98). Numbers against no feedback, descriptive: -0.41 [-3.06, +1.40]. The numbers arm had the most gated rounds (11, against 3 to 5).

**Finding 10.** With the first draft fixed, the stated rule in place and twice the pairs, the proxy summary did slightly worse than no feedback, by 0.9 points pooled [-1.70, -0.14] and negatively on every parser (0.5 to 1.4 points), Holm p 0.026: the one feedback direction confirmed under a frozen plan, and a small one. Names below numbers was not confirmed; as in Section 5.12, it recurred only among pairs whose finals drew.

## 6. Mechanism (exploratory): collapsed replicates resubmit their code, and recovery follows the repair path

Section 5.7 counted the author's failures and left one question open: why
a first-draft error sometimes becomes a generator that never recovers. This
section reads the collapsed replicates iteration by iteration and then
pools every gate event by the path the loop took after it. It is
exploratory in the pre-specified sense, generated from the logs after the
confirmatory analysis, with one prospective test at the end, specified
before it was run.

### 6.1 Most collapsed replicates resubmit their own code

Ten replicates across the pre-specified arms ended with a generator that
completed none of its twenty input sets, so each scored zero (Section
4.4). In six the draw raised on all three hundred attempts of
every seed, and json-parser C3n-rep8's draw process died on every seed
without producing an input; cJSON C2-rep1 completed 100 of the 10 000
inputs on two of its twenty seeds and tomlc99 C3s-rep8 on one, nothing
elsewhere; and json-parser C2-rep10 drew
15% to 29% of the inputs on every seed without completing a set. In the
proxy arm they are json-parser 7 and 10,
parson 6, tomlc99 3 and cJSON 1; in the coverage-scalar arm json-parser 9
and 10, tomlc99 8 and cJSON 8; in the named-function arm json-parser 8.
The four proxy-arm cases on the Stage 1 targets were analysed first, and
the example of Section 1.1 is one of them. Table 17 gives, for each, the
iteration-1 error and the similarity of every resubmitted module to the
one before it. Similarity, here and throughout this section, is the
difflib.SequenceMatcher character ratio on the module text, rounded to
three decimals. A byte-identical module scores 1.000, but a value shown as
1.000 can differ by a few characters, so every resubmission reported below
as byte-identical was checked for exact equality instead.

**Table 17. The four proxy-arm collapsed replicates on the Stage 1 targets: iteration-1 error and module similarity.**

| replicate | iteration-1 error | similarity of iterations 2, 3, 4, 5 to the previous module |
|---|---|---|
| parson C2-rep6 (Section 1.1) | TypeError: can only concatenate str (not "OneOfStrategy") to str | 0.999, 0.992, 1.000, 1.000 |
| tomlc99 C2-rep3 | AttributeError: 'function' object has no attribute 'validate' | 1.000, 1.000, 1.000, 1.000 |
| json-parser C2-rep7 | ExceptionGroup: Hypothesis found 2 distinct failures (2 sub-exceptions) | 0.752, 1.000, 1.000, 1.000 |
| json-parser C2-rep10 | the same ExceptionGroup message | 1.000, 1.000, 1.000, 1.000 |

The pattern is the same in all four. The model received the same in-place
repair instruction at iterations 2 to 5, with its own failed module in
full, and answered with code 98.4% similar to the previous iteration on
average, and all four returned byte-identical modules on at least two
consecutive iterations (three of them from iteration 2 onward). Across all
ten collapsed replicates, eight returned a byte-identical module on at
least two consecutive iterations. The other two did not resubmit:
json-parser C3s-rep9 changed its module on every iteration (similarity
0.89 to 0.96) without passing the gate, and json-parser C3n-rep8 passed
the gate on every iteration and failed only when its final generator was
drawn for measurement, so it never entered the repair path. Nine of the
ten therefore entered the in-place repair path, and eight ended there. The empty ExceptionGroup message explains two of
the four, but the other two received an explicit TypeError or
AttributeError that names the construct, and still resubmitted. In the
parson case the one change the model did make touched the right function in iteration 2's repair and left the strategy object where a string was needed. An
explicit error message is therefore not sufficient for recovery under this repair path; the next subsection asks what is.

**What "collapsed" covers.** Across the 240 runs, twelve finals were unusable: the ten above and two in the gpt-5-mini coverage arm on tomlc99 (Section 5.10). They are of four kinds. Eight resubmitted a failed module byte for byte on consecutive iterations. One, json-parser C3s-rep9, kept editing without passing the gate. One, json-parser C3n-rep8, passed the gate on every iteration and failed only when drawn for measurement. The two gpt-5-mini cases are a replicate whose five generators were all rejected at build (two for dunder attribute access, one for a disallowed import, one at import time, and one that did not parse) and a replicate whose generator draws too slowly to complete a set within the limit. A final that completes some sets and not others is not a collapse; its failed cells score zero under the cell rule (cJSON C3n replicate 2, Section 8). The resubmission pattern shows that the loop stagnated; on its own it does not say why.

### 6.2 Recovery differs by repair path, not by arm

Where each replicate started and ended is tabulated first, because the counts in Table 3 do not show it. Per target and arm, Table 18 counts replicates by whether the seed generator drew and whether the final was usable; the rows sum to ten.

**Table 18. Replicates by whether the seed generator drew and whether the final was usable.**

| target | arm | seed drew, final usable | seed failed, final usable | seed drew, final collapsed | seed failed, final collapsed |
|-----------|----------------|--------------|--------------|--------------|--------------|
| parson | C2 proxy | 9 | 0 | 0 | 1 |
| parson | A5 no steering | 10 | 0 | 0 | 0 |
| parson | C3s coverage | 10 | 0 | 0 | 0 |
| parson | C3n cov.+names | 10 | 0 | 0 | 0 |
| parson | C2, gpt-5-mini | 9 | 1 | 0 | 0 |
| parson | A5, gpt-5-mini | 10 | 0 | 0 | 0 |
| parson | C3s, gpt-5-mini | 10 | 0 | 0 | 0 |
| tomlc99 | C2 proxy | 8 | 1 | 0 | 1 |
| tomlc99 | A5 no steering | 9 | 1 | 0 | 0 |
| tomlc99 | C3s coverage | 9 | 0 | 0 | 1 |
| tomlc99 | C3n cov.+names | 9 | 1 | 0 | 0 |
| tomlc99 | C2' re-seed | 10 | 0 | 0 | 0 |
| tomlc99 | C2, gpt-5-mini | 9 | 1 | 0 | 0 |
| tomlc99 | A5, gpt-5-mini | 7 | 3 | 0 | 0 |
| tomlc99 | C3s, gpt-5-mini | 8 | 0 | 0 | 2 |
| cJSON | C2 proxy | 9 | 0 | 0 | 1 |
| cJSON | A5 no steering | 10 | 0 | 0 | 0 |
| cJSON | C3s coverage | 8 | 1 | 0 | 1 |
| cJSON | C3n cov.+names | 8 | 2 | 0 | 0 |
| json-parser | C2 proxy | 8 | 0 | 0 | 2 |
| json-parser | A5 no steering | 10 | 0 | 0 | 0 |
| json-parser | C3s coverage | 8 | 0 | 0 | 2 |
| json-parser | C3n cov.+names | 9 | 0 | 1 | 0 |
| json-parser | C2' re-seed | 10 | 0 | 0 | 0 |

Every collapse but one began with a seed that failed, but a failed seed did not decide the outcome: of the twenty-two replicates whose seed generator completed no input set, eleven ended with a usable final. Ten of those recovered on an in-place repair, two of them only after a re-seed had failed first; the eleventh, tomlc99 A5-rep10, had no failure event at all, every iteration passing the gate and the seed failing only at measurement. The one working seed that ended collapsed is json-parser C3n-rep8, whose iteration-5 generator passed the gate after four crash-first edits (Section 5.1) and then failed every measurement draw.

After a failure event, a gate failure, a build rejection or a mid-run
error, the loop takes one of three paths, decided by what the
next prompt shows the model (Section 3.2). Pooled over the 80 proxy and
no-steering replicates on the four targets:

**Table 19. Recovery by repair path, pooled over the proxy and no-steering replicates.**

| path | cases | next iteration recovered | code similarity to the failed iteration |
|---|---|---|---|
| in place: the failed code with "make exactly one change" | 25 (C2 22, A5 3) | 2 of 25 | 0.98 (min 0.75) |
| fallback: the last working generator | 4 (C2 3, A5 1) | 3 of 4 | 0.95 |
| re-seed from the grammar with the failure text | 14 (C2 9, A5 5) | 12 of 14 | 0.06 (0.02 to 0.11) |

The cases are the 43 of these replicates' 55 failure events that were followed by another iteration; the twelve that fell in iteration 5 had none, and similarity is undefined where the failed iteration wrote no module (2 of the fallback and 4 of the re-seed cases). They are also clustered: the 25 in-place cases come from nine replicates, 20 of them from the five proxy replicates whose five iterations all failed the gate, and the 14 re-seed cases from twelve replicates. Counting one event per replicate instead, the first in-place event recovered in 2 of 9 replicates against 11 of 12 for the first re-seed (Fisher p 0.002), so the association survives the clustering.

The pattern holds under the oracle arms, pooled over their 80 replicates:
in place 7 of 25 recovered at similarity 0.82 to 1.00, re-seed 11 of 15 at
0.02 to 0.15, fallback 1 of 2, although declustered the same way these are
6 of 12 against 9 of 12, the same direction at a sample too small to
separate the paths (p 0.40). In-iteration repairs, which always show the
failed code, resubmit near-identical code in every in-place arm (mean
similarity 0.94 to 1.00). The two paths differ in what the model is shown and in what it is asked
to do, not in what went wrong. The in-place prompt both shows the failed
code and restricts the model to one change, and re-seeding removes both,
so the design cannot say which of the two drives the resubmission. A build rejection and a gate failure are both
first-draft errors of the classes in Table 9, and the loop's routing of a
gate failure to an in-place repair, and of a build rejection to a fallback
refine or, when it holds nothing, to a re-seed, is an accident of its
design. The paths were assigned by that routing, not at random, so Table 19 is an association between path and recovery; a design that randomises the same failed generator to each path is stated in Section 10. The heading's "not by arm" rests on the prompt rather than on a test: the in-place repair prompt carries no arm-dependent term, and because a gated iteration records no run summary, 47 of the 50 in-place prompts across the four main arms told the model that no run feedback was provided, leaving the failed code as the only thing that differed between arms. The arms do not take the paths at comparable rates either (in-place C2 22 against A5 3), so a within-path comparison across arms is not available. Where a broken generator comes from is a separate question from whether it recovers. Nine of the ten collapsed replicates were broken in their
first draft, before any signal had acted, and never produced a working
iteration; the tenth, json-parser C3n-rep8, is the case above. Edits
broke a working generator at similar rates
with and without a signal (18 of 404 in the steered arms, 5 of 151 under
no steering; mostly build rejections, 14 and 3, the rest mid-run errors and
gate failures; artifact, eval/mechanism.md), and none of those breakages
ended in a collapse; the one
collapse that began from a working draft, C3n-rep8, passed the gate at
every iteration and failed only at measurement. The
no-steering arm's lack of collapses comes from its first drafts: none of
its 40 failed the gate, against 14 of 120 in the steered arms (Fisher p
0.022 before correction, one of several post hoc tests; artifact,
eval/mechanism.md), and its five
first-draft failures were build rejections, which the loop re-seeds, and
all five recovered. The iteration-1 prompt is byte-identical in every arm,
so this difference cannot come from the signal; the proxy and no-steering replicates were run alternately on every
target, so batch timing does not explain it either; we read it as sampling
variation in the kind of first-draft error, which decides the repair path.
Within the proxy arm on the three Stage 1 targets an iteration-1 gate predicts
collapse (4 of 4 collapsed had one, 5 of 26 healthy; Fisher p 0.005).

### 6.3 C2': repair by re-seed, on two targets

The one prospective test of the mechanism, specified after the analysis
above and before it was run, replaces the in-place repair
with a re-seed from the grammar and the failure text, and changes nothing
else. On json-parser 0 of 10 replicates collapsed (proxy 2 of 10); the
final reached 63.9 ± 1.3; A12 0.58 [0.32, 0.83] against the proxy, 0.47
among usable generators, 0.46 against no steering. On tomlc99 0 of 10
collapsed (proxy 1 of 10); final 59.3 ± 2.4; A12 0.54 [0.28, 0.81] against
the proxy, 0.40 against no steering. Over both targets, 0 collapses in 20
runs against the proxy's 3 in 20, pooled over the two targets (not
significant; two-sided Fisher p 0.23), and the
in-iteration repair's similarity to the gated code fell from 0.97 to 0.05. Re-seeding removes the resubmission, as expected once the failed code is
no longer shown; whether it also
removes unusable outputs is not established at this sample size, although
none occurred, and a re-seed is not sufficient on its own: cJSON C3s-rep8
was re-seeded twice after build rejections, recovered neither time and
collapsed, though its collapse came on two later in-place gate repairs,
the step this arm replaces. It adds no coverage on either target.
The ExceptionGroup formatter was left unchanged, so the result isolates
the repair path.

### 6.4 What this changes

In this exploratory analysis, 9 of the 10 unusable generators were broken in the first draft and entered the repair path, which every arm shares, while the signal, where it acted at all, moved coverage by rarely more than two points (Section 5.3). The practical lead for a loop of this shape is therefore the repair path before the signal: re-seeding with the failure text is the more promising alternative to in-place repair, although the one arm that used it added no coverage on either target and its zero collapses in twenty runs were not significant (two-sided Fisher p 0.23, Section 6.3), pending a controlled comparison on the same failed generators. The discussion asks what the whole pattern, small signal effects and a repair path that separates recoveries, says about where a synthesis-time loop's leverage lies.
