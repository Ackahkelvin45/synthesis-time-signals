# Draft: Abstract, Section 1 (Introduction), Section 2 (Background), Section 8 (Related work), Section 9 (Conclusion). Third draft, 2026-09-15, revised to the blueprint. No em-dashes.

## Title

What should a refinement loop tell the model? Four steering policies for
LLM-written grammar fuzzers, measured on four C parsers, three held out

## Abstract (261 words)

A language model can write a grammar-based input generator, and a loop can ask for changes. What should the loop tell it? We compare four steering policies in one loop on four C parsers, three held out, in two formats: no steering, a structural proxy needing no instrumentation, and measured coverage, with and without least-covered function names. A frozen plan fixed one primary outcome and ten replicates per cell; a second model ran on two parsers. The first working draft is most of the result: four refinement rounds rarely move it over two coverage points, and among held-out drafts that drew, the data exclude a gain above about four. The instrumentation-free signal carries less of the coverage it stands in for than its use assumes, ordering different generators roughly as coverage does on two targets but not variants of one generator; pooled, three independently designed signals do no better, bar one on one target no arm was given. No comparison in the pre-specified family survives correction; measured coverage helped on one parser uncorrected, and the second model reversed it. In one of two frozen replications the proxy's summary left the final below no feedback. What the draft adds over the grammar is narrow: Grammarinator with a one-step truncation mutator reached every ground-truth bug ours did (exploratory). Recovery from a broken draft followed the repair path, not the signal (exploratory, not randomised): 2 in 25 repaired in place, 12 in 14 re-seeded. At three cents a run, the evidence points to the draft, the prompt and the repair policy before any signal.

**Keywords.** fuzzing; grammar-based test generation; large language models; property-based testing; pre-specified analysis.

## 1. Introduction

Random inputs find bugs in real programs (Miller et al. 1990; Manès et al.
2021), but parsers of structured text are hard to fuzz with random bytes.
Almost every random input fails the first validation check, so the deeper
parsing logic, where the interesting bugs live, is rarely executed
(Zalewski 2014; Böhme et al. 2016; Padhye et al. 2019b). Grammar-based generation is the standard answer: a generator
that expands the format's grammar produces inputs that are in the language,
or close to it, and reaches code that mutation of raw bytes does not
(Hodován et al. 2018; Padhye et al. 2019b). On the four parsers in this
paper, random text covers on average 17 to 36% of the parser's reachable
branches across budgets of 10 to 10 000 inputs, and a grammar-based
generator 50 to 66% (Section 5.4; the figures for the generator are this
study's twenty first drafts per target, a draft that never drew scoring
zero, and Grammarinator on the same grammars reaches
61 to 65% with its default settings and 64 to 65% depth-matched). The cost of that gain is
authorship. A good generator encodes the format's structure and the
parser's quirks, and writing and maintaining one is work that many projects
never do.

Language models have made that authorship cheap. Recent systems have a model write the generator and then improve it over
several rounds: ELFuzz starts from a seed fuzzer that emits random text and
evolves whole generator programs under a coverage fitness (Chen et al.
2025), G2Fuzz has the model write and rewrite Python generators for binary
formats, starting from the format's name (Zhang et al. 2025), and Gentoo
gives a coding agent the library source and terminal access, adds
predicate-level coverage reports in two of its three configurations, and
lets it refine a Java generator under a one-hour cap (Vikram and Padhye 2026). Gentoo's central finding is
about fuzz time: once a strong agent has encoded the target's structure
into the generator, coverage-guided mutation adds almost nothing on top.

Every one of these loops is driven by a signal. The model proposes a
generator, the loop runs it, summarises the run, and asks for a change, and
what the summary contains is the loop's design. The signal in prior work is
coverage in some form: a coverage-set fitness, a stalled AFL++ run, a
list of unreached predicates; the same pattern, a model re-invoked when
coverage stalls, predates generator synthesis in LLM-assisted unit-test
generation (Lemieux et al. 2023). That choice carries an assumption that has
rarely been tested: that a synthesis-time loop needs a coverage-derived
signal, and that the refinement it drives is what separates the final
generator from the first draft. Every ablation of ELFuzz keeps coverage-based selection, and G2Fuzz
re-invokes its model only when coverage stalls.

Two comparisons of the signal itself exist that we know
of in generator synthesis. One is in Gentoo, whose baseline configuration refines from raw fuzzing
statistics and its own generated inputs while two others add
predicate-level coverage reports; final branch coverage was broadly
comparable across the three, with five repetitions and a strong agent that
reads the library's source (Vikram and Padhye 2026). Its two feedback
configurations did improve on their own first iteration, by 18 and 57% on
average (medians 12 and 11%), relative improvements far larger than
refinement produced here, where four rounds rarely moved the first draft by more
than about two coverage points on a base of 50 to 66; a stronger agent, access to the source and weaker first drafts
are possible reasons (Section 9). The other is Ibrahim (2026), who drops
the coverage signal altogether and steers refinement of a JSON generator
from the acceptance rate, a count of distinct structural shapes in the
generator's own outputs and a count of the parser's distinct rejection
messages; the comparison reported there is a descriptive ablation over
subsets of that signal, at four usable runs per condition and with no test
reported, and without a coverage-instrumented build the question of whether
the signal approximates the coverage it replaces cannot be put. The question here is whether the choice of signal matters as little for a
cheap model that never sees
the parser's source and is steered only by what a practitioner can observe,
with measured coverage as an oracle for comparison. We also ask whether the
answer survives replication with a pre-specified outcome and a correction.

The assumption matters in a regime many projects are plausibly in. They have
a grammar and a parser binary, not a coverage-instrumented build and a ten-dollar
agent. The generator is a short program written by a cheap model that never
sees the parser's source, its error messages or its coverage. The loop has
to steer it with whatever it can observe: whether the generator runs,
which of its inputs the parser accepts, and the generator's own outputs.
In that regime the question is what the loop should tell the model, and
whether telling it anything changes the generator it hands back.

