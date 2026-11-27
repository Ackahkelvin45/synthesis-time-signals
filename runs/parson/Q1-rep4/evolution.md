# Strategy evolution

- iter 1: gated at acc=0.00; full run skipped
- iter 2: gated at acc=0.00; discarded, back to iter 1
- iter 3: gated at acc=0.00; discarded, back to iter 1
- iter 4: acc=0.746 novelty=17 cap_mass=0.015 score=67.3 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.734 novelty=19 cap_mass=0.023 score=69.5 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
