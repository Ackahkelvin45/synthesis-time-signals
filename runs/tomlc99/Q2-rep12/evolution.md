# Strategy evolution

- iter 1: build rejected (import: TypeError: sequence item 0: expected str instance, SampledFromStrategy found) -> rollback
- iter 2: gated at acc=0.00; full run skipped
- iter 3: gated at acc=0.00; discarded, back to iter 2
- iter 4: acc=0.058 novelty=7 cap_mass=0.0 score=46.0 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.172 novelty=23 cap_mass=0.0 score=61.1 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