We answer that question with a replicated comparison under an analysis plan frozen before
the first replicate run. The
loop is fixed: grammar in, Hypothesis strategy out, five iterations in which a first
draft is followed by four rounds of one change each, the same validity
guards in every arm. Only the steering policy varies: the signal, and the edit instruction and selection rule built on it. The model is told one of four things. Nothing beyond whether its
generator runs and produces accepted inputs (A5 no steering; the validity
feedback every arm shares). A structural
proxy computed from the generator's own outputs and the parser's exit
codes, designed for this setting (C2 proxy). Measured branch and region coverage of the parser's reachable region (C3s
coverage). Or those numbers with the
names of the five least-covered functions (C3n coverage+names). The proxy is the signal under test; the coverage arms are the oracle it
was designed to approximate, not a guaranteed ceiling.
Ten independent replicates per arm on three held-out C parsers and one development parser give the design enough power to detect a large between-arm effect and to bound the paired refinement delta tightly; as analysed, with collapsed replicates entering at zero, the between-arm tests are less sensitive still, so every between-arm null reads "no large effect" (Section 5.9). The answer has five parts. The grammar-seeded first working draft
carries most of the result: under every signal, four refinement rounds rarely change it by more than
two coverage points, and on the held-out parsers, among first drafts that drew, the data bound the gain at about four. What that draft adds over the grammar alone is narrower than it first appears: a baseline added after the first review, a grammar expansion given a one-step truncation mutator, reached every ground-truth bug that any of our arms reached, so in the campaigns their one advantage was the truncated values the prompt asked for rather than anything a round of refinement produced (exploratory, Section 5.6). Between policies the design can detect only large effects, and none survives correction. The instrumentation-free signal is itself weakly validated: pooled over arms it orders different generators roughly as coverage does on two of the four targets, and within a replicate, the granularity the loop actually uses, barely at all (Section 5.5). And an exploratory analysis finds that 9 of the 10 unusable generators were
broken in their first draft and entered the loop's in-place repair path,
whichever signal they received: recovery followed the repair path, not the
signal, and re-seeding from the grammar recovered where repairing in place
rarely did. The paths were not randomised, so this is an association.

When only the feedback varied, a first replication under a frozen plan confirmed none of three directions (Section 5.12), and a second, with an implementation error of the first fixed, confirmed one: the proxy summary did worse than no feedback (Section 5.13).

### 1.1 A motivating example

Consider replicate 6 of the proxy arm on parson, a held-out JSON parser. The model's first draft was a 173-line Hypothesis strategy that
built deeply nested arrays by wrapping an inner value in brackets a chosen
number of times. The inner value was a strategy object, not a string, so
the first draw raised a TypeError: a string cannot be concatenated with a
strategy. The loop's acceptance gate caught it. Each iteration gives the model up to
two calls: the iteration's own prompt and, if the generator it returns
fails a guard, one repair prompt. Here the repair prompt showed the model
its own module in full with one instruction: make exactly one
change to fix this TypeError, change nothing else.

Over the next two prompts the model changed only an unrelated lambda,
which it ended up re-wrapping over three lines; the iteration-2 module was
99.9% identical to the failed one by character and raised the same error.
The repair prompt within iteration 2 was the same again. This time the
model rewrote the right function but left the strategy object where a
string was needed, and the error persisted. In iterations 3, 4 and 5 the
model returned the module it was shown byte for byte, six replies in a
row. After five iterations the loop handed back a generator that could not
draw a single input, and the replicate scored zero on the primary outcome under the scoring rule of Section 4.4,
an amendment fixed before any held-out target was measured, a
zero that counts in its arm's mean. In the proxy-arm
replicate on tomlc99 whose final generator could draw nothing (a collapse,
Section 4.4) the model resubmitted an identical
385-line module in each of four iterations, eight replies in a row. Ten of the 160 runs in the four
pre-specified arms ended with an unusable generator.

Nothing in this trace depends on the steering signal. The proxy never got to
act, because a gated generator produces no run to summarise. What decided
the outcome was the repair path: the model was shown its own failed code
and asked to change one thing, and it kept resubmitting what it had
written. The in-place prompt always combines the two, so this design
cannot say whether seeing its own code or the one-change rule drives the
resubmission. The study's mechanism analysis finds the same resubmission
in 8 of the 10 collapsed replicates (a ninth never recovered either, after
three in-place repairs and then a fallback to its last working generator), measures how often each repair path
recovers, and tests one alternative prospectively, re-seeding from the
grammar (Section 6).

### 1.2 Contributions

We investigate whether a synthesis-time refinement loop for LLM-authored generators needs a steering signal, and what a loop for a cheap, blind model can be told. The design gives a fixed loop four steering policies, varies the steering policy alone, and measures the final generator on fresh draws the loop never saw, ten replicates per cell, on three held-out C parsers and one development parser of two text formats, against random text, Grammarinator on the identical grammar and an hour of AFL++, with a second author model on two of the parsers. What is new is the combination: cheap models with no access to the parser's source, an instrumentation-free structural policy, of the kind recently proposed for targets that cannot be instrumented, set beside the coverage oracle needed to test whether such a policy carries the coverage it stands in for, a replicated comparison under a frozen analysis plan, and a diagnosis of the loop's repair and event-priority behaviour. The policies differ in their edit vocabulary as well as their signal, and each arm draws its own first draft; Sections 5.11 to 5.13 hold both fixed. Ten replicates rather than five strengthen the evidence; they are not themselves a contribution. Our evaluation yields seven results:

1. Four refinement rounds rarely change the first draft by more than two coverage points in either direction, so the grammar-seeded first working draft is most of the generator the loop delivers. Whether that first draft beats Grammarinator on the identical grammar depends on the target: a tie on json-parser, ahead on parson, clearly ahead on cJSON, and clearly behind on tomlc99 (Sections 5.3 and 5.4). In bug campaigns, the generators reached known bugs, including a CVE, that grammar-only Grammarinator missed in up to ten million inputs; Grammarinator with a fixed one-step truncation and delimiter mutator reached every one of them on every seed, and sooner on json-parser, so the advantage came from the prompt's request for truncated inputs, not from the model (Section 5.6). Concurrent and independent work on a JSON parser reports the same mechanism on an acceptance-rate outcome: its repository records a control arm whose prompts carry no feedback and which is indistinguishable from the refined arm (Section 9).

