# Strategy evolution

- iter 1: build rejected (import: NameError: name '_obj' is not defined) -> rollback
- iter 2: acc=0.42 novelty=9 cap_mass=0.0 score=74.4 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.483 novelty=10 cap_mass=0.0 score=78.4 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.597 novelty=11 cap_mass=0.0 score=76.4 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.706 novelty=17 cap_mass=0.0 score=78.1 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
