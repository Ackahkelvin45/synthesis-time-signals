# Draft: Section 7 Discussion, third draft (2026-09-15), revised to the blueprint. No em-dashes.

**The draft and the prompt, not the loop.** Four refinement rounds rarely moved a working first draft by more than two coverage points, so what the loop delivers is mostly what the model wrote first. The generators' clearest advantage over the grammar's own expansion was the bug campaigns, and the follow-up baseline shows why: the prompt asked for near-valid malformed inputs, and a grammar expansion given a one-step truncation mutator reaches every bug any LLM arm reached, and on json-parser's over-reads in a median of 2 to 86 inputs against the arms' 513 to 5 286 (Section 5.6). What a cheap model adds to a grammar is therefore small and nameable, here a habit of emitting cut-off values, and it belongs to the prompt rather than to any round of refinement. Evaluations that set an LLM-written generator against a grammar-only baseline, as ELFuzz and this paper's first version do, should include the cheapest mutation stage that the prompt's wording implies.

**What the heterogeneity says.** Gentoo's thesis is that a generator which
encodes the target's structure needs little help from the fuzzer that runs
it (Vikram and Padhye 2026). Seen from below, with a cheap model that never reads the parser, the same thesis appears at synthesis time. The analysis plan listed four possible outcomes and this is the fourth, a result that differs by target. The same policies, in the same loop, with the same model, produced a detectable gain, before correction,
on one held-out parser (parson, under measured coverage), a gain against
the proxy by effect size but not by the pre-specified test, and none
against no steering, on a second (cJSON), nothing on the
third (tomlc99), and nothing attributable to any signal on the development
target. A second author model changed the ordering again: on parson
gpt-5-mini's proxy arm beat no steering and its coverage arm did not beat
the proxy, the reverse of the first model, while tomlc99 stayed null
(Section 5.10). That reading has a
sharp limit on tomlc99, where a mechanical expansion of the same grammar
beat every LLM condition at the seed and after refinement, so the first
attempt is most of the result only where the model's first attempt is
good.

Three readings are consistent with the heterogeneity, and the study
separates them only partly. The first is headroom. The seed already
reaches 50 to 70% of reachable branches, and the branches left may need
inputs a grammar-derived generator does not naturally produce. parson is the one
target where the oracle found something to do, and 40 of its 144
functions are parse-reachable; tomlc99, where no signal did anything, has
the largest reachable region of the four (53 functions), so the count of
reachable functions does not order the gains. tomlc99's remaining
branches may lie on paths a TOML grammar does not describe. The second is
the author: the model failed a guard in 44 of 180 first drafts, and on
tomlc99 its seeds lose to a mechanical generator, so on that target the
author rather than the signal may be what binds. The third is the signal's form:
the scalar helped on parson and the named-function variant did not, which
suggests the model can act on "do better" with a number attached but not
on "cover function X" when X is a name whose body it has never seen
(the direction recurred in Section 5.11 and, among pairs whose finals
drew, in Section 5.12, but was confirmed under neither frozen plan).
Section 3.4 gives a second reading of the same result: X lay outside the
harness-reachable region on every held-out parser, which accounts for the
direction without appealing to the model's limits, and accounts too for
showing X's body not helping (R4, Section 5.12). The
second model bears on the second reading and complicates it: it is by effect size
the weaker author on every arm run, and yet on parson it is the model under which
the proxy helped, so author quality alone does not say which signal a loop
can use. A larger budget tests the first reading. For the third, showing the
function's source, tried in Section 5.12, did not help.

**The proxy is not vindicated.** Section 5.5 shows why it was unlikely to:
pooled over arms it orders different generators roughly as coverage does on
two of the four targets and not on the other two, and within a single
replicate, the granularity at which the loop picks a best iteration and
decides a rollback, the median correlation with coverage runs from zero to
+0.35. A signal that cannot reliably order variants of one generator cannot
reliably steer edits to one generator, so the proxy arm's nulls are
evidence about this proxy rather than about instrumentation-free steering in
general. Its outcomes match. How far that generalises is now partly
measured rather than argued: three signals designed independently of ours do
no better, pooled, on the three JSON parsers and worse on parson, under a plan
frozen before they were computed, although within a replicate they match or
exceed it on all four targets (Section 5.5). But one of them, the count of
distinct rejection messages on the secondary target tomlc99, carries more of
the coverage than any instrumentation-free signal this study steered on, so
signal weakness is not the claim we rest on.
The claim that does not depend on it is an empirical ceiling. The coverage
arms were given the oracle itself, and on three of the four targets that did
not detectably beat no steering, so on those targets there was little for any
approximation of it to capture. That is weaker than it first looks, and
deliberately so: steering value is not monotone in signal fidelity. Section
5.2 shows C3n, which carries strictly more coverage information than C3s,
doing no better, and Section 5.10 shows the proxy beating no steering on
parson under the second model where the oracle did not, so an approximation
can outperform what it approximates. The ceiling bounds what was available on
these targets; it does not bound what a better signal could elicit from a
different author. The proxy never detectably beat no steering on any
target under the first model, and on cJSON sat detectably below it
before correction, while beating it on one target under the second (A12 0.79,
exploratory), so it does not earn its place as a general component. But it is also not the reason refinement fails: on tomlc99 the
oracle does no better, and on parson the oracle's gain is one to two
points, so the ceiling the proxy was meant to approximate is itself low. What the proxy arm did have, uniquely, was the empty
ExceptionGroup repair message; it also holds five of the ten collapses,
and Section 6 shows both to be properties of the repair path rather than
of the signal. In the one frozen comparison run under the stated fallback rule, the proxy summary did slightly worse than no feedback, by 0.9 points (Section 5.13); the earlier frozen test of the same direction was reversed by three gate-failed finals (Section 5.12), so a loop like this one has no reason to include it.