2. What the draft adds over the grammar alone is narrow, and it belongs to
the prompt rather than to the loop. A baseline added after the first review,
Grammarinator with a one-step truncation mutator, found every ground-truth
bug that any LLM arm found. On the two bugs where the arms differed it
reached them in a median of 2 to 2 973 inputs against the arms' hundreds to
tens of thousands, while on tomlc99's NULL dereference the proxy and
no-steering arms were the faster pair by median (6 361 and 3 693 inputs
against the mutator's 10 969). In the bug campaigns, then, the generators' one advantage
over a grammar-only baseline was the truncated values the seed prompt asked
for, though on coverage they were ahead of Grammarinator on two of the four
targets (result 1), so an
evaluation that sets an LLM-written generator against a grammar-only
baseline should include the cheapest mutation stage that its own prompt
implies. This baseline was not pre-specified and the comparison is
exploratory (Sections 4.5 and 5.6).

3. The instrumentation-free signal this loop was given carries less of what it stands in for than its use assumes (RQ3 of the frozen plan). Pooled across arms, Spearman rho between the proxy score and measured coverage is +0.08 on json-parser, +0.37 on parson, +0.41 on tomlc99 and +0.23 on cJSON, and under a bootstrap that resamples replicates the interval excludes zero on parson and tomlc99 only. Within one replicate, the granularity the loop actually uses when it picks a best iteration and decides a rollback, the median rho is +0.10, +0.00, +0.35 and +0.10, and between 47 and 64% of replicates are positive. The frozen weights are not the cause: over 14 weight settings, including each component alone, the within-run relation stays weak under all but cap mass alone, which is +0.70 on tomlc99, −0.21 on parson and undefined on the other two. Under the coverage arms the loop also recorded coverage on the very inputs the proxy was computed from, a second pairing with no measurement noise, and on that pairing rho is higher on every target (+0.35, +0.53, +0.51 and +0.30). The proxy therefore orders different generators roughly as coverage does on two of the four targets, and does not reliably order variants of one generator, which is the job the loop gives it (Section 5.5). After the review we put the same question to three signals designed independently of ours, those of Ibrahim (2026), computed on the same 779 generators under a plan frozen before they were computed: pooled, they do no better on the three JSON parsers and worse on parson, and only four of fifteen signal-target pairs have intervals excluding zero, although within a replicate his best signal matches or exceeds our proxy on all four targets. One of the four, the count of distinct rejection messages on tomlc99, the target the plan designated secondary, carries more of the coverage than any instrumentation-free signal this study steered on, and no arm here was given it (Section 5.5).

4. No comparison in the pre-specified family survives correction. Measured coverage was the only signal with a detectable advantage before correction, on one held-out parser, parson (A12 0.76 against the proxy, p 0.044 uncorrected, 0.13 after Holm; Vargha-Delaney A12, the probability that a random replicate of one arm scores above a random replicate of the other, where 0.5 is no effect, Section 2.3); on a second, cJSON, it sat in the pre-specified practical band against the proxy by A12 (0.78) but not by the pre-specified test (p 0.49), and not above no steering. Under the first model the proxy never detectably beat no steering, and on cJSON it sat detectably below it before correction (A12 0.25, p 0.046, 0.14 after Holm). On parson, naming the functions to cover did worse than giving the number (A12 0.09, exploratory), suggesting that a cheap model can act on "do better" with a number attached but not on the name of a function it has never seen, although the function named was one the harness never entered (Section 3.4), so the instruction may have been unsatisfiable rather than merely unusable (Section 5.2; two later frozen plans did not confirm this direction, Sections 5.12 and 5.13). Under the second model the ranking on parson reversed: the proxy beat no steering and measured coverage did not beat the proxy, while tomlc99 stayed null. One reversal on one parser is a hypothesis, not a law: it suggests that which signal helps may depend on the author, and it is labelled exploratory (Section 5.10).

5. In an exploratory analysis (Section 6), 9 of the 10 unusable generators were broken in the first draft, before any signal had acted, never recovered, and entered the loop's in-place repair path; the tenth, on json-parser, passed every guard after four crash-first edits and failed only at measurement. Repaired in place, the model recovered 2 times in 25; re-seeded from the grammar it recovered 12 in 14, and the pattern holds, more weakly, under the oracle arms (7 of 25 against 11 of 15). The two paths were not randomised, so this is an association between path and recovery, not a measured effect of the path. A follow-up re-seeding loop, specified after the mechanism analysis and outside the confirmatory family, produced no unusable generator in 20 runs on two targets (0 of 20 against 3 of 20, not significant).

6. On the development target, json-parser, a crash-first event rule silently turned every steered arm into the same loop, a confound found by tabulating the loop's instructions across all ten replicates of each arm (Section 5.1).

7. After the review, one working first draft per replicate was branched into arms sharing one edit instruction and one selection rule, so that only the feedback differed. In an exploratory run no kind of feedback detectably beat none, and richer feedback did worse (Section 5.11). A replication under a plan frozen before any run confirmed none of these directions; three finals that had failed the acceptance gate, kept by an implementation error, reversed them (Section 5.12). A second frozen study with the error fixed confirmed that the proxy summary lowers the final below no feedback, by under one point, and did not confirm that names lower it below numbers (Section 5.13).

A failure taxonomy of the author's errors, the design's measured sensitivity, ground-truth bug campaigns, and an artifact with every run, prompt, input-set hash and script complete the study.

Three limits are argued later. No steered loop found a known bug more often than the no-steering arm (Section 5.6). The proxy arm's nulls are evidence about this proxy, whose validity result 3 reports, and not about instrumentation-free steering in general; what carries past this proxy is the coverage arms' empirical ceiling, since on three targets the oracle itself did not detectably help, leaving little for an approximation to capture there, though Section 5.10 shows steering value is not monotone in signal fidelity. And every null is a null at this budget and with these two cheap models; Section 5.9 states what effect the design could detect.

## 2. Background

### 2.1 Grammar-based generators and property-based strategies

A grammar-based generator produces inputs by expanding a grammar's
productions, so every output is in the language by construction; inputs just outside
it, such as a value cut off at the end of the buffer, need a separate
mutation step.
Grammarinator is a widely used tool for ANTLR grammars: it compiles a .g4
file into a generator class and samples derivations under a depth limit and
alternative weights (Hodován et al. 2018). It is the grammar-based baseline in LLM-generator work such as ELFuzz
(Chen et al. 2025), and the one we use. Grammar-aware greybox fuzzers go further and mutate derivation
trees under coverage guidance, as Superion (Wang et al. 2019) and Nautilus
(Aschermann et al. 2019) do; Gramatron (Srivastava and Payer 2021) keeps
the coverage guidance but mutates walks of a grammar automaton instead of
parse trees;
ISLa adds semantic constraints to a grammar (Steinhöfel and Zeller 2022).
All of these consume a grammar the author already has, which is also this
paper's starting point; GLADE instead infers a grammar from examples
(Bastani et al. 2017). Property-based testing libraries reach the same goal from the
other direction. In QuickCheck's lineage (Claessen and Hughes 2000) the
developer writes a generator as a small program that describes how to draw
values, and the library draws from it under a seed. In Hypothesis (MacIver
et al. 2019) that program is a strategy, composed from primitives such as
text, integers, lists and bounded recursion, and drawn by a runtime that
also handles shrinking and health checks. Coverage-guided property-based
testing (Lampropoulos et al. 2019; Padhye, Lemieux and Sen 2019a) and
parametric fuzzing (Padhye et al. 2019b; Hough and Bell 2024) steer the
draws of such a generator with coverage at fuzz time; this paper keeps the
generator's draws random and asks what steers its authorship.

The generators in this paper are Hypothesis strategies written by a
language model. Two properties of that setting recur in the results. A
strategy is an object that draws values, not a value, and confusing the two
is one of the first model's two most frequent errors (24 of 121 guard events,
Table 9): the example of Section 1.1
concatenated a strategy to a string. And a strategy that raises on some
draws still runs on others, so "usable" is a matter of degree, which the
measurement's draw protocol handles by drawing inputs in batches of 100, replacing any batch that
raises with a fresh one and counting the failures. Every scored input set
is therefore complete, and a generator that cannot complete one within
three times the batches it needs, or within the protocol's 900-second draw
limit, scores zero for that cell (Section 4.4). For this study, then, a generator is a short program, judged on two
things: whether it draws, and what the parser makes of what it draws.

