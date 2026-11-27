# Strategy evolution

- iter 1: build rejected (import: TypeError: sequence item 0: expected str instance, SampledFromStrategy found) -> rollback
- iter 2: build rejected (import: AttributeError: 'LazyStrategy' object has no attribute 'union') -> rollback
- iter 3: acc=0.38 novelty=44 cap_mass=0.075 score=250.5 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
- iter 4: acc=0.443 novelty=51 cap_mass=0.129 score=213.6 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
- iter 5: acc=0.489 novelty=57 cap_mass=0.187 score=225.7 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar (no run feedback is provided))
