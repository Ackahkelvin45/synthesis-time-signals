# Strategy evolution

- iter 1: build rejected (import: TypeError: text() got an unexpected keyword argument 'blacklist_characters') -> rollback
- iter 2: build rejected (import: InvalidArgument: Did you mean st.sampled_from([<function _array_from.<locals>.build at 0x106baad40>, <function _inline_table_from.<locals>.build at 0x106baade0>])?  st.one_of() is used to comb) -> rollback
- iter 3: acc=0.26 novelty=32 cap_mass=0.132 score=184.6 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 4: acc=0.237 novelty=38 cap_mass=0.217 score=212.3 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
- iter 5: acc=0.391 novelty=53 cap_mass=0.139 score=275.8 crash=False deviations=[] -> next: improve_strategy (make it a better fuzzer for this grammar, using the run feedback above where it is given)