### 2.2 Refinement loops and their signals

An LLM-authored generator is rarely used as written. The systems of Section
1 wrap authorship in a loop: the model proposes a generator, the loop runs
it against the target, summarises the run, and asks the model for a change.
Almost everything the model learns about the target after its first draft arrives
through that summary, so the summary's contents are the loop's steering
signal and the main design decision. ELFuzz selects surviving generator
variants by the sets of code their inputs cover rather than by a single
coverage value, and reports edge coverage as its evaluation metric
(Chen et al. 2025). G2Fuzz re-invokes the model when the coverage-guided
fuzzer stalls (Zhang et al. 2025). Gentoo shows the agent which
predicates its inputs fail to satisfy, in two of its three configurations
(Vikram and Padhye 2026). Once4All synthesises SMT-solver generators once, without a refinement
loop (Sun et al. 2026), and FuzzAgent distributes a synthesise-and-evolve
loop driven by coverage and crashes over several agents (Lyu et al. 2026).
Each of these refinement loops takes coverage in some form as its signal,
and each requires a coverage-instrumented build of the target. The exception is Ibrahim
(2026), who refines a Hypothesis strategy for a JSON parser from three
signals a black-box harness computes for itself, the acceptance rate, a
count of distinct structural shapes and a count of distinct parser
rejection messages, and argues that these suffice to steer refinement
where no coverage-instrumented build can be had. That is the premise our proxy arm
implements, and Section 5.5 tests it against a coverage oracle.

A loop has two other parts that decide what the model is told. When the
proposed generator does not run, the loop must repair it, and the repair
prompt is also a signal: it can show the model its own failed code, or discard it and start again
from the grammar with only the failure text. And when a change makes the generator worse, the loop
must decide whether to keep or discard it, which needs a score. In prior work the summary is coverage and the keep-or-discard rule is
built from it, as a score or as a comparison of covered-code sets;
repair, where it is described, feeds back the error text (Zhang et al.
2025). Our approach keeps the guards and the repair paths identical
across the four arms and varies what the summary contains, from nothing, through a proxy that needs no instrumentation, to measured coverage, and with it the edit instruction, the score used for rollback, and the generator a rejected build falls back to. Each arm is therefore a steering policy, a signal together with what the loop does with it, and the comparison is between policies; Section 3.5 says what that leaves open.

### 2.3 Measuring a generator, and why the replicate is the unit

A generator's quality is the code it reaches. We measure branch coverage
of the parser's parse-reachable region, the functions reachable from the
harness entry point in the static call graph, unioned with any function
found covered in the coverage profiles supplied when the region was built,
so that unreachable
utilities do not dilute the denominator. We summarise the coverage curve by its mean over eight log-spaced budgets
from 10 to 10 000 inputs (Section 4.4), on twenty draw seeds in a fresh process whose history no loop run shares,
so that a generator is credited for how fast it reaches code as well as
how much. Coverage is a proxy for bug-finding power; Section 5.6 checks that link on five known bugs.

Why this is the right evidence for the question, and not a fuzzing
campaign or a bug count, follows from what the question is about. The
question is whether the loop that writes a generator needs a signal, so
the outcome must measure the generator the loop hands back, on its own,
before any fuzzer mutates it and on inputs the loop never saw; a campaign
would measure the fuzzer as much as the generator, and a bug count on
five known bugs is too coarse to separate arms that differ by a few
points. Ten thousand inputs is the regime in which generator quality
dominates: almost every generator in the study draws and runs that many in under
five minutes, sixteen of the 1 172 measured generators taking longer and
thirteen of those sixteen being tomlc99's (Sections 8 and 5.13 give the
ones whose cells time out), the coverage curves have slowed (Figure 2),
and what
separates generators at that point is the structure they encode, not the
budget. Small parsers with a static call graph are the targets on which
that outcome can be measured exactly, as coverage of the whole reachable
region rather than a sample of it, and on which ground-truth bugs with
pre-fix builds exist to check the proxy; four small parsers of two text formats bound how far the result generalises (Section 8).

The unit of analysis is the loop replicate, not the draw, because the
model is a high-variance author: 44 of the first model's 180 first drafts failed a guard. Fuzzing
evaluations that compare configurations from one run each are unreliable
for the same reason (Klees et al. 2018; Böhme et al. 2022), and the remedy
is the same: independent repetitions, an effect size with an interval, and
a test that does not assume a distribution (Arcuri and Briand 2011). We
use the Vargha-Delaney A12 statistic (Vargha and Delaney 2000), a
permutation test on the difference of replicate means, and Holm's
correction within each target's confirmatory family. A systematisation of
150 fuzzing evaluations found the same guidance widely ignored (Schloegel
et al. 2024), and benchmark platforms such as FuzzBench (Metzman et al.
2021) and Magma (Hazimeh et al. 2020) exist to enforce it for fuzzers;
there is no equivalent for LLM-written generators, so the fixed references here are the grammar's own expansion and random
text, with an hour of AFL++ as a fuzzer reference. What the approach
needs from this section is one primary outcome fixed before the first run
and a design whose sensitivity can be stated next to every null.

## 8. Related work

**Language models that produce inputs directly.** TitanFuzz and FuzzGPT
have a model write the programs that exercise deep-learning libraries,
zero-shot and then steered towards unusual programs (Deng et al. 2023,
2024). Fuzz4All prompts a model for test inputs with an autoprompting loop
and fuzzes compilers with the inputs themselves (Xia et al. 2024).
ChatAFL draws a protocol's grammar and state model out of the model to
guide a network fuzzer (Meng et al. 2024), and Cottontail lets the model
solve the path constraints a concolic executor cannot, for highly
structured inputs (Tu et al. 2026). Ackerman and Cybenko (2023) have a
model read a format specification and produce seeds and generators for
parsers, in a registered report. Jiang et al. (2024) survey this line and
name its recurring limits, insufficient diversity and limited validity;
Wang et al. (2024) and Hou et al. (2024) place it within the wider use of
language models for testing and for software engineering. Our failure
taxonomy (Section 5.7) counts where the authoring itself fails, almost
always before either limit applies.
These systems ask the model for inputs; ours asks it for a program that
produces inputs, which is drawn ten thousand times per measurement and can
be steered by what it produces.

