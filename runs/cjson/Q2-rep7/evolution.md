# Strategy evolution

- iter 1: acc=0.269 novelty=16 cap_mass=0.0 score=74.4 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 2: acc=0.36 novelty=17 cap_mass=0.0 score=75.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.486 novelty=19 cap_mass=0.024 score=73.9 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: build rejected (import: TypeError: 'LazyStrategy' object is not subscriptable) -> rollback
- iter 5: acc=0.411 novelty=19 cap_mass=0.021 score=78.1 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
