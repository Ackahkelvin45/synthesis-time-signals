# Strategy evolution

- iter 1: build rejected (import: TypeError: _deep() missing 1 required positional argument: 'draw') -> rollback
- iter 2: acc=0.509 novelty=20 cap_mass=0.0 score=78.7 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.526 novelty=25 cap_mass=0.0 score=79.5 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.603 novelty=24 cap_mass=0.0 score=78.4 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.583 novelty=24 cap_mass=0.0 score=79.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