**Language models that write property-based tests.** Vikram et al. (2023)
ask whether models can write good property-based tests and find the
generators competent but the properties weak; Maaz et al. (2025) run an
agent that writes property-based tests across the Python ecosystem and
finds bugs. Both share our object, a Hypothesis strategy written by a
model, and neither compares feedback signals; the revision loop in Maaz et
al. is triggered by a failing test rather than by coverage.

**A coverage-free refinement loop.** Closest to our proxy arm is Ibrahim
(2026), concurrent and independent work we came to after our analysis plan
was frozen and our data collected. He refines a Hypothesis strategy for
cJSON, derived from the same ANTLR JSON grammar we use, from three signals
a black-box harness computes for itself: the acceptance rate, the number of
distinct structural fingerprints and the number of distinct parser
rejection messages. Over fifteen seeded runs per arm of up to five
iterations of up to 500 examples, with gpt-4.1-mini as the proposer, mean
acceptance rose from 58.2 to 97.1% against a static baseline with complete
rank separation; no crash occurred in either arm, and the paper is explicit
that the effect concerns generator validity rather than bug finding. The
design shares our object, our grammar, an AST screen over model-authored
code, and two of our targets, although the archived parson run substitutes a
human for the model as proposer and the repository's later parson
replication uses the model. It differs in what it measures. Acceptance
rate is the tested outcome throughout and there is by construction no
coverage oracle, so the premise that an instrumentation-free signal stands
in for coverage is argued rather than measured, and the risk that a
generator driven to a high acceptance rate stops exercising the
accept-or-reject boundary is named there as a limitation. Its own comparison of signals is an ablation over which subset of that
feedback the proposer sees, reported descriptively at four usable runs per
mode with no test claimed. Section 5.5 measures the premise against a
coverage oracle, and Sections 5.11 to 5.13 ask whether the signal is needed
at all. Two extensions that paper leaves to future
work are in the design reported here: a target in a second format, and a
comparison against an external fuzzer, although ours is not at a matched
execution budget either (Section 5.8). A third, a larger-sample replication
of that ablation, is exceeded by the ten replicates per cell here but not by
the fifteen runs per arm of its own main comparison. The accompanying repository reports, after the archived preprint, a
no-feedback arm, which it calls pre-registered, whose prompts carry no
feedback and which is indistinguishable from the refined arm on acceptance, and a replication on
parson with the same proposer in which refinement lowered it; both are
concordant with what we find on a different outcome.

**Evaluation methodology.** Klees et al. (2018) set the repetition and
statistics bar for fuzzing evaluations, Böhme et al. (2022) show how
unreliable a coverage comparison from few runs is, and Schloegel et al.
(2024) find the bar still rarely met. Kitsios et al. (2026) show that
fuzzer components interact, so that a component's effect measured in one
configuration need not hold in another; Section 5.10 is that observation
one level up, with the author model as the interacting factor. Wolff et
al. (2025) run twenty trials per fuzzer and target in a study of
fuzzing in development workflows, the replication level our design
approaches. Baltes et al. (2026) extend the same demands to studies whose
object is a language model, and Siddiq et al. (2025) document how often
such studies cannot be reproduced because the served model, its version
and its settings go unrecorded; every call in our artifact carries the
served identifier. Zhao et al. (2026) ask, in a replicability study,
whether coverage and mutation scores of model-generated tests predict
their effectiveness, the question Section 5.6 asks of coverage and bug
reach; Ouédraogo et al. (2026) show the scale at which prompt variation
alone must be evaluated. Park and Yun (2026) survey agentic fuzzing and
criticise single extended runs as its dominant evaluation. We follow Klees et al. and Böhme et al. with ten replicates, effect sizes with
bootstrap intervals, permutation tests and a pre-specified analysis, and
Section 5.1 is a concrete instance of Schloegel et al.'s criticism: a
confound only tabulating the loop's instructions across every replicate
exposed. We add the design's measured sensitivity,
which fuzzing evaluations rarely report.

**Loops that evolve generators with a model.** ELFuzz evolves whole fuzzer
programs with CodeLlama-13B, selecting survivors by the sets of code their
inputs cover rather than by a single coverage value, over 20 to 55 hours of
synthesis per target, against Grammarinator, ISLa, ISLearn and GLADE on
seven targets, ten repetitions, no significance tests (Chen et al. 2025). G2Fuzz has the
model write and mutate Python generators for binary formats and re-invokes
it when AFL++ stalls (Zhang et al. 2025). Both are driven by coverage
and neither asks whether that signal is needed. ELFuzz takes Grammarinator
on the same grammar as its grammar-based baseline, which is why it is ours;
G2Fuzz, on binary formats, compares against AFL++ configurations and
format-aware fuzzers.

**Agents that write generators.** Locus has an agent synthesise the
predicates that direct a fuzzer towards a target location (Zhu et al.
2026), and FuzzAgent has several agents evolve library fuzz drivers (Lyu
et al. 2026); both steer with coverage. Gentoo is the closest work (Vikram
and Padhye 2026). A Claude agent with terminal access, library source and JQF
tooling synthesises Java generators in three configurations: raw fuzzing
output only, static dominator analysis with per-branch coverage reports,
and agent-ranked predicates with the same reports. With five repetitions per configuration, agent generators significantly beat
human-written ones on four of seven libraries. Gentoo also compares synthesis-time
configurations: a baseline agent that refines from raw fuzzing statistics
and its own generated inputs, and two that add predicate-level coverage
reports. It finds predicate feedback "beneficial but not decisive compared
to a well-prompted baseline agent" (their Section 4.4) and that "the
initial agent synthesis accounts for most of the coverage gain" (their
Section 1.2), which is the result we reach. The convergence is in the
final level, not in the path to it: Gentoo's feedback configurations
improved on their own first iteration by 18 and 57% on average (medians 12
and 11%), against rarely more than two coverage points on a base of 50 to 66 here. A strong agent that reads the source, weaker first generators, a campaign
outcome and a one-hour cap on iteration may each explain the difference; none is
tested here. Our study differs in three ways. Its control sees no
coverage at all, where Gentoo's baseline still reads the fuzzer's
statistics. It works in the opposite regime: in the pre-specified design a cheap
model never sees the parser's source or its error messages, and sees its
coverage only in the two oracle arms, at three cents a run against their
7.5 to 12.8 USD per synthesis, and the signal it adds needs no
instrumentation. And it replaces
five repetitions with a pre-specified design of ten replicates per cell,
a single primary outcome and a correction over the family, which is what
let it bound the refinement delta within a replicate and state, beside
every null, how large a between-arm effect it could have detected
(Section 5.9). It does not separate the author's variance from the policy,
because each arm drew its own first draft; one shared draft branched four
ways is Sections 5.11 to 5.13. Their stated threats, Java only, one model,
possible memorisation of library source and fixed-time campaigns,
motivated our C targets, prompts anonymised apart from the injected
function names, input-count budgets and a second model; two cheap models remain a narrow base.

