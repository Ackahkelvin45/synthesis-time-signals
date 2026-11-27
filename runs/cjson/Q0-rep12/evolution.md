# Strategy evolution

- iter 1: build rejected (import: NameError: name '_obj' is not defined) -> rollback
- iter 2: acc=0.603 novelty=14 cap_mass=0.0 score=64.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.634 novelty=13 cap_mass=0.0 score=63.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.531 novelty=12 cap_mass=0.0 score=62.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.523 novelty=14 cap_mass=0.0 score=64.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
