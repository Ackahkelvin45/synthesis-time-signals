# Strategy evolution

- iter 1: build rejected (import: TypeError: sequence item 0: expected str instance, SampledFromStrategy found) -> rollback
- iter 2: acc=0.451 novelty=37 cap_mass=0.241 score=216.8 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.62 novelty=42 cap_mass=0.032 score=247.6 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.746 novelty=42 cap_mass=0.084 score=263.7 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.729 novelty=52 cap_mass=0.086 score=263.7 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
