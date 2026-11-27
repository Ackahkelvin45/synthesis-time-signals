# Strategy evolution

- iter 1: gated at acc=0.00; full run skipped
- iter 2: gated at acc=0.00; discarded, back to iter 1
- iter 3: acc=0.373 novelty=14 cap_mass=0.196 score=52.9 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.366 novelty=24 cap_mass=0.188 score=77.8 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.28 novelty=22 cap_mass=0.235 score=76.7 crash=False deviations=['duplicate_keys'] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
