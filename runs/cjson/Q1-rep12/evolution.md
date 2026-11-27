# Strategy evolution

- iter 1: build rejected (import: NameError: name '_obj' is not defined) -> rollback
- iter 2: build rejected (import: AttributeError: 'LazyStrategy' object has no attribute 'flat_map') -> rollback
- iter 3: acc=0.36 novelty=16 cap_mass=0.0 score=51.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.494 novelty=20 cap_mass=0.0 score=70.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.434 novelty=14 cap_mass=0.0 score=64.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
