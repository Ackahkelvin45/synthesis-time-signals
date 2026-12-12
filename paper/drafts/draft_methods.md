# Draft: Sections 3 (Approach), 4 (Experimental design), 7 (Threats to validity). Third draft, 2026-09-15, revised to the blueprint.

---

## 3. Approach: a synthesis-time refinement loop for LLM-authored generators

The core idea is to hold a refinement loop fixed and vary one thing: what
the model is told about the last run. The loop takes a formal grammar and
a short adaptation note, asks a language model for a Hypothesis strategy
that generates strings in the grammar's language, runs the strategy against
the parser under sanitizers, summarises the run, asks the model for exactly
one change, and repeats. Figure 1 shows the loop. Every arm shares the seed and repair prompts, the guards that keep a broken generator from consuming the budget,
the repair paths, and the budget of five iterations of 500 harness executions.
The arms differ along a single axis, which this paper calls the steering policy and, for short, the signal: the contents of the run summary, the edit instruction chosen from it, and the score used to pick the best iteration and to decide rollback. Its four
values are nothing beyond validity (A5 no
steering), a structural proxy that needs no instrumentation (C2 proxy),
measured branch coverage (C3s coverage), or measured coverage with the
names of the least-covered functions (C3n coverage+names). Table 1 sets
the four arms side by side; the subsections define the shared loop, the
guards, and then each signal. Arm labels follow the frozen plan, where C
marks loop conditions and A ablations; A5 is the only ablation run.

![The refinement loop. Every arm shares the seed prompt, the guards, the repair paths and the budget; the arms differ only in the signal: what the run summary contains, the edit instruction chosen from it and the score used for rollback.](figures/f0_loop.pdf)

