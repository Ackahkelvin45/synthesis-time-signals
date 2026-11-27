# Strategy evolution

- iter 1: acc=0.1 novelty=24 cap_mass=0.057 score=59.5 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 2: acc=0.286 novelty=29 cap_mass=0.01 score=64.9 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.294 novelty=24 cap_mass=0.0 score=63.8 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: build rejected (strategy does not parse: invalid syntax (<unknown>, line 1)) -> rollback
- iter 5: acc=0.326 novelty=28 cap_mass=0.0 score=62.0 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
