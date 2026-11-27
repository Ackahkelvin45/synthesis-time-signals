# Strategy evolution

- iter 1: acc=0.597 novelty=61 cap_mass=0.191 score=59.8 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 2: acc=0.654 novelty=50 cap_mass=0.114 score=60.0 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: build rejected (strategy does not parse: invalid syntax (<unknown>, line 1)) -> rollback
- iter 4: build rejected (strategy does not parse: invalid syntax (<unknown>, line 1)) -> rollback
- iter 5: acc=0.631 novelty=43 cap_mass=0.109 score=57.8 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