## 9. Conclusion

At a budget of five iterations under a nominal cap of 2 500 harness executions, with a cheap model
and no access to the parser, the generator a model writes from a grammar in
its first working draft is most of the generator the loop delivers. What
that draft adds over the grammar alone is narrow: a grammar expansion given
a one-step truncation mutator, a baseline added after the first review,
reached every ground-truth bug our generators reached, and on json-parser's
over-reads in a median of 2 to 86 inputs against the arms' 513 to 5 286,
though on tomlc99's NULL dereference two of the arms were faster
(exploratory, Section 5.6). The structural signal the loop was given
carries less of the coverage it stands in for than its use assumes: pooled
over arms it orders different generators roughly as coverage does on two of
the four targets and not on the other two, and within a single replicate,
where the loop uses it to pick a best iteration and to decide a rollback,
the median correlation runs from zero to +0.35 (Section 5.5). No comparison
in the pre-specified family survived correction on any target. Among replicates whose first draft drew, telling the
model nothing, or structural facts about its own outputs, changed that generator by less than two coverage points on the held-out
parsers; outside that correction, measured
coverage added one to two points on one of those parsers and nothing
detectable on the other two; on that parser, naming the functions to cover
helped less than giving the number (exploratory). In an exploratory analysis, recovery after a failure event followed the repair path the loop took, and a loop that re-seeds on failure produced no unusable generator in 20 runs (0 of 20 against 3 of 20, not significant) without detectably changing the coverage of a usable generator.

Two directions follow. For loop design, the evidence points at the first draft and the repair path before the signal: spend the budget on the grammar, the adaptation note and a seed prompt that asks for near-valid malformed inputs, test re-seeding on failure against in-place repair on the same failed generators, and treat a synthesis-time signal as a hypothesis to test rather than a component to assume. For
evaluation, the development target shows how an event rule can turn every
steered condition into one condition without any visible error, and only tabulating the loop's
instructions across every replicate made it visible. An LLM-written
generator should also be set against the cheapest mutation stage its own
prompt implies, which here matched our generators on every bug they found
(Section 5.6). A second author model,
run on two of the parsers, did not settle which signal to use: it reversed
the ranking on parson, left tomlc99 null, and by effect size was the weaker author on every arm run on those two parsers (Section 5.10). A second Stage 2 parser is pre-specified and costed but unrun; an oracle that also shows the body of the least-covered function was tried in Section 5.12 and did not help, the body shown being that of a function the harness never entered. A shared-seed follow-up was run after the review: with one first draft and one edit policy, no kind of feedback detectably beat none, and richer feedback did worse (Section 5.11), a replication under a frozen plan did not confirm those directions, decided by gate-failed finals that an implementation error kept (Section 5.12), and a second frozen study with the error fixed confirmed one of them: the proxy summary lowered the final below no feedback, by 0.9 points (Section 5.13). Two more have not been run. A repair experiment would randomise the same failed generator to in-place repair with the one-change rule, in-place repair without it, and re-seeding. And one instrumentation-free signal this design never steered on is the parser's own refusal: every arm here was told about its generator's outputs or about the parser's coverage, never the parser's own rejection message, and a summary of distinct rejection messages and offsets would cost no more than the proxy did (Ibrahim 2026). Section 5.5 now gives that signal the validity test the proxy got, and on tomlc99, the secondary target, it tracks coverage better than any instrumentation-free signal this study steered on (+0.49, interval excluding zero under a replicate-level bootstrap), while being null on the development target, not distinguishable from zero on cJSON, and uncomputable on parson. An arm steered on it is the experiment this result most clearly motivates. Everything needed to check these statements is in the artifact.

The use of large language models in this work is declared in Section 4.7.

## Statements and Declarations

**Competing interests.** The authors have no financial or non-financial
interests directly or indirectly related to this work.

**Funding.** No external funding was received. API usage was paid by the
authors: about 18.1 USD of DeepSeek credit, being 4.63 USD for the 180
main-study runs (Sections 4.3 and 4.6), 2.09, 5.03 and 6.32 USD for the
three follow-up studies (Section 4.3 and Sections 5.11 to 5.13), and about
0.05 USD for two pilot runs, and about 3.5 USD of OpenAI credit for the 60
second-model runs, about 21.6 USD in all. The
measurement cells, the bug campaigns and the AFL++ runs were local
compute (Section 5.8).

**Data availability.** Every run (prompts, responses, generators,
per-iteration statistics, provenance), every measured cell with its
input-set hash, the campaign rows, the analysis scripts that produce every
table and every data figure, the four frozen analysis plans and their amendment history, and the
vendored parser sources at their pinned commits are in the artifact
repository, branch paper/multi-target, tag jss-submission-2026-12b:
https://github.com/Ackahkelvin45/synthesis-time-signals/tree/jss-submission-2026-12b.
Figure 1 is a schematic of the loop drawn for the paper, not an output of the analysis scripts; every other figure is regenerated byte-identically by eval/figures.py. Every attempt, including those that failed, is a row in the batch
manifests, and the batch driver's raw logs are included, since the
correction recorded in Section 8 is derived from them and its count of
failing log segments is reconstructible only from the complete set. The
second model's runs are included on the same footing as the first's. The git history
is the timestamp of the plans, none of which was registered with a public
registry (Section 4.1).

**Ethics.** The study involved no human participants and no animals.

**Use of large language models.** Large language models appear in this
work in two distinct roles, as the object of study and as an assistant
during the research. Both are declared in Section 4.7.

**CRediT authorship contribution statement.** Kelvin Ackah:
Conceptualization, Methodology, Software, Investigation, Data curation,
Formal analysis, Visualization, Writing, original draft. Kwabena
Owusu-Agyemang: Supervision, Writing, review and editing. Rose-Mary
Owusuaa Mensah Gyening: Supervision, Writing, review and editing. Kate
Takyi: Supervision, Writing, review and editing.

