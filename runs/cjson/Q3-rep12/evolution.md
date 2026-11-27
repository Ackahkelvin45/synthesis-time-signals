# Strategy evolution

- iter 1: build rejected (import: NameError: name '_obj' is not defined) -> rollback
- iter 2: acc=0.154 novelty=14 cap_mass=0.0 score=77.8 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.526 novelty=14 cap_mass=0.0 score=76.7 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.429 novelty=14 cap_mass=0.0 score=75.3 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.694 novelty=16 cap_mass=0.0 score=75.6 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
