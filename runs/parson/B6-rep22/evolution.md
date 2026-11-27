# Strategy evolution

- iter 1: build rejected (import: NameError: name '_obj_from' is not defined) -> rollback
- iter 2: gated at acc=0.00; full run skipped
- iter 3: gated at acc=0.00; full run skipped
- iter 4: gated at acc=0.00; full run skipped
- iter 5: acc=0.209 novelty=5 cap_mass=0.0 score=30.0 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