**Declaration of generative AI and AI-assisted technologies in the
writing process.** During the preparation of this work the authors used
an AI coding assistant (Claude, Anthropic) to draft text that the authors
then revised, and to check numbers in the text against the generated
reports, as stated in Section 4.7. After using this tool, the authors
reviewed and edited the content as needed and take full responsibility
for the content of the published article.

## References

- Ackerman, J., and Cybenko, G. (2023). Large language models for fuzzing
  parsers (registered report). FUZZING 2023. ACM. https://doi.org/10.1145/3605157.3605173
- Arcuri, A., and Briand, L. (2011). A practical guide for using statistical
  tests to assess randomized algorithms in software engineering. ICSE 2011.
  https://doi.org/10.1145/1985793.1985795
- Aschermann, C., Frassetto, T., Holz, T., Jauernig, P., Sadeghi, A.-R., and
  Teuchert, D. (2019). NAUTILUS: fishing for deep bugs with grammars. NDSS
  2019. https://doi.org/10.14722/ndss.2019.23412
- Baltes, S., Angermeir, F., Arora, C., Muñoz Barón, M., Chen, C., Böhme,
  L., Calefato, F., Ernst, N., Falessi, D., Fitzgerald, B., Fucci, D., He,
  J., Treude, C., Kalinowski, M., Lambiase, S., Russo, D., Lungu, M.,
  Martinez Montes, C., Prechelt, L., Ralph, P., van Tonder, R., and Wagner,
  S. (2026). Guidelines for empirical studies in software engineering
  involving large language models. Accepted in Empirical Software
  Engineering. https://doi.org/10.48550/arXiv.2508.15503
- Bastani, O., Sharma, R., Aiken, A., and Liang, P. (2017). Synthesizing
  program input grammars. PLDI 2017. https://doi.org/10.1145/3062341.3062349
- Böhme, M., Pham, V.-T., and Roychoudhury, A. (2016). Coverage-based greybox
  fuzzing as Markov chain. ACM CCS 2016. https://doi.org/10.1145/2976749.2978428
- Böhme, M., Szekeres, L., and Metzman, J. (2022). On the reliability of
  coverage-based fuzzer benchmarking. ICSE 2022. https://doi.org/10.1145/3510003.3510230
- Chen, C., Dolan-Gavitt, B., and Lin, Z. (2025). ELFuzz: Efficient input
  generation via LLM-driven synthesis over fuzzer space. USENIX Security
  2025. https://doi.org/10.48550/arXiv.2506.10323
- Claessen, K., and Hughes, J. (2000). QuickCheck: a lightweight tool for
  random testing of Haskell programs. ICFP 2000. https://doi.org/10.1145/351240.351266
- Deng, Y., Xia, C. S., Peng, H., Yang, C., and Zhang, L. (2023). Large
  language models are zero-shot fuzzers: fuzzing deep-learning libraries via
  large language models. ISSTA 2023. https://doi.org/10.1145/3597926.3598067
- Deng, Y., Xia, C. S., Yang, C., Zhang, S. D., Yang, S., and Zhang, L.
  (2024). Large language models are edge-case generators: crafting unusual
  programs for fuzzing deep learning libraries. ICSE 2024.
  https://doi.org/10.1145/3597503.3623343
- Fioraldi, A., Maier, D., Eißfeldt, H., and Heuse, M. (2020). AFL++:
  combining incremental steps of fuzzing research. USENIX WOOT 2020.
- Hazimeh, A., Herrera, A., and Payer, M. (2020). Magma: a ground-truth
  fuzzing benchmark. Proceedings of the ACM on Measurement and Analysis of
  Computing Systems 4(3). https://doi.org/10.1145/3428334
- Hodován, R., Kiss, Á., and Gyimóthy, T. (2018). Grammarinator: a
  grammar-based open source fuzzer. A-TEST 2018.
  https://doi.org/10.1145/3278186.3278193 (Tool used at version 26.1; the pinned
  generator and every parameter are in the artifact.)
- Holm, S. (1979). A simple sequentially rejective multiple test procedure.
  Scandinavian Journal of Statistics 6(2), 65-70.
- Hou, X., Zhao, Y., Liu, Y., Yang, Z., Wang, K., Li, L., Luo, X., Lo, D.,
  Grundy, J., and Wang, H. (2024). Large language models for software
  engineering: a systematic literature review. ACM Transactions on Software
  Engineering and Methodology 33(8). https://doi.org/10.1145/3695988
- Hough, K., and Bell, J. (2024). Crossover in parametric fuzzing. ICSE
  2024. https://doi.org/10.1145/3597503.3639160
- Ibrahim, Z. M. M. (2026). Coverage-free fuzzing: LLM-guided refinement of
  grammar-based test generators. Preprint, Zenodo. https://doi.org/10.5281/zenodo.22556343
- Jiang, Y., Liang, J., Ma, F., Chen, Y., Zhou, C., Shen, Y., Wu, Z., Fu, J.,
  Wang, M., Li, S., and Zhang, Q. (2024). When fuzzing meets LLMs:
  challenges and opportunities. FSE 2024 Companion. https://doi.org/10.1145/3663529.3663784
- Kitsios, K., Böhme, M., and Bacchelli, A. (2026). On interaction effects in
  greybox fuzzing. ICSE 2026. https://doi.org/10.48550/arXiv.2510.19984
- Klees, G., Ruef, A., Cooper, B., Wei, S., and Hicks, M. (2018). Evaluating
  fuzz testing. ACM CCS 2018. https://doi.org/10.1145/3243734.3243804
- Lampropoulos, L., Hicks, M., and Pierce, B. C. (2019). Coverage guided,
  property based testing. Proceedings of the ACM on Programming Languages
  3(OOPSLA). https://doi.org/10.1145/3360607
- Lemieux, C., Inala, J. P., Lahiri, S. K., and Sen, S. (2023). CodaMosa:
  escaping coverage plateaus in test generation with pre-trained large
  language models. ICSE 2023. https://doi.org/10.1109/ICSE48619.2023.00085
- Lyu, Y., Chen, P., Wu, F., Yu, J., Hon, K. L., and Chen, H. (2026).
  FuzzAgent: multi-agent system for evolutionary library fuzzing.
  https://doi.org/10.48550/arXiv.2605.14431
- Maaz, M., DeVoe, L., Hatfield-Dodds, Z., and Carlini, N. (2025). Agentic
  property-based testing: finding bugs across the Python ecosystem. NeurIPS
  2025 Deep Learning for Code workshop.
  https://doi.org/10.48550/arXiv.2510.09907
