# Strategy evolution

- iter 1: build rejected (import: TypeError: sequence item 0: expected str instance, SampledFromStrategy found) -> rollback
- iter 2: acc=0.531 novelty=49 cap_mass=0.027 score=234.5 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.175 novelty=16 cap_mass=0.0 score=151.0 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.179 novelty=14 cap_mass=0.03 score=154.6 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.165 novelty=13 cap_mass=0.0 score=138.0 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
