# Strategy evolution

- iter 1: acc=0.351 novelty=3 cap_mass=0.0 score=73.6 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 2: acc=0.197 novelty=7 cap_mass=0.0 score=77.3 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: mid-run error (TypeError: <lambda>() missing 1 required positional argument: 'c') -> rollback
- iter 4: acc=0.369 novelty=8 cap_mass=0.0 score=74.7 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.289 novelty=16 cap_mass=0.0 score=79.5 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