- MacIver, D. R., Hatfield-Dodds, Z., et al. (2019). Hypothesis: a new
  approach to property-based testing. Journal of Open Source Software 4(43). https://doi.org/10.21105/joss.01891
- Manès, V. J. M., Han, H., Han, C., Cha, S. K., Egele, M., Schwartz, E. J.,
  and Woo, M. (2021). The art, science, and engineering of fuzzing: a
  survey. IEEE Transactions on Software Engineering 47(11).
  https://doi.org/10.1109/TSE.2019.2946563
- Meng, R., Mirchev, M., Böhme, M., and Roychoudhury, A. (2024). Large
  language model guided protocol fuzzing. NDSS 2024.
  https://doi.org/10.14722/ndss.2024.24556
- Metzman, J., Szekeres, L., Simon, L., Sprabery, R., and Arya, A. (2021).
  FuzzBench: an open fuzzer benchmarking platform and service. ESEC/FSE
  2021. https://doi.org/10.1145/3468264.3473932
- Miller, B. P., Fredriksen, L., and So, B. (1990). An empirical study of the
  reliability of UNIX utilities. Communications of the ACM 33(12).
  https://doi.org/10.1145/96267.96279
- National Vulnerability Database (2025). CVE-2023-53154: cJSON heap buffer over-read in
  parse_string via the length-taking API. NIST.
  https://nvd.nist.gov/vuln/detail/CVE-2023-53154 (accessed 30 October 2026)
- Ouédraogo, W. C., Kaboré, A. K., Li, Y., Tian, H., Koyuncu, A., Klein, J.,
  Lo, D., and Bissyandé, T. F. (2026). Prompt engineering in LLMs for
  automated unit test generation: a large-scale study. Empirical Software
  Engineering 31. https://doi.org/10.1007/s10664-026-10840-4
- Padhye, R., Lemieux, C., and Sen, K. (2019a). JQF: coverage-guided
  property-based testing in Java. ISSTA 2019.
  https://doi.org/10.1145/3293882.3339002
- Padhye, R., Lemieux, C., Sen, K., Papadakis, M., and Le Traon, Y. (2019b).
  Semantic fuzzing with Zest. ISSTA 2019. https://doi.org/10.1145/3293882.3330576
- Park, S., and Yun, I. (2026). Agentic fuzzing: opportunities and
  challenges. https://doi.org/10.48550/arXiv.2605.10074
- Schloegel, M., Bars, N., Schiller, N., Bernhard, L., Scharnowski, T.,
  Crump, A., Ale-Ebrahim, A., Bissantz, N., Muench, M., and Holz, T. (2024).
  SoK: prudent evaluation practices for fuzzing. IEEE S&P 2024.
  https://doi.org/10.1109/SP54263.2024.00137
- Serebryany, K., Bruening, D., Potapenko, A., and Vyukov, D. (2012).
  AddressSanitizer: a fast address sanity checker. USENIX ATC 2012.
- Siddiq, M. L., Islam-Gomes, A., Sekerak, N., and Santos, J. C. S. (2025).
  Large language models for software engineering: a reproducibility crisis.
  https://doi.org/10.48550/arXiv.2512.00651
- Srivastava, P., and Payer, M. (2021). Gramatron: effective grammar-aware
  fuzzing. ISSTA 2021. https://doi.org/10.1145/3460319.3464814
- Steinhöfel, D., and Zeller, A. (2022). Input invariants. ESEC/FSE 2022.
  https://doi.org/10.1145/3540250.3549139
- Sun, M., Yang, Y., and Zhou, Y. (2026). Once4All: skeleton-guided SMT
  solver fuzzing with LLM-synthesized generators. ASPLOS 2026.
  https://doi.org/10.48550/arXiv.2508.20340
- Tu, H., Lee, S., Li, Y., Chen, P., Jiang, L., and Böhme, M. (2026).
  Cottontail: large language model-driven concolic execution for highly
  structured test input generation. IEEE S&P 2026.
  https://doi.org/10.48550/arXiv.2504.17542
- Vargha, A., and Delaney, H. D. (2000). A critique and improvement of the CL
  common language effect size statistics of McGraw and Wong. Journal of
  Educational and Behavioral Statistics 25(2), 101-132.
  https://doi.org/10.3102/10769986025002101
- Vikram, V., Lemieux, C., Sunshine, J., and Padhye, R. (2023). Can large
  language models write good property-based tests?
  https://doi.org/10.48550/arXiv.2307.04346
- Vikram, V., and Padhye, R. (2026). Fuzzing with agents? Generators are all
  you need. https://doi.org/10.48550/arXiv.2604.01442
- Wang, J., Chen, B., Wei, L., and Liu, Y. (2019). Superion: grammar-aware
  greybox fuzzing. ICSE 2019. https://doi.org/10.1109/ICSE.2019.00081
- Wang, J., Huang, Y., Chen, C., Liu, Z., Wang, S., and Wang, Q. (2024).
  Software testing with large language models: survey, landscape, and
  vision. IEEE Transactions on Software Engineering 50(4), 911-936.
  https://doi.org/10.1109/TSE.2024.3368208
- Wolff, D. J., Shariffdeen, R., Noller, Y., and Roychoudhury, A. (2025).
  Shifting fuzzing left in software workflows. Empirical Software
  Engineering 30, 146. https://doi.org/10.1007/s10664-025-10702-5
- Xia, C. S., Paltenghi, M., Le Tian, J., Pradel, M., and Zhang, L. (2024).
  Fuzz4All: Universal fuzzing with large language models. ICSE 2024.
  https://doi.org/10.1145/3597503.3639121
- Zalewski, M. (2014). American Fuzzy Lop. https://lcamtuf.coredump.cx/afl/
- Zhang, K., Li, Z., Wu, D., Wang, S., and Xia, X. (2025). Low-cost and
  comprehensive non-textual input fuzzing with LLM-synthesized input
  generators. USENIX Security 2025. https://doi.org/10.48550/arXiv.2501.19282
- Zhao, J., Zhou, S., and Cohen, E. (2026). Do coverage and mutation scores
  of LLM-generated test suites correlate with their effectiveness?
  (replicability study). ISSTA 2026. https://doi.org/10.48550/arXiv.2607.22880
- Zhu, J., Shen, C., Li, Z., Yu, J., Chen, Y., and Pei, K. (2026). Locus:
  agentic predicate synthesis for directed fuzzing. ICSE 2026.
  https://doi.org/10.48550/arXiv.2508.21302
