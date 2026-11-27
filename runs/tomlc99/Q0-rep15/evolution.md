# Strategy evolution

- iter 1: build rejected (import: NameError: name '_array_of' is not defined) -> rollback
- iter 2: build rejected (import: NameError: name '_array' is not defined) -> rollback
- iter 3: acc=0.378 novelty=21 cap_mass=0.078 score=167.6 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.388 novelty=26 cap_mass=0.074 score=182.5 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.384 novelty=27 cap_mass=0.106 score=194.1 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
