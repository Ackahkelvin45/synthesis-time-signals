# Strategy evolution

- iter 1: build rejected (strategy does not parse: invalid syntax (<unknown>, line 1)) -> rollback
- iter 2: build rejected (import: AttributeError: 'function' object has no attribute 'calc_is_cacheable') -> rollback
- iter 3: acc=0.389 novelty=44 cap_mass=0.14 score=216.8 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
- iter 4: acc=0.409 novelty=51 cap_mass=0.021 score=231.4 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
- iter 5: acc=0.423 novelty=62 cap_mass=0.014 score=252.3 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
