# Strategy evolution

- iter 1: build rejected (import: TypeError: _deep() missing 1 required positional argument: 'draw') -> rollback
- iter 2: acc=0.389 novelty=15 cap_mass=0.0 score=60.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.346 novelty=24 cap_mass=0.0 score=74.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.369 novelty=24 cap_mass=0.0 score=74.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.294 novelty=24 cap_mass=0.0 score=74.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
