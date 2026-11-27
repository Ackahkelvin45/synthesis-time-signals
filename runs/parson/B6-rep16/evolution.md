# Strategy evolution

- iter 1: acc=0.163 novelty=16 cap_mass=0.105 score=58.1 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
- iter 2: build rejected (disallowed import: random) -> rollback
- iter 3: acc=0.131 novelty=15 cap_mass=0.13 score=57.6 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
- iter 4: acc=0.14 novelty=12 cap_mass=0.102 score=54.0 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
- iter 5: gated at acc=0.00; full run skipped
