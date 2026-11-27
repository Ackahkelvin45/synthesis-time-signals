# Strategy evolution

- iter 1: build rejected (import: TypeError: text() got an unexpected keyword argument 'blacklist_characters') -> rollback
- iter 2: acc=0.706 novelty=67 cap_mass=0.062 score=248.2 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 3: acc=0.611 novelty=58 cap_mass=0.108 score=240.2 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.604 novelty=60 cap_mass=0.136 score=257.7 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.538 novelty=48 cap_mass=0.141 score=230.8 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
