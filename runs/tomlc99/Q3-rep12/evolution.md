# Strategy evolution

- iter 1: build rejected (import: TypeError: sequence item 0: expected str instance, SampledFromStrategy found) -> rollback
- iter 2: acc=0.135 novelty=20 cap_mass=0.314 score=59.5 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.083 novelty=17 cap_mass=0.069 score=58.2 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.18 novelty=14 cap_mass=0.127 score=61.0 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.283 novelty=14 cap_mass=0.253 score=52.1 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