**Repair policy as the most promising lead.** Every agentic loop that lets a
model fix its own code has a repair path, and ours shows a clean,
replicated failure of the "here is your code, change one thing" pattern:
the model resubmits its own output, and an explicit error message does not
stop it. Whether seeing its own code or the one-change rule drives this,
the design cannot say. Re-seeding with the failure text, which removes
both, stops the resubmission, and a loop that always re-seeds produced no unusable generator on
two targets (0 of 20 against 3 of 20, not significant). This is exploratory in the pre-specified sense and the
collapse-count difference is not established at ten replicates per cell,
but the three-path table is over 80 replicates, it replicates under the
oracle arms, and its direction is not subtle. The paths were assigned by the loop's rules rather than at random, so what is shown is stagnation under one path and recovery under another, not yet the cause. Keeping the last working generator, as Sections 5.11 and 5.13 do, ends no loop on a gate-failed generator once any generator works, but it protects the loop, not the measurement: three of the second study's 240 finals passed the gate and failed at 10 000 inputs (Section 5.13). In Section 5.12 the rule was not applied to gate failures, an implementation error, and seven finals failed for that reason. For loop design the implication is that the repair path is worth testing before the signal and before any instrumentation, on evidence that is an association and not yet a tested fix: the one prospective comparison here, the re-seed arm, removed the resubmission but added no coverage on either target and its zero collapses in twenty runs were not significant (Section 6.3).

**The development target.** Designing the proxy on a parser whose default build crashes on any object with at least one member was a mistake with a benefit: no signal ever acted there, so its rows test nothing about signals, but it shows that an event priority above the signal, crash first, can silently turn every steered condition into one, a confound found only by tabulating the loop's instructions across every replicate (Section 5.1). The same priority exists in every loop that treats a crash as its objective.

**Implications for practice.** For someone who has a grammar and a parser
binary and wants a generator, the evidence orders the work.

- **Invest in the first draft.** The grammar, the adaptation note and a seed
  prompt that asks for near-valid malformed inputs fix most of the
  generator's reach; four refinement rounds rarely changed it by more than
  two coverage points (Section 5.3).
- **Try re-seeding before repairing in place.** Repaired in place, the model resubmitted its code; re-seeded from the grammar, it recovered (Section 6, exploratory and not randomised).
- **Add a synthesis-time signal only where it can pay.** That requires an
  instrumented build and a first draft that leaves headroom; no signal beat
  no steering in the pre-specified family after correction (Section 5.2). Twenty first drafts cost less than one refinement campaign of a source-reading agent and, on one of our four targets, would have been better spent on the grammar than on any refinement; under an oracle selection the best of three first drafts beat a random refined final in 10 of 12 held-out cells, an upper bound a real selector would not reach (Section 5.8).

**Implications for research.** For researchers evaluating agentic loops: treat the replicate as the unit and pre-specify the outcome and the correction, since a single run cannot separate a signal from the author's variance; check the loop's event priorities before any signal claim (Section 5.1); and test a signal under more than one author model (Section 5.10).

**What would change the conclusion.** A practical effect that this design
missed would have to be smaller than the bound the design puts on it. Between
arms, under the family correction, the test needed a mean shift of 4 to 10
coverage points on a base of 50 to 66, about a true A12 of 0.9, so what can
hide there is a gain of a few points rather than an effect of any size; for
what refinement adds within a replicate the bound is tighter, at most 4.1
points (Section 5.9). A larger
budget, parsers with more unreached branches, and a stronger author are the three cheapest ways to look for it; a claim that a particular signal helps needs more than one author model before it generalises (Section 5.10). The AFL++ row (Section 5.8) shows that the branches the
generators leave unreached are reachable, so headroom in the region is not
what limits them: at a matched input budget the no-steering arm sits 2.8 to
9.1 points below the fuzzer on the held-out parsers, and on parson the
coverage oracle closed that gap, which is where the one detectable oracle
advantage was found. The exception is cJSON's no-steering arm, 1.0 point
below the fuzzer, where the null says nothing about headroom.
