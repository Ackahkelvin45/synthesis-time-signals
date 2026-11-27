# Strategy evolution

- iter 1: build rejected (import: TypeError: _deep() missing 1 required positional argument: 'draw') -> rollback
- iter 2: acc=0.62 novelty=16 cap_mass=0.0 score=51.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.58 novelty=17 cap_mass=0.0 score=52.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.36 novelty=15 cap_mass=0.0 score=50.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.403 novelty=13 cap_mass=0.0 score=48.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
