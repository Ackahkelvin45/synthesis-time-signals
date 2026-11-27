# Strategy evolution

- iter 1: build rejected (import: TypeError: _deep() missing 1 required positional argument: 'draw') -> rollback
- iter 2: build rejected (import: NameError: name '_obj_with' is not defined) -> rollback
- iter 3: acc=0.391 novelty=20 cap_mass=0.051 score=66.0 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
- iter 4: acc=0.443 novelty=20 cap_mass=0.006 score=70.1 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
- iter 5: acc=0.508 novelty=18 cap_mass=0.008 score=63.2 crash=False deviations=['deep_nesting'] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
