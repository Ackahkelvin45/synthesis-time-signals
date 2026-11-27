# Strategy evolution

- iter 1: build rejected (import: TypeError: _make_array() missing 1 required positional argument: 'depth') -> rollback
- iter 2: acc=0.406 novelty=39 cap_mass=0.035 score=219.7 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.743 novelty=34 cap_mass=0.004 score=229.1 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.823 novelty=44 cap_mass=0.0 score=259.0 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.701 novelty=44 cap_mass=0.0 score=254.0 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
