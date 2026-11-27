# Strategy evolution

- iter 1: acc=0.469 novelty=15 cap_mass=0.043 score=73.1 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 2: acc=0.437 novelty=22 cap_mass=0.0 score=74.7 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.334 novelty=24 cap_mass=0.0 score=72.8 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: build rejected (dunder attribute access: __iter__) -> rollback
- iter 5: acc=0.577 novelty=20 cap_mass=0.0 score=71.5 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
