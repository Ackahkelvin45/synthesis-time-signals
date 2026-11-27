# Strategy evolution

- iter 1: acc=0.846 novelty=50 cap_mass=0.01 score=61.8 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 2: acc=0.889 novelty=48 cap_mass=0.003 score=59.9 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.849 novelty=45 cap_mass=0.02 score=57.7 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: build rejected (strategy does not parse: unterminated string literal (detected at line 762) (<unknown>, line 762)) -> rollback
- iter 5: build rejected (strategy does not parse: unterminated string literal (detected at line 791) (<unknown>, line 791)) -> rollback
