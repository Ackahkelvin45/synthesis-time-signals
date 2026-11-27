# Strategy evolution

- iter 1: build rejected (import: TypeError: _deep() missing 1 required positional argument: 'draw') -> rollback
- iter 2: acc=0.354 novelty=11 cap_mass=0.0 score=77.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.303 novelty=18 cap_mass=0.0 score=79.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.366 novelty=19 cap_mass=0.0 score=76.7 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.32 novelty=16 cap_mass=0.0 score=79.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