**Table 1. The four arms and the follow-up condition.** Everything not listed is identical: the seed prompt, the adaptation note, the AST screen, the acceptance gate, one in-iteration repair per iteration under the same gate and budget (its prompt differs for C2', last column), five iterations under a cap of 500 harness executions each, of which 350 go to the measured run, or 260 when that repair ran, temperature 0.7 on the deepseek-flash runs; the gpt-5-mini runs of Section 5.10 sent no temperature field and are recorded as default.

| arm | what the model sees after a run | next-edit instruction | rollback and best iteration | repair after a gate failure |
|-----------|----------------------------|------------------------|------------------------|-------------------|
| A5 no steering | nothing ("no run feedback is provided") | "make it a better fuzzer for this grammar" | the generator it last held; no score | in place |
| C2 proxy | the structural summary of its own outputs and the parser's exit codes | one of: add or up-weight a production, generate deeper, fix a feature, broaden, revert | by proxy score | in place |
| C3s coverage | branch and region coverage of the reachable region, two numbers | one of: "increase branch coverage", revert | by measured coverage | in place |
| C3n coverage+names | the two numbers and the five least-covered functions of the target source by name | one of: "cover function F", revert | by measured coverage | in place |
| C2' re-seed repair (follow-up) | as C2 proxy | as C2 proxy | as C2 proxy | re-seed from the grammar with the failure text |

### 3.1 The shared loop

The grammar is the ANTLR grammars-v4 grammar for the format, used verbatim.
The adaptation note records where the library's accepted language deviates
from that grammar: json-parser accepts a trailing comma and duplicate keys,
tomlc99 accepts leading zeros and calendar-invalid dates. It is produced by
running a fixed set of hand-written probe inputs through the harness
against a strict reference parser, is human-authored, and is identical
across conditions. The note and the per-target block of the seed prompt
also carry hand-written generation guidance: which value kinds to emit,
the depth band to aim at, whether a raw NUL byte can be tested, and on the
development target a steer toward objects with members, the path the pilot
found to be stressed. For tomlc99 the note states the nesting depth at
which the library's known unfixed recursion overflow occurs, roughly
20 000 levels, and names 1500 to 2048 as the band to aim at instead. All
of this is byte-identical in every arm, so it confounds no between-arm
comparison, but it means the prompt, not any signal, supplied the
deep-band steer and some of the edge-case repertoire the bug campaigns of
Section 5.6 rely on. The seed prompt asks for a strategy that covers the
grammar's recursive productions with bounded recursion, deliberately
produces edge cases (empty containers; deep nesting, near the parser's
limit where it has one; extreme numbers, escapes, near-valid malformed
inputs), and returns a string. The seed prompt shows the model no parser
name, source, API, error message or coverage. The model's observable world
is the grammar, the note, the aggregate outcome counts over the inputs it
generated (valid, rejected, crash, and skipped where the harness cannot
test the input), its own generated inputs, and the feedback the arm
supplies. In the two oracle arms the refinement prompt replaces that
summary with measured branch and region coverage, so those arms see no
outcome counts at all, and under C3n the names of the five
least-covered functions taken from the source, un-anonymised, where the
anonymiser otherwise rewrites the library's name, its parse entry
function's and its source file's, along with CVE and issue numbers
(Section 3.4). Five iterations: one
first draft and four refinements. A cap of 500 harness executions per
iteration: 90 to the acceptance gate under three PRNG seeds, a second 90
when the in-iteration repair runs, 60 to the six single-feature probes,
and the remaining 350, or 260 when the repair ran, to the measured run from
which every scored proxy term and every in-loop coverage figure is computed. A crash ends the measured run
early, and its shrink attempts also execute the harness and are not
budgeted, so a crashing iteration ran anywhere from 11 to 849 inputs; nine
iterations overran their allowance, one of them reaching 999 executions.
Temperature 0.7, no request seed.

The loop's output is the generator it holds when the iteration budget is
exhausted, after any revert, which is not necessarily the last
iteration's. A gated iteration still advances the held generator; the
earliest iteration that can draw is not always iteration 1, because the
first attempts can be rejected or gated (Section 4.4).

### 3.2 Guards and repair paths

The model is a high-variance author, so the loop applies a screen, a gate,
a repair and a rollback, plus two fallback routes that catch a generator
which fails at import or partway through a run. An AST screen parses the
module first, so an unparseable module is rejected there, and it rejects
disallowed imports, attribute access and banned builtin names before the
module is executed. An acceptance gate draws 90 inputs under three PRNG
seeds and rejects a generator that raises on any seed or whose mean
acceptance rate over the three seeds, counting only inputs the harness
could test, is below 5%. One in-iteration repair re-prompt
carries either the exception text or the acceptance rate; the repaired
generator is re-gated under the same three seeds and replaces the original
only if its acceptance rate is at least as high, which a repair that still
raises can satisfy when both rates are zero; otherwise the original is
retained. And rollback returns to an earlier generator
when a change made things worse. A generator that fails the gate after its
repair is kept as the loop's current generator, because the pre-specified
rule is that gated iterations count as they happened, and the next
iteration's prompt repairs it again.

Which repair prompt the model receives depends on how the generator
failed, and the distinction matters for Section 6. A build rejection,
meaning the code does not parse, fails the screen, or does not import, and
a mid-run error both send the loop back to the generator it had kept: the
score-best one in the steered arms, the last held one under no steering.
The rejected code is discarded and the kept generator is sent back with
the instruction fix_generator_error and the rejection text, alongside the
most recent completed run's summary, which is not always that generator's
own; the error being repaired was not produced by the code the model is
shown. Only when the loop holds no
generator at all, because every attempt so far was rejected before it ran,
does it re-seed from the grammar with the rejection text appended. After a
gate failure, when the module builds but raises on a draw or produces too
few accepted inputs, the loop re-prompts in place: it shows the model its
own failed module in full with a one-field summary carrying either the
exception text or the measured acceptance rate, and instructs it to make
exactly one change to fix the named error and change nothing else. The
replicate of Section 1.1 took that third path five times. After a gate
failure the next prompt can also carry the previous completed run's
summary, which happened in 26 prompts across 17 committed runs, two of those
runs being in the confirmatory arms and contributing three prompts (the
coverage arm on cJSON and on tomlc99).

One more rule matters for reading the results. In the steered arms a crash
outranks every content edit: when an iteration's run produced any crash at
all, whether or not its signature was already known, the next edit is
"mutate structurally around the crashing input", that iteration becomes
the best so far, and the score regression check is skipped. One rule sits
above it, the quiet-failure revert of Section 3.3, which fired on a
crashing iteration once in the whole study (the C2' arm, replicate 6). On
a parser whose default build crashes on any object input with at least one
member, which the development target does (Section 4.2), this rule fires in every iteration that completed a run in every steered arm; no steering receives
no run summary, so no crash event reaches it. Section 5.1 reports what that did to every steered arm
there.

### 3.3 The proxy signal (C2 proxy)

The proxy is a structural summary of the generator's own outputs and the
parser's verdicts, computed without instrumentation or source. The
intuition is that a generator which produces every grammar production in
accepted inputs, produces many distinct accepted structures, and pushes
nesting toward the parser's depth limit is exploring the parser, and that
these facts can be read from the inputs and the exit codes alone.

Concretely, after each run the loop parses every generated input with the
format's own feature extractor and records five things about the accepted
inputs. The set of grammar productions that appeared; the production
universe minus that set is the production gap. The number of distinct
accepted structure fingerprints, where a fingerprint is the set of
productions present and a bucketed nesting depth; the count is the
novelty. The fraction of accepted inputs whose nesting depth falls in the
deep band below the parser's limit, the cap mass. The acceptance rate. And
six single-feature probes, most of them a valid baseline input perturbed
by exactly one feature, the exceptions being the empty-container probe and
the near-valid-malformed probe, each run against the parser and a strict
reference; the near-valid-malformed probe is expected invalid and is
excluded from the repair branch, which leaves five probes eligible to
issue an edit. The summary handed to the model carries more than the five
scored terms: the outcome counts, the maximum nesting depth, the
divergence count with up to three examples, and the crash signatures seen
so far, anonymised; only the parser's rejection strings are withheld.
The score is

score = 5 x (number of grammar productions accepted) + novelty + 20 x cap mass,

and it drives rollback and best-iteration selection: an iteration whose
score falls more than max(2, 10% of the best score) below the best is
rolled back. A fixed decision procedure maps the summary to one named
edit, in priority order. Revert the last edit if acceptance rose by more
than 0.05 while novelty fell by more than 4, the signature of a generator
that got blander. Otherwise add or up-weight the first production in the
gap. Otherwise generate nesting toward the deep band if the cap mass is
below 0.05. Otherwise fix the feature whose probe the parser accepted less
than 20% of the time and the strict reference also rejected, ties broken
alphabetically; a probe the parser rejects but the reference accepts is
recorded as a target deviation and issues no edit. Otherwise broaden
exploration. The crash rule of Section 3.2 sits above all of these but the
quiet-failure revert. The prompt that carries a revert instruction already
shows the reverted generator.

The deep band is a per-target constant: 1500 to 2048 on json-parser,
parson and tomlc99, and 700 to 950 on cJSON, whose nesting limit is 1000.
On json-parser, which imposes no nesting limit, 2048 is a depth target
rather than a boundary. Only tomlc99's seed prompt names this band; on
parson and cJSON the prompt names the parser's own limit and asks for depth
near it, and on json-parser it names no depth at all and asks the model to
vary depth freely, so there the proxy's instruction is where the band first
appears (Section 3.1).

A recorded iteration shows the procedure at work. In replicate 2 of the
proxy arm on parson, the first draft's run produced 210 accepted and 140
rejected inputs (acceptance 0.60), all ten productions of the JSON grammar
in accepted inputs (gap empty), 24 distinct accepted structures, and 1.9%
of accepted inputs in the deep band, for a score of 74.4. The gap was
empty and the cap mass was below the 0.05 target, so the instruction for
iteration 2 was "generate nesting toward the cap, target depth 1500 to
2048". The model's change raised acceptance to 0.72 but cut the novelty to
16, the score fell to 66.5, below the tolerance band around 74.4, and the
loop rolled back to the first draft. The proxy has no access to the parser's coverage; Section 5.5 measures how well it tracks it.

The weights 5, 1 and 20 were set on the development target's pilot and frozen with the plan, and so were the thresholds, named individually here because three distinct constants have the value 0.05: the cap-mass target of 0.05, the acceptance-revert margin of 0.05, the acceptance gate of 0.05, the novelty-revert margin of 4, the probe-repair threshold of 20% and the rollback tolerance max(2, 10% of the best score). Section 5.5 reports the proxy's validity under these values and under a sweep of alternatives. The novelty term has a per-run standard deviation of the order of 1 to 3 points, so a rollback decision rests on a difference whose spread is about 1.4 times that, the square root of two; the revert margins were widened for this reason, and averaging over seeds was deferred.

**What the proxy costs to set up.** The API price of Section 5.8 is not the whole cost, so the pieces are listed by how far they transfer. Generic, written once for any ANTLR grammar: the production, depth and fingerprint extractor, which parses each generated input with the same .g4 file the model receives (258 lines of Python over the ANTLR runtime), and the decision procedure above. Per format: six single-feature probes with their expected verdicts (139 lines for JSON and TOML together) and a strict reference parser (Python's json, and tomllib for TOML), used to score the probes, to write the note and, inside the loop, as a differential channel: every accepted or rejected input of the measured run is replayed through it, and the number of disagreements with up to three example inputs enters the proxy summary. Per target: the C harness (62 to 77 lines) and the adaptation note (52 to 87 lines), produced by running the probes through the harness against the reference parser and writing down the differences. The per-format and per-target pieces are a few hours of hand work each; every arm receives the note and the harness, so only the probes are a cost of the proxy alone.

### 3.4 The control and the oracle signals

**A5 no steering.** The model receives no run summary; the refine prompt
says that no run feedback is provided and asks it to make the strategy a
better fuzzer for this grammar. Rollback is to the generator it last held,
which after a gate failure is one that failed the gate; the code's own
label, last_working, is optimistic. It is never to a score-best one,
because there is no score. A5 does receive the
validity feedback of Section 3.2, so it is named "no steering", not "no
feedback".

**C3s coverage and C3n coverage+names.** The proxy score is replaced by
measured branch coverage of the parse-reachable region in the rollback and
selection rules, measured on the iteration's measured run, which is 350
inputs, 260 after a repair, and fewer when a crash ended the run early,
with an instrumented build; the proxy's decision procedure is not called
at all under an oracle, so the quiet-failure guardrail has no counterpart
there. Under C3s the model sees two numbers, branch and region coverage,
and the instruction "increase branch coverage; reach parser code the current
inputs never execute". Under C3n it additionally sees the five
least-covered functions of the target source by name and the instruction
"cover function F", which names the least-covered of them and its branch
coverage. The list is not restricted to the parse-reachable region the two
numbers are measured on, and ties are broken toward the function with the
most regions. In every one of the 142 iterations in which a C3n run on a
held-out parser produced a list, all five names stood at 0% of branches and
0% of regions, and the function named first lay outside the reachable
region in 140 of them. All 104 "cover function F"
instructions the loop issued in the confirmatory C3n replicates, which
Table 4 counts, named one function per parser: json_serialize_string on
parson (39), cJSON_Compare on cJSON (38) and toml_utf8_to_ucs on tomlc99
(27), none of them in its target's reachable list. On
parson and cJSON none of the five names was ever reachable; tomlc99's list
also held reachable functions. The instruction this arm adds over C3s was
therefore, on each held-out parser, the same function no input of that
parser's runs ever entered, which is a property of this implementation
rather than of a coverage-plus-names signal in general. Names are
not anonymised, so this arm is white-box in the smallest possible way. Both arms record the proxy summary
as well, which yields the RQ3 validity data at no extra cost.

**C2' re-seed repair (follow-up).** Identical to C2 proxy except that a
generator failing the gate is never shown back to the model: the
in-iteration repair, and every prompt while the held generator is a failed
one, is the grammar seed prompt with the failure text appended. Added
after the mechanism analysis of Section 6 and outside the pre-specified
confirmatory family.

### 3.5 Design decisions

We chose a blind, single-edit loop over an open-ended agent for two
reasons. The first is attribution. An agent with terminal access and
source interleaves reading, running and editing in an order it chooses,
and that freedom is a strength when the goal is the best generator, but it
makes the effect of any one signal inseparable from everything else the
agent did. A loop that shows the model one summary and asks for one named
change makes the signal the only thing that differs between arms, which is
what a comparison needs. The second is the regime. The proxy exists
because a practitioner with a grammar and a parser binary has no
instrumented build; a loop that could read source or coverage would not
test whether that practitioner's loop can be steered.

The arms are not equally structured, and the design does not separate that from the signal. The proxy's decision procedure chooses among four content edits; the oracle arms choose among one. The revert and the crash edit are shared by all three steered arms and sit above the arm's own action, so the asymmetry is four against one, not six against one. No steering issues "improve". A null between the proxy and an oracle therefore compares two policies, and may understate what the oracle's information would do under the proxy's edit vocabulary, or overstate it. The design that separates the two, one first draft shared by every arm and a common edit prompt and selection rule, with only the information shown varied, was run after the review and is reported in Section 5.11. We chose the crash-first rule, the in-place repair and the gate thresholds
before the first replicate and did not change them afterwards, because the
design was frozen in the frozen plan. Two of them turned out to matter more
than the signal: the crash rule turned every steered arm on the development
target into the same loop (Section 5.1), and 9 of the 10 collapsed replicates entered the in-place
repair path, 8 of them resubmitting their own code (Section 6). We report both as
findings rather than fixing them, and the one intervention we did run,
C2', was specified after the mechanism analysis, before it was run, and is reported
outside the family.

## 4. Experimental design

Section 3 fixed the loop and named the axis along which its arms differ.
This section states how the comparison was pre-specified, on which parsers,
with what outcome, and how it is analysed.

### 4.1 The frozen analysis plan and its amendments

The hypotheses, single primary outcome, target set, conditions, replicate
count, the primary analysis code (eval/report.py) and a neutral title were
committed to the repository (commit 4762bad) before the first replicate run,
whose first recorded API call is seventeen minutes later in the run
provenance; the file released in the artifact is byte-identical to that
version (the plan is paper/preregistration.md in the artifact; its
amendments and every analysis decision are dated in DECISIONS.md). The
design was not registered on a public registry: the evidence of ordering is
the artifact's own commit sequence and run timestamps, which the authors
control, and git records no push time. We therefore describe the plan as frozen or pre-specified, not
as pre-registered; that term is reserved for plans lodged with a public
registry or submitted as a Registered Report. The artifact's own file names
and scripts use the older word "registered" for this plan, including a
status line that anticipated an OSF registration; no public registration
exists.
The frozen title was a neutral
statement of the object of study that named three alternatives, grouping
the two coverage-oracle arms as one; the title used here states the
question the study put and counts the four policies separately, the three
signals and no steering. Both changes are of presentation, made after the
results were known and recorded in the artifact; the question the study
tested is the one the frozen plan states, and the status of every result is
labelled where it is reported. Deviations are disclosed in Section 4.6.

### 4.2 Targets

Four C parsers, three grammars, two formats: json-parser (JSON; the
development target, on which the proxy was designed, reported separately),
parson (JSON; held out), tomlc99 (TOML; held out), and cJSON (JSON; held
out; the first of the two Stage 2 targets, whose count and budget the analysis
plan fixes and whose identities the project plan names (paper/plan.md at the
same commit),
run after the Stage 1 analysis, Section 4.6). Table 2 gives their sizes.
cJSON v1.7.18 is parsed through its length-taking entry point with an
exact-length buffer, so that the harness can reach the over-read of
Section 4.5 in the bug build; its adaptation note and prompts are
anonymised so that no library name reaches the model.

<!-- TABLE:T1 -->

Each target has three kinds of build. The loop uses a sanitizer build,
AddressSanitizer (Serebryany et al. 2012) and UndefinedBehaviorSanitizer at -O0 with recovery
disabled, so any detected memory or undefined-behaviour error aborts the
process; the harness reports valid, rejected, skipped or crashed by exit
code, and the loop never sees the parser's own error text. Measurement uses
a separate coverage build with clang's source-based instrumentation, which
the loop never touches except under the oracle arms, where it supplies the
in-loop coverage number. json-parser, tomlc99 and cJSON also have
sanitizer builds at pinned pre-fix commits of known bugs (Section 4.5).
Absolute coverage is not comparable across targets; every comparison is
within a target.

The primary outcome's denominator is the parse-reachable region: the
functions reachable from the harness entry point in the static call graph,
unioned with any function found covered in the coverage profiles supplied
when it was built, which closes the function-pointer gap: two early
profiles on json-parser added its two allocator hooks, two on parson added
nothing, and none was supplied on tomlc99 or cJSON, whose regions are
static only. It is committed
per target and its hash is recorded in every run and every measurement.

### 4.3 Conditions, replicates, and order

Loop conditions C2 proxy, A5 no steering, C3s coverage and C3n
coverage+names, ten independent replicates each per target (160 runs), plus
C2' re-seed repair on json-parser and tomlc99 (20 runs). Fixed generators,
measured on all four targets (cJSON's after the Stage 1 analysis,
Section 4.6): random text, Grammarinator 26.1 on
the identical grammar (defaults, and with recursive alternatives up-weighted
to match the mean nesting depth of the development target's pilot seed; the
up-weighting is calibrated on the JSON grammar only, so on tomlc99 the
Grammarinator row is the defaults alone, Section 8),
and each replicate's own seed generator. Model: deepseek-chat as requested;
the provider served deepseek-flash (DeepSeek-V4.1-Flash) on every call,
recorded per call, and the paper reports the served identifier. The deepseek-flash runs were made between 12 and 14 September 2026 through the provider's OpenAI-compatible endpoint (api.deepseek.com), and the gpt-5-mini runs on 14 and 15 September (tomlc99) and 26 September 2026 (parson) through api.openai.com; a served identifier is a name the provider attaches, not a snapshot the authors control, and the dates are the only further provenance available. Run order was interleaved within phase 1a so that provider drift is orthogonal to
the C2 and A5 comparison in phases 1a and 1b; the phase boundaries, and the H2 cells that
ran as later blocks, are disclosed in Section 4.6. In total the study comprises
240 loop runs (180 with deepseek-flash and 60 with gpt-5-mini, served as
gpt-5-mini-2025-08-07 on every call), 8.12 USD of API spend, 10 200
measurement cells of ten thousand inputs each plus 220 fixed-reference
cells, 779 loop-internal strategies measured for RQ3, 237 thirty-minute bug campaigns (24 of them for the mutation baseline of Section 4.5, added after the review), and 20 one-hour AFL++ (Fioraldi et al. 2020) runs. The shared-seed follow-up of Section 5.11 added 116 deepseek-flash runs and 2 320 cells between 30 October and 1 November 2026, for 2.09 USD, the frozen replication of Section 5.12 added 246 runs and 5 447 cells between 2 and 4 November 2026, for 5.03 USD, and the second frozen study of Section 5.13 added 312 runs between 5 and 13 November 2026, for 6.32 USD, and 6 240 planned cells, of which 6 220 were measured by 27 November (one tomlc99 draft produced none; eval/followup/DEVIATIONS_replication2.md).

### 4.4 Primary outcome and measurement

`auc_branch_reach`: the mean of cumulative branch coverage of the
parse-reachable region at the log-spaced checkpoints 10, 30, 100, 150, 300,
1000, 3000 and 10 000 inputs, for the loop's final generator, drawn on 20
PRNG seeds in a fresh process whose history no loop run shares; the loop's
own refinement draws are unseeded.

The seed generator of a replicate is the earliest iteration whose generator
draws. That is iteration 1 in 188 of the 240 replicates; in 48 it is a later
iteration (2 in 34, 3 in 6, 4 in 6, 5 in 2), because the first attempts were
rejected or gated and the loop had issued only repair prompts, which carry
the generator's own exception text or acceptance rate and no steering
signal; in 4 no iteration drew. Every "seed" quantity in this paper,
including RQ1 and the final-minus-seed delta, therefore uses the first
working draft. The same resolution governs the follow-up studies of Sections
5.11 to 5.13, where it is recorded as a deviation
(eval/followup/DEVIATIONS_replication2.md, deviation 4).

Inputs are drawn in a history-fixed subprocess and cached under a hash of
(generator source, n, seed, draw-protocol version); for the Grammarinator
references the hash also covers the tool and Python versions and the pinned
generation parameters. The Python and Hypothesis versions are pinned in the
artifact rather than hashed, so an input-set id identifies a draw under the
pinned environment. A generator that cannot complete its input set within
the draw protocol's retry limit, its 900-second draw limit (Section 2.1) or the 6 GB draw-memory cap added during the second follow-up study (Section 5.13) is a failed cell and scores
zero; a replicate whose final generator fails on all 20 seeds is "collapsed"
and scores zero in the primary analysis. This scoring rule is an amendment,
not a pre-specified rule. The frozen plan said that gated and rolled-back
iterations count as they happened and are never excluded, but did not say
how to score a generator that cannot draw at all. Phase 1a exposed one such
generator; the rule was then fixed in the analysis code (artifact commit
38349e89, decision log D25) before any held-out target was measured, and it
penalises the arm holding most collapses, which is the proxy arm the frozen
plan predicted would beat no steering. One further rule governs the refinement delta. A
replicate whose seed generator completed no input set but whose final
generator works is excluded from the per-replicate delta test and counted
separately (Table 3's "seed failed" column), because its delta is the whole
final level and says nothing about refinement. Like the scoring rule above,
this is an amendment adopted while the Stage 1 data were analysed and is
recorded in the artifact's decision log. The last working iteration is reported next to the final so that an oracle
condition cannot win by selecting the maximum of its own noisy metric. All
other metrics (region and line coverage, fixed-n and equal-time points,
acceptance, novelty, inputs per second) are exploratory. Two words are used with fixed meanings. "Coverage" of a generator, with no budget named, is this averaged outcome; "coverage at 10 000 inputs" is the curve's last point, used in Section 5.8 to set the generators beside AFL++. "Collapsed" is a replicate whose final generator completes none of its 20 input sets; a final that completes some sets and not others is not collapsed, and its failed cells score zero under the cell rule. The report scripts of the two frozen studies, Sections 5.12 and 5.13, apply the word more broadly, to a final with any erroring cell after their one re-measurement; that label selects the pairs dropped in their secondary rows and changes no score, each erroring cell scoring zero as here.

### 4.5 Ground-truth bugs

json-parser issue 78 (a truncated literal at the end of the buffer) and issue
68 (a \u escape truncated after three hex digits), both one-byte heap
over-reads at pinned pre-fix commits; tomlc99 issue 50 (a NULL dereference in
key-value parsing) and its unfixed recursion stack overflow. Each bug's
hand-written proof of concept must crash the pre-fix build through the same
batch harness (positive control) or the bug is dropped. A campaign feeds a
generator's inputs to the pre-fix build for 30 minutes and records the first
input whose normalised crash signature matches the proof of concept's, or
censoring. A control that times out (machine load) is a failed control,
not an oracle, and the campaign is rerun on a quiet machine. That rule is
an amendment: in a first pass of 173 campaigns run nine at a time the
runner accepted a timed-out control as the bug's oracle signature, and
seven campaigns then recorded a load-induced timeout as a trigger; all
thirteen campaigns whose control had timed out were discarded and rerun
under the corrected rule, and the first pass is kept in the artifact
(Section 5.6, decision log D28). Two facts
about the json-parser pair are stated with the results: both bugs
normalise to the same signature, and the issue-68 pre-fix build also
contains issue 78, so that row measures either over-read. cJSON
(Stage 2) adds CVE-2023-53154, a one-byte over-read after a trailing comma
reachable only through the length-taking API, with v1.7.17 as its bug
build. The analysis plan predicted the two tomlc99 bugs would not be reached by any condition within the budget. One fixed reference was added after the review and is a follow-up, not a pre-specified reference: Grammarinator with a one-step mutation stage, in which about half of the inputs pass unchanged and the rest receive one of a truncation of the last 1 to 8 bytes, the deletion of one structural delimiter, or the replacement of one delimiter by one drawn from the format's delimiter set, drawn with the same seeded generator (an input containing no delimiter is truncated instead). It is run for both Grammarinator variants on JSON and the default variant on TOML, three seeds per bug, under the same 30-minute protocol.

### 4.6 Research questions and analysis

The central question, what a synthesis-time refinement loop should tell a
cheap, blind model, is split into five pre-specified questions. RQ2 is the
confirmatory core; the others are secondary and descriptive.

- RQ1 (authorship against the grammar alone): does the model's first working
  draft (Section 4.4) beat random text and Grammarinator on the identical
  grammar?
  Measured on the primary outcome at the seed.
- RQ2 (the signal; confirmatory): which of the four signals makes refinement
  work? H1 compares the proxy with no steering, H2 compares the coverage
  oracle, with and without function names, with the proxy; the per-replicate
  final-minus-seed delta says whether any arm moves its own seed.
- RQ3 (proxy validity): does the proxy score track measured coverage, across
  generators and within one run's iterations?
- RQ4 (bugs): do the final generators reach known bugs within a fixed
  budget, and do the fixed generators?
- RQ5 (the author): how does the model fail, and what does the loop do
  about it? The mechanism analysis of Section 6 grows out of RQ5.

Section 5 reports the confirmatory question, RQ2, first and then RQ1 and RQ3
to RQ5 in order; Sections 5.8 to 5.10 report cost, the design's sensitivity
and the second model, outside the numbered questions; Sections 5.11 to 5.13
report three follow-up studies added after review, in which every arm of a
replicate shares one first draft and only the feedback differs, the last two
under plans frozen with their code before any run of those studies (artifact
commits 3edb0af and c087c6c9). A fourth follow-up, reported inside Section
5.5, measures an independently designed instrumentation-free signal set
against the primary outcome on the generators already measured for RQ3, under
a plan likewise frozen and committed before anything was computed (artifact
commit 8a1a7a16). It adds no runs and spends nothing on the model.

The unit of analysis is the loop replicate; draw seeds are averaged within a
replicate first. Per target: H1 (C2 vs A5) and H2 (C3s vs C2, C3n vs C2) as
differences of replicate means with a two-sample permutation test (20 000
shuffles) and Vargha-Delaney A12 with a 5 000-resample percentile bootstrap
interval, Holm-corrected
(Holm 1979) within target over the confirmatory family. The same bootstrap is
also reported on the mean difference, which is descriptive rather than part of
the frozen plan; Holm applies to the permutation p-values, not to either
interval. The
per-replicate delta (final minus seed) with an exact sign-flip test. Bands,
fixed in the frozen plan: A12 at or beyond 0.64 (or 0.36) with an interval
excluding 0.5 is a practical difference; 0.56 to 0.64 small; otherwise
negligible. Targets are replications: no replicate or draw seed is pooled across
targets, and the only cross-target statistic is the mean of the per-target
effects, which the frozen plan specified and which Tables 15 and 16 call
"pooled". Outside the confirmatory family, the per-replicate delta is
pre-specified but not family-corrected; everything else is exploratory: RQ1, RQ3, RQ4,
RQ5 and its mechanism analysis, C2', the second model and the follow-up
studies of Sections 5.11 to 5.13.

**Deviations from the pre-specified design.** Every H2 cell was run after phases 1a and 1b as run, the plan having specified a single interleaved phase 1b containing these cells, rather than interleaved with
them: C3s on tomlc99 in its own batch on 13 September, then C3s on
json-parser and parson, then C3n on all three later the same day (the last
two batches interleaved their targets internally). Provider drift is therefore
not orthogonal to the H2 contrasts on any target. Within phases 1a and 1b,
C2 and A5 alternated replicate by replicate, but the two phase-1b targets
ran as consecutive blocks rather than interleaved with each other as the
plan specified. The served model identifier was constant across every batch.
C2' was added after the mechanism analysis and is outside the confirmatory
family; the scoring of failed cells and collapsed replicates (Section 4.4)
was fixed after phase 1a and before any held-out target ran, as was the
exclusion of a replicate whose seed generator completed no input set but
whose final generator works. One pre-specified guarantee does not hold as
worded: the plan described the 20 draw seeds as seeds the loop never used
internally, and the loop's acceptance gate does draw under seeds 0, 1 and
2. The guarantee the measurement rests on is the one Section 4.4 states.
The gate draws 30 examples per seed where the measurement draws 10 000, and a
seeded draw is reproducible only within an identical process history
(decision log D13), so no gate draw and measurement draw are the same
input set. The first Stage 2 target, cJSON, was run in full (four arms, ten
replicates) after the Stage 1 analysis, as the plan's Stage 2 allows, and
is reported in every table beside the Stage 1 targets. The second model
(gpt-5-mini, arms C2, A5 and C3s, ten replicates each) was run on tomlc99
as planned and, beyond the plan, on parson, because parson is the target
on which the oracle effect appeared under the first model; both are
exploratory and are reported in Section 5.10, outside the confirmatory
family. Those runs also depart from the frozen plan's loop settings in one
respect: the gpt-5 family rejects the plan's temperature of 0.7, so the
client sent no temperature field and the runs used the model's default
(Table 1). The AFL++ reference row (Section 5.8), cJSON's fixed references
(RQ1), its RQ3 cells and its bug campaigns (RQ4) were measured after the confirmatory results were known and are included
here; the second Stage 2
target (libexpat) was not run. Two rules were applied while these were measured and are recorded in the artifact's decision log. A replicate
whose every iteration was rejected before it produced a parseable
strategy, so that no strategy file exists at all (tomlc99, second-model
coverage arm, replicate 10), is scored as collapsed for both its seed and
its final; the merge step had applied the collapse rule only to runs with
a strategy file. And three cJSON campaigns whose positive control failed
were rerun under the rule introduced for the Stage 1 campaigns (Section
5.6); two passed their control on rerun, and the third failed it in every
scheduler attempt and passed it in every direct call, so that campaign was
run directly with the same command (decision log D30). Sixteen of the twenty AFL++ runs
failed to start when a network outage interrupted the container image
download; they were rerun the same day and the four runs that had started
are kept. The pre-specified Stage 1 budget was 4.00 USD; 3.80 USD was
spent on the 140 Stage 1 and C2' runs, 0.84 USD on the 40 cJSON runs and
3.48 USD on the 60 second-model runs (8.12 USD in total), plus the spend of
attempts discarded after infrastructure failures, which is not recoverable from
the records because partial run directories are deleted under the
pre-specified rule; at least 24 of them had completed a paid iteration,
and the decision log costs the two cases it identified at about 0.03 USD
(Section 8).

### 4.7 Use of large language models

Large language models were used in two distinct roles. As the object of
study, the generators evaluated in this paper were written by the two
served models named in Sections 4.3 and 5.10, under the prompts released
in the artifact; that use is the experiment. As an
assistant during the research, an AI coding assistant (Claude, Anthropic)
was used for writing and refactoring the evaluation and analysis code, for
running and monitoring the experiment batches, for drafting text that the
authors then revised, and for checking numbers against the generated
reports. The experimental design, the analysis plan, the interpretation
of the results and the final text are the authors' own; the authors checked
every number in the paper against the committed run and cell data or
regenerated it from the released scripts; where a number was computed in an
interactive session rather than by a released script, the paper says so; no
AI tool is an author of this work. The reporting follows the community guidelines
for empirical studies involving language models (Baltes et al. 2026):
model versions and settings per call, prompts and interaction logs in the
artifact, an open-tool baseline on the identical grammar, and the
limitations of Section 8.

## 7. Threats to validity

**Construct.** Coverage of the parse-reachable region stands in for bug-finding power; Section 5.6 checks the link directly on five ground-truth bugs, but only five. That comparison is not neutral. The seed prompt asks for near-valid malformed inputs, which is the capability the two json-parser bugs and the cJSON bug need; the realities block asks for depth near the parser's limit on parson, cJSON and tomlc99, though not on json-parser, where it says there is no nesting cap; and the model was given no grammar-only baseline to beat. For tomlc99 the adaptation note cuts both ways: it names the depth at which the recursion overflow occurs and then names a shallower band to aim at instead, so the model was told where that bug lives and steered away from it. Section 5.6 runs the comparison. With a one-step mutation stage, Grammarinator reached every bug any LLM arm reached, on every seed, and in fewer inputs than every arm on the two json-parser bugs (medians 2 and 86 against the arms' 513 to 5 286); on cJSON its depth-matched variant was fastest at 261 inputs while its defaults variant's 2 973 sat above the coverage arm's 2 596; on tomlc99 issue 50 two arms reached the bug in fewer inputs than the mutator (6 361 and 3 693 against 10 969); and the unfixed recursion overflow was reached by nothing, mutator included. The mutation stage was designed after the review. The bug campaigns therefore say nothing in the generators' favour beyond what the prompt asked for. "Crash" includes UBSan-detected undefined behaviour by policy, and the development target's default build aborts on any object input with at least one member for that reason (a standards violation at json.c:437), which is why it is reported separately and why its bug builds disable that single check. That bug is also circular with respect to the prompt: the json-parser seed prompt tells the model to "bias toward OBJECTS WITH MEMBERS", which is exactly the triggering class, and every one of the 208 json-parser iterations that ran produced a crash, so the crash the loop reports there was secured by the prompt rather than found by the steering.

**Internal.** The loop's sanitizer build and the measurement's coverage build
are different binaries of the same source; a generator is measured on the
latter only. The served model differed from the requested alias on every call and was constant within each model family across all batches; the two pilots that informed the design
recorded only the alias. Infrastructure failures, never the loop, failed 498 run attempts in eleven of the seventeen batches, 113 in the main study's batches and 385 in the follow-ups, across 350 distinct runs. Almost all were name-resolution failures on the machine's phone-hotspot resolver; the rest were an unauthenticated API key the loop picked up during the cJSON batch, an exhausted provider balance during the shared-seed batches, a missing shared-draft file in the second study's arms batch, and isolated provider 503s and read timeouts (decision log D25, D28, D30; eval/followup/DEVIATIONS_replication2.md). Every affected run was discarded and rerun from the start under the pre-specified rule, every attempt is a row in the batch manifests, every one of the 350 later completed, and no failure touched a completed run; at least 24 attempts had completed one or more paid iterations before failing, and because partial run directories are deleted rather than reconstructed their spend is not recoverable from the records, the decision log costing the two cases it identified at about 0.03 USD.

Two implementation defects were found after the study was frozen and are left in place. The coverage+names arm's instruction was unsatisfiable as implemented: the least-covered-function list is built over the whole target source with no reachability filter and tie-broken toward the function with the most regions, so all 104 issued "cover function F" instructions named, on each held-out parser, one function that no input of any recorded run entered, and that arm's null is evidence about this instruction rather than about coverage-plus-names signals in general (Section 3.4). And the repair prompt sent when acceptance falls below the gate asks for "mostly VALID JSON" whatever the format, which reached the TOML target in 14 of the study's 26 low-acceptance repairs, across eight runs, three of them in the second model's replicates; the prompt text is not written to the artifact, so only the code path and its count are recoverable. The treatment is a policy, not a signal alone (Section 3.5): the proxy arm's edit vocabulary is richer than the oracle arms' and in the other direction the oracle arms' prompt replaces the outcome summary instead of adding to it (Section 3.1), so those arms gained coverage and lost acceptance, novelty and deviation counts in the same step, and a null between them is consistent with either effect, with both, and with neither; the first drafts of the four arms are independent draws rather than one seed branched four ways, so the between-arm contrasts carry the seed's variance as well as the policy's. Section 5.11 holds both fixed and finds no benefit of the information either. It is exploratory, ran on a later backend of the same served model, and gives every arm one plain edit instruction, so it says what the information does under that instruction, not under the proxy's richer vocabulary. Section 5.12 replicates it under a frozen plan on the same later backend; its confirmatory result rests on three finals that had failed the acceptance gate and were kept by an implementation error, and its bridge arm shows that backend writing weaker generators than the September one. Section 5.13 repeats two directions with the error fixed. Its draft rule was computed from the earliest drawing iteration, not iteration 1 as written (eight of 60 pairs start from a failed draft); its seven deviations changed no measured value; and its fixed collapse rule zeroes two finals in which only 4 and 6 of 20 seeds timed out, which decides the names contrast's sign on tomlc99.

The repair-path comparison of Section 6 is confounded by design. The
in-place prompt shows the model its failed code and also restricts it to
exactly one change; re-seeding removes both and presents the grammar
again. The data cannot say whether seeing its own code, the one-change
rule or their combination drives the resubmission, which is why Section 6
reports each path as a whole.

A defect in the loop's logging, found while checking the oracle runs, drops
the recorded coverage and proxy values from an iteration's stats file when
that iteration saw a crash; on the development target that is every
iteration. The loop's behaviour was unaffected, because it steers on the
live value and the surviving score field equals it, the run summary
survives, and the RQ3 analysis recomputes the proxy score from it. The
defect is left in place because the design is frozen and is listed for the
follow-up.

A second defect in the same family: when an iteration was gated, the loop carried the previous completed iteration's run summary forward unchanged, so the next refinement prompt showed the model that summary beside the gated iteration's code. Twenty-six prompts in seventeen measured runs carry such a figure, three of them in two of the 240 confirmatory replicates (cJSON C3s replicate 3 and tomlc99 C3s replicate 4, both coverage-oracle runs). Those prompts also carried the repair instruction the gate had chosen, so the stale figure was not what the edit was aimed at, but the affected prompts were not the prompts the design specifies. Like the logging defect, it is left in place because the design is frozen and is listed for the follow-up.

Machine load is the remaining internal threat. Draw times were measured
under varying load; they matter little, because nearly every generator produces and runs its 10 000 inputs in
under five minutes, so the equal-time views
coincide with the equal-n view. The batch-drift check (seed levels of the day-1 batches against phases 1a and 1b, same seed prompt) shows no shift on the three targets measured in Stage 1: A12 0.43 to 0.61, p > 0.15 (computed in an interactive session, decision log D28). The cJSON batch and the two gpt-5-mini batches were run later and were not drift-checked against an earlier batch under the same prompt. One cJSON final generator (C3n replicate
2) draws its 10 000 inputs in 729 to 891 s against the protocol's 900 s
draw limit; 6 of its 20 cells timed out and score 0 under the cell rule of Section 4.4, which is
why that replicate's mean is 48.0 in Table 3 and why the C3n row on cJSON
carries the widest interval. The bug campaigns are time-budgeted and ran
nine at a time on an eleven-core machine under heavy load; the load was
shared by every arm, so it compresses every campaign's input count alike,
but inputs-to-trigger is the more reliable of the two trigger measures and
is the one reported first.

**External.** Four small C parsers of two text formats (three of them JSON);
two model families, both cheap (deepseek-flash, and gpt-5-mini
on two targets); one grammar source; five iterations under a cap of 500 harness executions each. The nulls are "no detectable effect at this budget", and the design's sensitivity is stated next to each (with ten replicates per arm, the pre-specified test reaches 80% power at a true A12 of about 0.83 among usable generators, about 0.9 under the Holm correction the confirmatory family uses, and at a far larger shift once collapsed replicates are included as analysed; Section 5.9). The Grammarinator depth-matched variant was
calibrated on the development target's pilot; TOML's depth alternatives are
not a single rule, so no depth-matched TOML variant was built and on tomlc99
the Grammarinator row is the defaults only.
The finding that the first working draft carries most of the result may be a
property of these targets. Their grammars are small, and a reader may
suspect a ceiling. The AFL++ row argues against a ceiling in the measured
region. At a matched budget of 10 000 inputs the no-steering arm, the arm a
signal would have to improve on, reaches 76 to 82% of it against the
fuzzer's 81 to 90%, so branches remained for a signal to find on every
target: 2.8 points on parson, 4.7 on json-parser, 9.1 on tomlc99 and 1.0 on
cJSON, where that last margin is too small for the arm's null to bear on the
question (Section 5.8). It does
not show that the result holds for parsers with large or context-sensitive
grammars, such as a C front end, an SQL engine or a PDF reader, where a
first draft may cover far less and a signal may have more to do.

The proxy also assumes something those formats do not supply cheaply. Every input of the measured run is replayed inside the loop through a strict reference parser for the format, Python's json here and tomllib for TOML, and the disagreement count with up to three examples enters the proxy summary (Section 3.1); the six single-feature probes and the adaptation note are hand-written per format and per target. For a C front end, an SQL engine or a PDF reader none of that is a stdlib import, and the probes and the note scale with the grammar. The disagreement channel is shown to the model but is not a term in the proxy score, so a target without it would lose a channel rather than a decision rule; the proxy such a target would get is nonetheless not the proxy measured here.

That is
the most important limit on generalisation, and the natural next study.

**Statistical.** Ten replicates per cell was fixed in the frozen plan; the
intervals are wide and are reported everywhere the point estimate is. The
external-signal measurement in Section 5.5 carries limits of its own. The
three signals were re-implemented from the prose of a preprint by us and not
by their author, so an error of interpretation would look like a weak signal;
each cell draws 1 000 inputs rather than the primary outcome's 10 000, which
is the budget at which its own validity question is posed and not the budget
the arms were compared at; and the one result that breaks the pattern falls
on tomlc99, the target the plan designated secondary. It is a validity test
of the signals as specifications on our generators, not a replication of
another study. The rule that scores a non-drawing generator and a collapsed replicate at zero is an amendment, not a pre-specified rule (Section 4.4), and it is most of what the between-arm tests measure: as analysed they are tests of the collapse counts first and of the usable generators' levels second (Section 5.9). The mechanism analysis (Section 6) is exploratory and post hoc; its repair paths were assigned by the loop's rules, not at random, and C2' is its only prospective test, run on two targets. The refinement bound of Section 5.9 is conditional on a first working draft that drew.
